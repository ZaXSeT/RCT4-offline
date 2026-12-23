"""Run local checks and capture a private, read-only Android diagnostic report."""
import argparse
from collections import Counter
from datetime import datetime
import hashlib
from html import escape
import json
from pathlib import Path
import re
import subprocess
import time

import backup
import debug_local

PACKAGE = "com.atari.mobile.rct4m"
ROOT = Path(__file__).resolve().parent
ERRORS = (OSError, subprocess.SubprocessError, RuntimeError, ValueError, KeyError, TypeError)


def guest_summary(info, layout):
    """Count saved tiles, not route accessibility or actual ride usage."""
    def count(key):
        value = info.get(key)
        return value if type(value) is int and value >= 0 else None

    roads = {(x, y) for key, x, y, _ in layout if key.startswith("road_")}
    cells = len(roads)
    components = isolated = 0
    while roads:
        stack = [roads.pop()]
        components += 1
        size = 0
        while stack:
            x, y = stack.pop()
            size += 1
            for cell in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                if cell in roads:
                    roads.remove(cell)
                    stack.append(cell)
        if size == 1:
            isolated += 1
    return {
        "visitors": count("visitors"), "max_visitors": count("max_visitors"),
        "queue_pieces": sum(1 for key, *_ in layout if re.fullmatch(r"queue_line_[0-9]+_[0-9]+", key)),
        "queue_centers": sum(key == "queue_line_center" for key, *_ in layout),
        "ticket_booths": sum(key in ("booth", "ticket_booth") for key, *_ in layout),
        "road_cells": cells, "road_components": components, "isolated_roads": isolated,
    }


def closed_loop(rails):
    """Check that every rail occurs once in a single loop with reciprocal links."""
    if not isinstance(rails, list) or not rails:
        return False

    def ref(rail, field):
        value = rail.get(field)
        return str(value) if type(value) in (str, int) and str(value) else None

    links = {}
    for rail in rails:
        if not isinstance(rail, dict):
            return False
        key = ref(rail, "railRef")
        if key is None or key in links:
            return False
        links[key] = (ref(rail, "prevRailRef"), ref(rail, "nextRailRef"))
    start = current = next(iter(links))
    seen = set()
    while current not in seen:
        seen.add(current)
        following = links[current][1]
        if following not in links or links[following][0] != current:
            return False
        current = following
    return current == start and len(seen) == len(links)


def ride_summary(items, coasters):
    # A maintenance state is independent of the saved track geometry.
    rides = [item for item in items if "breakdown_rate" in item] + list(coasters)
    return {
        "closed_loops": sum(closed_loop(c["RailsList"]) for c in coasters),
        "under_repair": sum(r.get("state") == 128 or bool(r.get("forceBreakdown")) for r in rides),
        "operating_coasters": sum(c.get("state") == 64 and not c.get("forceBreakdown") for c in coasters),
    }


def water_summary(map_data):
    """Track distinct saved water positions independently of the renderer."""
    cells = map_data.get("Cells") if isinstance(map_data, dict) else None
    if not isinstance(cells, list):
        return {"water_tiles": None, "water_layout": None}
    positions = {(cell["x"], cell["y"]) for cell in cells
                 if isinstance(cell, dict) and cell.get("wtr") is True
                 and type(cell.get("x")) is int and type(cell.get("y")) is int}
    return {"water_tiles": len(positions),
            "water_layout": hashlib.sha256(json.dumps(sorted(positions)).encode()).hexdigest()}


