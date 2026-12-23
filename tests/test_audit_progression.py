"""Synthetic data only. No external game, credentials or emulator required."""
import json
from pathlib import Path
import tempfile
import unittest
from xml.etree import ElementTree as ET

import audit_progression as audit
import debug


class ProgressionTests(unittest.TestCase):
    def test_challenge_level_and_catalog_are_independent(self):
        challenges = [
            {"id": 1, "minLevel": 3, "shop_config": {
                "all": {"mode": "hide", "buildings_list": ["unused"]},
                "a": {"mode": "show", "buildings_list": ["ride"]}},
             "goals": [{"build": {"ride": 1}}]},
            {"id": 2, "minLevel": 84, "shop_config": {
                "b": {"mode": "show", "buildings_list": ["missing"]}},
             "goals": [{"build": {"missing": 1, "other": 2}}]},
        ]
        early = audit.scenario_checks(challenges, {"ride": {}}, 60)
        self.assertEqual(early["gates_above_table"], 1)
        late = audit.scenario_checks(challenges, {"ride": {}}, 84)
        self.assertEqual(late["gates_above_table"], 0)
        self.assertEqual(late["scenario_ids_with_missing_build_targets"], [2])
        self.assertEqual(late["scenario_ids_with_targets_outside_filter"], [2])
        self.assertEqual(late["filter_ids_missing_from_catalog"], 1)

    def test_preferences_reader_ignores_player_info(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "example.xml"
            root = ET.Element("map")
            ET.SubElement(root, "string", name="player_data").text = "private"
            ET.ElementTree(root).write(f)
            with self.assertRaises(ValueError):
                audit.read_config(f)
            ET.SubElement(root, "string", name="UserConfigDataKey").text = '{"buildings_list":{"a":1}}'
            ET.SubElement(root, "string", name="LDH_challenges_config").text = '{"data":[3]}'
            ET.ElementTree(root).write(f)
            self.assertEqual(audit.read_config(f), ({"buildings_list": {"a": 1}}, [3]))


class ArchiveTests(unittest.TestCase):
    def test_archive_marks_incomplete_data_and_keeps_names_private(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path / "unrelated.json").write_text("invalid")
            self.assertEqual(debug.archive_rows(path)[0][0], "fail")
            (path / "park-private.json").write_text("{")
            park = {"player_data": {"level": 1, "xp_points": 0, "money": 15, "premium": 2,
                                    "gameplay_time": 9, "num_in_app_purchases": 1},
                    "park_info": {"encoded_park_name": "secret"},
                    "buildings_data": [{"ownerCell": {"cellX": 0, "cellY": 0}, "id": "example"}],
                    "coasters_data": [], "crates": [], "map_data": {"Cells": []}}
            out = path / "park-example.json"
            out.write_text(json.dumps({"format": 1, "park": park}))
            rows = debug.archive_rows(path)
            self.assertIn("1/2", rows[0][2])
            self.assertEqual(rows[0][0], "fail")
            self.assertNotIn("secret", str(rows))
            self.assertNotIn("private", str(rows))
            self.assertIn(("warn", "In-app purchases"), [r[:2] for r in rows])
            park["map_data"]["Cells"] = [{"wtr": True, "x": 2, "y": 1}] * 2
            park["player_data"]["money"] = -2
            out.write_text(json.dumps({"format": 1, "park": park}))
            failures = [name for status, name, _ in debug.archive_rows(path) if status == "fail"]
            self.assertIn("Water layouts", failures)
            self.assertIn("Saved balances", failures)
