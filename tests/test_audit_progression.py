"""Synthetic data only. No external game, credentials or emulator required."""
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, call, patch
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

    def test_coaster_filters_distinguish_required_and_optional_goals(self):
        def scenario(number, offered, goals, mode="show"):
            return {"id": number, "minLevel": 8, "goals": goals, "shop_config": {
                "roller_coasters": {"mode": mode, "buildings_list": offered},
                "attractions": {"mode": "show", "buildings_list": ["ride"]}}}

        challenges = [
            scenario(1, ["missing"], [{"coastersLength": 100}, {"coastersLength": 200}]),
            scenario(2, ["missing"], [{"parkValue": 500}]),
            scenario(3, ["missing", "absent"], [{"parkValue": 500}, {"exRating": 8.5}]),
            scenario(4, ["missing", "wood"], [{"exRating": 8}]),
            scenario(5, [], [{"coastersLength": 500}]),
            scenario(6, ["missing"], [{"exRating": 7}], mode="hide"),
        ]
        result = audit.scenario_checks(challenges, {"ride": {}, "wood": {}}, 84)
        self.assertEqual(result["scenario_ids_without_available_coaster"], [1, 2, 3])
        self.assertEqual(result["scenario_ids_without_required_coaster"], [1, 3])

    def test_build_migration_preserves_quantities_and_scenario_rules(self):
        old = {"id": 19, "minLevel": 44, "timeValues": [100, 80], "tiers": [{"coins": 30}],
               "goals": [{"build": {"frisbees": 1, "bouncy_castle": 2}}],
               "shop_config": {"attractions": {"mode": "show",
                                               "buildings_list": ["spinning_hammer", "roundabout"]}}}
        new = {**old, "goals": [{"build": {"spinning_hammer": 1, "roundabout": 2}}]}
        items = {"spinning_hammer": {}, "roundabout": {}}
        report = audit.scenario_migration([old], [new], items, set(items))
        self.assertEqual(report["build_targets_replaced"], 2)
        self.assertEqual(report["scenario_ids_with_invalid_changes"], [])
        cached = audit.scenario_migration([new], [new], items, set(items))
        self.assertEqual(cached["build_targets_replaced"], 0)
        self.assertEqual(cached["scenario_ids_with_invalid_changes"], [])
        for change in ({"minLevel": 43}, {"timeValues": [100, 79]}, {"tiers": [{"coins": 31}]},
                       {"goals": [{"build": {"spinning_hammer": 2, "roundabout": 1}}]},
                       {"goals": [{"build": {"roundabout": 3}}]}, {"goals": []}):
            with self.subTest(change=change):
                result = audit.scenario_migration([old], [{**new, **change}], items, set(items))
                self.assertEqual(result["scenario_ids_with_invalid_changes"], [19])
        unlisted = audit.scenario_migration([old], [new], items, {"roundabout"})
        self.assertEqual(unlisted["scenario_ids_with_invalid_changes"], [19])
        hidden = {"attractions": {"mode": "hide", "buildings_list": list(items)}}
        blocked = audit.scenario_migration([{**old, "shop_config": hidden}],
                                           [{**new, "shop_config": hidden}], items, set(items))
        self.assertEqual(blocked["scenario_ids_with_invalid_changes"], [19])

    def test_only_unavailable_single_coaster_choices_may_change(self):
        def row(choices):
            return {"id": 24, "goals": [{"exRating": 8}],
                    "shop_config": {"roller_coasters": {"mode": "show", "buildings_list": choices}}}

        items = {"coaster_steel": {}, "coaster_titanium": {}}
        for old, expected in (("coaster_hanging", "coaster_steel"), ("coaster_pipe", "coaster_titanium")):
            before, after = row([old]), row([expected])
            report = audit.scenario_migration([before], [after], items, set(items))
            self.assertEqual(report["coaster_filters_replaced"], 1)
            self.assertEqual(report["scenario_ids_with_invalid_changes"], [])
            wrong = row(list(set(items) - {expected}))
            for original, adapted, listed in ((before, wrong, set(items)), (before, after, set()),
                                               (row([old, expected]), after, set(items))):
                result = audit.scenario_migration([original], [adapted], items, listed)
                self.assertEqual(result["scenario_ids_with_invalid_changes"], [24])

    def test_road_orientation_needs_a_matching_shop_template(self):
        row = {"id": 49, "goals": [{"build": {"road_4_0": 100}}],
               "shop_config": {"decorations": {"mode": "show", "buildings_list": ["road_4_0"]}}}
        items = {"road_4": {}, "road_4_0": {}}
        report = audit.scenario_migration([row], [row], items, {"road_4"})
        self.assertEqual(report["scenario_ids_using_road_templates"], [49])
        self.assertEqual(report["scenario_ids_with_invalid_changes"], [])
        missing = audit.scenario_migration([row], [row], items, {"road_1"})
        self.assertEqual(missing["scenario_ids_with_invalid_changes"], [49])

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