def summarize(data):
    park = json.loads(backup.validate(data))["park"]
    player = park["player_data"]
    items = park["buildings_data"]
    if isinstance(items, dict):
        items = items.values()
    layout = sorted((str(b["id"]), int(b["ownerCell"]["cellX"]), int(b["ownerCell"]["cellY"]),
                     int(b.get("rotation", 0))) for b in items)
    coasters = park.get("coasters_data", [])
    # Include rail links, directions and height, but ignore changing maintenance clocks.
    tracks = sorted(json.dumps([ride["id"], ride["ownerCell"], ride.get("rotation", 0),
                                ride["RailsList"]], sort_keys=True) for ride in coasters)
    summary = {field: int(player[field]) for field in ("level", "xp_points", "money", "gameplay_time")}
    summary.update(buildings=len(layout), paths=sum(t[0].startswith("road_") for t in layout),
                   wheels=sum(t[0] == "ferris_wheel" for t in layout),
                   coasters=len(tracks), rails=sum(len(c["RailsList"]) for c in coasters),
                   tracks=hashlib.sha256(json.dumps(tracks).encode()).hexdigest(),
                   tickets=player.get("premium"),
                   layout=hashlib.sha256(json.dumps(layout).encode()).hexdigest())
    summary.update(guest_summary(park["park_info"], layout))
    summary.update(ride_summary(items, coasters))
    summary.update(water_summary(park.get("map_data")))
    return summary


def snapshot_rows(profile):
    premium = profile["tickets"]
    balance = f"{premium:,} tickets" if type(premium) is int else "Tickets unavailable"
    visitors = profile["visitors"]
    capacity = profile["max_visitors"]
    guests = f"Visitors {visitors:,}" if visitors is not None else "Visitor count unavailable"
    limit = f"capacity {capacity:,}" if capacity is not None else "capacity unavailable"
    rows = [
        ("pass", "Park snapshot", "Level {level} / {xp_points} XP / {money:,} coins / "
         "{balance} / {buildings} objects / {paths} roads / Ferris wheels {wheels} / "
         "Coasters {coasters} / {rails} rail entries".format(balance=balance, **profile)),
        ("pass", "Guest and road counts", "{guests}, {limit} / "
         "Queue pieces {queue_pieces} / Queue centers {queue_centers} / "
         "Ticket booths {ticket_booths} / Road cells {road_cells} / "
         "Road groups {road_components} / Isolated cells {isolated_roads}. "
         "Check boarding in the game.".format(guests=guests, limit=limit, **profile)),
    ]
    water = profile.get("water_tiles")
    if water is None:
        rows.append(("skip", "Saved water tiles", "Map cells unavailable in this snapshot"))
    else:
        rows.append(("pass", "Saved water tiles",
                     f"Distinct positions {water:,}. Verify water rendering on screen."))
    if profile["coasters"]:
        complete = profile["closed_loops"] == profile["coasters"]
        rows.append(("pass" if complete else "warn", "Coaster links",
                     "Closed rail loops {closed_loops}/{coasters}. "
                     "Check train movement on screen.".format(**profile)))
    if profile["coasters"] or profile["under_repair"]:
        rows.append(("warn" if profile["under_repair"] else "pass", "Ride maintenance",
                     "Operating coasters {operating_coasters}/{coasters}. "
                     "Buildings or coasters flagged for repair {under_repair}.".format(**profile)))
    return rows


def compare(before, after, credit=0):
    fields = ("layout", "tracks", "level", "xp_points", "tickets")
    changes = [key for key in fields if before[key] != after[key]]
    if (before.get("water_layout") is not None and after.get("water_layout") is not None
            and before["water_layout"] != after["water_layout"]):
        changes.append("water tile positions")
    if before["money"] + credit != after["money"]:
        changes.append("money")
    if before["gameplay_time"] > after["gameplay_time"]:
        changes.append("play time decreased")
    if changes:
        return "warn", "Save comparison", "Changed since baseline — " + ", ".join(changes)
    if credit:
        return "pass", "Save comparison", f"Objects, tracks, level, XP and tickets match. Coins increased by exactly {credit:,}"
    return "pass", "Save comparison", "Objects, tracks, level, XP, tickets and coins match the baseline"


def has_default_route(routes):
    # Android 17 can retain a dummy interface even with both radios disabled.
    return any(not re.match(r"^default dev dummy0(?: |$)", line)
               for line in routes.splitlines() if line.startswith("default "))


def game_window(windows, armbat):
    component = (r"dev\.armbat/(?:dev\.armbat)?\.GuestActivity(?=[}\s]|$)"
                 if armbat else re.escape(PACKAGE) + "/")
    return any("mCurrentFocus=" in line and re.search(r"(?<![\w.])" + component, line)
               for line in windows.splitlines())


