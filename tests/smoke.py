"""Offline integration smoke test for the isolated Server-Test app only."""
import argparse
import base64
import json
import secrets
import subprocess
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen

PACKAGE = "dev.park.localtest"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial", required=True)
    parser.add_argument("--adb", default="adb")
    args = parser.parse_args()

    def adb(*command):
        return subprocess.check_output([args.adb, "-s", args.serial, *command], text=True).strip()

    def start():
        adb("shell", "am", "start", "-n", PACKAGE + "/.Probe")
        for _ in range(60):
            try:
                if call("health").get("ready"):
                    return
            except OSError:
                pass
            time.sleep(1)
        raise RuntimeError("Probe did not start")

    def call(path, **data):
        url = "http://127.0.0.1:" + port + "/" + path
        request = Request(url, data=urlencode(data).encode() if data else None,
                          headers={"Host": "127.0.0.1:8192"})
        with urlopen(request, timeout=90) as res:
            return json.load(res)

    def rpc(name, **data):
        result = call("?module=" + name, **data)
        if result.get("status") != "OK":
            raise RuntimeError(name + " failed")
        print(name, "OK")
        return result

    if adb("shell", "getprop", "ro.kernel.qemu") != "1":
        parser.error("Use a dedicated Android emulator for this writable test.")
    packages = adb("shell", "pm", "list", "packages", "-u").splitlines()
    if "package:" + PACKAGE not in packages:
        parser.error("Install Server-Test.apk first.")
    if "package:com.atari.mobile.rct4m" in packages:
        parser.error("Use a separate emulator without the game to protect real parks.")
    adb("shell", "am", "force-stop", PACKAGE)
    port = adb("forward", "tcp:0", "tcp:8192")
    try:
        try:
            call("health")
        except OSError:
            pass
        else:
            raise RuntimeError("Port 8192 is already occupied")
        start()
        for method in ("Register", "Login", "v2login", "v2Checksums", "getWorldMap"):
            rpc(method)
        park = json.loads(rpc("v3PullState")["data"])
        label = "Park " + secrets.token_hex(4)
        park["park_info"].update(park_name=label, encoded_park_name=base64.b64encode(label.encode()).decode())
        elapsed = int(park["player_data"]["gameplay_time"]) + 404
        park["player_data"]["gameplay_time"] = elapsed
        rpc("v3PushState", parkId="1", parkState=json.dumps(park),
            playerState=json.dumps(park["player_data"]))
        adb("shell", "am", "force-stop", PACKAGE)
        start()
        restored = json.loads(rpc("v3PullState")["data"])
        if (restored["park_info"]["park_name"] != label
                or int(restored["player_data"]["gameplay_time"]) != elapsed
                or restored["buildings_data"] != park["buildings_data"]):
            raise RuntimeError("Restored state mismatch")
        print("Park persisted across restart")
    finally:
        adb("forward", "--remove", "tcp:" + port)


if __name__ == "__main__":
    main()
