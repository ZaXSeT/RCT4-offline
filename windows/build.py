"""Build the Windows game with Rust, and optionally pack it with your own RCT4 Offline APK into one EXE."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
CRATE = ROOT / "windows/game"
OUTPUT = ROOT / "build/RCT4-Offline-Windows.exe"


def cargo(command, toolchain=None):
    """Run Cargo from PATH or from a folder that holds its `cargo` and `rustup` homes."""
    env = dict(os.environ, CARGO_TARGET_DIR=str(ROOT / "build/windows/target"))
    program = shutil.which("cargo")
    if toolchain:
        env.update(CARGO_HOME=str(toolchain / "cargo"), RUSTUP_HOME=str(toolchain / "rustup"))
        env["PATH"] = str(toolchain / "cargo/bin") + os.pathsep + env["PATH"]
        program = str(toolchain / "cargo/bin/cargo.exe")
    if not program:
        raise FileNotFoundError("Rust is not installed. See windows/README.md.")
    subprocess.run([program, command, "--release", "--locked", "--manifest-path", str(CRATE / "Cargo.toml")],
                   env=env, check=True)
    return Path(env["CARGO_TARGET_DIR"]) / "release/rct4-offline.exe"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rust", type=Path, metavar="DIR", help="folder with a private Rust installation")
    parser.add_argument("--test", action="store_true", help="run the unit tests first")
    parser.add_argument("--pack", type=Path, metavar="APK", help="also write one EXE that contains this game file")
    args = parser.parse_args()
    toolchain = args.rust.resolve() if args.rust else None
    if args.test:
        cargo("test", toolchain)
    built = cargo("build", toolchain)
    OUTPUT.parent.mkdir(exist_ok=True)
    shutil.copyfile(built, OUTPUT)
    print(f"{OUTPUT} ({OUTPUT.stat().st_size:,} bytes, no game files)")
    if args.pack:
        single = ROOT / "build/RCT4 Offline Game.exe"
        subprocess.run([str(OUTPUT), "--pack", str(single), "--game", str(args.pack.resolve())], check=True)
        print(f"{single} ({single.stat().st_size:,} bytes, contains your game: do not share it)")


if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.CalledProcessError) as error:
        sys.exit(f"Build failed: {error}")
