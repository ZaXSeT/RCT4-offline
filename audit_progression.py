"""Audit the standard Android economy against a private rct.xml snapshot.

Run with Python 3.11+, a JDK and the same org.json JAR used by debug.py.
Only the two configuration objects are read from preferences. The report uses
aggregate counts and scenario IDs. It never writes preferences or exports assets.
"""
import argparse
from http.client import HTTPException
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET
from zipfile import BadZipFile, ZipFile

import backup
import build
import economy
import store


ROOT = Path(__file__).resolve().parent
LAST_LEVEL = 84
WATER = "water_id"
QUEUE_IDS = ({"queue_line_center"}
             | {f"queue_line_{kind}_{direction}" for kind in (1, 2, 3)
                for direction in (0, 1, 2, 3, 4, 5, 6, 8, 9, 10, 12)}
             | {f"{end}_booth_{kind}" for end in ("entrance", "exit") for kind in (1, 2, 3)})
CHALLENGES = "assets/Bundle/Tycoon/challenges_config.json"
CHALLENGE_MAPS = "assets/Bundle/Tycoon/challenge_maps_config.json"
COASTER_FALLBACKS = {"coaster_hanging": "coaster_steel", "coaster_pipe": "coaster_titanium"}
# Independent expected IDs let the audit check quantities per target, even for two replacements in one goal.
BUILD_FALLBACKS = {
    "billboard_1": "bush", "flying_jumbos": "chain_carousel", "frisbees": "spinning_hammer",
    "bouncy_castle": "roundabout", "jungle_rush": "pirate_ship", "bullet": "bump_cars",
    "tattoo_parlor": "photo_booth", "clothing": "souvenir_shop", "lake_pond": "small_fountain",
    "tree_4": "tree", "wind_mill": "ferris_wheel", "centrifuge": "spinning_hammer",
}
HARNESS = """
package com.atari.mobile.rct4m;
import java.nio.charset.StandardCharsets;
import java.util.Scanner;
import org.json.JSONObject;

public class CheckProgression {
    public static void main(String[] args) throws Exception {
        String source = new Scanner(System.in, "UTF-8").useDelimiter("\\\\A").next();
        JSONObject input = new JSONObject(source);
        StarterPond.enable();
        String first = OfflineProgress.config(input.getJSONObject("config").toString());
        String second = OfflineProgress.config(first);
        JSONObject config = new JSONObject(first);
        if (!config.similar(new JSONObject(second)))
            throw new IllegalStateException("Repeated migration changed the configuration");
        JSONObject buildings = config.getJSONObject("buildings_list");
        String raw = input.getJSONObject("scenarios").toString();
        JSONObject fresh = new JSONObject(ParkScenarios.fresh(raw, first));
        String cached = ParkScenarios.adapt(raw, buildings);
        JSONObject adapted = new JSONObject(cached);
        if (!fresh.similar(adapted) || !adapted.similar(new JSONObject(ParkScenarios.adapt(cached, buildings))))
            throw new IllegalStateException("Fresh and repeated scenario migrations disagree");
        JSONObject result = new JSONObject().put("config", config).put("scenarios", adapted.getJSONArray("data"));
        System.out.write(result.toString().getBytes(StandardCharsets.UTF_8));
    }
}
"""


def read_config(path, *, wrapper=False):
    root = ET.parse(path).getroot()
    config = json.loads(root.findtext("string[@name='UserConfigDataKey']") or "{}")
    challenges = json.loads(root.findtext("string[@name='LDH_challenges_config']") or "{}")
    if not config.get("buildings_list") or not challenges.get("data"):
        raise ValueError("Missing game configuration")
    return config, challenges if wrapper else challenges["data"]


