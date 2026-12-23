"""Compare two local game builds without requiring the same signing key."""
import argparse
import os
from pathlib import Path
from zipfile import ZipFile

from build_installer import entries, build


def compare(desktop, mobile):
    with ZipFile(desktop) as reference, ZipFile(mobile) as result:
        records = entries(reference)
        if records != entries(result):
            raise ValueError("Entry names, sizes or CRCs differ")
        for name in records:
            with reference.open(name) as a, result.open(name) as b:
                while True:
                    left = a.read(262144)
                    if left != b.read(262144):
                        raise ValueError(f"Payload differs in {name}")
                    if not left:
                        break
        return len(records)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("desktop", type=Path)
    parser.add_argument("mobile", type=Path)
    parser.add_argument("--tools", type=Path, required=True)
    args = parser.parse_args()
    build.run("java", "-jar", args.tools / "lib/apksigner.jar", "verify", "--verbose",
              "--min-sdk-version", "24", args.mobile)
    build.run(args.tools / ("zipalign.exe" if os.name == "nt" else "zipalign"),
              "-c", "4", args.mobile)
    print(f"{compare(args.desktop, args.mobile)} matching payload entries")
