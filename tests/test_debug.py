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

    def test_guest_java_and_native_crashes(self):
        log = ("FATAL EXCEPTION: FinalizerDaemon\nProcess: dev.armbat:guest, PID: 345\n"
               "java.io.UncheckedIOException: close failed: EIO (I/O error)")
        self.assertEqual(debug.crash_check(log)[0], "pass")
        result = debug.crash_check(log, armbat=True)
        self.assertEqual(result[0], "warn")
        self.assertIn("extraction", result[2])
        native = ">>> dev.armbat:guest <<<\nbad adaptive filter value"
        self.assertIn("texture", debug.crash_check(native, armbat=True)[2])
        other = "Process: dev.armbat, PID: 2\n" + ">>> unrelated:guest <<<\nWaterBatch"
        self.assertEqual(debug.crash_check(other, armbat=True)[0], "pass")
        self.assertNotIn("Water", debug.crash_check(">>> dev.armbat:guest <<<\n" + other, True)[2])

    def test_only_the_game_window_counts(self):
        focus = "  mCurrentFocus=Window{1234 u0 %s}"
        game = focus % "com.atari.mobile.rct4m/.Game"
        guest = focus % "dev.armbat/dev.armbat.GuestActivity"
        self.assertTrue(debug.game_window(guest, True))
        self.assertFalse(debug.game_window(guest, False))
        self.assertTrue(debug.game_window(game, False))
        self.assertFalse(debug.game_window(game, True))
        for name in (".MainActivity", ".GuestActivityOther", "dev.armbat.Other"):
            self.assertFalse(debug.game_window(focus % ("dev.armbat/" + name), True))
        self.assertFalse(debug.game_window(guest.replace("mCurrentFocus", "mLastFocus"), True))

    def test_airplane_routes(self):
        dummy = "default dev dummy0 table dummy proto static metric 1024\n"
        self.assertFalse(debug.has_default_route(dummy + "local ::1 dev lo"))
        for route in ("default via 10.0.2.2 dev eth0", "default dev wlan0",
                      "default dev dummy01", "default via fe80::1 dev rmnet0"):
            self.assertTrue(debug.has_default_route(dummy + route))

    def test_starter_cache_readiness(self):
        for invalid in (None, True, -1, 5):
            self.assertEqual(debug.starter_check({"starterPacks": invalid})[0], "skip")
        self.assertEqual(debug.starter_check({})[0], "skip")
        for count in range(4):
            self.assertEqual(debug.starter_check({"starterPacks": count})[0], "warn")
        self.assertEqual(debug.starter_check({"starterPacks": 4})[0], "pass")

    def test_private_report(self):
        with tempfile.TemporaryDirectory() as path:
            folder = Path(path)
            counts = debug.report(folder, [{"title": "Test", "checks": [("warn", "ABI", "<value>")]}])
            self.assertEqual(counts["warn"], 1)
            self.assertIn("&lt;value&gt;", (folder / "index.html").read_text(encoding="utf-8"))
