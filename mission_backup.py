"""Transfer a private mission preview between disposable Armbat emulators."""
import argparse
from datetime import datetime, timezone
from http.client import HTTPException
import json
import os
from pathlib import Path
import re
import subprocess
from uuid import uuid4

import backup
import restore_armbat as restore

FORMAT = "rct4-missions-1"
ACTIVE_LIMIT = 2 * 1024 * 1024
APK = restore.ROOT + "/RCT4-Offline.apk"


def packed(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()


def encode(snapshot, completed, active, apk):
    park = backup._restore_park(snapshot)
    if not isinstance(apk, str) or not re.fullmatch("[0-9a-f]{64}", apk):
        raise ValueError("Invalid preview APK digest.")
    if not isinstance(active, str) or len(active.encode()) > ACTIVE_LIMIT or "\x00" in active:
        raise ValueError("Invalid mission state.")
    paid = park["player_data"].get("rewarded_challenges_list", {})
    if not isinstance(paid, dict) or not isinstance(completed, list) or len(completed) > 20:
        raise ValueError("Missing mission rewards.")
    scores = {}
    for record in completed:
        if not isinstance(record, dict):
            raise ValueError("Invalid mission history.")
        key, stars = record.get("challengeId"), record.get("rating")
        if (type(key) is not int or not 0 <= key < 20 or str(key) in scores
                or type(stars) is not int or not 1 <= stars <= 3):
            raise ValueError("Unexpected result in mission history.")
        scores[str(key)] = stars
    if scores != paid or any(type(stars) is not int for stars in paid.values()):
        raise ValueError("Rewards still pending. Return home and wait for the park to save.")
    data = packed(dict(format=FORMAT, home=json.loads(snapshot), completed=completed,
                       active=active, apk=apk))
    if len(data) > backup.LIMIT:
        raise ValueError("Mission backup exceeds 8 MiB.")
    return data


def decode(data):
    if not isinstance(data, bytes) or len(data) > backup.LIMIT:
        raise ValueError("Invalid mission backup size.")
    value = json.loads(data)
    if not isinstance(value, dict) or value.get("format") != FORMAT:
        raise ValueError("Expected a local mission preview backup.")
    try:
        parts = packed(value["home"]), value["completed"], value["active"], value["apk"]
    except KeyError as error:
        raise ValueError("Incomplete backup.") from error
    encode(*parts)
    return parts


def export(adb, serial):
    if not re.fullmatch(r"emulator-[0-9]+", serial):
        raise ValueError("Use an emulator serial.")
    with backup._forward(adb, serial) as (run, call):
        health = call("/health")
        if (health.get("service") != "park-local" or health.get("package") != "com.atari.mobile.rct4m"
                or health.get("ready") is not True or health.get("hasSave") is not True
                or run("shell", "getprop ro.kernel.qemu") != "1"):
            raise RuntimeError("Open the mission preview and let it save first.")
        pid = run("shell", "pidof dev.armbat:guest")
        if not re.fullmatch(r"[1-9][0-9]*", pid):
            raise RuntimeError("Expected one running Armbat guest.")
        digest = run("shell", "sha256sum " + APK).split()[0]
        key = uuid4().hex
        path = restore.PROFILE + "/files/mission-" + key
        run("shell", "mkdir " + path)
        try:
            reply = call("/?module=v3PullState&missionExport=" + key)
        finally:
            run("shell", "rmdir " + path)
        if (reply.get("status") != "OK" or not isinstance(reply.get("data"), str)
                or str(reply.get("parkId")) != "1" or "activeMission" not in reply
                or run("shell", "pidof dev.armbat:guest") != pid):
            raise RuntimeError("Expected a stable mission preview with transfer support.")
        snapshot = packed(dict(format=1, created=datetime.now(timezone.utc).isoformat(),
                               park=json.loads(reply["data"])))
        return encode(snapshot, reply.get("missionHistory"), reply["activeMission"], digest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["export", "stage"])
    parser.add_argument("file", nargs="?", type=Path)
    parser.add_argument("--adb", default="adb")
    parser.add_argument("--serial", required=True)
    args = parser.parse_args()
    try:
        if args.action == "export":
            if args.file:
                parser.error("Exports use a unique file in backups/.")
            data = export(args.adb, args.serial)
            backup.FOLDER.mkdir(exist_ok=True)
            target = backup.FOLDER / ("missions-" + uuid4().hex + ".json")
            with target.open("xb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            if target.read_bytes() != data:
                raise RuntimeError("Backup verification failed.")
            _, history, active, _ = decode(data)
            print("Completed", len(history), "Active mission", bool(active))
            print(target)
        else:
            if not args.file:
                parser.error("Supply a mission backup.")
            with args.file.open("rb") as stream:
                data = stream.read(backup.LIMIT + 1)
            restore.stage(args.adb, args.serial, args.file, mission=decode(data))
            print("Files verified. Start the preview on this fresh emulator and check the map.")
    except (OSError, HTTPException, RuntimeError, ValueError, RecursionError,
            subprocess.SubprocessError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