def apply_policy(config, scenarios, jar):
    """Run the release code twice in the existing local Android test fixtures."""
    sources = [ROOT / "src" / (name + ".java") for name in
               ("OfflineProgress", "ParkFiles", "ParkRules", "ParkScenarios", "ParkCatalog", "ParkWorld", "ParkLabels",
                "ParkGoals", "StarterPond", "TextureCache")]
    with TemporaryDirectory() as folder:
        main = Path(folder) / "CheckProgression.java"
        main.write_text(HARNESS, encoding="ascii")
        subprocess.run(["javac", "-cp", jar, "-d", folder, main, *sources,
                        ROOT / "tests/OfflineProgressTest.java",
                        *sorted((ROOT / "tests/fixtures").rglob("*.java"))],
                       check=True, capture_output=True, timeout=60)
        result = subprocess.run(["java", "-cp", folder + os.pathsep + str(jar),
                                 "com.atari.mobile.rct4m.CheckProgression"],
                                input=json.dumps({"config": config, "scenarios": scenarios}).encode(),
                                capture_output=True,
                                timeout=30, check=True)
        output = json.loads(result.stdout)
        return output["config"], output["scenarios"]


def scenario_checks(challenges, buildings, max_level, materials=None):
    filters, missing_goals, out_of_filter = set(), [], []
    above_ceiling = []
    unavailable, required_coasters = [], []
    for challenge in challenges:
        if type(challenge["id"]) is not int or type(challenge["minLevel"]) is not int:
            raise ValueError("Invalid scenario ID or level")
        offered = {key for group in challenge["shop_config"].values()
                   if group.get("mode") == "show" for key in group["buildings_list"]}
        filters.update(offered)
        required = {key for goal in challenge["goals"] for key in goal.get("build", {})}
        if required - buildings.keys():
            missing_goals.append(challenge["id"])
        if required - offered:
            out_of_filter.append(challenge["id"])
        group = challenge["shop_config"].get("roller_coasters", {})
        choices = group.get("buildings_list", [])
        if materials is not None and group.get("mode") == "show" and choices:
            target = max((goal.get("exRating", 0) for goal in challenge["goals"]), default=0)
            ceiling = max((spec.get("ratio_max", 0) for kind, spec in materials.items()
                           if "coaster_" + kind in choices and "coaster_" + kind in buildings), default=0)
            if target > ceiling:
                above_ceiling.append(challenge["id"])
        if group.get("mode") == "show" and choices and buildings.keys().isdisjoint(choices):
            unavailable.append(challenge["id"])
            if any("coastersLength" in goal or "exRating" in goal for goal in challenge["goals"]):
                required_coasters.append(challenge["id"])
    return {
        "count": len(challenges),
        "highest_player_gate": max(c["minLevel"] for c in challenges),
        "gates_above_60": sum(c["minLevel"] > 60 for c in challenges),
        "gates_above_table": sum(c["minLevel"] > max_level for c in challenges),
        "filter_ids_missing_from_catalog": len(filters - buildings.keys()),
        "scenario_ids_with_missing_build_targets": sorted(missing_goals),
        "scenario_ids_with_targets_outside_filter": sorted(out_of_filter),
        "scenario_ids_without_available_coaster": sorted(unavailable),
        "scenario_ids_without_required_coaster": sorted(required_coasters),
        "scenario_ids_above_coaster_ceiling": sorted(above_ceiling) if materials is not None else None,
    }


