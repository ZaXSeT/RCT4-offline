"""Read the packaged economy snapshot locally, without editing the APK."""
import argparse
import csv
import json
from pathlib import Path
from zipfile import ZipFile

from build import BASE, ORIGINAL, ROOT, digest

FIELDS = ("type", "level_gate", "price_money", "price_premium", "profit_per_minute",
          "money_capacity", "build_time", "completion_xp")


def minutes(amount, rate):
    if amount > 0 and rate > 0:
        return round(amount / rate, 2)
    return ""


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
    path = ROOT / "build/economy-baseline.csv"
    path.parent.mkdir(exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        out = csv.writer(f)
        out.writerow(["item_id", *FIELDS, "coin_payback_min_ideal", "capacity_min_ideal"])
        for key, row in sorted(buildings.items()):
            rate = row["profit_per_minute"]
            out.writerow([key, *(row[k] for k in FIELDS),
                          minutes(row["price_money"], rate),
                          minutes(row["money_capacity"], rate)])
    print("Packaged sample only. Confirm values in the running game.")
    print("Entries:", len(buildings), "Premium price:", sum(
        row["price_premium"] > 0 for row in buildings.values()), "Store entries:", len(store))
    print(path)


if __name__ == "__main__":
    main()
