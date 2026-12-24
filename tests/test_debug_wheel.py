import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import debug_wheel


class WheelTest(unittest.TestCase):
    def setUp(self):
        self.parks = []
        for i, money in enumerate([100000, 95000, 95065, 95565, 95680]):
            player = dict(money=money, level=1 + int(i >= 3), premium=1015 if i >= 3 else 1000,
                          xp_points=90 if i >= 3 else 0, gameplay_time=i,
                          num_in_app_purchases=0, limited_time_promo_start=0,
                          limited_time_promo_start_times=[])
            buildings = [dict(id=name, ownerCell=dict(cellX=n, cellY=0), state=64)
                         for n, name in enumerate(["road_1", "ice_cream_stand", "booth", "gift", "hostel"])]
            if i:
                buildings.append(dict(id="ferris_wheel", ownerCell=dict(cellX=1, cellY=2),
                                      state=[None, 32, 0, 64, 64][i], collectedXp=i >= 3,
                                      boughtForCoins=5000, boughtForPremium=0,
                                      buildingTimeStamp=160 if i == 1 else 0, build_time=50 if i == 1 else 0))
            pond = [dict(x=k, y=4, wtr=True) for k in range(12)]
            self.parks.append(dict(park_sync_timestamp=100 + i * 70, player_data=player,
                                   park_info={"encoded_park_name": "private", "park_opened": True},
                                   map_data={"Cells": pond}, buildings_data=buildings,
                                   coasters_data=[], crates=[]))

    def exports(self):
        return [json.dumps(dict(format=1, park=p)).encode() for p in self.parks]

    def check(self):
        return debug_wheel.verify(self.exports(), [60, 60])

    def test_two_credits_one_prize_and_no_save_in_report(self):
        result = self.check()
        self.assertEqual(result["coins"], 95680)
        self.assertEqual(result["tickets"], 1015)
        self.assertNotIn("private", json.dumps(result))

    def test_rejects_early_or_repeated_claims(self):
        self.parks[2]["buildings_data"][-1]["collectedXp"] = True
        with self.assertRaises(debug_wheel.Mismatch):
            self.check()
        self.parks[2]["buildings_data"][-1]["collectedXp"] = False
        self.parks[-1]["player_data"]["money"] += 500
        with self.assertRaises(debug_wheel.Mismatch):
            self.check()

    def test_requires_real_counters_and_no_ticket_spend(self):
        self.parks[2]["player_data"]["num_in_app_purchases"] = False
        with self.assertRaises(debug_wheel.Mismatch):
            self.check()
        self.parks[2]["player_data"]["num_in_app_purchases"] = 0
        self.parks[1]["buildings_data"][-1]["boughtForPremium"] = 1
        with self.assertRaises(debug_wheel.Mismatch):
            self.check()

    def test_rejects_short_timer_wrong_credit_and_missing_offer_history(self):
        with self.assertRaises(debug_wheel.Mismatch):
            debug_wheel.verify(self.exports(), [60, 65])
        self.parks[1]["buildings_data"][-1]["buildingTimeStamp"] = 100
        with self.assertRaises(debug_wheel.Mismatch):
            self.check()
        self.parks[1]["buildings_data"][-1]["buildingTimeStamp"] = 160
        del self.parks[-1]["player_data"]["limited_time_promo_start_times"]
        with self.assertRaises(debug_wheel.Mismatch):
            self.check()

    def test_detects_changed_geometry(self):
        for item, key in [(self.parks[4]["map_data"]["Cells"][0], "x"),
                          (self.parks[2]["buildings_data"][-1]["ownerCell"], "cellY"),
                          (self.parks[3]["buildings_data"][0]["ownerCell"], "cellX")]:
            with self.subTest(key=key), self.assertRaises(debug_wheel.Mismatch):
                item[key] += 20
                self.check()
            item[key] -= 20

    def test_earnings_round_per_building_and_stop_at_capacity(self):
        self.assertEqual(debug_wheel.earnings(69, False), 73)
        self.assertEqual(debug_wheel.earnings(51, True), 96)
        self.assertEqual(debug_wheel.earnings(36000, True), 4075)

    def test_short_absence_and_closed_park(self):
        with self.assertRaises(debug_wheel.Mismatch):
            debug_wheel.verify(self.exports(), [5, 60])
        self.parks[1]["park_info"]["park_opened"] = False
        with self.assertRaises(debug_wheel.Mismatch):
            self.check()

    def test_inconsistent_second_absence(self):
        self.parks[-1]["park_sync_timestamp"] = self.parks[-2]["park_sync_timestamp"] + 5
        with self.assertRaisesRegex(debug_wheel.Mismatch, "exceeds"):
            self.check()

    def test_bad_input_stays_private(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "private.json"
            path.write_bytes(b"invalid")
            with patch("sys.argv", ["debug_wheel.py", *([str(path)] * 5), "--away", "10", "20"]), \
                    patch("sys.stderr", io.StringIO()) as stderr, self.assertRaises(SystemExit):
                debug_wheel.main()
            self.assertNotIn("private", stderr.getvalue())
            self.assertEqual(path.read_bytes(), b"invalid")