def scenario_migration(original, adapted, buildings, listed):
    """Verify replacements and the exact ordered subset of surviving optional choices."""
    invalid, variants = set(), set()
    changed_goals = changed_filters = 0
    trimmed_groups = removed = 0
    if len(original) != len(adapted):
        raise ValueError("Scenario count changed")
    for old, new in zip(original, adapted):
        sid = old["id"]
        shop = old["shop_config"].copy()
        group = shop.get("roller_coasters", {})
        choices = group.get("buildings_list", [])
        if (group.get("mode") == "show" and len(choices) == 1
                and choices[0] not in buildings and choices[0] in COASTER_FALLBACKS):
            replacement = COASTER_FALLBACKS[choices[0]]
            if replacement not in buildings or replacement not in listed:
                invalid.add(sid)
            shop["roller_coasters"] = {**group, "buildings_list": [replacement]}
            changed_filters += 1
        required = {key for goal in new["goals"] for key in goal.get("build", {})}
        for category, group in shop.items():
            choices = group.get("buildings_list", [])
            if group.get("mode") != "show" or buildings.keys().isdisjoint(choices):
                continue
            kept = [key for key in choices if key in buildings or key in required]
            if len(kept) < len(choices):
                trimmed_groups += 1
                removed += len(choices) - len(kept)
                shop[category] = {**group, "buildings_list": kept}
        # This includes tier prizes, timing, gates, IDs and all unrelated filters.
        if new != {**old, "shop_config": shop, "goals": new["goals"]} or len(old["goals"]) != len(new["goals"]):
            invalid.add(sid)
        offered = {key for section in shop.values() if section.get("mode") == "show"
                   for key in section["buildings_list"]}
        for source, target in zip(old["goals"], new["goals"]):
            if "build" not in source:
                if source != target:
                    invalid.add(sid)
                continue
            before, after = source["build"], target.get("build", {})
            expected = {key if key in buildings else BUILD_FALLBACKS.get(key, key): count
                        for key, count in before.items()}
            added = after.keys() - before.keys()
            changed_goals += len(added)
            if (target != {**source, "build": expected} or len(after) != len(before)
                    or any(type(count) is not int or count < 1 for count in after.values())
                    or not added <= listed or not after.keys() <= offered or not after.keys() <= buildings.keys()):
                invalid.add(sid)
            for key in after.keys() - listed:
                road = re.fullmatch(r"(road_\d+)_\d+", key)
                if road and road[1] in listed:
                    variants.add(sid)
                else:
                    invalid.add(sid)
    return {"build_targets_replaced": changed_goals, "coaster_filters_replaced": changed_filters,
            "mixed_filters_trimmed": trimmed_groups, "optional_choices_removed": removed,
            "scenario_ids_using_road_templates": sorted(variants),
            "scenario_ids_with_invalid_changes": sorted(invalid)}


def map_coverage(data, buildings):
    """Count preplaced map objects separately from the available shop choices."""
    missing, missing_tracks = set(), set()
    affected = affected_tracks = 0
    for entry in data:
        park = json.loads(entry["state"]["parkState"])
        unknown = {item["id"] for item in park["buildings_data"]} - buildings.keys()
        tracks = {item["id"] for item in park["coasters_data"]} - buildings.keys()
        missing.update(unknown)
        missing_tracks.update(tracks)
        affected += bool(unknown)
        affected_tracks += bool(tracks)
    return {"count": len(data), "unlisted_building_ids": len(missing),
            "maps_with_unlisted_buildings": affected, "unlisted_track_or_transport_ids": len(missing_tracks),
            "maps_with_unlisted_tracks_or_transports": affected_tracks}


def matches_scenario_cache(original, adapted, cache):
    if cache in (original, adapted):
        return True
    # The preceding version replaced goals and single coaster options, leaving mixed lists intact.
    previous = []
    for old, new in zip(original, adapted):
        shop = old["shop_config"].copy()
        if len(shop.get("roller_coasters", {}).get("buildings_list", [])) == 1:
            shop["roller_coasters"] = new["shop_config"]["roller_coasters"]
        previous.append({**new, "shop_config": shop})
    return cache == previous


