import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import paths


def item(key, x, y, **extra):
    return {"id": key, "ownerCell": {"cellX": x, "cellY": y}, "state": 64, **extra}


def park():
    return {
        "park_info": {"encoded_park_name": "private-name"}, "player_data": {},
        "buildings_data": [item("booth", -2, 3), item("road_1_2", 1, 3),
                           item("road_1_8", 2, 3), item("roundabout", 6, 2)],
        "map_data": {
            "MapHeader": {"NumCellsPerBlockWidth": 10, "NumCellsPerBlockHeight": 10,
                          "NumBlocksWidth": 1, "NumBlocksHeight": 1},
            "MapGrid": [{"x": 0, "y": 0, "owned": True}],
            "Cells": [],
        },
    }


CATALOG = {"roundabout": {"size": [3, 3]}, "stall": {"size": [1, 2]}}
GATES = {("roundabout", 0): {"offset": [0, 1], "dir": 6}}


def output(data):
    return "\n".join(paths.report(data, (CATALOG, GATES)))


def queued_park():
    data = park()
    data["buildings_data"].extend([item("queue_line_2_2", 3, 3), item("queue_line_2_8", 4, 3),
                                   item("entrance_booth_12", 5, 3), item("exit_booth_2", 2, 4)])
    return data


def directed_park():
    data = park()
    data["buildings_data"][2]["id"] = "road_1_12"
    target = {"targetBuildingCellX": 6, "targetBuildingCellY": 2}
    data["buildings_data"].extend([
        item("queue_line_center", 1, 6),
        item("road_1_3", 2, 4), item("road_1_10", 3, 4), item("road_1_8", 4, 4),
        item("queue_line_1_2", 3, 3, is_banner=True,
             connections=[{"x": 4, "y": 3, "is_traffic": True}]),
        item("queue_line_1_10", 4, 3, is_banner=False,
             connections=[{"x": 3, "y": 3, "is_traffic": False},
                          {"x": 5, "y": 3, "is_traffic": True}]),
        item("entrance_booth_1", 5, 3, **target),
        item("exit_booth_1", 5, 4, **target),
    ])
    return data


def packed(entries):
    stream = io.BytesIO()
    with ZipFile(stream, "w") as archive:
        for key, value in entries.items():
            archive.writestr(key, value)
    return stream.getvalue()


