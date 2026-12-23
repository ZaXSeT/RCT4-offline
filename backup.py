"""Export a park, test recovery in a disposable emulator, or use a private Worker."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
from getpass import getpass
from http.client import HTTPConnection, HTTPSConnection, HTTPException
import json
import os
from pathlib import Path
import re
import subprocess
from urllib.parse import urlencode
from uuid import UUID, uuid4

LIMIT = 8 * 1024 * 1024
FOLDER = Path(__file__).resolve().parent / "backups"
PROBE = "dev.park.localtest"


def validate(data):
    if len(data) > LIMIT:
        raise ValueError("Snapshot exceeds 8 MiB.")
    obj = json.loads(data.decode("utf-8"))
    if not isinstance(obj, dict) or type(obj.get("format")) is not int or obj["format"] != 1:
        raise ValueError("Unrecognized snapshot format.")
    park = obj.get("park")
    if (not isinstance(park, dict)
            or not isinstance(park.get("park_info"), dict)
            or not isinstance(park.get("player_data"), dict)
            or not isinstance(park.get("buildings_data"), (list, dict))):
        raise ValueError("Unrecognized park format.")
    return data


def request(conn, method, path, headers, body=None):
    try:
        conn.request(method, path, body=body, headers=headers)
        reply = conn.getresponse()
        if reply.status not in (200, 201):
            raise RuntimeError(f"HTTP {reply.status}. Local files unchanged.")
        return reply.read(LIMIT + 1)
    finally:
        conn.close()


@contextmanager
def _forward(adb, serial):
    def run(*args):
        # ADB shell otherwise consumes confirmation input while probing the emulator.
        return subprocess.check_output([adb, "-s", serial, *args], text=True,
                                       stdin=subprocess.DEVNULL, timeout=90).strip()

    port = run("forward", "tcp:0", "tcp:8192")
    try:
        def call(path, body=None):
            client = HTTPConnection("127.0.0.1", int(port), timeout=60)
            headers = {"Host": "127.0.0.1:8192"}
            if body is not None:
                headers["Content-Type"] = "application/x-www-form-urlencoded"
            method = "GET" if body is None else "POST"
            result = json.loads(request(client, method, path, headers, body))
            if not isinstance(result, dict):
                raise RuntimeError("Unexpected local response.")
            return result

        yield run, call
    finally:
        run("forward", "--remove", "tcp:" + port)


def _pull(call):
    response = call("/?module=v3PullState")
    if response.get("status") != "OK" or not isinstance(response.get("data"), str):
        raise RuntimeError("The local server could not read this park.")
    obj = {"format": 1, "created": datetime.now(timezone.utc).isoformat(),
           "park": json.loads(response["data"])}
    return validate(json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode())


def export(adb, serial, on_health=None):
    with _forward(adb, serial) as (_, call):
        health = call("/health")
        if health.get("service") != "park-local":
            raise RuntimeError("Unexpected local server.")
        if on_health is not None:
            on_health(health)
        return _pull(call)


def save(data):
    validate(data)
    FOLDER.mkdir(mode=0o700, exist_ok=True)
    target = FOLDER / f"park-{uuid4()}.json"
    with target.open("xb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    print(target)
    return target


def _restore_park(data):
    park = json.loads(validate(data))["park"]
    player = park["player_data"]
    info = park["park_info"]
    items = park["buildings_data"]
    if isinstance(items, dict):
        items = items.values()
    if (str(info.get("park_id", "1")) != "1"
            or not isinstance(info.get("encoded_park_name"), str)
            or not isinstance(park.get("map_data"), dict)
            or not isinstance(park.get("coasters_data"), list)
            or not isinstance(park.get("crates"), (list, dict))
            or any(type(player.get(k)) is not int
                   for k in ("level", "xp_points", "money", "premium", "gameplay_time"))):
        raise ValueError("Expected a complete first-park snapshot.")
    for item in items:
        cell = item.get("ownerCell") if isinstance(item, dict) else None
        if (not isinstance(cell, dict) or not isinstance(item.get("id"), str)
                or any(type(cell.get(key)) is not int for key in ("cellX", "cellY"))):
            raise ValueError("Invalid building data.")
    return park


def _restore_body(data):
    park = _restore_park(data)
    player = park["player_data"]
    body = urlencode({
        "parkId": "1",
        "restoreTest": "1",
        "parkState": json.dumps(park, ensure_ascii=False, allow_nan=False, separators=(",", ":")),
        "playerState": json.dumps(player, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    }).encode("ascii")
    if len(body) > LIMIT:
        raise ValueError("Encoded restore exceeds the server's 8 MiB limit.")
    return body


def prepare_restore(data):
    """Reconstruct the two server files for slot 1 without touching a device."""
    park = _restore_park(data)
    # OfflineProgress.mirror stores player data separately. The adapter generates
    # sync_timestamp when joining the files on read. Keep park_sync_timestamp.
    player = park.pop("player_data")
    park.pop("sync_timestamp", None)
    outputs = {
        "rct4m_park_1.json": json.dumps(park, ensure_ascii=False, allow_nan=False,
                                        separators=(",", ":")).encode(),
        "rct4m_state_1.txt": json.dumps(player, ensure_ascii=False, allow_nan=False,
                                        separators=(",", ":")).encode(),
    }
    if FOLDER.resolve() != FOLDER.absolute():
        raise ValueError("Use a local backups directory without redirects.")
    FOLDER.mkdir(mode=0o700, exist_ok=True)
    target = FOLDER / f"restore-{uuid4()}"
    target.mkdir(mode=0o700)
    created = []
    try:
        for name, payload in outputs.items():
            path = target / name
            with path.open("xb") as stream:
                created.append(path)
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            if path.read_bytes() != payload:
                raise OSError("Prepared file failed verification.")
    except BaseException:
        for path in created:
            path.unlink(missing_ok=True)
        target.rmdir()
        raise
    return target


def _probe(run, call, *, saved):
    if run("shell", "getprop", "ro.kernel.qemu") != "1":
        raise RuntimeError("Restore requires a dedicated Android emulator.")
    packages = run("shell", "pm", "list", "packages", "-u").splitlines()
    if "package:" + PROBE not in packages or "package:com.atari.mobile.rct4m" in packages:
        raise RuntimeError("Use a dedicated emulator with only the diagnostics app and no game.")
    health = call("/health")
    if (health.get("service") != "park-local" or health.get("ready") is not True
            or health.get("package") != PROBE or health.get("hasSave") is not saved):
        raise RuntimeError("Unexpected diagnostics server or save status.")


def _contents(data, *, starter=False):
    park = json.loads(data)["park"]
    # The adapter can refresh server timestamps independently of park changes.
    park.pop("sync_timestamp", None)
    park.pop("park_sync_timestamp", None)
    # On each pull the adapter recalculates this field from the device clock.
    # Keep presence significant, even though its changing value is not saved progress.
    if type(park["player_data"].get("daily_rewards_last_timestamp")) is int:
        park["player_data"]["daily_rewards_last_timestamp"] = "<server time>"
    if starter:
        # Only the unused starter park gets a new free-slots timer on each read.
        park["player_data"].pop("free_slots_timestamp", None)
    return park


def restore_test(adb, serial, data, *, verify_only=False):
    if not re.fullmatch(r"emulator-[0-9]+", serial):
        raise ValueError("Use an emulator-N serial for this writable test.")
    body = _restore_body(data)
    with _forward(adb, serial) as (run, call):
        if verify_only:
            _probe(run, call, saved=True)
            if _contents(_pull(call)) != _contents(data):
                raise RuntimeError("Saved park differs from the snapshot. No changes made.")
            print("Diagnostics park matches the snapshot. No write attempted.")
            return
        _probe(run, call, saved=False)
        before = _pull(call)
        initial = _contents(before, starter=True)
        if (initial["player_data"].get("gameplay_time") != 0
                or initial["player_data"].get("level") != 1
                or initial["player_data"].get("xp_points") != 0
                or len(initial["buildings_data"]) != 41):
            raise RuntimeError("Expected the untouched starter park.")
        print("Saving the starting park locally.")
        if save(before).read_bytes() != before:
            raise RuntimeError("Starting snapshot verification failed.")
        phrase = "RESTORE " + serial
        if input(f"Type {phrase} to write one park to {PROBE}: ") != phrase:
            raise RuntimeError("Cancelled without writing to the emulator.")
        if _contents(_pull(call), starter=True) != initial:
            raise RuntimeError("The starter park changed. No write attempted.")
        _probe(run, call, saved=False)
        try:
            if call("/?module=v3PushState", body).get("status") != "OK":
                raise RuntimeError("The server rejected the park.")
            _probe(run, call, saved=True)
            if _contents(_pull(call)) != _contents(data):
                raise RuntimeError("Park readback differs from the snapshot.")
        except (RuntimeError, ValueError, OSError, HTTPException, subprocess.SubprocessError) as error:
            # A lost response can still mean the save succeeded. Never overwrite it.
            raise RuntimeError("Restore unverified. Keep both local files and use a fresh test emulator.") from error
        print("Diagnostics park matched the snapshot after one write.")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="action", required=True)
    local = commands.add_parser("export")
    local.add_argument("--adb", default="adb")
    local.add_argument("--serial", required=True)
    prepare = commands.add_parser("prepare-restore", help="Create local server files for an empty test install")
    prepare.add_argument("file", type=Path)
    restore = commands.add_parser("restore-test", help="Write only to an empty emulator test app")
    restore.add_argument("file", type=Path)
    restore.add_argument("--adb", default="adb")
    restore.add_argument("--serial", required=True)
    restore.add_argument("--verify-only", action="store_true", help="Compare a restored test park without writing")
    for action in ("upload", "download"):
        remote = commands.add_parser(action)
        remote.add_argument("host", help="Your Worker hostname without https:// or a path")
        remote.add_argument("file" if action == "upload" else "id", type=Path if action == "upload" else UUID)
    args = cli.parse_args()
    if args.action == "export":
        save(export(args.adb, args.serial))
        return
    if args.action == "prepare-restore":
        try:
            if not args.file.is_file():
                cli.error("Expected a local snapshot file.")
            with args.file.open("rb") as f:
                data = f.read(LIMIT + 1)
            print(prepare_restore(data))
        except (OSError, ValueError, RuntimeError) as error:
            cli.error(str(error))
        return
    if args.action == "restore-test":
        try:
            with args.file.open("rb") as f:
                restore_test(args.adb, args.serial, f.read(LIMIT + 1), verify_only=args.verify_only)
        except (EOFError, ValueError, OSError, RuntimeError, HTTPException, subprocess.SubprocessError) as error:
            cli.error(str(error) or "Cancelled.")
        return

    if not re.fullmatch(r"[a-z0-9-]+\.[a-z0-9-]+\.workers\.dev", args.host):
        cli.error("Expected a private Worker hostname such as park-backup.example.workers.dev")
    client = HTTPSConnection(args.host, timeout=60)
    token = getpass(f"Private backup token for {args.host}: ")
    headers = {"Authorization": "Bearer " + token, "Content-Type": "application/json"}
    if args.action == "upload":
        data = validate(args.file.read_bytes())
        result = request(client, "POST", "/v1/parks", headers, data)
        print("Backup ID:", UUID(json.loads(result)["id"]))
    else:
        save(request(client, "GET", "/v1/parks/" + str(args.id), headers))


if __name__ == "__main__":
    main()
