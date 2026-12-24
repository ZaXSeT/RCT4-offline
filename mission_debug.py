"""Check a running --scenario-preview game without launching it or exporting a save."""
import argparse
from http.client import HTTPException
import json
from pathlib import Path
import re
import subprocess
import sys
from uuid import uuid4

import backup
from restore_armbat import PROFILE


class InvalidPreview(Exception):
    """A diagnostic message that contains no device-supplied strings."""


def check_images(adb, serial):
    """Inspect file sizes only. This also works after the graphics thread exits."""
    command = (f"cd {PROFILE}/files/Bundle/Tycoon/Textures/buildings && "
               "find . -mindepth 2 -maxdepth 2 -type f -name 'spritesheet*.png' -printf '%s\\n'")
    sizes = subprocess.check_output([adb, "-s", serial, "shell", command], timeout=20,
                                    stderr=subprocess.DEVNULL).splitlines()
    if not sizes or any(not re.fullmatch(rb"[0-9]{1,12}", size) for size in sizes):
        raise InvalidPreview("No readable Armbat image sizes. Check the profile and local file access.")
    empty = sum(int(size) == 0 for size in sizes)
    print(f"Building image sheets {len(sizes)}, empty files {empty}")
    if empty:
        print("FAIL Wait for extraction to finish. Reopen the preview to retry recovery and check again.")
        return False
    print("PASS No empty sheets found. Missing files and decoding errors still need separate checks.")
    return True


def expected_ratings(value):
    """Parse an exact set of completed IDs with optional individual ratings."""
    if value == "none":
        return {}
    wanted = {}
    for part in value.split(","):
        match = re.fullmatch(r"([0-9]|[1-4][0-9])(?::([1-3]))?", part)
        if not match:
            raise argparse.ArgumentTypeError("Use none or comma-separated IDs 0-49 with optional stars 1-3.")
        key = int(match[1])
        if key in wanted:
            raise argparse.ArgumentTypeError("Each expected ID must occur once.")
        wanted[key] = int(match[2]) if match[2] else None
    return wanted


def _rows(data, key, label):
    if not isinstance(data, list) or len(data) > 50:
        raise InvalidPreview(f"Expected a flat {label} array of up to 50 rows. Check the preview build.")
    found = {}
    for row in data:
        number = row.get(key) if isinstance(row, dict) else None
        if type(number) is not int or not 0 <= number < 50 or number in found:
            raise InvalidPreview(f"Invalid or duplicate {label} ID.")
        found[number] = row
    return found


def _fetch(call, module):
    token = uuid4().hex
    response = call(f"/?module={module}&requestId={token}")
    if not isinstance(response, dict) or response.get("status") != "OK":
        raise InvalidPreview(f"{module} did not return OK.")
    # The stock checksums handler need not echo the ID. The client requires
    # an exact match on the mission history response before it accepts rewards.
    if module == "GetCompletedChallenges" or "requestId" in response:
        if response.get("requestId") != token:
            raise InvalidPreview(f"Missing or mismatched {module} request ID.")
    return response


def goals_met_at_start(config, missions, maps):
    """Find rating and value goals that a starting layout passes before any building.

    Return None without a building catalog. Coaster ratings depend on the track,
    so layouts with a coaster are left out of the rating check.
    """
    catalog = config.get("config")
    if isinstance(catalog, dict) and isinstance(catalog.get("data"), dict):
        catalog = catalog["data"]
    items = catalog.get("buildings_list") if isinstance(catalog, dict) else None
    if not isinstance(items, dict):
        return None
    met = set()
    try:
        for key in missions.keys() & maps.keys():
            park = json.loads(maps[key]["state"]["parkState"])
            ratings = [items[row["id"]].get("excitement_rate", 0) for row in park["buildings_data"]
                       if items.get(row["id"], {}).get("type") == "attraction"]
            average = sum(ratings) / len(ratings) if ratings and not park["coasters_data"] else 0
            value = int(park["park_info"]["park_value"])
            for goal in missions[key]["goals"]:
                if ("exRating" in goal and average >= goal["exRating"]
                        or "parkValue" in goal and value >= goal["parkValue"]):
                    met.add(key)
    except (KeyError, TypeError, ValueError, AttributeError):
        raise InvalidPreview("Unreadable goals or starting layout.") from None
    return met


