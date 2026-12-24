package com.atari.mobile.rct4m;

import org.json.*;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashSet;
import java.util.Iterator;
import java.util.regex.Pattern;

/** Offline objectives for the pinned scenario catalog. Never edits a park or a reward. */
final class ParkScenarios {
    static final String CACHE = "LDH_challenges_config";
    private static final Pattern QUEUE = Pattern.compile(
        "queue_line_(?:center|[1-3]_(?:[0-6]|8|9|10|12))|(?:entrance|exit)_booth_[1-3]");

    private static JSONArray offered(JSONObject shop, String category) {
        JSONObject group = shop.optJSONObject(category);
        return group != null && "show".equals(group.optString("mode"))
                ? group.optJSONArray("buildings_list") : null;
    }

    private static boolean canReplace(JSONObject catalog, String old, String replacement) {
        return !catalog.has(old) && catalog.optJSONObject(replacement) != null;
    }

    private static boolean replace(JSONObject goal, JSONObject shop, JSONObject catalog,
                                   String category, String old, String replacement) throws JSONException {
        Object count = goal.opt(old);
        if (!(count instanceof Integer) || (Integer)count <= 0 || goal.has(replacement)
                || !canReplace(catalog, old, replacement)) return false;
        JSONArray options = offered(shop, category);
        if (options == null) return false;
        for (int i = 0; i < options.length(); ++i) {
            if (!replacement.equals(options.optString(i))) continue;
            goal.put(replacement, count);
            goal.remove(old);
            return true;
        }
        return false;
    }

    private static boolean objectives(int id, JSONObject row, JSONObject shop, JSONObject catalog)
            throws JSONException {
        JSONArray coasters = offered(shop, "roller_coasters");
        if (coasters != null && coasters.length() == 1) {
            String old = coasters.optString(0);
            String replacement = "coaster_hanging".equals(old) ? "coaster_steel"
                    : "coaster_pipe".equals(old) ? "coaster_titanium" : null;
            if (replacement != null && canReplace(catalog, old, replacement)) {
                coasters.put(0, replacement);
                return true;
            }
        }
        JSONArray goals = row.optJSONArray("goals");
        if (goals == null || goals.length() != 1 || goals.optJSONObject(0) == null) return false;
        JSONObject goal = goals.getJSONObject(0).optJSONObject("build");
        if (goal == null) return false;
        boolean changed = false;
        switch (id) {
            case 31:
                changed = replace(goal, shop, catalog, "decorations", "billboard_1", "bush");
                // Both scenarios ask for the same unavailable attraction.
            case 17:
                return replace(goal, shop, catalog, "attractions", "flying_jumbos", "chain_carousel") || changed;
            case 19:
                changed = replace(goal, shop, catalog, "attractions", "frisbees", "spinning_hammer");
                return replace(goal, shop, catalog, "attractions", "bouncy_castle", "roundabout") || changed;
            case 28:
                changed = replace(goal, shop, catalog, "attractions", "jungle_rush", "pirate_ship");
                return replace(goal, shop, catalog, "attractions", "bullet", "bump_cars") || changed;
            case 35:
                changed = replace(goal, shop, catalog, "businesses", "tattoo_parlor", "photo_booth");
                return replace(goal, shop, catalog, "businesses", "clothing", "souvenir_shop") || changed;
            case 39:
                return replace(goal, shop, catalog, "decorations", "lake_pond", "small_fountain");
            case 45:
                return replace(goal, shop, catalog, "decorations", "tree_4", "tree");
            case 46:
                return replace(goal, shop, catalog, "attractions", "wind_mill", "ferris_wheel");
            case 49:
                return replace(goal, shop, catalog, "attractions", "centrifuge", "spinning_hammer");
            default:
                return false;
        }
    }

    static boolean queueEntry(String id) {
        return QUEUE.matcher(id).matches();
    }

    private static boolean standardCatalog(JSONObject catalog) {
        if (catalog == null || (catalog.length() != 127 && catalog.length() != 128
                && catalog.length() != 168)) return false;
        ArrayList<String> ids = new ArrayList<>();
        int queues = 0;
        for (Iterator<String> keys = catalog.keys(); keys.hasNext();) {
            String id = keys.next();
            JSONObject item = catalog.optJSONObject(id);
            if (item == null || !id.equals(item.optString("id"))) return false;
            if (queueEntry(id)) queues++;
            else if (!"water_id".equals(id)) ids.add(id);
        }
        // Unique keys plus this exact count require the full optional queue set.
        if (queues != 0 && queues != 40) return false;
        // List.hashCode of the sorted stock IDs. A partial or customized inventory
        // is not evidence that a choice is unavailable in the pinned offline base.
        Collections.sort(ids);
        return ids.size() == 127 && ids.hashCode() == 0x8c07e712;
    }

    static boolean trimChoices(JSONObject shop, JSONArray goals, JSONObject catalog) throws JSONException {
        if (goals == null) return false;
        HashSet<String> required = new HashSet<>();
        for (int i = 0; i < goals.length(); i++) {
            JSONObject goal = goals.getJSONObject(i);
            if (!goal.has("build")) continue;
            for (Iterator<String> keys = goal.getJSONObject("build").keys(); keys.hasNext();)
                required.add(keys.next());
        }
        boolean changed = false;
        for (String category : new String[]{"decorations", "attractions", "businesses", "hotels",
                                            "roller_coasters", "specials"}) {
            JSONArray choices = offered(shop, category);
            if (choices == null || choices.length() < 2) continue;
            JSONArray kept = new JSONArray();
            boolean available = false;
            for (int i = 0; i < choices.length(); i++) {
                Object value = choices.get(i);
                if (!(value instanceof String) || ((String)value).isEmpty())
                    throw new JSONException("Invalid scenario choice");
                String id = (String)value;
                boolean valid = catalog.optJSONObject(id) != null;
                available |= valid;
                if (valid || required.contains(id)) kept.put(id);
            }
            // An empty list can mean no restriction. Never turn a restricted group into one.
            if (available && kept.length() < choices.length()) {
                shop.getJSONObject(category).put("buildings_list", kept);
                changed = true;
            }
        }
        return changed;
    }

    static String fresh(String raw, String config) {
        if (config == null) return raw;
        try {
            return adapt(raw, new JSONObject(config).getJSONObject("buildings_list"));
        } catch (JSONException invalid) {
            return raw;
        }
    }

    static String adapt(String raw, JSONObject catalog) {
        if (raw == null || raw.isEmpty() || catalog == null) return raw;
        try {
            JSONObject wrapper = new JSONObject(raw);
            JSONArray rows = wrapper.getJSONArray("data");
            boolean trim = standardCatalog(catalog);
            boolean changed = false;
            for (int i = 0; i < rows.length(); ++i) {
                JSONObject row = rows.getJSONObject(i);
                int id = row.optInt("id", -1);
                String mission = (id < 9 ? "mission_0" : "mission_") + (id + 1);
                if (id < 0 || id >= 50 || !mission.equals(row.optString("name")))
                    continue;
                JSONObject shop = row.optJSONObject("shop_config");
                if (shop == null) continue;
                changed |= objectives(id, row, shop, catalog);
                if (trim) changed |= trimChoices(shop, row.optJSONArray("goals"), catalog);
            }
            return changed ? wrapper.toString() : raw;
        } catch (JSONException invalid) {
            return raw;
        }
    }
}
