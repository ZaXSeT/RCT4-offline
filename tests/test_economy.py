"""Synthetic economy cases. No game, device or player data is required."""
import csv
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import economy


def building(**changes):
    row = dict(type="business", level_gate=2, price_money=3000, price_premium=3,
               profit_per_minute=25, money_capacity=300, build_time=80, completion_xp=50)
    row.update(changes)
    return row


def read_report(path):
    with path.open(encoding="utf-8-sig", newline="") as report:
        return {row["item_id"]: row for row in csv.DictReader(report)}


class EconomyTests(unittest.TestCase):
    def test_cli_retains_the_baseline_and_writes_standard_report(self):
        items = {"stand": building(), "ride": building(money_capacity=0),
                 "inactive": building(profit_per_minute=0, money_capacity=0),
                 "slow": building(profit_per_minute=1, money_capacity=800)}
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            apk = root / "synthetic.apk"
            with ZipFile(apk, "w") as archive:
                archive.writestr("assets/Bundle/Tycoon/Temporary_Configs.json",
                                 json.dumps({"buildings_list": items}))
                archive.writestr("assets/Bundle/Tycoon/Temporary_InApps.json", "[]")
            with patch.object(economy, "ROOT", root), patch.object(economy, "BASE", economy.digest(apk)), \
                 patch("sys.argv", ["economy.py", str(apk)]), redirect_stdout(io.StringIO()):
                economy.main()
            baseline = read_report(root / "build/economy-baseline.csv")
            standard = read_report(root / "build/economy-standard.csv")
        self.assertEqual(baseline["stand"]["price_money"], "3000")
        self.assertEqual(baseline["stand"]["price_premium"], "3")
        self.assertEqual(baseline["stand"]["coin_payback_min_ideal"], "120.0")
        self.assertNotIn("tickets_before", baseline["stand"])
        row = standard["stand"]
        self.assertEqual(row["coins_before"], "3000")
        self.assertEqual(row["tickets_before"], "3")
        self.assertEqual(row["price_money"], "3750")
        self.assertEqual(row["price_premium"], "0")
        self.assertEqual(row["coin_payback_min_ideal"], "150.0")
        self.assertEqual(row["build_time_before"], "80")
        self.assertEqual(row["build_time"], "37")
        self.assertEqual(row["completion_xp_before"], "50")
        self.assertEqual(row["completion_xp"], "62")
        self.assertEqual(row["money_capacity_before"], "300")
        self.assertEqual(row["money_capacity"], "1500")
        self.assertEqual(row["capacity_min_ideal"], "60.0")
        self.assertEqual(row["offline_coins_15m"], "375")
        self.assertEqual(row["offline_coins_8h"], "1500")
        self.assertEqual(row["offline_collections_to_payback"], "3")
        self.assertEqual(standard["ride"]["offline_coins_8h"], "1500")
        self.assertEqual(standard["inactive"]["offline_coins_8h"], "0")
        for key in ("coin_payback_min_ideal", "capacity_min_ideal", "offline_collections_to_payback"):
            self.assertEqual(standard["inactive"][key], "")
        self.assertEqual(standard["slow"]["capacity_min_ideal"], "800.0")
        self.assertEqual(standard["slow"]["offline_coins_8h"], "480")
        self.assertEqual(standard["slow"]["offline_collections_to_payback"], "8")

    def test_standard_rules_apply_after_conversion_across_supported_types(self):
        for kind in ("attraction", "business", "stand", "hotel", "decoration", "booth", "gift", "coaster"):
            with self.subTest(kind=kind):
                row = building(type=kind, price_money=1001, price_premium=2, completion_xp=0)
                expected = dict(row, price_money=1501, price_premium=0, build_time=15,
                                money_capacity=751, completion_xp=25)
                self.assertEqual(economy.standard_building(row), expected)
                self.assertEqual(row["price_premium"], 2)
                self.assertEqual(row["money_capacity"], 300)
                self.assertEqual(economy.standard_building(expected), expected)
        other = building(type="other")
        self.assertEqual(economy.standard_building(other), dict(other, price_money=3750, price_premium=0))

    def test_balance_limits_keep_existing_faster_timers_and_larger_rewards(self):
        cheap = building(price_money=99, price_premium=0, completion_xp=0, money_capacity=0)
        self.assertEqual(economy.standard_building(cheap),
                         dict(cheap, build_time=5, completion_xp=5, money_capacity=50))
        expensive = building(price_money=9000, price_premium=0)
        self.assertEqual(economy.standard_building(expensive),
                         dict(expensive, build_time=60, completion_xp=100, money_capacity=1500))
        for seconds in (0, 3):
            better = dict(expensive, build_time=seconds, money_capacity=2000, completion_xp=150)
            self.assertEqual(economy.standard_building(better), better)
        for changes in ({"profit_per_minute": 0}, {"price_money": 0}):
            row = dict(cheap, **changes)
            self.assertEqual(economy.standard_building(row), dict(row, build_time=5))

    def test_expansion_precedes_price_conversion_and_preserves_source(self):
        items = {"Coaster": building(type="coaster", price_money=100, price_premium=2)}
        for n in range(6):
            items[f"road_{n}"] = building(type="road", price_money=50, price_premium=0)
        rows = economy.runtime_buildings(items)
        self.assertEqual(len(rows), 4 + 6 + 4 * 16)
        self.assertNotIn("Coaster", rows)
        self.assertNotIn("road_0_0", rows)
        self.assertNotIn("road_5_0", rows)
        for material in ("wooden", "steel", "titanium", "carbon_fiber"):
            row = rows["coaster_" + material]
            self.assertEqual(row["template_id"], "Coaster")
            self.assertEqual(economy.standard_price(row), (600, 0))
        for n, price in enumerate((50, 100, 250, 250), 1):
            for orientation in range(16):
                row = rows[f"road_{n}_{orientation}"]
                self.assertEqual(row["template_id"], f"road_{n}")
                self.assertEqual(row["completion_xp"], 3)
                self.assertEqual(economy.standard_price(row), (price, 0))
        self.assertEqual(items["road_3"]["price_money"], 50)
        self.assertEqual(items["road_3"]["type"], "road")
        self.assertEqual(economy.runtime_buildings(rows), rows)

    def test_ticket_conversion_is_idempotent_and_saturates(self):
        for coins, tickets, expected in ((0, 2, 500), (500, 0, 500),
                                         (50, 2, 550), (2**31 - 5, 1, 2**31 - 1)):
            row = building(price_money=coins, price_premium=tickets)
            row["price_money"], row["price_premium"] = economy.standard_price(row)
            self.assertEqual(economy.standard_price(row), (expected, 0))
            self.assertEqual(row["price_premium"], 0)

    def test_income_rounds_down_and_respects_both_caps(self):
        self.assertEqual(economy.income(31, 15, 1000), 7)
        self.assertEqual(economy.income(900, 25, 50), 50)
        self.assertEqual(economy.income(86400, 2, 5000), 960)
        for args in ((-1, 5, 10), (600, 0, 10), (600, 5, 0)):
            self.assertEqual(economy.income(*args), 0)

    def test_constants_match_android_policy(self):
        policy = (economy.ROOT / "src/ParkRules.java").read_text(encoding="utf-8")
        self.assertIn(f"COINS_PER_TICKET = {economy.COINS_PER_TICKET};", policy)
        self.assertIn(f"LIMIT = {economy.MAX_AWAY_SECONDS // 3600} * 3600;", policy)
