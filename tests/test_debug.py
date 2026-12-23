import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import debug


class DebugTests(unittest.TestCase):
    def test_water_counts_distinct_exact_integer_positions_only(self):
        cells = [{"x": -1, "y": 2, "wtr": True}, {"x": 0, "y": 0, "wtr": True}]
        valid = debug.water_summary({"Cells": cells})
        self.assertEqual(valid["water_tiles"], 2)
        self.assertEqual(len(valid["water_layout"]), 64)
        cells.extend([cells[0], None, {}, {"x": -1, "y": 3, "wtr": 1},
                      {"x": 3, "y": 2, "wtr": False}, {"x": "2", "y": 0, "wtr": True},
                      {"x": 4, "y": 2.0, "wtr": True}, {"x": False, "y": 3, "wtr": True}])
        self.assertEqual(debug.water_summary({"Cells": cells[::-1]}), valid)
        self.assertEqual(debug.water_summary({"Cells": []})["water_tiles"], 0)
        for missing in (None, {}, {"Cells": None}, {"Cells": {}}):
            self.assertIsNone(debug.water_summary(missing)["water_layout"])

    def test_water_comparison_detects_relocation_at_equal_count(self):
        park = {"park_info": {}, "buildings_data": [], "player_data": {
            "level": 1, "xp_points": 0, "money": 10, "gameplay_time": 3}}

        def profile():
            return debug.summarize(json.dumps({"format": 1, "park": park}).encode())

        absent = profile()
        self.assertIsNone(absent["water_tiles"])
        self.assertIn(("skip", "Saved water tiles"), [r[:2] for r in debug.snapshot_rows(absent)])
        park["map_data"] = {"Cells": [{"x": 7, "y": 2, "wtr": True}]}
        before = profile()
        self.assertEqual(debug.compare(absent, before)[0], "pass")
        row = next(r for r in debug.snapshot_rows(before) if r[1] == "Saved water tiles")
        self.assertIn("Distinct positions 1", row[2])
        self.assertIn("Verify water rendering", row[2])
        park["map_data"]["Cells"][0]["x"] += 1
        after = profile()
        self.assertEqual(before["water_tiles"], after["water_tiles"])
        self.assertNotEqual(before["water_layout"], after["water_layout"])
        result = debug.compare(before, after)
        self.assertEqual(result[0], "warn")
        self.assertIn("water tile positions", result[2])

    def test_opensles_error_requires_matching_process_block(self):
        error = "opensles: player source or sink not understood"
        unrelated = ">>> dev.armbat <<<\n" + error
        guest = ">>> dev.armbat:guest <<<\n"
        game = "Process: com.atari.mobile.rct4m, PID: 7\n"
        self.assertEqual(debug.crash_check(error, True)[0], "pass")
        self.assertEqual(debug.crash_check(guest + error)[0], "pass")
        self.assertEqual(debug.crash_check(game + error, True)[0], "pass")
        self.assertNotIn("OpenSL ES", debug.crash_check(guest + unrelated, True)[2])
        for log, armbat in ((guest + error, True), (game + error, False)):
            state, _, hint = debug.crash_check(log, armbat)
            self.assertEqual(state, "warn")
            self.assertIn("OpenSL ES", hint)
            self.assertIn("--silent", hint)

    def test_rail_links_and_repairs(self):
        rails = [{"railRef": str(i), "prevRailRef": (i-1) % 8, "nextRailRef": (i+1) % 8}
                 for i in range(8)]
        ride = {"RailsList": rails[::-1], "state": 64}
        self.assertEqual(debug.ride_summary([{"state": 128, "breakdown_rate": 3600}], [ride]),
                         {"closed_loops": 1, "operating_coasters": 1, "under_repair": 1})
        ride["forceBreakdown"] = True
        self.assertEqual(debug.ride_summary([], [ride]),
                         {"closed_loops": 1, "operating_coasters": 0, "under_repair": 1})

    def test_disconnected_and_incomplete_rail_links(self):
        rails = [{"railRef": i, "prevRailRef": (i-1) % 4, "nextRailRef": (i+1) % 4}
                 for i in range(4)]
        self.assertTrue(debug.closed_loop(rails))
        for invalid in ([], [None], [{}], rails[1:], rails + [rails[1]],
                        rails + [{"railRef": 8, "prevRailRef": 8, "nextRailRef": 8}],
                        rails[:-1] + [dict(rails[-1], prevRailRef=0)],
                        rails[:-1] + [dict(rails[-1], nextRailRef=False)]):
            self.assertFalse(debug.closed_loop(invalid))

    def test_guest_counts_and_road_components(self):
        cells = [(0, 0), (0, 0), (1, 0), (1, -1), (2, 1), (4, 1), (4, 2)]
        layout = [("road_1_0", x, y, 0) for x, y in cells]
        layout.extend((item, n, 1, 0) for n, item in enumerate((
            "queue_line_1_0", "queue_line_12_14", "queue_line_center", "queue_line_1",
            "entrance_booth_1", "exit_booth_1", "photo_booth", "booth")))
        result = debug.guest_summary({"visitors": 0, "max_visitors": 1000}, layout)
        self.assertEqual(result, {"visitors": 0, "max_visitors": 1000, "queue_pieces": 2,
                                  "queue_centers": 1, "ticket_booths": 1, "road_cells": 6,
                                  "road_components": 3, "isolated_roads": 1})

    def test_missing_counts_do_not_fail_comparison(self):
        park = {"park_info": {}, "buildings_data": {}, "player_data": {
            "level": 1, "xp_points": 0, "money": 10, "gameplay_time": 3}}
        before = debug.summarize(json.dumps({"format": 1, "park": park}).encode())
        self.assertIsNone(before["visitors"])
        self.assertEqual(before["road_components"], 0)
        detail = debug.snapshot_rows(before)[1][2]
        self.assertIn("Visitor count unavailable", detail)
        self.assertIn("capacity unavailable", detail)
        park["park_info"] = {"visitors": 5, "max_visitors": 30}
        after = debug.summarize(json.dumps({"format": 1, "park": park}).encode())
        self.assertEqual(debug.compare(before, after)[0], "pass")

    def test_saved_report_without_device_or_nested_tests(self):
        park = {"park_info": {"visitors": 123, "max_visitors": 500, "park_name": "PRIVATE"},
                "buildings_data": {"a": {"id": "road_1_0", "ownerCell": {"cellX": 4, "cellY": 6}}},
                "player_data": {"level": 1, "xp_points": 0, "money": 10, "gameplay_time": 3}}
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            export = root / "test.json"
            export.write_text(json.dumps({"format": 1, "park": park}), encoding="utf-8")
            with patch.object(debug, "ROOT", root), patch("debug.inspect_device") as device, \
                 patch("debug_local.run") as suites, patch("sys.stdout", io.StringIO()), \
                 patch("sys.argv", ["debug.py", "--snapshot", str(export), "--baseline", str(export)]):
                self.assertEqual(debug.main(), 0)
            device.assert_not_called()
            suites.assert_not_called()
            folder, = (root / "build/diagnostics").iterdir()
            html = (folder / "index.html").read_text(encoding="utf-8")
            self.assertIn("Visitors 123, capacity 500", html)
            self.assertIn("Queue centers 0", html)
            self.assertIn("Save comparison", html)
            report = (folder / "report.json").read_text(encoding="utf-8")
            self.assertNotIn("PRIVATE", html + report)
            self.assertEqual(json.loads(report)[0]["snapshot"]["isolated_roads"], 1)

    def test_expected_credit_comparison(self):
        park = {"park_info": {}, "buildings_data": [], "player_data": {
            "level": 1, "xp_points": 0, "money": 100, "gameplay_time": 3}}
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp)
            before, after = source / "before.json", source / "after.json"
            before.write_text(json.dumps({"format": 1, "park": park}), encoding="utf-8")
            park["player_data"]["money"] += 1234
            after.write_text(json.dumps({"format": 1, "park": park}), encoding="utf-8")
            for expected, state in ((None, "warn"), (0, "warn"), (1234, "pass"), (2147483647, "warn")):
                root = source / str(expected)
                args = ["debug.py", "--snapshot", str(after), "--baseline", str(before)]
                if expected is not None:
                    args.extend(["--expected-credit", str(expected)])
                with self.subTest(expected=expected), patch.object(debug, "ROOT", root), \
                     patch("sys.argv", args), patch("sys.stdout", io.StringIO()):
                    self.assertEqual(debug.main(), 0)
                    folder, = (root / "build/diagnostics").iterdir()
                    result = json.loads((folder / "report.json").read_text(encoding="utf-8"))
                    row = result[0]["checks"][-1]
                    self.assertEqual(row[:2], [state, "Save comparison"])
                    if expected is None:
                        self.assertNotIn("User-specified", row[2])
                    else:
                        self.assertIn(f"User-specified credit of {expected:,} coins", row[2])
                        self.assertIn("No live payout check", row[2])

    def test_reject_invalid_expected_credit(self):
        both = ["--snapshot", "a", "--baseline", "b"]
        for flags, value in ((both, "-1"), (both, "2147483648"), (both, "1.5"),
                             (["--snapshot", "a"], "1"), ([], "0"),
                             (["--serial", "ignored", "--baseline", "b"], "0")):
            args = ["debug.py", *flags, "--expected-credit", value]
            with self.subTest(args=args), patch("sys.stderr", io.StringIO()) as stderr, \
                 patch("sys.argv", args), self.assertRaises(SystemExit) as exit_code:
                debug.main()
            self.assertEqual(exit_code.exception.code, 2)
            self.assertIn("--expected-credit", stderr.getvalue().splitlines()[-1])

    def test_snapshot_rejects_device_options(self):
        for flags in (["--capture"], ["--armbat"], ["--serial", "ignored"], ["--samples", "2"]):
            with self.subTest(flags=flags), patch("sys.stderr", io.StringIO()) as stderr, \
                 patch("sys.argv", ["debug.py", "--snapshot", "unused.json", *flags]), \
                 self.assertRaises(SystemExit) as exit_code:
                debug.main()
            self.assertEqual(exit_code.exception.code, 2)
            self.assertIn("--serial", stderr.getvalue())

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
