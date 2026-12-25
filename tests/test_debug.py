import io
import json
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import debug


class DebugTests(unittest.TestCase):
    @staticmethod
    def archive_park():
        ride = {"id": "private-ride", "ownerCell": {"cellX": 1, "cellY": 2},
                "state": 128, "breakdown_rate": 1}
        return {"format": 1, "park": {
            "park_info": {"encoded_park_name": "private-name", "joy_points": 3.5},
            "player_data": {"level": 2, "xp_points": 30, "money": 99, "gameplay_time": 5,
                            "premium": 12, "num_in_app_purchases": 0},
            "buildings_data": {"one": ride}, "coasters_data": [], "crates": [],
            "map_data": {"Cells": [{"x": 3, "y": 4, "wtr": True}]}}}

    def test_archive_cli_is_local_aggregate_only(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(debug, "ROOT", Path(tmp)), \
             patch("sys.argv", ["debug.py", "--archive", tmp]), patch("sys.stdout", io.StringIO()) as output, \
             patch("debug.inspect_device") as device, patch("debug_local.run") as suites:
            folder = Path(tmp)
            (folder / "unrelated.json").write_text("invalid")
            (folder / "nested").mkdir()
            (folder / "nested" / "park-private.json").write_text("invalid")
            data = self.archive_park()
            first = folder / "park-private.json"
            first.write_text(json.dumps(data))
            original = first.read_bytes()
            park = data["park"]
            park["player_data"].update(level=5, premium=21)
            del park["player_data"]["num_in_app_purchases"]
            park["map_data"]["Cells"][0]["x"] = 0
            (folder / "park-2.json").write_text(json.dumps(data))
            self.assertEqual(debug.main(), 0)
            device.assert_not_called()
            suites.assert_not_called()
            self.assertEqual(first.read_bytes(), original)
            report = next(folder.glob("build/diagnostics/*/report.json"))
            text = report.read_text()
            self.assertEqual(len(json.loads(text)), 1)
            for expected in ("2/2 exports", "2 distinct levels (2 to 5)", "Tickets 12 to 21",
                             "Counter present in 1/2", "2 distinct nonempty layouts", "1 distinct building",
                             "Repair flags in 2", "No live gameplay test"):
                self.assertIn(expected, text)
            self.assertNotIn("private-", text + output.getvalue() + report.with_name("index.html").read_text(
                encoding="utf-8"))

    def test_archive_rejects_bad_states_and_reports_open_coasters(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            data = self.archive_park()
            park = data["park"]
            park["player_data"].update(money=-1, num_in_app_purchases=2)
            park["buildings_data"]["one"]["state"] = -1
            park["map_data"]["Cells"] *= 2
            park["coasters_data"] = [{"id": "wood", "ownerCell": {"cellX": 2, "cellY": 3},
                                      "previous_excitement_rating": 4.25,
                                      "RailsList": [{"railRef": 1, "prevRailRef": 1, "nextRailRef": 2}]}]
            (folder / "park-test.json").write_text(json.dumps(data))
            (folder / "park-private.json").write_text("invalid-private-data")
            rows = {label: (state, detail) for state, label, detail in debug.archive_rows(folder)}
            for label in ("Park archive", "Saved balances", "Progress and object states", "Water layouts"):
                self.assertEqual(rows[label][0], "fail")
            self.assertEqual(rows["Coaster links"][0], "warn")
            self.assertIn("0/1 saved coaster", rows["Coaster links"][1])
            self.assertEqual(rows["In-app purchases"][0], "warn")
            self.assertIn("4.25", rows["Saved ratings"][1])
            self.assertNotIn("private", str(rows))
            park["coasters_data"][0]["RailsList"][0]["nextRailRef"] = 1
            self.assertEqual(debug.archive_sample(json.dumps(data).encode())["closed_loops"], 1)

    def test_archive_missing_data_is_not_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self.assertEqual(debug.archive_rows(folder)[0][0], "fail")
            data = self.archive_park()
            del data["park"]["player_data"]["num_in_app_purchases"]
            data["park"]["map_data"].clear()
            del data["park"]["park_info"]["joy_points"]
            (folder / "park-test.json").write_text(json.dumps(data))
            rows = {label: state for state, label, _ in debug.archive_rows(folder)}
            for label in ("Water layouts", "In-app purchases", "Coaster links", "Saved ratings"):
                self.assertEqual(rows[label], "skip")

    def test_archive_rejects_conflicting_options(self):
        for flags in (["--serial", "unused"], ["--capture"], ["--samples", "2"], ["--baseline", "x"],
                      ["--snapshot", "x"], ["--expected-credit", "10"], ["--apk", "x"]):
            with self.subTest(flags=flags), patch("sys.stderr", io.StringIO()), \
                 patch("sys.argv", ["debug.py", "--archive", "unused", *flags]), \
                 self.assertRaises(SystemExit) as result:
                debug.main()
            self.assertEqual(result.exception.code, 2)

    def test_active_audio_tracks_use_client_pid(self):
        track = (" 61    yes    5145/  10234     129      21 A  0x000 00000001 00000003  "
                 "44100  3   e  2   -39    -6    -6")
        another = " 60 yes 5145/10234 121 20 A 0x001 00000001 00000003 44100 3 1 0"
        unrelated = [track.replace("5145/", "15145/"), track.replace("5145/  10234", "77/  5145"),
                     track.replace("yes", "no"), track.replace("21 A", "21 S"),
                     "Permission Denial", "5145/ 10234 44100"]
        self.assertEqual(debug.guest_audio("\n".join(unrelated), "5145")[0], "skip")
        status, _, summary = debug.guest_audio("\n".join([track, another, track] + unrelated), "5145")
        self.assertEqual(status, "pass")
        self.assertIn("tracks 2", summary)
        self.assertIn("44,100 Hz", summary)
        self.assertNotIn("10234", summary)

    def test_startup_timings_separate_work_from_elapsed_and_ignore_old_pids(self):
        prefix = "12-23 22:03:20.506 5145 5146 I ParkLocal: Startup "
        restart = "12-23 22:05:00.000 812 810 I am_proc_start: [0,5145,10234,dev.armbat:guest,activity,x]"
        log = "\n".join([prefix + "recovery 777 ms", restart, prefix + "progress 5 ms",
                         prefix + "listener 8 ms", prefix + "textures 1500 ms", prefix + "firstPush 27000 ms",
                         prefix + "firstPush 29000 ms", prefix + "audio -5 ms",
                         prefix + "private 2 ms", prefix + "audio 6 ms private",
                         prefix.replace("5145", "1234") + "audio 3 ms"])
        rows = debug.guest_log_rows(log, "5145")
        self.assertEqual(rows[2:], [("pass", "Startup work", "progress 5 ms"),
                                    ("pass", "Elapsed since server start",
                                     "listener 8 ms, textures 1,500 ms, firstPush 27,000 ms")])
        self.assertEqual(len(debug.guest_log_rows(log + "\n" + restart, "5145")), 2)

    def test_guest_image_errors_ignore_other_sessions_and_color_warnings(self):
        prefix = "12-23 22:03:20.506 5145 5163 E Guest: libpng "
        log = prefix + "warning: iCCP: known incorrect sRGB profile"
        self.assertEqual(len(debug.guest_log_rows(log, "5145")), 2)
        log += "\n" + prefix + "error: bad adaptive filter value private.png"
        rows = debug.guest_log_rows(log, "5145")
        self.assertEqual(rows[-1][:2], ("warn", "Guest image decoding"))
        self.assertNotIn("private.png", str(rows))
        self.assertEqual(len(debug.guest_log_rows(log, "514")), 2)
        restart = "12-23 22:03:25.005 812 810 I am_proc_start: [0,5145,12345,dev.armbat:guest]"
        self.assertEqual(len(debug.guest_log_rows(log + "\n" + restart, "5145")), 2)

    def test_music_events_are_scoped_and_ordered(self):
        start = "12-23 22:03:20.506  5145  5145 I ParkMusic: Playing local park music"
        error = "12-23 22:03:20.501  5145  5146 W ParkMusic: Music playback error 1/-21"
        self.assertEqual(debug.guest_log_rows(start, "514")[0][0], "skip")
        self.assertEqual(debug.guest_log_rows(start.replace("5145  5145", "9000  5145"), "5145")[0][0], "skip")
        self.assertEqual(debug.guest_log_rows(error + "\n" + start, "5145")[0][0], "pass")
        self.assertEqual(debug.guest_log_rows(start + "\n" + error, "5145")[0][0], "warn")
        self.assertEqual(debug.guest_log_rows("Permission denied", "5145")[1][0], "skip")

    def test_guest_network_warning_omits_address_and_skips_old_processes(self):
        log = "12-23 22:48:02.005 5145 5163 E GrowMobileSDK: UnknownHostException private.example"
        rows = debug.guest_log_rows(log, "5145")
        self.assertEqual(rows[-1][:2], ("warn", "Legacy SDK"))
        self.assertNotIn("private.example", str(rows))
        self.assertEqual(len(debug.guest_log_rows(log, "514")), 2)
        start = "12-23 22:48:12.006 812 810 I am_proc_start: [0,5145,10234,dev.armbat:guest,activity,x]"
        self.assertEqual(len(debug.guest_log_rows(log + "\n" + start, "5145")), 2)

    def test_guest_anr_needs_full_package_and_target_pid(self):
        event = "12-23 22:04:20.507  812  915 I am_anr  : [0,5145,dev.armbat:guest,0,private details]"
        start = "12-23 22:05:00.000  812  810 I am_proc_start: [0,5145,10234,dev.armbat:guest,activity,x]"
        manager = "12-23 22:04:20.506  812  915 E ActivityManager: "
        title = manager + "ANR in dev.armbat:guest (dev.armbat/.GuestActivity)\n"
        target = manager + "PID: 5145"
        for log in (event, title + target, start + "\n" + event):
            status, _, summary = debug.guest_log_rows(log, "5145")[1]
            self.assertEqual(status, "warn")
            self.assertNotIn("private details", summary)
        for log in (event.replace("5145", "15145"), event.replace(":guest", ":guest2"),
                    title.replace(":guest", "") + target, title + target + "0",
                    title + target.replace("915", "1000"), event + "\n" + start,
                    "mCurrentFocus=Window{6bdfe9d u0 Application Not Responding: dev.armbat}"):
            self.assertNotEqual(debug.guest_log_rows(log, "5145")[1][0], "warn")

    def test_guest_graphics_warnings_are_private_and_scoped_to_the_active_guest(self):
        bad = "12-23 22:03:20.506 5145 5146 E GFXSTREAM: private path [index >= CODEC_MAX_VERTEX_ATTRIBUTES]"
        start = "12-23 22:05:00.000 812 810 I am_proc_start: [0,5145,10234,dev.armbat:guest,activity,x]"
        log = "\n".join([bad, start, bad.replace("5145", "15145"), bad.replace("index", "res"),
                         bad, bad.replace("index", "indx")])
        rows = debug.guest_log_rows(log, "5145")
        self.assertEqual(rows[-1][:2], ("warn", "Guest graphics"))
        self.assertIn("2 invalid", rows[-1][2])
        self.assertNotIn("private", str(rows))
        self.assertEqual(len(debug.guest_log_rows(log + "\n" + start, "5145")), 2)

    def test_guest_sample_skips_unavailable_and_restarted_processes(self):
        shell = Mock()
        self.assertEqual(debug.guest_checks(shell, "5145 7123")[0][0], "skip")
        shell.assert_not_called()
        shell.side_effect = [OSError(), subprocess.TimeoutExpired("logcat", 10), "5145"]
        self.assertEqual([row[0] for row in debug.guest_checks(shell, "5145")], ["skip"] * 3)
        self.assertEqual(shell.call_args_list[0].args, ("dumpsys media.audio_flinger",))
        self.assertIn("logcat -d", shell.call_args_list[1].args[0])
        self.assertEqual(shell.call_args_list[2].args, ("pidof dev.armbat:guest",))
        shell.side_effect = ["", "12-23 22:03:20.506 5145 5145 I ParkMusic: Playing local park music", "7950"]
        self.assertEqual([row[0] for row in debug.guest_checks(shell, "5145")], ["skip"])

    def test_device_reports_audio_only_for_ready_game(self):
        args = SimpleNamespace(serial="emulator-1234", adb="unused", armbat=True, capture=False)
        park = {"park_info": {}, "buildings_data": [], "player_data": {
            "level": 1, "xp_points": 0, "money": 10, "gameplay_time": 3}}
        identity = {"package": debug.PACKAGE, "ready": True}

        def export(adb, serial, check):
            check(identity)
            return json.dumps({"format": 1, "park": park}).encode()

        def fake_adb(command, **options):
            cmd = command[-1]
            if cmd.startswith("getprop"):
                return b"17\n37\nx86_64,arm64-v8a"
            if cmd.startswith("settings get"):
                return b"1\n0\n0"
            if cmd.startswith("logcat -d -v"):
                return b"12-23 22:03:20.506 5145 5145 I ParkMusic: Playing local park music"
            return {"get-state": b"device", "ip route show table all": b"local ::1 dev lo",
                    "pidof dev.park.localtest || true": b"", "pidof dev.armbat:guest": b"5145",
                    "dumpsys media.audio_flinger": b"61 yes 5145/ 10234 129 21 A 0x000 01 03 44100 3",
                    "logcat -b crash -d": b""}[cmd]

        with patch("subprocess.check_output", side_effect=fake_adb) as adb, \
             patch("backup.export", side_effect=export):
            rows, _, _ = debug.inspect_device(args, None, 1, None)
            checks = {label: status for status, label, _ in rows}
            self.assertEqual(checks["Guest audio tracks"], "pass")
            self.assertEqual(checks["Park music"], "pass")
            identity["package"] = "dev.park.localtest"
            adb.reset_mock()
            rows, _, _ = debug.inspect_device(args, None, 1, None)
            self.assertIn(("skip", "Guest diagnostics"), [row[:2] for row in rows])
            self.assertFalse(any("media.audio_flinger" in call.args[0][-1] for call in adb.call_args_list))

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

    def test_camera_turn_keeps_queue_layout(self):
        def layout(key, x=3):
            return debug.summarize_park({
                "player_data": {"level": 1, "xp_points": 0, "money": 0, "gameplay_time": 0},
                "park_info": {}, "buildings_data": [{"id": key, "ownerCell": {"cellX": x, "cellY": 4}}],
            })["layout"]
        self.assertEqual(layout("queue_line_1_5"), layout("queue_line_1_10"))
        self.assertNotEqual(layout("queue_line_1_5"), layout("queue_line_2_5"))
        self.assertNotEqual(layout("queue_line_1_5"), layout("queue_line_1_5", 5))
        self.assertNotEqual(layout("road_1_5"), layout("road_1_10"))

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

    def test_native_signal_without_tombstone(self):
        log = ("F libc : Fatal signal 6 (SIGABRT), code -1 (SI_QUEUE) in tid 33 "
               "(GLThread 82), pid 32 (ev.armbat:guest)\n")
        result = debug.crash_check(log, armbat=True)
        self.assertEqual(result[0], "warn")
        self.assertIn("Graphics thread", result[2])
        self.assertNotIn("82", result[2])
        self.assertEqual(debug.crash_check(log)[0], "pass")
        other = log.replace("ev.armbat:guest", "other.armbat:guest")
        self.assertEqual(debug.crash_check(other, armbat=True)[0], "pass")
        direct = log.replace("ev.armbat:guest", debug.PACKAGE).replace("GLThread 82", "worker")
        self.assertEqual(debug.crash_check(direct)[0], "warn")
        self.assertEqual(debug.crash_check(direct, armbat=True)[0], "pass")
        self.assertIn("texture", debug.crash_check(
            log + ">>> dev.armbat:guest <<<\nbad adaptive filter value", armbat=True)[2])

    def test_response_dialog_belongs_to_the_selected_host(self):
        focus = "mCurrentFocus=Window{123 u0 Application Not Responding: %s}"
        self.assertTrue(debug.response_dialog(focus % "dev.armbat", True))
        self.assertTrue(debug.response_dialog(focus % "dev.armbat:guest", True))
        self.assertTrue(debug.response_dialog(focus % debug.PACKAGE))
        self.assertFalse(debug.response_dialog(focus % "dev.armbat"))
        self.assertFalse(debug.response_dialog(focus % "dev.armbat.other", True))
        self.assertFalse(debug.response_dialog(focus.replace("Current", "Last") % debug.PACKAGE))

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
