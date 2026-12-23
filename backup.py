"""Read a local park snapshot or manually transfer one to a private Worker."""
import argparse
from datetime import datetime, timezone
from getpass import getpass
from http.client import HTTPConnection, HTTPSConnection
import json
from pathlib import Path
import re
import subprocess
from uuid import UUID, uuid4

LIMIT = 8 * 1024 * 1024
FOLDER = Path(__file__).resolve().parent / "backups"


def validate(data):
    if len(data) > LIMIT:
        raise ValueError("Snapshot exceeds 8 MiB.")
    obj = json.loads(data.decode("utf-8"))
    park = obj.get("park")
    if (obj.get("format") != 1 or not isinstance(park, dict)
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


def export(adb, serial):
    def run(*args):
        return subprocess.check_output([adb, "-s", serial, *args], text=True, timeout=45).strip()

    port = run("forward", "tcp:0", "tcp:8192")
    try:
        def get(path):
            client = HTTPConnection("127.0.0.1", int(port), timeout=60)
            return json.loads(request(client, "GET", path, {"Host": "127.0.0.1:8192"}))

        if get("/health").get("service") != "park-local":
            raise RuntimeError("Unexpected local server.")
        response = get("/?module=v3PullState")
        if response.get("status") != "OK":
            raise RuntimeError("The local server could not read this park.")
        obj = {"format": 1, "created": datetime.now(timezone.utc).isoformat(),
               "park": json.loads(response["data"])}
        return validate(json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode())
    finally:
        run("forward", "--remove", "tcp:" + port)


def save(data):
    validate(data)
    FOLDER.mkdir(mode=0o700, exist_ok=True)
    target = FOLDER / f"park-{uuid4()}.json"
    with target.open("xb") as f:
        f.write(data)
    print(target)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="action", required=True)
    local = commands.add_parser("export")
    local.add_argument("--adb", default="adb")
    local.add_argument("--serial", required=True)
    for action in ("upload", "download"):
        remote = commands.add_parser(action)
        remote.add_argument("host", help="Your Worker hostname without https:// or a path")
        remote.add_argument("file" if action == "upload" else "id", type=Path if action == "upload" else UUID)
    args = cli.parse_args()
    if args.action == "export":
        save(export(args.adb, args.serial))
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
