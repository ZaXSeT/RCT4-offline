import json
from pathlib import Path
import tempfile
import unittest

import debug


class DebugTests(unittest.TestCase):
    def test_layout_comparison(self):
        buildings = [{"id": key, "ownerCell": {"cellX": n, "cellY": 2}, "rotation": 1}
                     for n, key in enumerate(["ferris_wheel", "road_1_0"])]
        park = {"park_info": {}, "buildings_data": buildings, "player_data": {
            "level": 3, "xp_points": 108, "money": 94750, "gameplay_time": 700}}

        def current():
            return debug.summarize(json.dumps({"format": 1, "park": park}).encode())

        before = current()
        self.assertEqual((before["paths"], before["wheels"]), (1, 1))
        buildings.reverse()
        park["player_data"]["gameplay_time"] += 20
        self.assertEqual(debug.compare(before, current())[0], "pass")
        park["player_data"]["money"] += 275
        self.assertEqual(debug.compare(before, current(), 275)[0], "pass")
        self.assertEqual(debug.compare(before, current(), 550)[0], "warn")
        park["player_data"]["money"] -= 275
        self.assertEqual(debug.compare(before, current(), 275)[0], "warn")
        buildings[1]["rotation"] += 1
        self.assertEqual(debug.compare(before, current())[0], "warn")

    def test_coaster_layout_and_tickets(self):
        ride = {"id": "wood", "ownerCell": {"cellX": 2, "cellY": 4},
                "RailsList": [{"type": 1, "height": 3, "nextRailRef": 2}]}
        park = {"park_info": {}, "buildings_data": [], "coasters_data": [ride], "player_data": {
            "level": 3, "xp_points": 108, "money": 95270, "gameplay_time": 710, "premium": 1000}}

        def current():
            return debug.summarize(json.dumps({"format": 1, "park": park}).encode())

        before = current()
        self.assertEqual((before["coasters"], before["rails"]), (1, 1))
        ride["last_update"] = 200
        self.assertEqual(debug.compare(before, current())[0], "pass")
        ride["RailsList"][0]["height"] = 2
        self.assertIn("tracks", debug.compare(before, current())[2])
        park["player_data"]["premium"] -= 1
        self.assertIn("tickets", debug.compare(before, current())[2])

    def test_crash_ownership(self):
        log = ">>> different.package <<<\nlibndk_translation.so"
        self.assertEqual(debug.crash_check(log)[0], "pass")
        log += "\n>>> com.atari.mobile.rct4m <<<\nWaterBatch"
        self.assertIn("--no-water", debug.crash_check(log)[2])

    def test_private_report(self):
        with tempfile.TemporaryDirectory() as path:
            folder = Path(path)
            counts = debug.report(folder, [{"title": "Test", "checks": [("warn", "ABI", "<value>")]}])
            self.assertEqual(counts["warn"], 1)
            self.assertIn("&lt;value&gt;", (folder / "index.html").read_text(encoding="utf-8"))
