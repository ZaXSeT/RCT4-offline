"""Build a separate test Activity without any of the 32-bit libraries."""
import argparse
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from build import ROOT, run, sign


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tools", type=Path, required=True)
    parser.add_argument("--android-jar", type=Path, required=True)
    args = parser.parse_args()
    out = ROOT / "build"
    source = ROOT / "tests/android"
    with TemporaryDirectory(dir=out) as work:
        tmp = Path(work)
        aapt = args.tools / ("aapt.exe" if os.name == "nt" else "aapt")
        run(aapt, "package", "-f", "-M", source / "AndroidManifest.xml",
            "-I", args.android_jar, "-F", tmp / "unsigned.apk")
        run("javac", "--release", "8", "-cp", args.android_jar, "-d", tmp, source / "Probe.java")
        run("java", "-cp", args.tools / "lib/d8.jar", "com.android.tools.r8.D8",
            "--min-api", "23", "--lib", args.android_jar, "--output", tmp,
            tmp / "dev/park/localtest/Probe.class")
        with ZipFile(out / "Park-Local.apk") as local, ZipFile(tmp / "unsigned.apk", "a") as z:
            z.write(tmp / "classes.dex", "classes.dex")
            z.writestr("classes2.dex", local.read("classes3.dex"))
            for f in local.infolist():
                if f.filename.startswith("assets/"):
                    z.writestr(f.filename, local.read(f), compress_type=f.compress_type)
        sign(tmp, args.tools, out / "Server-Test.apk")


if __name__ == "__main__":
    main()