def starter_check(health):
    count = health.get("starterPacks")
    name = "Starter textures"
    if type(count) is not int or not 0 <= count <= 4:
        return "skip", name, "Starter cache information requires game patch 0.2.1 or later"
    if count < 4:
        return "warn", name, f"{count}/4 image and atlas pairs present. Wait for extraction and reopen the game."
    return "pass", name, "4/4 primary image and atlas pairs present. Confirm rendering on screen."


def crash_check(log, armbat=False):
    name = "Recent crash log"
    package = "dev.armbat:guest" if armbat else PACKAGE
    blocks = re.split(r"(?=>>> [\w.:]+ <<<|Process: [\w.:]+, PID:)", log)
    own = "\n".join(b[:24000] for b in blocks if b.startswith(
        (f">>> {package} <<<", f"Process: {package}, PID:")))
    if own:
        for marker, hint in (
            ("close failed: EIO", "File close error — reopen and check extraction"),
            ("bad adaptive filter value", "Partial image in the texture cache — restart once to recover"),
            ("WaterBatch", "Water renderer — test --silent --no-water"),
            ("opensles: player source or sink not understood", "OpenSL ES audio — test --silent"),
            ("Invalid audio buffer size", "OpenAL audio — test --silent"),
            ("Must Initialize Fabric", "Legacy analytics — rebuild with the current builder"),
            ("libndk_translation.so", "ARM translation — try an ARM32 runtime"),
            ("libGLESv2_enc.so", "Emulator graphics encoder"),
        ):
            if marker in own:
                return "warn", name, hint + ". Log may include earlier sessions."
        return "warn", name, "Game crash recorded. Check local logcat for the timestamp."
    return "pass", name, "No matching game crash in the sampled buffer"


def inspect_device(args, folder, number, baseline):
    rows = []
    profile = None
    frame = None

    def adb(*cmd, timeout=45):
        return subprocess.check_output([args.adb, "-s", args.serial, *cmd], timeout=timeout,
                                       stderr=subprocess.DEVNULL)

    def shell(cmd, timeout=45):
        return adb("shell", cmd, timeout=timeout).decode("utf-8", "replace").strip()

    armbat = getattr(args, "armbat", False)
    process = "dev.armbat:guest" if armbat else PACKAGE
    health = {}

    def focused():
        if armbat and (health.get("package") != PACKAGE or health.get("ready") is not True
                       or shell("pidof " + process) != pid):
            return False
        windows = shell("dumpsys window | grep mCurrentFocus")
        return game_window(windows, armbat)

    try:
        if adb("get-state").strip() != b"device":
            raise RuntimeError()
        version, api, abis = shell(
            "getprop ro.build.version.release; getprop ro.build.version.sdk; getprop ro.product.cpu.abilist"
        ).splitlines()
        arm = {"armeabi", "armeabi-v7a"}.intersection(abis.split(","))
        rows.append(("pass" if arm or armbat else "warn", "Android runtime",
                     f"Android {version} / API {api} / {abis}" + (" / Armbat guest" if armbat else "" if arm else " / No direct ARM32 support")))
    except ERRORS:
        return [("fail", "Android runtime", "Check adb devices, serial and USB authorization")], None, None

    try:
        routes = shell("ip route show table all")
        mode = shell("settings get global airplane_mode_on; settings get global wifi_on; "
                     "settings get global mobile_data", timeout=150).splitlines()
        offline = mode == ["1", "0", "0"] and bool(routes) and not has_default_route(routes)
        rows.append(("pass" if offline else "warn", "Offline settings",
                     "Airplane mode on, Wi-Fi and mobile data off, no external default route detected"
                     if offline else "Offline conditions not confirmed. Check radios and default routes."))
    except ERRORS:
        rows.append(("warn", "Offline settings", "Could not verify radio state"))
    try:
        pid = shell("pidof " + process)
        if not pid:
            raise RuntimeError()
        rows.append(("pass", "Game process", "Process running"))
    except ERRORS:
        rows.append(("fail", "Game process", "Open the game in the selected Android environment"))
    else:
        try:
            if shell("pidof dev.park.localtest || true"):
                raise RuntimeError("Close the server test app first")
            def check_health(value):
                if armbat and (value.get("package") != PACKAGE or value.get("ready") is not True):
                    raise RuntimeError("The RCT4 Offline guest did not respond")
                health.update(value)

            profile = summarize(backup.export(args.adb, args.serial, check_health))
            rows.append(("pass", "Local server", "Health and park state returned over loopback"))
            rows.append(starter_check(health))
            rows.extend(snapshot_rows(profile))
            credit, away = health.get("offlineCoins"), health.get("awaySeconds")
            if type(credit) is int and type(away) is int and credit >= 0 and away >= 0:
                rows.append(("pass", "Last cold launch", f"{away:,} seconds since save / {credit:,} coins awarded"))
            else:
                rows.append(("skip", "Last cold launch", "Server has no valid offline earnings report"))
                credit = 0
            if baseline is not None:
                rows.append(compare(baseline, profile, credit if args.baseline else 0))
        except ERRORS as error:
            rows.append(("fail", "Local server", type(error).__name__ +
                         " — wait for the game to load and close Server-Test"))
        if args.capture:
            try:
                if not focused():
                    raise RuntimeError()
                image = adb("exec-out", "screencap", "-p", timeout=90)
                if not image.startswith(b"\x89PNG\r\n\x1a\n") or not focused():
                    raise RuntimeError()
                filename = f"screen-{number:02}.png"
                (folder / filename).write_bytes(image)
                frame = filename
                rows.append(("pass", "Screen capture", "Review the image to confirm the park is interactive"))
            except ERRORS:
                rows.append(("warn", "Screen capture", "Game focus or PNG capture not confirmed"))
    try:
        log = shell("logcat -b crash -d", timeout=65)
        rows.append(crash_check(log[-200000:], armbat))
    except ERRORS:
        rows.append(("warn", "Recent crash log", "Crash buffer unavailable or timed out"))
    return rows, profile, frame


