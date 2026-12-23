"""Create a standalone, game-free patch installer from two private APKs."""
import argparse
import gzip
import hashlib
import os
from pathlib import Path
import struct
import sys
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
import build
import store

AUDIO = "assets/park-audio.conf"
VARIANT = "assets/rct4m_variant.txt"
WATER = "lib/armeabi/librct.so"
CORE = {"classes.dex", "classes3.dex", "AndroidManifest.xml", "resources.arsc", WATER, AUDIO, VARIANT}
SILENT = b"[general]\ndrivers = null\n"
NAME = "RCT4-Offline-Installer.apk"


def changes(old, new):
    if not old:
        return [(0, len(new), 0)], b"", new
    if len(old) == len(new):
        return [(len(new), 0, 0)], bytes((b-a) & 255 for a, b in zip(old, new)), b""
    from bsdiff4 import core
    raw, diff, extra = core.diff(old, new)
    # bsdiff uses little-endian sign-magnitude integers, including for backward seeks.
    triples = [(x, y, (1 << 63) - z if z >> 63 else z)
               for x, y, z in struct.iter_unpack("<QQQ", raw)]
    return triples, diff, extra


def record(out, name, old, new):
    key = name.encode("ascii")
    out.write(struct.pack(">H", len(key)) + key + struct.pack(">I", len(new)))
    out.write(hashlib.sha256(new).digest())
    triples, diff, extra = changes(old, new)
    out.write(struct.pack(">I", len(triples)))
    a = b = 0
    for x, y, z in triples:
        out.write(struct.pack(">iii", x, y, z))
        out.write(diff[a:a+x])
        out.write(extra[b:b+y])
        a += x
        b += y
    if a != len(diff) or b != len(extra) or a+b != len(new):
        raise ValueError("Invalid binary difference")


def verify_change(name, source, target):
    if name in ("classes.dex", "classes3.dex"):
        if not source.startswith(b"dex\n") or not target.startswith(b"dex\n"):
            raise ValueError("Invalid code input")
        return
    prescribed = {
        AUDIO: lambda _: SILENT,
        VARIANT: lambda _: b"standard",
        "AndroidManifest.xml": build.remove_billing,
        "resources.arsc": build.label_resources,
        WATER: lambda data: build.omit_water_batch(build.omit_ambient_audio(build.prefer_null_audio(data))),
    }
    if name in prescribed:
        expected = prescribed[name](source)
    elif name.startswith(store._VIEWS) and name.endswith(".json"):
        expected = store.patch_asset(name, source)
    else:
        raise ValueError("Unexpected change: " + name)
    if target != expected:
        raise ValueError("Use the standard silent build without water: " + name)


def entries(archive):
    items = [i for i in archive.infolist() if not i.filename.startswith("META-INF/")]
    result = {i.filename: (i.CRC, i.file_size) for i in items}
    if len(items) != len(result):
        raise ValueError("Duplicate APK entry")
    return result


def make_delta(base, game, dest):
    if build.digest(base) != build.BASE:
        raise ValueError("Unsupported offline base")
    with ZipFile(base) as original, ZipFile(game) as modified:
        left, right = entries(original), entries(modified)
        if set(right) != set(left) | {AUDIO}:
            raise ValueError("Unexpected APK file list")
        keys = sorted(n for n in right if left.get(n) != right[n])
        if not CORE <= set(keys):
            raise ValueError("Rebuild with --silent --no-water first")
        with gzip.GzipFile(filename="", mode="wb", fileobj=dest, mtime=0, compresslevel=6) as out:
            out.write(b"RCTP1001" + struct.pack(">I", len(keys)))
            for name in keys:
                old = original.read(name) if name in left else b""
                new = modified.read(name)
                verify_change(name, old, new)
                record(out, name, old, new)
        print(f"{len(keys)} patch records, {dest.tell():,} bytes")
        if dest.tell() > 2_000_000:
            raise ValueError("Unexpected patch size")


def check_public_apk(path):
    with ZipFile(path) as result:
        expected = {"classes.dex", "AndroidManifest.xml", "assets/changes.bin", "assets/NOTICE.txt"}
        signature_files = {"META-INF/PARK.SF", "META-INF/PARK.RSA", "META-INF/MANIFEST.MF"}
        if (set(entries(result)) != expected or set(result.namelist()) - expected - signature_files
                or path.stat().st_size > 3_000_000):
            raise ValueError(f"Unexpected installer contents: {entries(result)}, {path.stat().st_size} bytes")
        if result.testzip():
            raise ValueError("Installer ZIP check failed")


def assemble(tmp, tools, android):
    signer = tools / "lib/apksigner.jar"
    library = tmp / "apksig.jar"
    with ZipFile(signer) as jar, ZipFile(library, "w") as out:
        for name in jar.namelist():
            if name.startswith("com/android/apksig/") and name.endswith(".class"):
                out.writestr(name, jar.read(name))
    assets = tmp / "assets"
    # Later, unrelated SDK notices can use other encodings on Windows.
    notice = (tools / "NOTICE.txt").read_bytes().split(b"Apache License", 1)[1]
    license_text = "Apache License" + notice.split(b"==============", 1)[0].decode("ascii")
    (assets / "NOTICE.txt").write_text(
        "Android apksig. Copyright The Android Open Source Project.\n"
        "https://android.googlesource.com/platform/tools/apksig/\n\n" + license_text,
        encoding="utf-8")
    classes = tmp / "classes"
    classes.mkdir()
    build.run("javac", "--release", "8", "-encoding", "UTF-8", "-cp",
              os.pathsep.join(map(str, [android, library])), "-d", classes,
              *sorted((HERE / "src").glob("*.java")))
    build.run("java", "-cp", tools / "lib/d8.jar", "com.android.tools.r8.D8",
              "--lib", android, "--min-api", "26", "--output", tmp, library,
              *sorted(classes.rglob("*.class")))
    package = tmp / "unsigned.apk"
    build.run(tools / ("aapt.exe" if os.name == "nt" else "aapt"), "package", "-f",
              "-M", HERE / "AndroidManifest.xml", "-I", android, "-A", assets, "-F", package)
    with ZipFile(package, "a") as apk:
        apk.write(tmp / "classes.dex", "classes.dex", compress_type=ZIP_DEFLATED)
    output = tmp / NAME
    build.sign(tmp, tools, output)
    check_public_apk(output)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("base", "game", "tools", "android-jar"):
        parser.add_argument("--" + key, type=Path, required=True)
    args = parser.parse_args()
    folder = ROOT / "build"
    folder.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        tmp = Path(tmp)
        (tmp / "assets").mkdir()
        with (tmp / "assets/changes.bin").open("wb") as dest:
            make_delta(args.base, args.game, dest)
        apk = assemble(tmp, args.tools.resolve(), args.android_jar.resolve())
        sha = build.digest(apk)
        apk.replace(folder / NAME)
        (folder / (NAME + ".sha256.txt")).write_text(f"{sha}  {NAME}\n", encoding="ascii")
        print(NAME, sha)


if __name__ == "__main__":
    main()