def inspect_apk(base, apk, config, original, adapted, cache):
    """Compare UI and billing changes with the pinned base, without running the APK."""
    with ZipFile(base) as before, ZipFile(apk) as after:
        bundle = "assets/Bundle/Tycoon/"
        manifest = "AndroidManifest.xml"
        sample = json.loads(before.read(bundle + "Temporary_Configs.json"))["buildings_list"]
        expected = economy.runtime_buildings(sample)
        items = config["buildings_list"]
        matches = matches_inventory(expected, items) and matches_policy(expected, items)
        maps = before.read(CHALLENGE_MAPS)
        changed = mismatches = 0
        for name in before.namelist():
            if not name.startswith(store._VIEWS):
                continue
            asset = before.read(name)
            patched = store.patch_asset(name, asset)
            if asset != patched:
                changed += 1
                mismatches += after.read(name) != patched
        return {
            "standard_build": after.read("assets/rct4m_variant.txt") == b"standard",
            "policy_matches_packaged_templates": matches,
            "scenario_data_matches_base": json.loads(after.read(CHALLENGES))["data"] == original,
            "scenario_data_matches_cache": matches_scenario_cache(original, adapted, cache),
            "scenario_maps_unchanged": after.read(CHALLENGE_MAPS) == maps,
            "map_coverage": map_coverage(json.loads(maps)["data"], items),
            "billing_permission_removed": after.read(manifest) == build.remove_billing(before.read(manifest)),
            "old_store_adapter_absent": b"FreeStore;" not in after.read("classes3.dex"),
            "patched_store_and_ad_layouts": changed,
            "layout_mismatches": mismatches,
            "empty_store_catalog": json.loads(after.read(store.OFFERS)) == [],
        }


def matches_inventory(before, after):
    """Allow a complete generated queue set without dropping or aliasing any original ID."""
    original, current = set(before), set(after)
    extra = current & QUEUE_IDS
    if extra:
        center = after.get("queue_line_center", {})
        if (center.get("type") != "research" or center.get("size") != [3, 3] or "road" in center
                or any(after[key].get("type") != "road" or after[key].get("subtype") != "queue_line"
                       for key in extra - {"queue_line_center"})):
            return False
    return (len(current) in (128, 168) and (not extra or extra == QUEUE_IDS)
            and (not original & QUEUE_IDS or QUEUE_IDS <= original)
            and current == original | {WATER} | extra
            and all(after[key].get("id") == key for key in extra))


def shop_filters(items, groups, original):
    """Resolve each card to its template. The base food stand appears in the business tab."""
    categories = ("food_stands", "businesses", "decorations")
    cards = {group: [card["id"] for card in groups[group]["items"]] for group in categories}
    counts = {group: 0 for group in categories}
    valid = True
    for group, ids in cards.items():
        expected_ids = {card["id"] for card in original[group]["items"]}
        if group == "decorations":
            expected_ids.add(WATER)
        if len(ids) != len(expected_ids) or set(ids) != expected_ids:
            valid = False
        for key in ids:
            template = items.get(key, {})
            if "filter" not in template:
                continue
            if group == "decorations":
                if key in ("tree", "flower", "bush"):
                    expected = "greenhouse"
                elif key.endswith("fountain") or key == "exhibition":
                    expected = "stone"
                elif key == WATER or re.fullmatch(r"road_[1-4]", key):
                    expected = "other"
                else:
                    expected = None
            elif group == "food_stands" or key == "base_foodstand":
                expected = "food_stands"
            else:
                expected = "restaurants" if key.endswith("_restaurant") else "businesses"
            if expected and template["filter"] == expected and template.get("id") == key:
                counts[group] += 1
            else:
                valid = False
    # Older 128-entry configurations may have no filters at all.
    if any(counts.values()) or not QUEUE_IDS.isdisjoint(items):
        valid &= counts == {"food_stands": 4, "businesses": 13, "decorations": 12}
    return {**counts, "valid": valid}


def matches_policy(before, after):
    for key, row in before.items():
        if key == WATER:
            continue
        expected = economy.standard_building(row)
        # The modern profile restores native road objects after the base
        # generator has expanded the road templates into orientation variants.
        if re.fullmatch(r"road_[0-9]+(_[0-9]+)?", key) and row["type"] == "decoration":
            expected["type"] = "road"
            if after.get(key, {}).get("subtype") != "":
                return False
        if any(after.get(key, {}).get(field) != expected[field] for field in economy.FIELDS):
            return False
    return True


