"""Synthetic snapshots only. No game, device or network required."""
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import backup
import level_fixture


class LevelFixtureTests(unittest.TestCase):
    def setUp(self):
        self.snapshot = {"format": 1, "created": "unchanged", "park": {
            "park_info": {"park_id": "1", "encoded_park_name": "example", "park_name": "Café"},
            "player_data": {"level": 2, "xp_points": 120, "money": 456, "premium": 78,
                            "gameplay_time": 90, "rewarded_challenges_list": [1, 2]},
            "map_data": {"Cells": [{"x": 3, "y": 5, "wtr": True}]}, "buildings_data": [],
            "coasters_data": [], "crates": [], "park_sync_timestamp": 42}}
        self.data = json.dumps(self.snapshot).encode()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        self.source = root / "example.json"
        self.source.write_bytes(self.data)
        self.folder = root / "build" / "fixtures"
        self.enterContext(patch.object(level_fixture, "FOLDER", self.folder))

    def test_exact_level_boundaries_change_only_two_player_fields(self):
        for gate, xp in ((4, 249), (8, 949), (61, 25329), (84, 44649)):
            with self.subTest(gate=gate):
                result = level_fixture.fixture(self.data, gate)
                backup._restore_park(result)
                expected = json.loads(self.data)
                expected["park"]["player_data"].update(level=gate - 1, xp_points=xp)
                self.assertEqual(json.loads(result), expected)

    def test_cli_creates_unique_private_copies_without_device_access(self):
        with patch("sys.argv", ["level_fixture.py", str(self.source), "--next-level", "8"]), \
             patch("sys.stdout", io.StringIO()) as out, patch("backup._forward") as device, \
             patch("backup.HTTPSConnection") as network:
            level_fixture.main()
            first = Path(out.getvalue().strip())
            self.assertEqual(first.parent, self.folder)
            self.assertTrue(first.name.startswith("test-only-level-8-"))
            saved = first.read_bytes()
            second = level_fixture.create(self.source, 8)
            self.assertNotEqual(first, second)
            self.assertEqual(set(self.folder.iterdir()), {first, second})
            self.assertEqual(first.read_bytes(), saved)
            self.assertEqual(second.read_bytes(), saved)
            self.assertEqual(self.source.read_bytes(), self.data)
            device.assert_not_called()
            network.assert_not_called()

    def test_rejects_invalid_input_before_output(self):
        for gate in (3, 85, 8.0, True, "8"):
            with self.assertRaises(ValueError):
                level_fixture.create(self.source, gate)
        self.snapshot["park"]["player_data"]["xp_points"] = True
        for data in (b"invalid", b"{}", json.dumps(self.snapshot).encode()):
            self.source.write_bytes(data)
            with self.assertRaises(ValueError):
                level_fixture.create(self.source, 8)
        self.assertFalse(self.folder.exists())

    def test_failed_write_leaves_other_files_untouched(self):
        existing = level_fixture.create(self.source, 8)
        with patch("level_fixture.os.fsync", side_effect=OSError("disk full")), self.assertRaises(OSError):
            level_fixture.create(self.source, 8)
        self.assertEqual(list(self.folder.iterdir()), [existing])
        self.assertEqual(self.source.read_bytes(), self.data)
