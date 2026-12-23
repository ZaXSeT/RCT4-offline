import io
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import backup


class BackupTests(unittest.TestCase):
    def test_export_reads_only_and_preserves_old_files(self):
        park = {"park_info": {"park_name": "Taman"}, "player_data": {}, "buildings_data": []}
        responses = [b'{"service":"park-local"}',
                     json.dumps({"status": "OK", "data": json.dumps(park)}).encode()]
        with patch("subprocess.check_output", side_effect=["31500", ""]) as adb, \
             patch("backup.request", side_effect=responses) as send:
            data = backup.export("adb", "emulator-1234")
        self.assertEqual(park, json.loads(data)["park"])
        self.assertEqual([c.args[1:3] for c in send.call_args_list],
                         [("GET", "/health"), ("GET", "/?module=v3PullState")])
        self.assertEqual(adb.call_args.args[0][-2:], ["--remove", "tcp:31500"])
        self.assertTrue(all(c.kwargs["stdin"] == subprocess.DEVNULL for c in adb.call_args_list))
        with TemporaryDirectory() as temp, patch("backup.FOLDER", Path(temp)), \
             patch("sys.stdout", io.StringIO()):
            backup.save(data)
            backup.save(data)
            with self.assertRaises(ValueError):
                backup.save(b'{"format":1}')
            self.assertEqual(len(list(Path(temp).glob("*.json"))), 2)

    def test_wrong_service_removes_forward(self):
        with patch("subprocess.check_output", side_effect=["31500", ""]) as adb, \
             patch("backup.request", return_value=b'{}'), self.assertRaises(RuntimeError):
            backup.export("adb", "emulator-1234")
        self.assertEqual(adb.call_args.args[0][-2:], ["--remove", "tcp:31500"])
