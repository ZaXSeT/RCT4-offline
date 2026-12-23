import io
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import backup


class BackupTests(unittest.TestCase):
    @staticmethod
    def sample():
        return {"format": 1, "park": {
            "park_info": {"park_id": "1", "encoded_park_name": "A+B/==", "park_name": "Taman & Café"},
            "player_data": {"level": 3, "xp_points": 108, "money": 95270, "premium": 1000,
                            "gameplay_time": 10, "daily_rewards_last_timestamp": 42},
            "map_data": {}, "buildings_data": [{"id": "road_1_0", "ownerCell": {"cellX": 2, "cellY": 1}}],
            "coasters_data": [], "crates": [], "sync_timestamp": 71, "park_sync_timestamp": 55,
        }}

    def test_prepare_restore_cli(self):
        with TemporaryDirectory() as temp, patch("backup.FOLDER", Path(temp) / "backups"), \
             patch("backup._forward") as forward, patch("backup.HTTPSConnection") as remote:
            data = json.dumps(self.sample()).encode()
            source = Path(temp) / "input.json"
            source.write_bytes(data)
            with patch("sys.argv", ["backup.py", "prepare-restore", str(source)]), \
                 patch("sys.stdout", io.StringIO()) as output:
                backup.main()
            folder = Path(output.getvalue().strip())
            self.assertEqual(folder.parent, backup.FOLDER)
            self.assertEqual({f.name for f in folder.iterdir()}, {"rct4m_park_1.json", "rct4m_state_1.txt"})
            park = self.sample()["park"]
            player = park.pop("player_data")
            del park["sync_timestamp"]
            self.assertEqual(json.loads((folder / "rct4m_park_1.json").read_bytes()), park)
            self.assertEqual(json.loads((folder / "rct4m_state_1.txt").read_bytes()), player)
            self.assertEqual(source.read_bytes(), data)
            self.assertNotEqual(backup.prepare_restore(data), folder)
            forward.assert_not_called()
            remote.assert_not_called()

    def test_prepare_restore_rejects_invalid_before_creation(self):
        source = self.sample()
        source["park"]["park_info"]["park_id"] = "2"
        with TemporaryDirectory() as temp, patch("backup.FOLDER", Path(temp) / "backups"):
            for bad in (b"{}", b"invalid", json.dumps(source).encode()):
                with self.assertRaises(ValueError):
                    backup.prepare_restore(bad)
            self.assertFalse(backup.FOLDER.exists())

    def test_prepare_restore_never_reuses_folder(self):
        data = json.dumps(self.sample()).encode()
        with TemporaryDirectory() as temp, patch("backup.FOLDER", Path(temp)), \
             patch("backup.uuid4", return_value="fixed"):
            existing = backup.FOLDER / "restore-fixed"
            existing.mkdir()
            previous = existing / "rct4m_state_1.txt"
            previous.write_bytes(b"previous")
            with self.assertRaises(FileExistsError):
                backup.prepare_restore(data)
            self.assertEqual(previous.read_bytes(), b"previous")
            self.assertEqual(list(existing.iterdir()), [previous])

    def test_prepare_restore_cleans_incomplete_pair(self):
        with TemporaryDirectory() as temp, patch("backup.FOLDER", Path(temp)), \
             patch("backup.os.fsync", side_effect=[None, OSError("disk full")]):
            with self.assertRaises(OSError):
                backup.prepare_restore(json.dumps(self.sample()).encode())
            self.assertEqual(list(backup.FOLDER.iterdir()), [])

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
