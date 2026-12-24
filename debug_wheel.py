"""Check five local exports from the first Ferris wheel playtest. Never modify a park."""
import argparse
import json
from pathlib import Path

import backup
import debug
from level_fixture import buildings, read_export


class Mismatch(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise Mismatch(message)


def nonnegative(value):
    return type(value) is int and 0 <= value <= 2147483647


def earnings(seconds, wheel):
    # Reference rates and storage in the standard 0.2.9 park. Each building
    # rounds down separately. Only the second absence includes the wheel.
    rates = [(25, 500), (15, 1000), (25, 75)]
    if wheel:
        rates.append((50, 2500))
    return sum(min(cap, min(seconds, 28800) * rate // 60) for rate, cap in rates)


def verify(exports, away):
    require(len(exports) == 5 and len(away) == 2 and all(nonnegative(x) and x for x in away),
            "Supply five exports and the two recorded absences in seconds.")
    credits = (earnings(away[0], False), earnings(away[1], True))
    parks = [backup._restore_park(raw) for raw in exports]
    first, construction, ready, claimed, reopened = parks
    original = buildings(first)
    fixed = sorted(b["id"] for b in original.values() if not b["id"].startswith("road_"))
    require(fixed == ["booth", "gift", "hostel", "ice_cream_stand"] and not first["coasters_data"],
            "Use a fresh park before buying the first wheel.")
    items = [buildings(park) for park in parks[1:]]
    added = items[0].keys() - original.keys()
    require(len(added) == 1, "Expected exactly one new building.")
    cell = added.pop()
    baseline = debug.summarize_park(first)
    require(baseline["water_tiles"] == 12 and baseline["water_layout"] is not None,
            "Use the standard starter pond.")
    name = first["park_info"]["encoded_park_name"]
    last_sync = last_played = -1
    first_credit, second_credit = credits
    expected = [
        (1, 0, 100000, 1000), (1, 0, 95000, 1000),
        (1, 0, 95000 + first_credit, 1000),
        (2, 90, 95500 + first_credit, 1015),
        (2, 90, 95500 + first_credit + second_credit, 1015),
    ]
    for i, park in enumerate(parks):
        player = park["player_data"]
        sync = park.get("park_sync_timestamp")
        require(park["park_info"]["encoded_park_name"] == name
                and nonnegative(sync) and sync > last_sync
                and player["gameplay_time"] >= last_played,
                "Use consecutive autosaves from the same park.")
        require(park["park_info"].get("park_opened") is True, "Keep the park open.")
        last_sync, last_played = sync, player["gameplay_time"]
        require(tuple(player[k] for k in ("level", "xp_points", "money", "premium")) == expected[i],
                f"Unexpected level, XP, coins or tickets in export {i + 1}.")
        for key in ("num_in_app_purchases", "limited_time_promo_start"):
            require(nonnegative(player.get(key)) and player[key] == 0,
                    "Missing or nonzero purchase or timed offer counter.")
        require(player.get("limited_time_promo_start_times") == [], "Unexpected timed offer history.")
        current = items[i - 1] if i else original
        require(all(current[k].get("state") == 64 for k, b in original.items()
                    if b["id"] in ("booth", "hostel", "ice_cream_stand") and k in current),
                "Keep the three earning buildings active.")
        if i == 0:
            continue
        profile = debug.summarize_park(park)
        require(all(profile[k] == baseline[k] for k in ("water_layout", "tracks")),
                "The pond or the coaster layout changed.")
        require(current.keys() == original.keys() | {cell} and all(
            (current[k]["id"], current[k].get("rotation", 0)) == (b["id"], b.get("rotation", 0))
            for k, b in original.items()), "An existing building changed or the wheel moved.")
        ride = current[cell]
        require(ride["id"] == "ferris_wheel" and ride.get("rotation", 0) == items[0][cell].get("rotation", 0)
                and nonnegative(ride.get("boughtForCoins")) and ride["boughtForCoins"] == 5000
                and nonnegative(ride.get("boughtForPremium")) and ride["boughtForPremium"] == 0,
                "Expected the same wheel bought for 5,000 coins and zero tickets.")
        require(nonnegative(ride.get("state")) and ride["state"] == (32, 0, 64, 64)[i - 1]
                and ride.get("collectedXp") is (i >= 3) and not ride.get("forceBreakdown"),
                f"Unexpected construction, maintenance or XP flag in export {i + 1}.")
    require(ready["park_sync_timestamp"] - construction["park_sync_timestamp"] >= away[0]
            and reopened["park_sync_timestamp"] - claimed["park_sync_timestamp"] >= away[1],
            "An absence exceeds the time between its two saves.")
    wheel = items[0][cell]
    start = wheel.get("buildingTimeStamp")
    require(nonnegative(start) and wheel.get("build_time") == 50
            and construction["park_sync_timestamp"] - start + away[0] >= 50
            and start <= construction["park_sync_timestamp"] < start + 50 <= ready["park_sync_timestamp"],
            "Expected a 50-second build in progress and a later ready state.")
    return {"objects": len(original) + 1, "water_tiles": 12, "level": 2, "xp": 90,
            "coins": reopened["player_data"]["money"], "tickets": 1015,
            "build_seconds": 50, "offline_credits": list(credits), "purchases": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exports", nargs=5, type=Path, metavar="FILE",
                        help="Before purchase, building, ready, claimed and reopened")
    parser.add_argument("--away", required=True, type=int, nargs=2, metavar=("FIRST", "SECOND"),
                        help="Seconds since save reported by the local server after each restart")
    args = parser.parse_args()
    try:
        result = verify([read_export(path) for path in args.exports], args.away)
    except Mismatch as error:
        parser.error(str(error))
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError):
        parser.error("Cannot read complete first-park exports.")
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
