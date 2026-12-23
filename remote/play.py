"""Optional low-frame-rate remote play for a dedicated, local Android emulator."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import ipaddress
import json
from pathlib import Path
import re
import secrets
import struct
import subprocess
from threading import Lock
from time import sleep
from PIL import Image

PAGE = Path(__file__).with_name("index.html").read_bytes()
KEY = secrets.token_urlsafe(24)
LOCK = Lock()
GAME = b"com.atari.mobile.rct4m/"


def local(value):
    ip = ipaddress.IPv4Address(value)
    if not any(ip in ipaddress.ip_network(net) for net in (
            "127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")):
        raise ValueError("Use a single private IPv4 address")
    return str(ip)


def jpeg(raw):
    width, height, fmt = struct.unpack_from("<III", raw)
    start = len(raw) - width * height * 4
    if start not in (12, 16) or fmt not in (1, 2) or not 0 < width * height <= 4096 * 4096:
        raise ValueError("Unexpected display format")
    frame = Image.frombytes("RGBA", (width, height), raw[start:])
    buf = BytesIO()
    frame.convert("RGB").save(buf, "JPEG", quality=80)
    return buf.getvalue(), (width, height)


def gesture(data, size):
    if not isinstance(data, list) or len(data) != 5 or not all(type(v) is int for v in data):
        raise ValueError()
    x, y, u, v, ms = data
    w, h = size
    if not (0 <= x < w and 0 <= u < w and 0 <= y < h and 0 <= v < h and 0 <= ms <= 1500):
        raise ValueError()
    if abs(x-u) + abs(y-v) < 8 and ms < 400:
        return ["tap", str(x), str(y)]
    return ["swipe", str(x), str(y), str(u), str(v), str(max(ms, 50))]


def emulator_mouse(run, action, size, windows):
    """Use the Android emulator console for a portrait AVD rotated to landscape."""
    width, height = size
    if width <= height or not re.search(rb"\bmRotation=1\b", windows):
        raise ValueError("Requires a landscape frame at rotation 1")
    x, y = map(int, action[1:3])
    u, v, ms = (x, y, 120) if action[0] == "tap" else map(int, action[3:])

    def event(a, b, down):
        result = run("emu", "event", "mouse", str(height - 1 - b), str(a), "0", str(down))
        if not result.startswith(b"OK"):
            raise OSError("Mouse input was rejected")

    steps = 0 if (x, y) == (u, v) else min(10, max(2, ms // 60))
    a, b = x, y
    try:
        event(a, b, 1)
        if steps == 0:
            sleep(ms / 1000)
        for n in range(1, steps + 1):
            sleep(ms / (1000 * steps))
            a, b = round(x + (u - x) * n / steps), round(y + (v - y) * n / steps)
            event(a, b, 1)
    finally:
        event(a, b, 0)


class View(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, status, content=b"", mime="text/plain"):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        if self.path == "/":
            return self.send(200, PAGE, "text/html; charset=utf-8")
        if self.path != "/frame":
            return self.send(404)
        self.process(False)

    def do_POST(self):
        if self.path != "/touch":
            return self.send(404)
        self.process(True)

    def process(self, touch):
        if not secrets.compare_digest(self.headers.get("X-Park-Key", "").encode(), KEY.encode()):
            return self.send(403)
        try:
            if touch:
                length = int(self.headers["Content-Length"] or 0)
                if not 0 < length <= 100:
                    raise ValueError()
                action = json.loads(self.rfile.read(length))
            with LOCK:
                run = self.server.run_adb
                windows = run("shell", "dumpsys", "window", "windows")
                if not any(b"mCurrentFocus=" in s and GAME in s for s in windows.splitlines()):
                    return self.send(409)
                if touch:
                    action = gesture(action, self.server.size)
                    if getattr(self.server, "emulator_mouse", False):
                        emulator_mouse(run, action, self.server.size, windows)
                    else:
                        run("shell", "input", *action)
                    return self.send(204)
                image, self.server.size = jpeg(run("exec-out", "screencap"))
            self.send(200, image, "image/jpeg")
        except (ValueError, struct.error, TypeError):
            self.send(400)
        except (subprocess.SubprocessError, OSError):
            self.send(503)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--adb", default="adb")
    parser.add_argument("--serial", required=True)
    parser.add_argument("--bind", type=local, default="127.0.0.1")
    parser.add_argument("--emulator-mouse", action="store_true",
                        help="Use emulator console gestures on a portrait AVD at rotation 1")
    args = parser.parse_args()
    if not re.fullmatch(r"emulator-[0-9]{4,5}", args.serial):
        parser.error("Only a dedicated local Android emulator is supported.")

    def adb(*command):
        return subprocess.check_output([args.adb, "-s", args.serial, *command], timeout=60)

    if adb("shell", "getprop", "ro.kernel.qemu").strip() != b"1":
        parser.error("Not an Android emulator")
    with ThreadingHTTPServer((args.bind, 8765), View) as server:
        server.run_adb = adb
        server.size = (0, 0)
        server.emulator_mouse = args.emulator_mouse
        print(f"Private session: http://{args.bind}:8765/#{KEY}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
