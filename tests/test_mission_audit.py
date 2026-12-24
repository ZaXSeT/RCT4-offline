"""Synthetic map envelopes only. No emulator or real save required."""
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import mission_audit as ma


def placement(key, x):
    return {"id": key, "ownerCell": {"cellX": x, "cellY": 0}}


def layout(index, missing=False):
    buildings = [placement("booth", 0), placement("flower_pot", 1), placement("water_id", 2),
                 placement("queue_line_1_5", 3)]
    tracks = [{**placement("coaster_wooden", 4), "RailsList": [{}, {}]}]
    if missing:
        buildings.extend([placement("unlisted", 5), placement("unlisted", 6)])
        tracks.append({**placement("transport_1", 7), "RailsList": [{}]})
    park = {"buildings_data": buildings, "coasters_data": tracks,
            "map_data": {"MapGrid": [{}]}, "park_info": {"name": "PRIVATE_MARKER"}}
    state = {"playerState": "{}", "parkState": json.dumps(park),
             "playerSignature": "{}", "parkSignature": "{}"}
    return {"challengeId": index, "version": 1, "state": state}


class MissionAuditTests(unittest.TestCase):
    def setUp(self):
        self.missions = [{"id": i, "minLevel": 8} for i in range(50)]
        self.maps = [layout(i, missing=i == 49) for i in range(50)]
        self.standard = {"booth", "coaster_wooden", "water_id", "queue_line_1_5"}
        self.extra = {"flower_pot"}

    def report(self, only=None):
        return ma.audit(self.missions, self.maps, self.standard, self.extra, only)

    def test_counts_road_overlays_without_unlocking_maps_or_counting_flowers(self):
        state = self.maps[4]["state"]
        park = json.loads(state["parkState"])
        park["buildings_data"][1]["serviceable_data"] = {"level": 0}
        park["buildings_data"].extend([placement("road_1_5", 5), placement("trash_1", 5),
                                       placement("trash_2", 5), placement("puke_1", 7)])
        self.standard.add("road_1_5")
        state["parkState"] = json.dumps(park)
        result = self.report()
        self.assertEqual(result["litter_placements"], 3)
        self.assertEqual(result["litter_on_roads"], 2)
        self.assertEqual(result["missions_with_litter"], 1)
        self.assertEqual(result["unlisted_non_litter_ids"], 1)
        self.assertNotIn(4, result["covered_starting_layout_ids"])
        self.assertEqual(self.report(4)["litter_on_roads"], 2)
        self.assertNotIn("ownerCell", json.dumps(result))

    def test_registry_uses_only_preview_literal_ids(self):
        self.assertEqual(ma.scenery('String[] SCENERY = { "red",\n "green_2", };'), {"red", "green_2"})
        self.assertIn("flower_pot", ma.scenery(ma.PREVIEW.read_text(encoding="utf-8")))
        for entries in ('"a","a"', '"plant" + value', '"a/b"', '', 'table()'):
            with self.subTest(entries=entries), self.assertRaises(ValueError):
                ma.scenery("String[] SCENERY = {" + entries + "};")

    def test_only_resolvable_template_chains_count(self):
        source = 'String[][] ALIASES = {{"up", "stock"}, {"next", "up"}, {"bad", "absent"}};'
        self.assertEqual(ma.aliases(source, {"stock"}), {"up", "next"})
        with self.assertRaises(ValueError):
            ma.aliases(source.replace('"bad"', '"up"'), {"stock"})

    def test_layout_coverage_is_separate_from_level_gates(self):
        self.missions[1]["minLevel"] = 84
        self.missions[3]["minLevel"] = 85
        result = self.report()
        self.assertEqual(result["above_level_60"], 2)
        self.assertEqual(result["above_level_table"], [3])
        self.assertEqual(result["covered_starting_layout_ids"], list(range(49)))
        self.assertEqual(result["missing_building_counts"], {"unlisted": 2})
        self.assertEqual(result["missing_coaster_and_transport_counts"], {"transport_1": 1})
        self.assertEqual(result["missions_missing_coasters_and_transports"], 1)
        self.assertEqual(result["missions_missing_buildings"], 1)
        self.assertEqual(result["unlisted_building_ids"], 1)
        self.assertEqual(self.report(49), result["missions"][49])
        self.assertEqual(self.report(49)["rails"], 3)
        self.assertEqual(self.report(0)["preview_scenery"], 1)
        self.assertNotIn("PRIVATE_MARKER", json.dumps(result))
        self.assertNotIn("ownerCell", json.dumps(result))

    def test_rejects_incomplete_or_unpaired_rows_even_when_filtering(self):
        for key, value in (("version", 2), ("challengeId", 0), ("version", True)):
            with patch.dict(self.maps[49], {key: value}), self.assertRaises(ValueError):
                self.report(0)
        with patch.dict(self.missions[0], {"id": False}), self.assertRaises(ValueError):
            self.report()
        with patch.dict(self.maps[2]["state"], {"parkState": "[]"}), self.assertRaises(ValueError):
            self.report()
        self.maps.pop()
        with self.assertRaises(ValueError):
            self.report()

    def test_cli_checks_input_without_exporting_maps_or_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            base, prefs = Path(tmp) / "synthetic.apk", Path(tmp) / "prefs.xml"
            prefs.write_text('<map><string name="UserConfigDataKey">' +
                             json.dumps({"buildings_list": {"booth": {"id": "booth"}}}) +
                             '</string><string name="player_data">PRIVATE_MARKER</string></map>', encoding="utf-8")
            with ZipFile(base, "w") as apk:
                apk.writestr("assets/Bundle/Tycoon/Temporary_Configs.json",
                             json.dumps({"buildings_list": {"booth": {"id": "booth"}}}))
                apk.writestr(ma.progression.CHALLENGES, json.dumps({"data": self.missions}))
                apk.writestr(ma.progression.CHALLENGE_MAPS, json.dumps({"data": self.maps}))
            with self.assertRaises(ValueError):
                ma.inspect(prefs, base)
            argv = ["mission_audit.py", str(prefs), "--base", str(base), "--summary"]
            with patch.object(ma.build, "BASE", ma.build.digest(base)), patch("sys.argv", argv), \
                    patch("sys.stdout", io.StringIO()) as output:
                ma.main()
                report = json.loads(output.getvalue())
                self.assertEqual(report["mission_count"], 50)
                self.assertEqual(report["unlisted_building_ids"], 1)
                self.assertNotIn("missions", report)
                self.assertNotIn("PRIVATE_MARKER", output.getvalue())
                self.assertNotIn(tmp, output.getvalue())
                self.assertEqual(set(Path(tmp).iterdir()), {base, prefs})
