"""Build the on-device server into a verified, user-supplied offline base."""
import argparse
import hashlib
import os
import re
from pathlib import Path
import secrets
import subprocess
import tempfile
from zipfile import ZipFile, ZIP_STORED, ZIP_DEFLATED
import store

ROOT = Path(__file__).resolve().parent
BASE = "3fe88eeb8f129d6c6fce7dd2dfbdc0b2b224b278bd6452d25a31811002ab0915"
ORIGINAL = "ece2e030d3e826d8120309bc6faf88e3ea628f5c36dcd2dc17966395e17e084b"
PACKAGE = Path("com/atari/mobile/rct4m")


def run(*args, **kwargs):
    subprocess.run([str(p) for p in args], check=True, **kwargs)


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def omit_water_batch(data):
    """Optional ARM emulator workaround for a GLES encoder crash during map drawing."""
    # WaterBatch::Render() in the pinned input is a void Thumb function.
    # Return before binding any buffers, keeping the simulation unchanged.
    offset = 0x4D4738
    if data[offset:offset+8] != bytes.fromhex("4f4bf0b57b441b68"):
        raise ValueError("Unknown water renderer")
    return data[:offset] + bytes.fromhex("7047") + data[offset+2:]


def assemble(tmp, base, apktool, tools, android):
    classes = tmp / "classes"
    classes.mkdir()
    run("javac", "--release", "8", "-cp", android, "-d", classes,
        ROOT / "stubs/Contracts.java", *sorted((ROOT / "src").glob("*.java")))
    # Pass only our classes to D8. Never ship the compile-time declarations.
    inputs = [p for p in (classes / PACKAGE).glob("*.class")
              if p.stem not in ("Assets", "Modules")]
    run("java", "-cp", tools / "lib/d8.jar", "com.android.tools.r8.D8",
        "--min-api", "21", "--lib", android, "--output", tmp, *inputs)

    def decode(label, data):
        archive = tmp / (label + ".apk")
        with ZipFile(archive, "w") as z:
            z.writestr("classes.dex", data)
        dest = tmp / label
        run("java", "-Xmx900m", "-jar", apktool, "d", "-r", "-o", dest, archive)
        return dest

    # The retired telemetry SDKs read device identifiers and load a legacy NDK
    # crash handler during launch. Keep the activity context, skip their setup.
    main = decode("client", base.read("classes.dex"))
    folder = main / "smali" / PACKAGE
    activity = folder / "rct.smali"
    text = activity.read_text(encoding="utf-8")
    start = text.index("OfflineServer;->start(")
    end = text.index(".end method", start)
    segment = text[start:end]
    keep = next(line for line in segment.splitlines() if "->instance:" in line)
    first = segment.index("    .line 250")
    window = segment.index("    .line 269")
    finish = segment.index("    .line 261", window)
    if "->startTracking(" not in segment[first:window] or "CrashlyticsNdk;" not in segment[first:window]:
        raise ValueError("Unexpected startup code")
    patched = text[:start] + segment[:first] + keep + "\n" + segment[window:finish] + text[end:]
    activity.write_text("\n".join(line for line in patched.splitlines()
                                   if "Crashlytics;->logException(" not in line) + "\n",
                        encoding="utf-8")
    # JNI still calls these analytics hooks after the player selects a park.
    # Preserve their signatures and the singleton, without invoking Fabric.
    tracker = folder / "EventTracker.smali"
    hooks, count = re.subn(
        r"^(\.method public \w+\(.*?\)V)\n[\s\S]*?^\.end method",
        r"\1\n    .locals 0\n    return-void\n.end method",
        tracker.read_text(encoding="utf-8"), flags=re.MULTILINE)
    if count != 21 or "Lcom/crashlytics/" in hooks:
        raise ValueError(f"Unexpected analytics hooks ({count})")
    tracker.write_text(hooks, encoding="utf-8")
    callback = folder / "rct$3.smali"
    lines = callback.read_text(encoding="utf-8").splitlines()
    callback.write_text("\n".join(line for line in lines if "->initCrashlytics()V" not in line)
                        + "\n", encoding="utf-8")
    store.patch_client(folder)
    run("java", "-Xmx900m", "-jar", apktool, "b", main, "-o", tmp / "clean.apk")
    with ZipFile(tmp / "clean.apk") as z:
        client = z.read("classes.dex")

    original = decode("base", base.read("classes3.dex"))
    server = decode("server", (tmp / "classes.dex").read_bytes())
    target = original / "smali" / PACKAGE
    store.remove_adapter_shop(target)
    state = target / "State.smali"
    raw = state.read_text(encoding="utf-8")
    signature = ".method static declared-synchronized write(Ljava/lang/String;Ljava/lang/String;)V"
    begin = raw.index(signature) + len(signature)
    stop = raw.index(".end method", begin)
    state.write_text(raw[:begin] + """
    .locals 0
    invoke-static {p0, p1}, Lcom/atari/mobile/rct4m/OfflineProgress;->write(Ljava/lang/String;Ljava/lang/String;)V
    return-void
""" + raw[stop:], encoding="utf-8")
    modules = target / "Modules.smali"
    raw = modules.read_text(encoding="utf-8")
    begin = raw.index(".method static configJson()")
    stop = raw.index(".end method", begin)
    anchor = "    :try_end_6"
    if raw[begin:stop].count(anchor + "\n") != 1:
        raise ValueError("Unexpected configuration builder")
    pos = raw.index(anchor, begin)
    modules.write_text(raw[:pos] + """    invoke-static {v1}, Lcom/atari/mobile/rct4m/OfflineProgress;->config(Ljava/lang/String;)Ljava/lang/String;
    move-result-object v1
""" + raw[pos:], encoding="utf-8")
    for name in ("OfflineServer.smali", "OfflineServer$1.smali"):
        (target / name).unlink()
    for path in (server / "smali").rglob("*.smali"):
        dest = original / path.relative_to(server)
        dest.parent.mkdir(exist_ok=True, parents=True)
        with dest.open("xb") as f:
            f.write(path.read_bytes())
    run("java", "-jar", apktool, "b", original, "-o", tmp / "combined.apk")
    with ZipFile(tmp / "combined.apk") as z:
        return client, z.read("classes.dex")