def inspect_preview(adb, serial, reward_saves=None, return_credit=0):
    """Return only validated numeric data. Keep all raw responses in memory."""
    with backup._forward(adb, serial) as (_, call):
        health = call("/health")
        if (not isinstance(health, dict) or health.get("service") != "park-local"
                or health.get("package") != "com.atari.mobile.rct4m" or health.get("ready") is not True):
            raise InvalidPreview("Expected a ready local game server.")
        config = _fetch(call, "v2Checksums")
        missions = config.get("challengesConfig")
        layouts = config.get("challengeMapsConfig")
        if not isinstance(missions, dict) or not isinstance(layouts, dict):
            raise InvalidPreview("Missing mission or map configuration.")
        rows = _rows(missions.get("data"), "id", "mission")
        maps = _rows(layouts.get("data"), "challengeId", "map")
        gates = {}
        for key, row in rows.items():
            gate = row.get("minLevel")
            if type(gate) is not int or not 1 <= gate <= 84:
                raise InvalidPreview(f"Invalid level gate for ID {key}.")
            gates[key] = gate
        for key, row in maps.items():
            state = row.get("state")
            park = state.get("parkState") if isinstance(state, dict) else None
            if not isinstance(park, str) or not park.strip():
                raise InvalidPreview(f"Missing park state for map ID {key}.")
        history = _fetch(call, "GetCompletedChallenges")
        completed = _rows(history.get("completedChallenges"), "challengeId", "completion")
        ratings = {}
        for key, row in completed.items():
            stars = row.get("rating")
            if type(stars) is not int or not 1 <= stars <= 3:
                raise InvalidPreview(f"Invalid rating for ID {key}.")
            ratings[key] = stars
        if reward_saves:
            from level_fixture import read_export
            from mission_reward import verify
            try:
                exports = [read_export(path) for path in reward_saves]
                credit = health.get("offlineCoins")
                mission = verify(exports, rows, ratings, return_credit, credit)
            except (ValueError, TypeError, OSError, OverflowError, KeyError, AttributeError, RecursionError):
                raise InvalidPreview("Check export order, home layout, results, rewards and offline credits.") from None
            print(f"PASS Mission ID {mission} paid once. Cold start added {credit} offline coins.")
        return gates, set(maps), ratings, goals_met_at_start(config, rows, maps)


def _ids(keys):
    return ", ".join(str(key) for key in sorted(keys)) or "none"


def check(gates, maps, ratings, met=None, count=None, expected=None):
    print(f"Mission IDs and level gates ({len(gates)})",
          ", ".join(f"{key} at level {gates[key]}" for key in sorted(gates)) or "none")
    print(f"Map IDs ({len(maps)})", _ids(maps))
    print("Missions without maps", _ids(gates.keys() - maps))
    print("Maps without missions", _ids(maps - gates.keys()))
    print("Completed IDs and stars",
          ", ".join(f"{key}:{ratings[key]}" for key in sorted(ratings)) or "none")
    valid = bool(gates) and gates.keys() == maps
    if not gates:
        print("No missions selected.")
    print("Goals already met at the start", "not checked" if met is None else _ids(met))
    if met:
        valid = False
    if count is not None and len(gates) != count:
        print("Expected mission count", count)
        valid = False
    if ratings.keys() - gates.keys():
        # Players may have completed missions in a previous preview.
        print("History outside the current selection", _ids(ratings.keys() - gates.keys()))
    if expected is not None:
        missing = expected.keys() - ratings.keys()
        extra = ratings.keys() - expected.keys()
        mismatches = {key for key in expected.keys() & ratings.keys()
                      if expected[key] is not None and expected[key] != ratings[key]}
        if missing or extra or mismatches:
            print("Missing completions", _ids(missing))
            print("Unexpected completions", _ids(extra))
            print("Unexpected ratings", _ids(mismatches))
            valid = False
    return valid


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial", required=True, help="ADB serial for the running test profile")
    parser.add_argument("--adb", default="adb", help="Path to ADB")
    parser.add_argument("--textures-only", action="store_true",
                        help="Only check Armbat for empty building images, even after a crash")
    parser.add_argument("--reward-saves", type=Path, nargs=3, metavar=("BEFORE", "PAID", "REOPENED"),
                        help="Verify a first three-star prize using three regular home exports and the live restart credit")
    parser.add_argument("--return-credit", type=int,
                        help="Coins credited offline between BEFORE and PAID, normally zero")
    parser.add_argument("--expect-count", type=int, metavar="1..50", help="Expected number of selected missions")
    parser.add_argument("--expect-completed", type=expected_ratings, metavar="ID[:STARS],...",
                        help="Exact history, e.g. 0:3,4:2 or 0,4. Use none for empty history.")
    args = parser.parse_args(argv)
    if args.expect_count is not None and not 1 <= args.expect_count <= 50:
        parser.error("--expect-count must be between 1 and 50")
    if args.return_credit is not None and (not args.reward_saves or args.return_credit < 0):
        parser.error("--return-credit requires a nonnegative value and --reward-saves")
    if args.textures_only and (args.expect_count is not None or args.expect_completed is not None
                               or args.reward_saves):
        parser.error("--textures-only cannot check mission counts or results")
    try:
        if args.textures_only:
            return 0 if check_images(args.adb, args.serial) else 1
        summary = inspect_preview(args.adb, args.serial, args.reward_saves, args.return_credit or 0)
    except InvalidPreview as error:
        print("FAIL", error, file=sys.stderr)
        return 1
    except (OSError, ValueError, RuntimeError, HTTPException, subprocess.SubprocessError, RecursionError):
        print("FAIL Could not read the local preview. Check the running game and ADB.", file=sys.stderr)
        return 1
    passed = check(*summary, count=args.expect_count, expected=args.expect_completed)
    print("PASS" if passed else "FAIL", "Mission catalog and completion checks")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
