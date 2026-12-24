"""Prepare a private level test or verify a one-bush level-up from two exports."""
import argparse
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

import backup


FOLDER = Path(__file__).resolve().parent / "build" / "fixtures"


def starting_xp(next_level):
    if type(next_level) is not int or not 4 <= next_level <= 84:
        raise ValueError("The next level must be between 4 and 84.")
    # ParkRules.levelThreshold uses the current level's cumulative XP row.
    n = next_level - 3
    return 100 + 150 * n + 5 * n * (n - 1) - 1


def fixture(data, next_level):
    xp = starting_xp(next_level)
    park = backup._restore_park(data)
    snapshot = json.loads(data)
    snapshot["park"] = park
    park["player_data"].update(level=next_level - 1, xp_points=xp)
    return backup.validate(json.dumps(snapshot, ensure_ascii=False, allow_nan=False,
                                      separators=(",", ":")).encode("utf-8"))


def read_export(source):
    with source.open("rb") as stream:
        return stream.read(backup.LIMIT + 1)


def buildings(park):
    rows = park["buildings_data"]
    result = {}
    for item in rows.values() if isinstance(rows, dict) else rows:
        cell = item["ownerCell"]
        key = (cell["cellX"], cell["cellY"])
        if key in result:
            raise ValueError("Ambiguous building positions.")
        result[key] = item
    return result


def check_bush(before, after, next_level):
    """Check a single test-session purchase and reward. Never write a snapshot."""
    xp = starting_xp(next_level)
    old, new = backup._restore_park(before), backup._restore_park(after)
    a, b = old["player_data"], new["player_data"]
    if (old["park_info"]["encoded_park_name"] != new["park_info"]["encoded_park_name"]
            or b["gameplay_time"] < a["gameplay_time"]):
        raise ValueError("Expected consecutive exports from the same park.")
    if (a["level"], a["xp_points"]) != (next_level - 1, xp):
        raise ValueError("Expected a baseline exactly one XP below the selected level.")
    if (b["level"], b["xp_points"]) != (next_level, xp + 5):
        raise ValueError("Expected one level and five XP from the new bush.")
    previous, current = buildings(old), buildings(new)
    added = current.keys() - previous.keys()
    if len(added) != 1 or any(current.get(k, {}).get("id") != v["id"] for k, v in previous.items()):
        raise ValueError("Expected one new building and the original layout.")
    bush = current[added.pop()]
    if (bush["id"] != "bush" or bush.get("collectedXp") is not True
            or type(bush.get("boughtForCoins")) is not int or bush["boughtForCoins"] != 30
            or type(bush.get("boughtForPremium")) is not int or bush["boughtForPremium"] != 0):
        raise ValueError("Expected a completed bush bought for 30 coins and zero tickets.")
    if b["money"] - a["money"] != 500 - 30 or b["premium"] - a["premium"] != 15:
        raise ValueError("Expected 500 coins and 15 tickets after accounting for the bush.")
    for player in (a, b):
        if type(player.get("num_in_app_purchases")) is not int or player["num_in_app_purchases"] != 0:
            raise ValueError("Expected a recorded purchase count of zero.")
        if (type(player.get("limited_time_promo_start")) is not int
                or player["limited_time_promo_start"] != 0 or player.get("limited_time_promo_start_times") != []):
            raise ValueError("Expected no recorded timed offers in this test park.")
    return (f"PASS  Level {next_level}, {xp} to {xp + 5} XP. Bush cost 30 coins. "
            "Reward 500 coins and 15 tickets. No recorded purchases or timed offers.")


def create(source, next_level):
    payload = fixture(read_export(source), next_level)
    if FOLDER.resolve() != FOLDER.absolute():
        raise ValueError("Use a local fixtures directory without redirects.")
    FOLDER.mkdir(mode=0o700, parents=True, exist_ok=True)
    # Exclusive creation also protects an existing fixture on a name collision.
    output = NamedTemporaryFile(dir=FOLDER, prefix=f"test-only-level-{next_level}-",
                                suffix=".json", delete=False)
    path = Path(output.name)
    try:
        with output:
            output.write(payload)
            output.flush()
            os.fsync(output.fileno())
    except OSError:
        path.unlink(missing_ok=True)
        raise
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Complete first-park export from backup.py")
    parser.add_argument("--next-level", type=int, required=True, metavar="4..84")
    parser.add_argument("--after-bush", type=Path, metavar="AFTER",
                        help="Compare the source export to the same session after one bush and its level reward. "
                             "Requires a test park with no previous purchases or timed offers. Writes no files.")
    args = parser.parse_args()
    if not 4 <= args.next_level <= 84:
        parser.error("--next-level must be between 4 and 84")
    try:
        if args.after_bush is not None:
            try:
                print(check_bush(read_export(args.source), read_export(args.after_bush), args.next_level))
            except (ValueError, OSError, RecursionError) as error:
                parser.error(f"Level check failed. {error}")
            return
        print(create(args.source, args.next_level))
    except (OSError, ValueError, RecursionError) as error:
        parser.error(f"Cannot prepare the test fixture ({type(error).__name__}). Check the export and output folder.")


if __name__ == "__main__":
    main()