class PathTests(unittest.TestCase):
    def test_reads_local_metadata_and_preserves_private_files(self):
        sheet = packed({"example/roundabout.json": json.dumps({
            "params": {"entrances": list(GATES.values())}})})
        obb = packed({"Textures/buildings/buildings_1_v8_low.zip": sheet})
        apk = packed({"assets/obb/main.168.obb": obb,
                      "assets/Bundle/Tycoon/Temporary_Configs.json":
                          json.dumps({"buildings_list": CATALOG})})
        raw = json.dumps({"format": 1, "park": park()}).encode()
        with tempfile.TemporaryDirectory() as folder, patch("sys.stdout", io.StringIO()) as capture:
            snapshot = Path(folder) / "private-file.json"
            base = Path(folder) / "example.apk"
            snapshot.write_bytes(raw)
            base.write_bytes(apk)
            self.assertEqual(paths.main([str(snapshot), "--base", str(base)]), 0)
            self.assertEqual(snapshot.read_bytes(), raw)
            self.assertEqual(base.read_bytes(), apk)
            self.assertEqual(len(list(Path(folder).iterdir())), 2)
            report = capture.getvalue()
            self.assertNotIn("private", report)
            self.assertIn("Booths touching roads 1/1", report)
            self.assertIn("Test 3 new road cells [(3, 3), (4, 3), (5, 3)]", report)
            self.assertIn("actual boarding in the game", report)

    def test_without_base_only_counts_roads_and_booths(self):
        data = park()
        data["buildings_data"] = dict(enumerate(data["buildings_data"]))
        report = "\n".join(paths.report(data))
        self.assertIn("reachable roads 2", report)
        self.assertIn("Entrance unknown", report)
        self.assertNotIn("new road cells", report)

    def test_broken_masks_and_absent_booth_cannot_confirm_access(self):
        data = park()
        data["buildings_data"][2]["id"] = "road_1_0"
        report = output(data)
        self.assertIn("components 2, inconsistent masks 1", report)
        self.assertIn("reachable roads 1", report)
        self.assertNotIn("new road cells", report)
        data["buildings_data"].pop(0)
        self.assertIn("No connected booth", output(data))

    def test_reachable_ride_can_still_be_under_repair(self):
        data = park()
        data["buildings_data"][-1] = item("roundabout", 3, 2, state=128)
        report = output(data)
        self.assertIn("Route candidate, gap 0", report)
        self.assertIn("repair", report)

    def test_gate_on_first_outside_cell_is_not_shifted_again(self):
        area = paths.footprint((3, 3), [3, 3])
        for y in (2, 3):
            gate = paths.gate_cell((3, 3), area, {"offset": [1, y], "dir": 4})
            self.assertEqual(gate, (4, 6))
        self.assertIsNone(paths.gate_cell((3, 3), area, {"offset": [7, 7], "dir": 4}))

    def test_avoid_water_occupied_cells_unowned_blocks_and_outer_edges(self):
        data = park()
        data["map_data"]["Cells"].append({"x": 3, "y": 3, "wtr": True})
        data["buildings_data"].append(item("stall", 4, 2))
        report = output(data)
        self.assertIn("Test 5 new road cells", report)
        self.assertNotIn("(3, 3)", report)
        self.assertNotIn("(4, 3)", report)
        self.assertNotIn("(4, 2)", report)
        interior = paths.interior(data["map_data"])
        self.assertFalse(interior.intersection({(0, 3), (9, 3), (3, 0), (3, 9), (3, 3)}))
        data["map_data"]["MapGrid"][0]["owned"] = False
        self.assertNotIn("new road cells", output(data))

    def test_prefer_fewer_additions_over_shorter_distance(self):
        roads = {(1, 1)} | {(x, 3) for x in range(1, 7)}
        allowed = {(x, y) for x in range(1, 7) for y in range(1, 4)}
        self.assertEqual(paths.additions({(1, 1)}, roads, allowed, (6, 1)),
                         [(1, 2), (6, 2), (6, 1)])

    def test_unknown_geometry_withholds_suggestions_and_private_identifiers(self):
        for key in ("queue_line_1_2", "private-structure"):
            data = park()
            data["buildings_data"].append(item(key, 4, 3, breakdown_rate=1))
            report = output(data)
            self.assertNotIn(key, report)
            self.assertNotIn("new road cells", report)

    def test_estimated_queue_is_distinct_from_a_ticket_booth_or_boarding_proof(self):
        report = output(queued_park())
        self.assertIn("Booths touching roads 1/1", report)
        self.assertIn("Queue pieces 2, centers 0, ride entrances 1, ride exits 1", report)
        self.assertIn("road-to-entrance groups 1/1, disconnected pieces 0", report)
        self.assertIn("Queue geometry candidate only", report)
        self.assertNotIn("new road cells", report)

    def test_nonreciprocal_link_and_missing_exit_stop_queue_estimate(self):
        data = queued_park()
        data["buildings_data"].pop()
        data["buildings_data"][-2]["id"] = "queue_line_2_0"
        report = output(data)
        self.assertIn("groups 0/2, disconnected pieces 2", report)
        self.assertIn("missing or detached ride exit", report.lower())
        self.assertIn("ambiguous links", report)
        self.assertNotIn("Queue geometry candidate", report)

    def test_closed_park_does_not_pass_the_queue_check(self):
        data = queued_park()
        data["park_info"]["park_opened"] = False
        self.assertIn("Queue checks stopped. Park closed", output(data))

    def test_saved_directions_match_active_ride_and_exit_without_boarding_claim(self):
        data = directed_park()
        for geometry in (None, (CATALOG, GATES)):
            lines, counts = paths.inspect_routes(data, geometry)
            report = "\n".join(lines)
            self.assertEqual(counts["directed routes"], 1)
            self.assertIn("Saved entrance and exit target the same ride", report)
            self.assertIn("cannot confirm guest boarding", report)
            self.assertNotIn("checks stopped", report)
            self.assertNotIn("Estimated road entrance", report)

    def test_conflicting_traffic_or_gate_metadata_prevents_legacy_fallback(self):
        for index, update in (
            (-4, {"is_banner": False}), (-4, {"connections": None}),
            (-3, {"connections": [{"x": 3, "y": 3, "is_traffic": True},
                                  {"x": 5, "y": 3, "is_traffic": False}]}),
            (-3, {"connections": [{"x": 3, "y": 3, "is_traffic": False},
                                  {"x": 6, "y": 3, "is_traffic": True}]}),
            (-3, {"id": "queue_line_1_8"}), (-2, {"targetBuildingCellY": True}),
            (-1, {"targetBuildingCellX": 7}),
            (-1, {"ownerCell": {"cellX": 5, "cellY": 2}}),
            (3, {"forceBreakdown": True}),
        ):
            with self.subTest(index=index, update=update):
                data = directed_park()
                data["buildings_data"][index].update(update)
                report = output(data)
                self.assertIn("incomplete or inconsistent traffic", report.lower())
                self.assertNotIn("Queue geometry candidate", report)

    def test_center_occupies_nine_cells_and_is_optional_for_geometry(self):
        data = directed_park()
        center = data["buildings_data"].pop(4)
        self.assertIn("Queue geometry candidate", output(data))
        center["ownerCell"] = {"cellX": 1, "cellY": 1}
        data["buildings_data"].append(center)
        report = output(data)
        self.assertIn("overlapping pieces", report)
        self.assertNotIn("Queue geometry candidate", report)

    def test_saved_route_does_not_hide_unconfirmed_exit_road(self):
        data = directed_park()
        data["buildings_data"][-5]["state"] = 0
        report = output(data)
        self.assertIn("Roads without confirmed active state 1", report)
        self.assertIn("Saved routes from roadside banners to ride entrances 1", report)
        self.assertIn("Road condition unverified", report)
        self.assertNotIn("Queue geometry candidate", report)

    def test_centers_inactive_and_detached_gates_stop_queue_estimate(self):
        data = queued_park()
        data["buildings_data"].extend([item("queue_line_center", 6, 8),
                                       item("entrance_booth_1", 7, 8, state=32),
                                       item("exit_booth_1", 8, 8), item("exit_booth_fake", 1, 4)])
        report = output(data)
        self.assertIn("centers 1, ride entrances 2, ride exits 2", report)
        self.assertIn("exits beside reachable roads 1", report)
        self.assertIn("detached ride entrance", report.lower())
        self.assertIn("1 inactive", report)
        self.assertIn("Queue checks stopped", report)

    def test_ordered_local_comparison_counts_additions_and_removals(self):
        with tempfile.TemporaryDirectory() as folder, patch("sys.stdout", io.StringIO()) as capture:
            args = []
            for i, park_data in enumerate((park(), queued_park(), park())):
                path = Path(folder) / f"private-export-{i}.json"
                path.write_text(json.dumps({"format": 1, "park": park_data}))
                args.append(str(path))
            self.assertEqual(paths.main(args), 0)
            text = capture.getvalue()
            self.assertNotIn("private", text)
            self.assertIn("Export 3 (input order)", text)
            self.assertIn("queue pieces +2, centers +0, entrances +1, exits +1", text)
            self.assertIn("queue pieces -2, centers +0, entrances -1, exits -1", text)
            self.assertIn("linked groups -1", text)

    def test_bad_input_has_a_generic_error(self):
        with tempfile.TemporaryDirectory() as folder, patch("sys.stderr", io.StringIO()) as error:
            source = Path(folder) / "private-data.json"
            source.write_text("private")
            with self.assertRaises(SystemExit) as exit_code:
                paths.main([str(source)])
            self.assertEqual(exit_code.exception.code, 2)
            self.assertNotIn("private", error.getvalue())


if __name__ == "__main__":
    unittest.main()
