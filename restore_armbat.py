"""Stage a first-park recovery in a new Armbat emulator profile before first play."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

import backup


ROOT = "/sdcard/armbat"
PARENT = ROOT + "/android/data"
PROFILE = PARENT + "/com.atari.mobile.rct4m"
NAMES = ("rct4m_park_1.json", "rct4m_state_1.txt")


def stage(adb, serial, source, *, mission=None):
    if not re.fullmatch(r"emulator-[0-9]+", serial):
        raise ValueError("Use a dedicated Android emulator.")
    names = list(NAMES)
    if mission is None:
        with source.open("rb") as stream:
            data = stream.read(backup.LIMIT + 1)
        folder = backup.prepare_restore(data)
    else:
        data, completed, active, digest = mission
        folder = backup.prepare_restore(data)
        extra = {"rct4m_challenges.json": json.dumps(completed, separators=(",", ":"))}
        if active:
            extra["rct4m_resume.txt"] = active
        for name, text in extra.items():
            with (folder / name).open("xb") as stream:
                stream.write(text.encode("utf-8"))
            names.append(name)

    def run(*args):
        return subprocess.check_output([adb, "-s", serial, *args], text=True,
                                       stdin=subprocess.DEVNULL, timeout=60).strip()

    if run("shell", "getprop ro.kernel.qemu") != "1":
        raise RuntimeError("Device did not identify as an emulator.")
    if not run("shell", "pm path dev.armbat").startswith("package:"):
        raise RuntimeError("Install Armbat on a fresh emulator first.")
    # Require an initialized launcher and a completely absent game profile.
    # Never replace a partial recovery. Stop if another process claims the same directory.
    def check_empty():
        processes = run("shell", "ps -A -o NAME").split()
        if not processes or any(p.split(":")[0] in {
                "dev.armbat", "dev.park.localtest", "com.atari.mobile.rct4m"} for p in processes):
            raise RuntimeError("Close the launcher, game and diagnostics app before staging.")
        guard = (f"test -d {ROOT} && test ! -e {PROFILE} && test ! -L {PROFILE} "
                 f"&& test -s {ROOT}/RCT4-Offline.apk && echo ready || echo blocked")
        if run("shell", guard) != "ready":
            raise RuntimeError("Use a fresh profile with RCT4-Offline.apk in the Armbat folder.")

        if mission is not None and run("shell", f"sha256sum {ROOT}/RCT4-Offline.apk").split()[:1] != [digest]:
            raise RuntimeError("Use the same preview APK on both emulators.")

    check_empty()
    for directory in (ROOT, ROOT + "/android", PARENT):
        if run("shell", f"mkdir -p {directory} && realpath {directory}") != (
                "/storage/emulated/0" + directory.removeprefix("/sdcard")):
            raise RuntimeError("Unexpected Armbat storage location.")
    temporary = PARENT + "/." + folder.name
    run("shell", f"mkdir {temporary} && mkdir {temporary}/files")
    for name in names:
        path = folder / name
        target = temporary + "/files/" + name
        run("push", str(path), target)
        checksum = hashlib.sha256(path.read_bytes()).hexdigest()
        if run("shell", "sha256sum " + target).split()[:1] != [checksum]:
            raise RuntimeError("File verification failed. Discard this test profile.")
    check_empty()
    # Android's mv -n can return success without moving. Confirm that the source vanished.
    run("shell", f"mv -nT {temporary} {PROFILE} && test ! -e {temporary} && test -d {PROFILE}/files")
    return folder


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--serial", required=True)
    parser.add_argument("--adb", default="adb")
    args = parser.parse_args()
    try:
        folder = stage(args.adb, args.serial, args.file)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        parser.error(f"{error} If staging was interrupted, use another fresh test emulator.")
    print("Both files verified. Launch the guest and compare the next autosave.")
    print("Local copy:", folder)


if __name__ == "__main__":
    main()