def audit(before, config, original_challenges, challenges):
    """Validate the configured economy separately from actual gameplay and rendering."""
    items = config["buildings_list"]
    levels = config["level_xp_table"]
    groups = config["shop_list"]
    materials = config["coaster_material_settings"]
    errors = []

    def check(condition, message):
        if not condition:
            errors.append(message)

    expected = {str(i) for i in range(1, LAST_LEVEL + 1)}
    check(levels.keys() == expected, "Incomplete or unexpected level table")
    previous = -1
    for i in range(1, LAST_LEVEL + 1):
        row = levels.get(str(i), {})
        n = i - 2
        ceiling = 0 if i == 1 else 100 + 150 * n + 5 * n * (n - 1)
        xp = row.get("xp", -1)
        check(previous < xp <= ceiling, f"Invalid cumulative XP at row {i}")
        if i > 1:
            check(row.get("award_money", 0) >= 500 and row.get("award_premium", 0) >= 15,
                  f"Insufficient configured reward at row {i}")
        previous = xp
    original = before["buildings_list"]
    check(matches_inventory(original, items), "Building inventory changed")
    check(matches_policy(original, items), "Java and Python building policies disagree")
    water = items.get(WATER, {})
    check(water.get("price_money") == 0 and water.get("type") == "decoration"
          and water.get("completion_xp") == water.get("profit_per_minute") == 0, "Invalid water policy")
    check(all(row["price_premium"] == 0 and row["price_money"] >= 0
              and row["upgrade_cost"] == 0 for row in items.values()), "Building or upgrade cost mismatch")
    check(all(0 <= row["level_gate"] == row["level_gate_displayed"] <= LAST_LEVEL
              for row in [*items.values(), *materials.values()]), "Unreachable or inconsistent level gate")
    check(all(row["build_time"] in range(61) for row in items.values()),
          "Building timer outside the standard range")
    check(all(row["money_capacity"] > 0 for row in items.values() if row["profit_per_minute"] > 0),
          "A positive-rate building has no capacity")
    cards = [r for group in groups.values() for r in group["items"]]
    listed = {card["id"] for card in cards}
    check(len(cards) == len(listed) and WATER in listed and all(
        card["id"] in items and card.get("cost") == str(items[card["id"]]["price_money"]) + "$"
        for card in cards), "Missing, duplicate or mispriced shop card")
    check(all(not groups[g]["items"] for g in ("resources", "promotion")), "Active store category")
    upgrades = {item["upgrade_id"] for item in items.values() if item.get("upgrade_id")}
    check(upgrades <= items.keys(), "Upgrade target missing")
    check(QUEUE_IDS.isdisjoint(listed), "A queue component is exposed as a shop item")
    filters = shop_filters(items, groups, before["shop_list"])
    check(filters["valid"], "Shop filters are missing or disagree with their linked templates")
    unlisted = set(items) - listed - upgrades - {"booth", "gift"} - QUEUE_IDS
    check(all(re.fullmatch(r"road_\d+(_\d+)?", key) for key in unlisted), "Unlisted catalog item")
    check(set(materials) == set(economy.MATERIALS) and all(
        r["price_premium_min"] == r["price_premium_max"] == 0 for r in materials.values()),
        "Coaster material requirements changed")
    prices = config["coaster_price_list"]
    check(all(cost == 0 for group in prices.values() for part, cost in group.items()
              if part.endswith("_premium")), "Track or add-on requires tickets")
    tracks = ("1x1", "2x2", "3x3", "loop", "spiral", "sturn", "helix")
    addons = ("fireworks", "water", "photo")
    for key in (*economy.MATERIALS, "addons"):
        parts = addons if key == "addons" else tracks
        costs = prices.get(key, {})
        check(all(costs.get(p + "_premium") == 0 and costs.get(p + "_money", -1) >= 0
                  for p in parts), "Invalid coaster price for " + key)
    initial = scenario_checks(original_challenges, items, len(levels))
    scenarios = scenario_checks(challenges, items, len(levels), materials)
    migration = scenario_migration(original_challenges, challenges, items, listed)
    check(scenarios["count"] == 50 and {row["id"] for row in challenges} == set(range(50))
          and scenarios["gates_above_table"] == 0,
          "Scenario count or player level range changed")
    check(not migration["scenario_ids_with_invalid_changes"], "Unexpected scenario changes or unavailable shop items")
    check(not scenarios["scenario_ids_with_missing_build_targets"]
          and not scenarios["scenario_ids_with_targets_outside_filter"], "Unreachable scenario build targets")
    check(not scenarios["scenario_ids_without_available_coaster"], "No available coaster in a scenario filter")
    check(not scenarios["scenario_ids_above_coaster_ceiling"], "A rating goal exceeds every offered coaster ceiling")
    starters = [items[k] for k in ("hostel", "ice_cream_stand")]
    income = sum(economy.income(900, r["profit_per_minute"], r["money_capacity"]) for r in starters)
    ride = items["roundabout"]
    check(income > 0 and "roundabout" in listed and ride["level_gate"] <= 1
          and ride["completion_xp"] > 0, "No early coin and XP route")
    settings = config["settings"]
    check(config["map_config"]["base_price"] >= 0 and config["map_config"]["price_multiplier"] > 0
          and settings["promo_base_cost"] >= 0 and settings["promo_per_level_cost"] >= 0,
          "Invalid land or promotion costs")
    check(not any(config.get(key) for key in ("collections", "collectibles", "maintenance_setting_list",
                                              "map_crates", "crate_prizes_list")),
          "Additional progression catalog requires review")
    return {
        "errors": errors,
        "levels": {"input_rows": len(before["level_xp_table"]), "output_rows": len(levels),
                   "xp_at_row_60": levels.get("60", {}).get("xp"), "xp_at_row_84": previous,
                   "interpretation": "Cumulative thresholds. Row 3 was crossed on entry to level 4."},
        "catalog": {"entries_including_water": len(items), "shop_cards": len(cards),
                    "queue_entries": len(QUEUE_IDS.intersection(items)), "template_filters": filters,
                    "ticket_prices_converted": sum(r["price_premium"] > 0 for r in original.values()),
                    "positive_income_rates": sum(r["profit_per_minute"] > 0 for r in items.values()),
                    "upgrade_targets": len(upgrades), "special_items": sum(bool(i.get("special")) for i in items.values()),
                    "track_prices": len(tracks) * len(materials), "addon_prices": len(addons)},
        "play_route": {"starter_coins_per_15m_if_operating": income,
                       "roundabout_coins": ride["price_money"], "roundabout_xp": ride["completion_xp"],
                       "wait_instead_of_rushing_seconds": ride["build_time"],
                       "rush_setting": settings["pay_to_rush"],
                       "map_base_price": config["map_config"]["base_price"],
                       "map_multiplier": config["map_config"]["price_multiplier"],
                       "promotion_base_cost": settings["promo_base_cost"],
                       "promotion_cost_per_level": settings["promo_per_level_cost"]},
        "scenarios_before": initial,
        "scenario_migration": migration,
        "scenarios": scenarios,
        "unverified": [
            "Native level limits, late rewards, maintenance, land expansion and optional rush charges.",
            "Scenario map loading, road orientation counts, prerequisites and actual completion.",
            "Special item timing, runtime ad or purchase prompts and any catalog outside the snapshot.",
        ],
    }


