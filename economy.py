"""Compare the packaged snapshot and standard offline economy without editing the APK.

The standard report models the pinned adapter's building configuration. Times are
ideal minutes from opening, assuming timely collection and no downtime. Build
times are seconds. Coaster prices exclude track pieces. Road variants share a
template and should not be counted as separate unlocks. In the standard CSV,
columns ending in _before hold pre-balance values. The original field names
show the standard settings after applying the 0.2.2 rules.
"""
import argparse
import csv
import json
from pathlib import Path
from zipfile import ZipFile

from build import BASE, ORIGINAL, ROOT, digest

FIELDS = ("type", "level_gate", "price_money", "price_premium", "profit_per_minute",
          "money_capacity", "build_time", "completion_xp")
COINS_PER_TICKET = 250
MAX_COINS = 2**31 - 1
MAX_AWAY_SECONDS = 8 * 3600
MATERIALS = ("wooden", "steel", "titanium", "carbon_fiber")
BALANCED_TYPES = {"attraction", "business", "stand", "hotel", "decoration", "booth", "gift", "coaster"}
BEFORE_FIELDS = ("build_time", "completion_xp", "money_capacity")


def minutes(amount, rate):
    if amount > 0 and rate > 0:
        return round(amount / rate, 2)
    return ""


def write_baseline(path, buildings):
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        out = csv.writer(f)
        out.writerow(["item_id", *FIELDS, "coin_payback_min_ideal", "capacity_min_ideal"])
        for key, row in sorted(buildings.items()):
            rate = row["profit_per_minute"]
            out.writerow([key, *(row[k] for k in FIELDS),
                          minutes(row["price_money"], rate),
                          minutes(row["money_capacity"], rate)])


def runtime_buildings(buildings):
    """Expand the 1.13.5 templates before applying the standard price policy."""
    result = {}
    for key, item in buildings.items():
        row = dict(item, template_id=item.get("template_id", key))
        if key == "Coaster":
            for material in MATERIALS:
                variant = "coaster_" + material
                result[variant] = dict(row, id=variant)
            continue
        if key.startswith("road_") and key[5:].isdigit() and row["type"] == "road":
            road = int(key[5:])
            row.update(type="decoration", completion_xp=3)
            if road == 2:
                row.update(price_money=100, price_premium=0)
            elif road >= 3:
                row.update(price_money=0, price_premium=1)
            if 1 <= road <= 4:
                for orientation in range(16):
                    variant = f"{key}_{orientation}"
                    result[variant] = dict(row, id=variant)
        result[key] = row
    return result


def standard_price(row):
    """Mirror ParkRules.prices. A converted price carries zero remaining tickets."""
    coins, tickets = row["price_money"], row["price_premium"]
    if tickets > 0:
        return min(MAX_COINS, coins + tickets * COINS_PER_TICKET), 0
    return coins, tickets


def standard_building(row):
    """Apply the standard conversion and pacing rules without changing the template."""
    coins, tickets = standard_price(row)
    standard = dict(row, price_money=coins, price_premium=tickets)
    if row["type"] not in BALANCED_TYPES:
        return standard
    if row["build_time"] > 0:
        standard["build_time"] = min(row["build_time"], max(5, min(60, coins // 100)))
    rate = row["profit_per_minute"]
    if rate > 0 and coins > 0:
        standard["money_capacity"] = max(row["money_capacity"], min((coins + 1) // 2, rate * 60))
        standard["completion_xp"] = max(row["completion_xp"], min(100, max(5, coins // 60)))
    return standard


def income(seconds, rate, capacity):
    """Mirror ParkRules.income for a single eligible building."""
    if seconds < 1 or rate <= 0 or capacity <= 0:
        return 0
    return min(capacity, min(seconds, MAX_AWAY_SECONDS) * rate // 60)


def write_standard(path, items):
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        out = csv.writer(f)
        out.writerow(["item_id", "template_id", "coins_before", "tickets_before",
                      *(key + "_before" for key in BEFORE_FIELDS), *FIELDS,
                      "coin_payback_min_ideal", "capacity_min_ideal", "offline_coins_15m",
                      "offline_coins_8h", "offline_collections_to_payback"])
        for key, row in sorted(items.items()):
            standard = standard_building(row)
            coins = standard["price_money"]
            rate, cap = standard["profit_per_minute"], standard["money_capacity"]
            payout = income(MAX_AWAY_SECONDS, rate, cap)
            # No positive capacity means no offline payout, even with a listed rate.
            payback = minutes(coins, rate) if payout else ""
            collections = (coins + payout - 1) // payout if coins > 0 and payout else ""
            out.writerow([key, row["template_id"], row["price_money"], row["price_premium"],
                          *(row[k] for k in BEFORE_FIELDS),
                          *(standard[k] for k in FIELDS), payback, minutes(cap, rate),
                          income(15 * 60, rate, cap), payout, collections])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("apk", type=Path)
    args = parser.parse_args()
    if digest(args.apk) not in {BASE, ORIGINAL}:
        parser.error("Use the stock 1.13.5 APK or verified offline base.")
    with ZipFile(args.apk) as z:
        config = json.loads(z.read("assets/Bundle/Tycoon/Temporary_Configs.json"))
        store = json.loads(z.read("assets/Bundle/Tycoon/Temporary_InApps.json"))
    buildings = config["buildings_list"]
    folder = ROOT / "build"
    folder.mkdir(exist_ok=True)
    baseline = folder / "economy-baseline.csv"
    standard = folder / "economy-standard.csv"
    write_baseline(baseline, buildings)
    items = runtime_buildings(buildings)
    write_standard(standard, items)
    print("Packaged sample:", baseline)
    print("Entries:", len(buildings), "Premium price:", sum(
        row["price_premium"] > 0 for row in buildings.values()), "Store entries:", len(store))
    print("Standard configuration model:", standard)
    print("Entries:", len(items), "Converted prices:", sum(
        row["price_premium"] > 0 for row in items.values()))
    changes = [(row, standard_building(row)) for row in items.values()]
    for field in BEFORE_FIELDS:
        print(field, "changed in", sum(old[field] != new[field] for old, new in changes), "entries")
    print("Offline estimates assume an open park and operating buildings. Blank times are unavailable.")


if __name__ == "__main__":
    main()