def report(folder, groups):
    counts = Counter(row[0] for group in groups for row in group["checks"])
    (folder / "report.json").write_text(json.dumps(groups, indent=2), encoding="utf-8")
    page = ["""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>RCT4 Offline • Diagnostics</title>
<style>
body{background:#0d1117;color:#e6edf3;max-width:940px;margin:auto;padding:24px;font:16px/1.55 system-ui}
h1,h2{line-height:1.2}h2{font-size:20px}section{background:#161b22;border:1px solid #30363d;
border-radius:10px;padding:6px 20px 18px;margin:18px 0}p{color:#a9b7c6}article{display:grid;
grid-template-columns:60px 190px auto;gap:14px;padding:10px 0;border-top:1px solid #30363d}
strong{font-size:13px;letter-spacing:.4px}.pass{color:#56d477}.warn{color:#ffc155}.fail{color:#ff8182}
.skip{color:#a9b7c6}img{display:block;width:100%;margin-top:15px;border-radius:5px}
@media(max-width:650px){body{padding:10px}article{grid-template-columns:55px auto}span{grid-column:2}}
</style><h1>RCT4 Offline</h1><p>Private diagnostic report • """ + escape(folder.name) + "</p>"]
    for state in ("pass", "fail", "warn", "skip"):
        page.append(f'<strong class="{state}">{counts[state]} {state.upper()}</strong> &nbsp; ')
    for group in groups:
        page.append("<section><h2>" + escape(group["title"]) + "</h2>")
        for state, label, value in group["checks"]:
            page.append(f'<article><strong class="{state}">{state.upper()}</strong>'
                        f'<b>{escape(label)}</b><span>{escape(value)}</span></article>')
        if group.get("image"):
            page.append(f'<img alt="Game screen" src="{escape(group["image"])}">')
        page.append("</section>")
    page.append("<p>Reports stay on this computer. Review screenshots before sharing.</p></html>")
    (folder / "index.html").write_text("\n".join(page), encoding="utf-8")
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apk", type=Path)
    parser.add_argument("--tools", type=Path)
    parser.add_argument("--json-jar", type=Path, help="Local org.json JAR for offline economy tests")
    parser.add_argument("--adb", default="adb")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--serial", help="Include a running game on this ADB device")
    source.add_argument("--snapshot", type=Path, help="Inspect a saved backup.py export without ADB")
    parser.add_argument("--armbat", action="store_true", help="Check the Armbat guest and its loopback server")
    parser.add_argument("--capture", action="store_true", help="Save local screen captures")
    parser.add_argument("--baseline", type=Path, help="Compare to a local backup.py export")
    parser.add_argument("--expected-credit", type=int, metavar="COINS",
                        help="Expected coin increase between --baseline and --snapshot (default 0)")
    parser.add_argument("--samples", type=int, default=1)
    parser.add_argument("--interval", type=int, default=15, help="Seconds between samples")
    args = parser.parse_args()
    if not 1 <= args.samples <= 60 or args.interval < 1:
        parser.error("Use 1 to 60 samples and a positive interval")
    if not args.serial and (args.capture or args.armbat or args.samples != 1):
        parser.error("Device checks require --serial")
    if args.baseline and not (args.serial or args.snapshot):
        parser.error("--baseline requires --serial or --snapshot")
    if args.expected_credit is not None:
        if not (args.snapshot and args.baseline):
            parser.error("--expected-credit requires both --snapshot and --baseline")
        if not 0 <= args.expected_credit <= 2_147_483_647:
            parser.error("--expected-credit must be between 0 and 2147483647")

    def load_export(path):
        try:
            with path.open("rb") as stream:
                return summarize(stream.read(backup.LIMIT + 1))
        except ERRORS as error:
            parser.error(f"Cannot read park export ({type(error).__name__}). Check the file and format.")

    baseline = load_export(args.baseline) if args.baseline else None
    profile = load_export(args.snapshot) if args.snapshot else None
    folder = ROOT / "build" / "diagnostics" / datetime.now().strftime("%Y-%m-%d_%H-%M-%S-%f")
    folder.mkdir(parents=True)
    print(folder / "index.html", flush=True)
    groups = []
    if not args.snapshot or args.apk or args.tools or args.json_jar:
        groups.append({"title": "Local checks", "checks": debug_local.run(args.apk, args.tools, args.json_jar)})
    if args.snapshot:
        rows = snapshot_rows(profile)
        if baseline is not None:
            result, label, detail = compare(baseline, profile, args.expected_credit or 0)
            if args.expected_credit is not None:
                detail = (f"User-specified credit of {args.expected_credit:,} coins. "
                          f"No live payout check. {detail}")
            rows.append((result, label, detail))
        groups.append({"title": "Saved park", "checks": rows, "snapshot": profile})
    elif not args.serial:
        groups.append({"title": "Android", "checks": [("skip", "Device checks", "No --serial supplied")]})
    counts = report(folder, groups)
    if args.serial:
        for n in range(1, args.samples+1):
            if n > 1:
                time.sleep(args.interval)
            print(f"Android sample {n}/{args.samples}", flush=True)
            rows, profile, frame = inspect_device(args, folder, n, baseline)
            groups.append({"title": f"Android • sample {n} • {datetime.now():%H:%M:%S}",
                           "checks": rows, "snapshot": profile, "image": frame})
            if baseline is None:
                baseline = profile
            counts = report(folder, groups)
    groups.append({"title": "Manual gameplay checks", "checks": [
        ("skip", "Build and operate", "Place a ride, connect a path and verify guests and income."),
        ("skip", "Coaster", "Build a custom track, test it and check the train after a restart."),
        ("skip", "Save and resume", "Restart the game offline, then compare against the original export."),
        ("skip", "Economy", "Check progression costs, reward prompts and store access without purchasing.")
    ]})
    counts = report(folder, groups)
    for group in groups:
        for state, name, detail in group["checks"]:
            print(f"{state.upper():5} {name} - {detail}".encode("ascii", "replace").decode())
    print(folder / "index.html")
    return int(bool(counts["fail"]))


if __name__ == "__main__":
    raise SystemExit(main())
