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
        for gate, xp in ((4, 249), (8, 949), (60, 24609), (61, 25329), (83, 43699), (84, 44649)):
            with self.subTest(gate=gate):
                result = level_fixture.fixture(self.data, gate)
                backup._restore_park(result)
                expected = json.loads(self.data)
                expected["park"]["player_data"].update(level=gate - 1, xp_points=xp)
                self.assertEqual(json.loads(result), expected)

    def bush_exports(self, gate):
        before = json.loads(level_fixture.fixture(self.data, gate))
        before["park"]["player_data"].update(num_in_app_purchases=0, limited_time_promo_start=0,
                                              limited_time_promo_start_times=[])
        before["park"]["buildings_data"] = [{"id": "bush", "ownerCell": {"cellX": 1, "cellY": 1}}]
        data = json.dumps(before).encode()
        after = json.loads(data)
        player = after["park"]["player_data"]
        player.update(level=gate, xp_points=player["xp_points"] + 5, money=926, premium=93)
        after["park"]["buildings_data"].insert(0, {
            "id": "bush", "ownerCell": {"cellX": 1, "cellY": 2},
            "boughtForCoins": 30, "boughtForPremium": 0, "collectedXp": True})
        return data, after

    def test_one_bush_levels_at_both_sides_of_extension(self):
        for gate in (60, 61, 83, 84):
            with self.subTest(gate=gate):
                before, after = self.bush_exports(gate)
                prepared = level_fixture.fixture(before, gate)
                self.assertEqual(level_fixture.fixture(prepared, gate), prepared)
                message = level_fixture.check_bush(before, json.dumps(after).encode(), gate)
                self.assertIn(f"PASS  Level {gate}", message)

    def test_wrong_level_balance_purchases_and_promos_are_rejected(self):
        before, after = self.bush_exports(84)
        for key, bad in (("level", 83), ("level", 85), ("xp_points", 44650),
                         ("money", 956), ("premium", 92), ("gameplay_time", 89),
                         ("num_in_app_purchases", 1), ("num_in_app_purchases", False),
                         ("limited_time_promo_start", 10), ("limited_time_promo_start_times", [10])):
            with self.subTest(key=key, bad=bad):
                with patch.dict(after["park"]["player_data"], {key: bad}), self.assertRaises(ValueError):
                    level_fixture.check_bush(before, json.dumps(after).encode(), 84)
        with self.assertRaises(ValueError):
            level_fixture.check_bush(before, json.dumps(after).encode(), 83)

    def test_bush_price_and_original_objects_must_match(self):
        before, after = self.bush_exports(61)
        rows = after["park"]["buildings_data"]
        for index, key, bad in ((0, "id", "tree"), (0, "collectedXp", False),
                                (0, "boughtForCoins", 0), (0, "boughtForPremium", 1),
                                (0, "boughtForPremium", False), (1, "id", "tree"),
                                (1, "ownerCell", rows[0]["ownerCell"])):
            with self.subTest(key=key, bad=bad):
                with patch.dict(rows[index], {key: bad}), self.assertRaises(ValueError):
                    level_fixture.check_bush(before, json.dumps(after).encode(), 61)

    def test_cli_comparison_is_read_only_and_rejects_incomplete_export(self):
        before, after = self.bush_exports(60)
        self.source.write_bytes(before)
        target = self.source.with_name("after.json")
        target.write_bytes(json.dumps(after).encode())
        command = ["level_fixture.py", str(self.source), "--next-level", "60", "--after-bush", str(target)]
        with patch("sys.argv", command), patch("sys.stdout", io.StringIO()) as out:
            level_fixture.main()
            self.assertIn("24609 to 24614 XP", out.getvalue())
            self.assertEqual(self.source.read_bytes(), before)
            self.assertEqual(json.loads(target.read_bytes()), after)
            del after["park"]["player_data"]["num_in_app_purchases"]
            target.write_bytes(json.dumps(after).encode())
            with patch("sys.stderr", io.StringIO()), self.assertRaises(SystemExit) as error:
                level_fixture.main()
            self.assertNotEqual(error.exception.code, 0)
        self.assertFalse(self.folder.exists())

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
