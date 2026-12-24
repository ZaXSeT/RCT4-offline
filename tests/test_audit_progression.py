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
    def test_rating_goal_uses_only_offered_coasters_with_a_catalog_entry(self):
        group = {"mode": "show", "buildings_list": ["coaster_steel"]}
        rows = [{"id": 27, "minLevel": 8, "goals": [{"exRating": 8.8}],
                 "shop_config": {"roller_coasters": group}}]
        materials = {"steel": {"ratio_max": 8}, "titanium": {"ratio_max": 10}}
        buildings = {"coaster_steel": {}}

        def blocked():
            return audit.scenario_checks(rows, buildings, 84, materials)["scenario_ids_above_coaster_ceiling"]

        self.assertEqual(blocked(), [27])
        group["buildings_list"].append("coaster_titanium")
        self.assertEqual(blocked(), [27])
        buildings["coaster_titanium"] = {}
        self.assertEqual(blocked(), [])
        group["buildings_list"].pop()
        materials["steel"]["ratio_max"] = 10
        self.assertEqual(blocked(), [])

    def test_inventory_accepts_only_the_exact_generated_queue_set(self):
        before = {f"item_{i}": {} for i in range(127)}
        legacy = {**before, "water_id": {}}
        additions = {key: {"id": key, "type": "road", "subtype": "queue_line"} for key in audit.QUEUE_IDS}
        additions["queue_line_center"] = {"id": "queue_line_center", "type": "research", "size": [3, 3]}
        modern = {**legacy, **additions}
        self.assertEqual((len(legacy), len(modern)), (128, 168))
        self.assertTrue(audit.matches_inventory(before, legacy))
        self.assertTrue(audit.matches_inventory(before, modern))
        self.assertTrue(audit.matches_inventory(legacy, modern))
        self.assertTrue(audit.matches_inventory(modern, modern))
        for key, changes in (("queue_line_center", {"type": "road"}), ("queue_line_center", {"road": 1}),
                             ("queue_line_center", {"size": [1, 1]}), ("exit_booth_3", {"subtype": ""}),
                             ("queue_line_2_5", {"type": "decoration"})):
            self.assertFalse(audit.matches_inventory(before, {**modern, key: {**modern[key], **changes}}))
        self.assertFalse(audit.matches_inventory(modern, legacy))
        self.assertFalse(audit.matches_inventory({**before, "unknown": {}}, modern))
        partial = modern.copy()
        del partial["queue_line_2_12"]
        self.assertFalse(audit.matches_inventory(before, partial))
        self.assertFalse(audit.matches_inventory(partial, modern))
        for unknown in ("queue_line_2_7", "queue_line_4_0", "exit_booth_0", "entrance_booth_4"):
            self.assertFalse(audit.matches_inventory(before, {**partial, unknown: {"id": unknown}}))
        self.assertFalse(audit.matches_inventory(before, {**modern, "queue_line_center": {"id": "wrong"}}))

    def test_template_filters_follow_card_ids_and_original_groups(self):
        def cards(ids):
            return {"items": [{"id": key} for key in ids]}

        stands = [f"stand_{n}" for n in range(4)]
        businesses = ["base_foodstand", "demo_restaurant"] + [f"business_{n}" for n in range(11)]
        plants = ["flower", "tree", "bush"]
        stone = ["fountain", "large_fountain", "small_fountain", "exhibition"]
        roads = [f"road_{n}" for n in range(1, 5)]
        groups = {"food_stands": cards(stands), "businesses": cards(businesses),
                  "decorations": cards(plants + stone + roads + ["water_id"])}
        original = {**groups, "decorations": cards(plants + stone + roads)}
        codes = {"food_stands": stands + ["base_foodstand"], "restaurants": ["demo_restaurant"],
                 "businesses": businesses[2:], "greenhouse": plants, "stone": stone, "other": roads + ["water_id"]}
        items = {key: {"id": key, "filter": group} for group, keys in codes.items() for key in keys}
        self.assertEqual(audit.shop_filters(items, groups, original),
                         {"food_stands": 4, "businesses": 13, "decorations": 12, "valid": True})
        legacy = {key: {"id": key} for key in items}
        self.assertTrue(audit.shop_filters(legacy, groups, original)["valid"])
        for key, value in (("base_foodstand", "businesses"), ("demo_restaurant", "food_stands"),
                           ("flower", "stone"), ("water_id", "greenhouse"), ("road_2", "unexpected")):
            with self.subTest(key=key):
                wrong = {**items, key: {"id": key, "filter": value}}
                self.assertFalse(audit.shop_filters(wrong, groups, original)["valid"])
        swapped = {**items, "stand_1": items["stand_2"]}
        self.assertFalse(audit.shop_filters(swapped, groups, original)["valid"])
        self.assertFalse(audit.shop_filters({**items, "tree": {}}, groups, original)["valid"])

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

    def test_sole_coaster_replacements_and_mixed_filters(self):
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
            mixed = audit.scenario_migration([row([old, expected])], [after], items, set(items))
            self.assertEqual(mixed["scenario_ids_with_invalid_changes"], [])
            self.assertEqual(mixed["coaster_filters_replaced"], 0)
            self.assertEqual(mixed["optional_choices_removed"], 1)
            for original, adapted, listed in ((before, wrong, set(items)), (before, after, set()),
                                               (row([old, expected]), wrong, set(items))):
                result = audit.scenario_migration([original], [adapted], items, listed)
                self.assertEqual(result["scenario_ids_with_invalid_changes"], [24])

    def test_trimmed_filters_must_be_exact_ordered_subsets(self):
        def row(choices, hidden=None, unavailable=None):
            return {"id": 2, "goals": [{"parkValue": 3000}], "shop_config": {
                "decorations": {"mode": "show", "buildings_list": choices},
                "hotels": {"mode": "hide", "buildings_list": ["lost", "a"] if hidden is None else hidden},
                "businesses": {"mode": "show", "buildings_list": ["lost", "other"] if unavailable is None
                               else unavailable}}}

        before = row(["b", "lost", "a", "lost", "b"])
        choices = ["b", "a", "b"]
        items = {"a": {}, "b": {}, "extra": {}}
        report = audit.scenario_migration([before], [row(choices)], items, set(items))
        self.assertEqual(report["mixed_filters_trimmed"], 1)
        self.assertEqual(report["optional_choices_removed"], 2)
        self.assertEqual(report["scenario_ids_with_invalid_changes"], [])
        for altered in (row([]), row(["a", "b", "b"]), row(choices + ["extra"]), row(["b", "a"]),
                        row(choices, unavailable=[]), row(choices, hidden=["a"]), before):
            result = audit.scenario_migration([before], [altered], items, set(items))
            self.assertEqual(result["scenario_ids_with_invalid_changes"], [2])

    def test_cache_accepts_previous_goals_but_rejects_arbitrary_filters(self):
        original = {"goals": [{"build": {"missing": 1}}], "shop_config": {
            "roller_coasters": {"buildings_list": ["coaster_pipe"]},
            "attractions": {"buildings_list": ["missing", "ride"]}}}
        previous = {"goals": [{"build": {"ride": 1}}], "shop_config": {
            **original["shop_config"], "roller_coasters": {"buildings_list": ["coaster_titanium"]}}}
        adapted = {**previous, "shop_config": {
            **previous["shop_config"], "attractions": {"buildings_list": ["ride"]}}}
        for cache in (original, previous, adapted):
            self.assertTrue(audit.matches_scenario_cache([original], [adapted], [cache]))
        self.assertFalse(audit.matches_scenario_cache([original], [adapted], [{**previous, "goals": []}]))

    def test_map_coverage_counts_static_objects_without_exposing_map_contents(self):
        state = {"buildings_data": [{"id": "ride"}, {"id": "private"}, {"id": "private"}],
                 "coasters_data": [{"id": "transport"}]}
        entry = {"state": {"parkState": json.dumps(state)}}
        report = audit.map_coverage([entry, entry], {"ride": {}})
        self.assertEqual(report["unlisted_building_ids"], 1)
        self.assertEqual(report["maps_with_unlisted_buildings"], 2)
        self.assertEqual(report["unlisted_track_or_transport_ids"], 1)
        self.assertNotIn("private", str(report))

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

    def test_preview_matches_entire_prefix_and_rejects_extra_shop_choices(self):
        goal = [{"build": {"chain_carousel": 2}}]
        row = {"id": 0, "goals": goal, "shop_config": {"attractions": {"buildings_list": ["chain_carousel"]}}}
        bad = {**row, "shop_config": {"attractions": {"buildings_list": ["chain_carousel", "private-id"]}}}
        expected = [row, {"id": 1}]
        for rows, ok in [([row], True), ([bad], False), (expected, False), ([], False)]:
            response = {"status": "OK", "challengesConfig": {"data": rows}}
            with patch.object(audit.backup, "_forward") as forward:
                forward.return_value.__enter__.return_value = (None, Mock(side_effect=[self.HEALTH, response]))
                report = audit.live_scenarios("adb", "serial", expected, preview_count=1)
                self.assertIs(report["matches_expected"], ok)
                self.assertNotIn("private-id", json.dumps(report))

    def test_preview_rejects_the_normal_response_and_invalid_counts(self):
        response = {"status": "OK", "challengesConfig": {"data": {"data": [{"id": 0}]}}}
        for count in [1, 2, 0, True]:
            with patch.object(audit.backup, "_forward") as forward:
                forward.return_value.__enter__.return_value = (None, Mock(side_effect=[self.HEALTH, response]))
                with self.assertRaises(RuntimeError if count == 1 and type(count) is int else ValueError):
                    audit.live_scenarios("adb", "serial", [{"id": 0}], preview_count=count)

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
