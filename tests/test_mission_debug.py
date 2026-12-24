from contextlib import contextmanager, redirect_stderr, redirect_stdout
from io import StringIO
import json
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import mission_debug as tool


class MissionDebugTests(unittest.TestCase):
    def test_texture_sizes_work_with_guest_closed_and_reject_unreadable_output(self):
        for raw, expected in [(b"302\n15\n", 0), (b"302\r\n0\r\n", 1),
                              (b"", 1), (b"private-path\n", 1)]:
            with patch.object(tool.subprocess, "check_output", return_value=raw) as shell, \
                    patch.object(tool, "inspect_preview") as inspect, \
                    redirect_stdout(StringIO()) as output, redirect_stderr(StringIO()) as errors:
                self.assertEqual(tool.main(["--serial", "test", "--textures-only"]), expected)
                inspect.assert_not_called()
                self.assertIn("-printf", shell.call_args.args[0][-1])
                self.assertNotIn("private-path", output.getvalue() + errors.getvalue())

    def test_texture_sizes_never_skip_an_expected_mission_check(self):
        with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
            tool.main(["--serial", "test", "--textures-only", "--expect-completed", "none"])

    def setUp(self):
        self.health = {"ready": True, "service": "park-local", "package": "com.atari.mobile.rct4m"}
        self.select([7, 0])
        self.completed = {"status": "OK", "completedChallenges": [{"challengeId": 7, "rating": 2}]}
        self.calls = []
        self.tokens = []
        self.closed = False

    def select(self, ids):
        self.missions = [{"id": key, "minLevel": 8 + key, "description": "PRIVATE"} for key in ids]
        self.maps = [{"challengeId": key, "state": {"parkState": "PRIVATE"}} for key in reversed(ids)]
        self.config = {"status": "OK", "challengesConfig": {"data": self.missions},
                       "challengeMapsConfig": {"data": self.maps}}

    def call(self, path):
        if path == "/health":
            self.calls.append("health")
            return self.health
        target = urlsplit(path)
        self.assertEqual(target.path, "/")
        fields = parse_qs(target.query, strict_parsing=True)
        self.assertEqual(set(fields), {"module", "requestId"})
        module, = fields["module"]
        token, = fields["requestId"]
        self.tokens.append(token)
        self.calls.append(module)
        if module == "v2Checksums":
            return self.config
        self.assertEqual(module, "GetCompletedChallenges")
        return {"requestId": token, **self.completed}

    @contextmanager
    def forward(self, adb, serial):
        self.assertEqual((adb, serial), ("test-adb", "PRIVATE"))
        try:
            yield None, self.call
        finally:
            self.closed = True

    def run_cli(self, *extra, status=0):
        out = StringIO()
        self.closed = False
        with patch.object(tool.backup, "_forward", self.forward), redirect_stdout(out), redirect_stderr(out):
            result = tool.main(["--serial", "PRIVATE", "--adb", "test-adb", *extra])
        self.assertTrue(self.closed)
        self.assertNotIn("PRIVATE", out.getvalue())
        for token in self.tokens:
            self.assertNotIn(token, out.getvalue())
        self.assertEqual(result, status, out.getvalue())
        return out.getvalue()

    def test_noncontiguous_ids_reordered_maps_and_only_read_requests(self):
        result = self.run_cli("--expect-count", "2", "--expect-completed", "7:2")
        self.assertEqual(self.calls, ["health", "v2Checksums", "GetCompletedChallenges"])
        self.assertEqual(len(set(self.tokens)), 2)
        self.assertIn("0 at level 8, 7 at level 15", result)
        self.assertIn("Map IDs (2) 0, 7", result)
        self.assertIn("Completed IDs and stars 7:2", result)

    def test_all_fifty_and_historical_ratings(self):
        self.completed["completedChallenges"].append({"challengeId": 49, "rating": 3})
        self.assertIn("outside the current selection 49", self.run_cli("--expect-completed", "49,7:2"))
        self.select(range(50))
        self.missions[-1]["minLevel"] = 84
        self.assertIn("49 at level 84", self.run_cli("--expect-count", "50"))

    def test_rejects_goals_that_pass_before_building(self):
        def layout(rides, value=100, coasters=()):
            return {"parkState": json.dumps({
                "buildings_data": [{"id": ride} for ride in (*rides, "tree")],
                "coasters_data": list(coasters), "park_info": {"park_value": str(value)}})}

        self.assertIn("at the start not checked", self.run_cli())
        items = {"spinner": {"type": "attraction", "excitement_rate": 6},
                 "cars": {"type": "attraction", "excitement_rate": 4.5}, "tree": {"type": "decoration"}}
        self.config["config"] = {"checksum": "PRIVATE", "data": {"buildings_list": items}}
        rows = {row["challengeId"]: row for row in self.maps}
        self.missions[0]["goals"] = [{"exRating": 4.2}, {"exRating": 5.2}]
        self.missions[1]["goals"] = [{"parkValue": 130}, {"build": {"cars": 1}}, {"coastersLength": 1}]
        rows[7]["state"], rows[0]["state"] = layout(["spinner", "cars"]), layout(["cars"])
        self.assertIn("at the start 7", self.run_cli(status=1))
        items["spinner"]["excitement_rate"] = 3.5
        self.assertIn("at the start none", self.run_cli())
        items["spinner"]["excitement_rate"] = 6
        rows[7]["state"] = layout(["spinner", "cars"], coasters=[{}])
        self.assertIn("at the start none", self.run_cli())
        rows[0]["state"] = layout([], value=130)
        self.assertIn("at the start 0", self.run_cli(status=1))
        rows[0]["state"] = {"parkState": "PRIVATE"}
        self.assertIn("Unreadable goals", self.run_cli(status=1))

    def test_empty_history_and_single_mission(self):
        self.select([0])
        self.completed["completedChallenges"] = []
        self.run_cli("--expect-count", "1", "--expect-completed", "none")
        self.assertIn("Missing completions 0", self.run_cli("--expect-completed", "0", status=1))

    def test_prize_check_uses_live_credit_and_sanitizes_invalid_files(self):
        self.health["offlineCoins"] = 18
        self.completed["completedChallenges"][0]["rating"] = 3
        args = ["--reward-saves", "before", "paid", "reopened", "--return-credit", "26"]
        with patch("level_fixture.read_export", side_effect=[b"a", b"b", b"c"]), \
                patch("mission_reward.verify", return_value=7) as verify:
            self.assertIn("18 offline coins", self.run_cli(*args))
            verify.assert_called_once_with([b"a", b"b", b"c"], {m["id"]: m for m in self.missions},
                                           {7: 3}, 26, 18)
        with patch("level_fixture.read_export", side_effect=ValueError("PRIVATE")):
            self.assertIn("FAIL", self.run_cli(*args, status=1))

    def test_reward_options_require_live_history(self):
        for args in (["--return-credit", "2"], ["--textures-only", "--reward-saves", "a", "b", "c"]):
            with redirect_stderr(StringIO()), self.assertRaises(SystemExit):
                tool.main(["--serial", "test", *args])

    def test_empty_arrays_and_count_mismatch(self):
        self.run_cli("--expect-count", "3", status=1)
        self.select([])
        self.run_cli(status=1)

    def test_report_both_missing_pairs(self):
        self.maps[0]["challengeId"] = 43
        output = self.run_cli(status=1)
        self.assertIn("Missions without maps 0", output)
        self.assertIn("Maps without missions 43", output)

    def test_exact_expected_set_and_stars(self):
        self.run_cli("--expect-completed", "7")
        self.assertIn("Unexpected completions 7", self.run_cli("--expect-completed", "none", status=1))
        self.assertIn("Unexpected ratings 7", self.run_cli("--expect-completed", "7:3", status=1))

    def test_reject_wrong_server_before_reading_config(self):
        self.health["package"] = "PRIVATE"
        self.run_cli(status=1)
        self.assertEqual(self.calls, ["health"])

    def test_reject_standard_envelope(self):
        self.config["challengesConfig"]["data"] = {"data": self.missions}
        self.assertIn("flat mission", self.run_cli(status=1))
        self.assertEqual(self.calls, ["health", "v2Checksums"])

    def test_reject_unmatched_history_and_errors(self):
        for field, value in [("requestId", None), ("requestId", "PRIVATE"), ("status", "PRIVATE"),
                             ("completedChallenges", None)]:
            with self.subTest(field=field), patch.dict(self.completed, {field: value}):
                self.run_cli(status=1)
        self.config["requestId"] = "PRIVATE"
        self.run_cli(status=1)

    def test_reject_untrusted_fields(self):
        history = self.completed["completedChallenges"][0]
        for row, key, wrong in [(self.missions[0], "id", [True, -1, 50, "PRIVATE", 0]),
                                (self.missions[0], "minLevel", [0, False, 85, 4.5]),
                                (self.maps[0], "challengeId", [None, 7, False]),
                                (self.maps[0], "state", [{}, None, {"parkState": ""}]),
                                (history, "challengeId", [False, 50]),
                                (history, "rating", [True, 4, 0, 1.9, "PRIVATE"])]:
            for value in wrong:
                with self.subTest(key=key, value=value), patch.dict(row, {key: value}):
                    self.run_cli(status=1)
        self.completed["completedChallenges"].append(dict(history))
        self.run_cli(status=1)

    def test_reject_bad_expectations_before_adb(self):
        with patch.object(tool.backup, "_forward") as forward, redirect_stderr(StringIO()):
            for value in ("", "7,7", "50", "-1", "0:0", "1:4", "0:2,", "none,7"):
                with self.subTest(value=value), self.assertRaises(SystemExit):
                    tool.main(["--serial", "test", "--expect-completed", value])
            for count in ("0", "51"):
                with self.assertRaises(SystemExit):
                    tool.main(["--serial", "test", "--expect-count", count])
            forward.assert_not_called()

    def test_do_not_print_transport_failures(self):
        with patch.object(self, "call", side_effect=RuntimeError("PRIVATE")):
            self.assertIn("Could not read", self.run_cli(status=1))