def sign(tmp, tools, output):
    folder = ROOT / ".private"
    folder.mkdir(mode=0o700, exist_ok=True)
    key = folder / "park.p12"
    pwd = folder / "password"
    if pwd.exists() and not key.is_file():
        raise SystemExit("Restore the matching .private/park.p12 before building an update.")
    if not key.exists() and not pwd.exists():
        with pwd.open("x", encoding="ascii") as f:
            f.write(secrets.token_hex(24))
        pwd.chmod(0o600)
    if not pwd.is_file():
        raise SystemExit("Restore .private/password for this signing key.")
    env = dict(os.environ, PARK_PASSWORD=pwd.read_text(encoding="ascii").strip())
    if not key.exists():
        run("keytool", "-genkeypair", "-keystore", key, "-storetype", "PKCS12",
            "-storepass:env", "PARK_PASSWORD", "-alias", "park", "-keyalg", "RSA",
            "-keysize", "3072", "-validity", "10000", "-dname", "CN=Local Park", env=env)
    align = tools / ("zipalign.exe" if os.name == "nt" else "zipalign")
    run(align, "4", tmp / "unsigned.apk", tmp / "aligned.apk")
    signer = tools / "lib/apksigner.jar"
    run("java", "-jar", signer, "sign", "--ks", key, "--ks-pass", "env:PARK_PASSWORD",
        "--v4-signing-enabled", "false", "--out", tmp / "signed.apk", tmp / "aligned.apk", env=env)
    run("java", "-jar", signer, "verify", "--verbose", tmp / "signed.apk")
    (tmp / "signed.apk").replace(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("--apktool", type=Path, required=True)
    parser.add_argument("--tools", type=Path, required=True, help="Android build-tools folder")
    parser.add_argument("--android-jar", type=Path, required=True)
    parser.add_argument("--unlimited", action="store_true", help="Keep the base sandbox economy")
    parser.add_argument("--silent", action="store_true", help="Request the OpenAL null output backend")
    parser.add_argument("--no-water", action="store_true", help="Skip drawing water on legacy ARM emulators")
    args = parser.parse_args()
    sha = digest(args.base)
    if sha == ORIGINAL:
        parser.error("Stock 1.13.5 lacks the offline adapter and expansion data. See README.")
    if sha != BASE:
        parser.error("Unknown base SHA-256. No changes made.")
    out = ROOT / "build"
    out.mkdir(exist_ok=True)
    output = out / ("Park-Sandbox.apk" if args.unlimited else "Park-Local.apk")
    if args.silent:
        output = output.with_name(output.stem + "-Silent.apk")
    if args.no_water:
        output = output.with_name(output.stem + "-NoWater.apk")
    with tempfile.TemporaryDirectory(dir=out) as work:
        tmp = Path(work)
        with ZipFile(args.base) as base:
            client, dex = assemble(tmp, base, args.apktool, args.tools, args.android_jar)
            with ZipFile(tmp / "unsigned.apk", "w") as z:
                if args.silent:
                    z.writestr("assets/park-audio.conf", b"[general]\ndrivers = null\n")
                for item in base.infolist():
                    name = item.filename
                    if name.startswith("META-INF/"):
                        continue
                    if name == "classes.dex":
                        data = client
                    elif name == "classes3.dex":
                        data = dex
                    elif name == "lib/armeabi/librct.so" and args.no_water:
                        data = omit_water_batch(base.read(item))
                    elif name == "assets/rct4m_variant.txt" and not args.unlimited:
                        data = b"standard"
                    else:
                        data = base.read(item)
                    data = store.patch_asset(name, data)
                    method = ZIP_STORED if item.compress_type == ZIP_STORED else ZIP_DEFLATED
                    z.writestr(name, data, compress_type=method)
        sign(tmp, args.tools, output)
    print(output, digest(output))


if __name__ == "__main__":
    main()
