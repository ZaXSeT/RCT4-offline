"""Exercise restore safeguards without ADB, network access or player data."""
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs

import backup


def sample(elapsed=0):
    return {
        "player_data": {"gameplay_time": elapsed, "level": 1, "xp_points": 0,
                        "money": 100000, "premium": 1000},
        "park_info": {"encoded_park_name": "UGFyaw=="},
        "map_data": {}, "coasters_data": [], "crates": [],
        "buildings_data": [{"id": "road", "ownerCell": {"cellX": x, "cellY": 0}}
                           for x in range(41)],
    }


def snapshot(park):
    return json.dumps({"format": 1, "park": park}).encode()


class RestoreTests(unittest.TestCase):
    def test_only_starter_timers_may_change_between_probes(self):
        park = sample()
        park["player_data"].update(daily_rewards_last_timestamp=200, free_slots_timestamp=4)
        before = snapshot(park)
        park["player_data"].update(daily_rewards_last_timestamp=400, free_slots_timestamp=10)
        after = snapshot(park)
        self.assertEqual(backup._contents(before, starter=True), backup._contents(after, starter=True))
        self.assertNotEqual(backup._contents(before), backup._contents(after))
        park["player_data"]["money"] += 1
        self.assertNotEqual(backup._contents(before, starter=True),
                            backup._contents(snapshot(park), starter=True))

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        self.enterContext(patch("backup.FOLDER", self.folder))
        self.enterContext(patch("sys.stdout", io.StringIO()))
        self.prompt = self.enterContext(patch("builtins.input", return_value="RESTORE emulator-5554"))
        self.adb = self.enterContext(patch("subprocess.check_output", side_effect=self.shell))
        self.enterContext(patch("backup.request", side_effect=self.respond))
        self.health = {"service": "park-local", "package": backup.PROBE,
                       "ready": True, "hasSave": False}
        self.packages = "package:" + backup.PROBE
        self.qemu = "1"
        self.park = sample()
        self.writes = 0
        self.failure = None

    def shell(self, args, **options):
        commands = {("forward", "tcp:0", "tcp:8192"): "31500",
                    ("forward", "--remove", "tcp:31500"): "",
                    ("shell", "getprop", "ro.kernel.qemu"): self.qemu,
                    ("shell", "pm", "list", "packages", "-u"): self.packages}
        return commands[tuple(args[3:])]

    def respond(self, client, method, path, headers, body=None):
        if method == "GET" and path == "/health":
            return json.dumps(self.health).encode()
        if method == "GET" and path == "/?module=v3PullState":
            return json.dumps({"status": "OK", "data": json.dumps(self.park)}).encode()
        self.assertEqual((method, path), ("POST", "/?module=v3PushState"))
        self.assertEqual(headers["Content-Type"], "application/x-www-form-urlencoded")
        self.writes += 1
        baseline, = self.folder.glob("*.json")
        self.assertEqual(json.loads(baseline.read_bytes())["park"], sample())
        fields = parse_qs(body.decode())
        self.assertEqual(fields["parkId"], ["1"])
        self.assertEqual(fields["restoreTest"], ["1"])
        self.park = json.loads(fields["parkState"][0])
        self.assertEqual(json.loads(fields["playerState"][0]), self.park["player_data"])
        self.health["hasSave"] = True
        if self.failure == "timeout":
            raise TimeoutError()
        if self.failure == "mismatch":
            self.park["player_data"]["money"] += 1
        self.park["sync_timestamp"] = 12345
        return b'{"status":"OK"}'

    def run_restore(self):
        backup.restore_test("adb", "emulator-5554", snapshot(sample(404)))

    def test_one_verified_write(self):
        self.run_restore()
        self.assertEqual(self.writes, 1)
        self.assertEqual(self.park["player_data"]["gameplay_time"], 404)
        self.assertEqual(self.adb.call_args.args[0][-2:], ["--remove", "tcp:31500"])
        with self.assertRaises(RuntimeError):
            self.run_restore()
        self.assertEqual(self.writes, 1)

    def test_verify_only_checks_saved_progress(self):
        self.park["player_data"]["daily_rewards_last_timestamp"] = 200
        data = snapshot(self.park)
        self.health["hasSave"] = True
        self.park["player_data"]["daily_rewards_last_timestamp"] = 300
        backup.restore_test("adb", "emulator-5554", data, verify_only=True)
        self.park["player_data"]["premium"] -= 1
        with self.assertRaises(RuntimeError):
            backup.restore_test("adb", "emulator-5554", data, verify_only=True)
        self.prompt.assert_not_called()
        self.assertEqual(self.writes, 0)

    def test_bad_input_never_connects(self):
        with self.assertRaises(ValueError):
            backup.restore_test("adb", "phone", snapshot(sample()))
        malformed = sample()
        malformed["buildings_data"] = [{}]
        for data in (b"[]", b'{"format":true}', snapshot(malformed), snapshot({})):
            with self.assertRaises(ValueError):
                backup.restore_test("adb", "emulator-5554", data)
        with patch("backup.LIMIT", len(snapshot(sample(404))) + 1), self.assertRaises(ValueError):
            self.run_restore()
        self.adb.assert_not_called()

    def test_untrusted_or_populated_target(self):
        for key, value in (("qemu", "0"), ("packages", self.packages + "\npackage:com.atari.mobile.rct4m"),
                           ("packages", ""), ("park", sample(1))):
            with patch.object(self, key, value), self.assertRaises(RuntimeError):
                self.run_restore()
        for change in ({"package": "com.atari.mobile.rct4m"}, {"ready": False},
                       {"hasSave": True}, {"hasSave": None}):
            with patch.dict(self.health, change), self.assertRaises(RuntimeError):
                self.run_restore()
        self.prompt.assert_not_called()
        self.assertEqual(self.writes, 0)

    def test_cancel_and_target_change(self):
        self.prompt.return_value = "yes"
        with self.assertRaises(RuntimeError):
            self.run_restore()
        self.prompt.side_effect = lambda _: self.health.update(hasSave=True) or "RESTORE emulator-5554"
        with self.assertRaises(RuntimeError):
            self.run_restore()
        self.assertEqual(self.writes, 0)
        self.assertEqual(self.adb.call_args.args[0][-2:], ["--remove", "tcp:31500"])

    def test_backup_failure(self):
        with patch("backup.save", side_effect=OSError()), self.assertRaises(OSError):
            self.run_restore()
        self.prompt.assert_not_called()
        self.assertEqual(self.writes, 0)

    def test_ambiguous_response_never_retries(self):
        self.failure = "timeout"
        with self.assertRaisesRegex(RuntimeError, "unverified"):
            self.run_restore()
        self.assertEqual(self.writes, 1)

    def test_mismatch_never_overwrites(self):
        self.failure = "mismatch"
        with self.assertRaisesRegex(RuntimeError, "unverified"):
            self.run_restore()
        self.assertEqual(self.writes, 1)
