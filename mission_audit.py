"""Check starting map templates and level gates without loading or changing a park.

Use an original 1.13.5 rct.xml and the supported offline base. The JSON report
contains only IDs and counts. Template coverage cannot establish playability.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET
from zipfile import BadZipFile, ZipFile

import audit_progression as progression
import build
import economy


PREVIEW = Path(__file__).resolve().parent / "preview" / "MissionPreview.java"
COUNT = 50
LITTER = frozenset(("trash_1", "trash_2", "puke_1", "puke_2"))


def litter_counts(items):
    """These are overlays. Other objects with service data include ordinary plants."""
    def cell(item):
        return item["ownerCell"]["cellX"], item["ownerCell"]["cellY"]

    roads = {cell(item) for item in items if item["id"].startswith("road_")}
    litter = [item for item in items if item["id"] in LITTER]
    return len(litter), sum(cell(item) in roads for item in litter)


def scenery(source):
    """Read only a literal String[] initializer. Fail if the preview format changes."""
    matches = re.findall(r'\bString\[\]\s+SCENERY\s*=\s*\{([^{}]+)\}\s*;', source)
    if len(matches) != 1:
        raise ValueError("Expected one preview scenery declaration")
    entries = matches[0].strip().removesuffix(",").split(",")
    ids = set()
    for entry in entries:
        match = re.fullmatch(r'"([a-z][a-z0-9_]*)"', entry.strip())
        if not match or match[1] in ids:
            raise ValueError("Invalid preview scenery ID")
        ids.add(match[1])
    return ids


def aliases(source, stock):
    """Follow the template pairs in order, including chained upgrades."""
    matches = re.findall(r'\bString\[\]\[\]\s+ALIASES\s*=\s*\{(.*?)\}\s*;', source, re.S)
    if len(matches) != 1:
        raise ValueError("Expected one preview template list")
    pairs = re.findall(r'\{\s*"([a-z][a-z0-9_]*)"\s*,\s*"([a-z][a-z0-9_]*)"\s*\}', matches[0])
    if not pairs or len(pairs) != matches[0].count("{") or len({k for k, _ in pairs}) != len(pairs):
        raise ValueError("Invalid preview template pairs")
    added = set()
    for key, parent in pairs:
        if key not in stock and (parent in stock or parent in added):
            added.add(key)
    return added


def templates(prefs, base, extra):
    raw = ET.parse(prefs).findtext("string[@name='UserConfigDataKey']")
    catalog = json.loads(raw or "{}")["buildings_list"]
    packaged = json.loads(base.read("assets/Bundle/Tycoon/Temporary_Configs.json"))
    expected = set(economy.runtime_buildings(packaged["buildings_list"]))
    standard = expected | {progression.WATER} | progression.QUEUE_IDS
    if (not expected <= catalog.keys() <= standard | extra
            or any(item.get("id") != key for key, item in catalog.items())):
        raise ValueError("Unexpected template inventory")
    return standard


def inventory(items):
    if not isinstance(items, list):
        raise ValueError("Expected a list of placements")
    ids = Counter()
    for item in items:
        key, cell = item["id"], item["ownerCell"]
        if (not isinstance(key, str) or not re.fullmatch(r"[a-z0-9_]{1,64}", key)
                or any(type(cell[k]) is not int for k in ("cellX", "cellY"))):
            raise ValueError("Invalid placement")
        ids[key] += 1
    return ids


def audit(missions, maps, standard, extra, only=None):
    if len(missions) != COUNT or len(maps) != COUNT:
        raise ValueError("Incomplete mission data")
    known = standard | extra
    rows = []
    missing_buildings, missing_tracks = Counter(), Counter()
    for index, (mission, layout) in enumerate(zip(missions, maps)):
        gate = mission["minLevel"]
        if (type(mission["id"]) is not int or mission["id"] != index
                or type(layout["challengeId"]) is not int or layout["challengeId"] != index
                or type(layout["version"]) is not int or layout["version"] != 1
                or type(gate) is not int or gate < 1):
            raise ValueError("Unexpected mission order, map version or level")
        state = layout["state"]
        if not all(isinstance(json.loads(state[key]), dict)
                   for key in ("playerState", "parkSignature", "playerSignature")):
            raise ValueError("Invalid map envelope")
        park = json.loads(state["parkState"])
        grid = park.get("map_data", {}).get("MapGrid") if isinstance(park, dict) else None
        if not isinstance(grid, list) or not grid:
            raise ValueError("Missing map grid")
        buildings = inventory(park["buildings_data"])
        litter, on_roads = litter_counts(park["buildings_data"])
        tracks = inventory(park["coasters_data"])
        if any(not isinstance(item["RailsList"], list) for item in park["coasters_data"]):
            raise ValueError("Missing track data")
        missing = {key: buildings[key] for key in buildings.keys() - known}
        unlisted = {key: tracks[key] for key in tracks.keys() - standard}
        missing_buildings.update(missing)
        missing_tracks.update(unlisted)
        rows.append({
            "id": index, "min_level": gate, "buildings": buildings.total(),
            "booths": buildings["booth"], "roads": sum(v for k, v in buildings.items() if k.startswith("road_")),
            "preview_scenery": sum(buildings[key] for key in extra - standard),
            "litter_placements": litter, "litter_on_roads": on_roads,
            "coasters_and_transports": tracks.total(),
            "rails": sum(len(item["RailsList"]) for item in park["coasters_data"]),
            "missing_buildings": missing, "missing_coasters_and_transports": unlisted,
        })
    if only is not None:
        if type(only) is not int or not 0 <= only < COUNT:
            raise ValueError("Unknown mission ID")
        return rows[only]
    return {
        "mission_count": len(rows),
        "highest_min_level": max(row["min_level"] for row in rows),
        "above_level_60": sum(row["min_level"] > 60 for row in rows),
        "above_level_table": [row["id"] for row in rows if row["min_level"] > progression.LAST_LEVEL],
        "standard_template_count": len(standard),
        "preview_scenery_ids": sorted(extra - standard),
        "covered_starting_layout_ids": [row["id"] for row in rows
                                        if not row["missing_buildings"] and not row["missing_coasters_and_transports"]],
        "unlisted_building_ids": len(missing_buildings),
        "unlisted_non_litter_ids": len(missing_buildings.keys() - LITTER),
        "missions_with_litter": sum(row["litter_placements"] > 0 for row in rows),
        "litter_placements": sum(row["litter_placements"] for row in rows),
        "litter_on_roads": sum(row["litter_on_roads"] for row in rows),
        "unlisted_coaster_and_transport_ids": len(missing_tracks),
        "missions_missing_buildings": sum(bool(row["missing_buildings"]) for row in rows),
        "missions_missing_coasters_and_transports": sum(bool(row["missing_coasters_and_transports"]) for row in rows),
        "missing_building_counts": missing_buildings,
        "missing_coaster_and_transport_counts": missing_tracks,
        "missions": rows,
    }


def inspect(prefs, apk, only=None):
    if build.digest(apk) != build.BASE:
        raise ValueError("Unsupported base")
    extra = scenery(PREVIEW.read_text(encoding="utf-8"))
    with ZipFile(apk) as base:
        standard = templates(prefs, base, extra)
        derived = aliases(PREVIEW.with_name("MissionTemplates.java").read_text(encoding="utf-8"), standard)
        missions = json.loads(base.read(progression.CHALLENGES))["data"]
        maps = json.loads(base.read(progression.CHALLENGE_MAPS))["data"]
    report = audit(missions, maps, standard | derived, extra, only)
    if only is None:
        report["standard_template_count"] = len(standard)
        report["preview_alias_ids"] = sorted(derived)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prefs", type=Path, help="Private rct.xml with the stock building catalog")
    parser.add_argument("--base", required=True, type=Path, help="Supported offline base APK")
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--mission", type=int, metavar="0..49", help="Show just one zero-based mission ID")
    options.add_argument("--summary", action="store_true", help="Omit individual mission rows")
    args = parser.parse_args()
    try:
        report = inspect(args.prefs, args.base, args.mission)
    except (BadZipFile, OSError, ET.ParseError, ValueError, TypeError, AttributeError, KeyError, RecursionError):
        parser.error("Check the base APK, private preferences, preview scenery and mission data.")
    if args.summary:
        report.pop("missions")
    print(json.dumps(report, sort_keys=True, separators=(",", ":")))


if __name__ == "__main__":
    main()
