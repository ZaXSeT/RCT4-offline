"""Read-only Android and app checks. No package installation or device changes."""
import argparse
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--adb", default="adb")
    parser.add_argument("-s", "--serial", required=True)
    args = parser.parse_args()

    def shell(*command):
        return subprocess.check_output([args.adb, "-s", args.serial, "shell", *command],
                                       text=True).strip()

    def prop(key):
        return shell("getprop", key)

    print("Android", prop("ro.build.version.release"), "API", prop("ro.build.version.sdk"))
    abis = prop("ro.product.cpu.abilist") or prop("ro.product.cpu.abi")
    print("ABI:", abis)
    try:
        page_size = shell("getconf PAGE_SIZE 2>/dev/null")
    except subprocess.CalledProcessError:
        # Older Android images can omit getconf entirely.
        page_size = "unknown"
    print("Memory page size:", page_size or "unknown")
    if "armeabi" in abis.split(","):
        print("ARM 32-bit advertised. Test game startup and save after restart.")
    elif "armeabi-v7a" in abis.split(","):
        print("ARMv7 available, but legacy armeabi is not listed. Test installation.")
    else:
        print("No ARM 32-bit ABI. Use a compatible virtual Android environment.")
    package = "com.atari.mobile.rct4m"
    packages = shell("pm", "list", "packages", package).splitlines()
    print("RCT4M:", "installed" if "package:" + package in packages else "absent")


if __name__ == "__main__":
    main()