class LiveScenarioTests(unittest.TestCase):
    HEALTH = {"service": "park-local", "ready": True, "package": "com.atari.mobile.rct4m"}

    def test_live_response_compares_only_the_challenge_array(self):
        expected = [{"id": 2, "goals": [{"build": {"ride": 2}}]}, {"id": 3, "minLevel": 18}]
        for rows, mismatches in ((expected, []), ([{"id": "secret"}, expected[1]], [2]),
                                 (expected[:1], [3]), (expected[::-1], [2, 3]), (expected + [{}], [])):
            response = {"status": "OK", "user_uid": "secret", "challengesConfig": {
                "checksum": "outer", "data": {"checksum": "inner", "data": rows}}}
            request = Mock(side_effect=[self.HEALTH, response])
            with patch.object(audit.backup, "_forward") as forward:
                forward.return_value.__enter__.return_value = (None, request)
                report = audit.live_scenarios("local-adb", "test-device", expected)
                forward.assert_called_once_with("local-adb", "test-device")
                forward.return_value.__exit__.assert_called_once()
                self.assertEqual(request.call_args_list, [call("/health"), call("/?module=v2Checksums")])
                self.assertEqual(report["matches_expected"], rows == expected)
                self.assertEqual(report["mismatched_expected_ids"], mismatches)
                self.assertEqual(report["count"], len(rows))
                self.assertNotIn("secret", str(report))

    def test_wrong_server_or_malformed_scenario_response(self):
        for field, value in (("package", "dev.park.localtest"), ("ready", 1), ("service", "other")):
            request = Mock(return_value={**self.HEALTH, field: value})
            with patch.object(audit.backup, "_forward") as forward:
                forward.return_value.__enter__.return_value = (None, request)
                with self.assertRaises(RuntimeError):
                    audit.live_scenarios("adb", "device", [])
                request.assert_called_once_with("/health")
        for response in ({"status": "OK"}, {"status": "OK", "challengesConfig": {"data": []}},
                         {"status": "ERROR", "challengesConfig": {"data": {"data": []}}}):
            with patch.object(audit.backup, "_forward") as forward:
                forward.return_value.__enter__.return_value = (None, Mock(side_effect=[self.HEALTH, response]))
                with self.assertRaises(RuntimeError):
                    audit.live_scenarios("adb", "device", [])

    def test_cli_opt_in_and_private_failures(self):
        args = ["audit_progression.py", "example.xml", "--json-jar", "jar"]
        adapted = [{"id": 1}]
        with patch.object(audit, "read_config", return_value=({}, {"data": []})), \
             patch.object(audit, "apply_policy", return_value=({}, adapted)), \
             patch.object(audit, "audit", side_effect=lambda *args: {"errors": [], "unverified": []}), \
             patch.object(audit, "live_scenarios") as live, patch("sys.stdout", io.StringIO()) as output:
            with patch("sys.argv", args):
                self.assertEqual(audit.main(), 0)
                live.assert_not_called()
                self.assertNotIn("live_scenarios", json.loads(output.getvalue()))
            with patch("sys.argv", [*args, "--serial", "device", "--adb", "local-adb"]):
                live.side_effect = [{"matches_expected": True}, {"matches_expected": False}, OSError("secret")]
                self.assertEqual(audit.main(), 0)
                live.assert_called_once_with("local-adb", "device", adapted)
                self.assertEqual(audit.main(), 1)
                self.assertEqual(audit.main(), 1)
                self.assertNotIn("secret", output.getvalue())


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