def live_scenarios(adb, serial, expected, *, preview_count=None):
    """Compare the local game's v2Checksums response without reading or writing a park."""
    with backup._forward(adb, serial) as (_, call):
        health = call("/health")
        if (health.get("service") != "park-local" or health.get("ready") is not True
                or health.get("package") != "com.atari.mobile.rct4m"):
            raise RuntimeError("Expected a ready game server")
        response = call("/?module=v2Checksums")
    outer = response.get("challengesConfig")
    wrapper = outer.get("data") if isinstance(outer, dict) else None
    if preview_count is None:
        rows = wrapper.get("data") if isinstance(wrapper, dict) else None
    else:
        if type(preview_count) is not int or not 1 <= preview_count <= min(50, len(expected)):
            raise ValueError("Invalid preview size")
        # The preview returns a flat prefix, unlike the regular nested response.
        # Check the entire mission, including shop filters and reward amounts.
        rows = wrapper
        expected = expected[:preview_count]
    if response.get("status") != "OK" or not isinstance(rows, list):
        raise RuntimeError("Missing scenario array in the local game response")
    # Use trusted reference IDs only. Never copy the raw response or device identifiers into the report.
    mismatches = [reference["id"] for index, reference in enumerate(expected)
                  if index >= len(rows) or rows[index] != reference]
    return {"count": len(rows), "matches_expected": rows == expected,
            "mismatched_expected_ids": mismatches}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("preferences", type=Path, help="Private Android rct.xml file")
    parser.add_argument("--json-jar", type=Path, required=True)
    parser.add_argument("--base", type=Path, help="Verified 1.13.5 offline base")
    parser.add_argument("--apk", type=Path, help="Standard game APK built from --base")
    parser.add_argument("--serial", help="Also compare scenarios served by a running game on this ADB device")
    parser.add_argument("--preview-count", type=int, metavar="N",
                        help="Expect a flat preview response with the first N standard missions")
    parser.add_argument("--adb", default="adb", help="ADB executable for --serial")
    args = parser.parse_args()
    if bool(args.base) != bool(args.apk):
        parser.error("Provide --base and --apk together")
    if args.preview_count is not None and (not args.serial or not 1 <= args.preview_count <= 50):
        parser.error("--preview-count requires --serial and a count from 1 to 50")
    try:
        original, cache = read_config(args.preferences, wrapper=True)
        # When a base is supplied, audit even a previously adapted cache against the original goals.
        source = cache
        if args.base:
            if build.digest(args.base) != build.BASE:
                raise ValueError("Unknown base")
            with ZipFile(args.base) as base:
                source = json.loads(base.read(CHALLENGES))
        updated, scenarios = apply_policy(original, source, args.json_jar)
        result = audit(original, updated, source["data"], scenarios)
        if args.apk:
            apk = inspect_apk(args.base, args.apk, updated, source["data"], scenarios, cache["data"])
            result["apk"] = apk
            if (any(value is False for value in apk.values()) or apk["layout_mismatches"]
                    or apk["patched_store_and_ad_layouts"] != 22):
                result["errors"].append("APK changes or cached settings differ from the standard build")
        else:
            result["unverified"].append("APK store, ad and billing checks skipped. Supply --base and --apk.")
    except (OSError, BadZipFile, ValueError, ET.ParseError, KeyError, TypeError, AttributeError,
            subprocess.SubprocessError) as error:
        parser.error(f"Cannot run the local audit ({type(error).__name__}). Check inputs, JDK and JSON JAR.")
    if args.serial:
        try:
            options = {} if args.preview_count is None else {"preview_count": args.preview_count}
            result["live_scenarios"] = live_scenarios(args.adb, args.serial, scenarios, **options)
            if not result["live_scenarios"]["matches_expected"]:
                result["errors"].append("Live v2Checksums scenarios differ from the expected offline configuration")
        except (OSError, HTTPException, RuntimeError, ValueError, subprocess.SubprocessError):
            result["errors"].append("Could not check live scenarios. Check ADB and start the game on the selected device.")
    print(json.dumps(result, indent=2))
    return int(bool(result["errors"]))


if __name__ == "__main__":
    raise SystemExit(main())
