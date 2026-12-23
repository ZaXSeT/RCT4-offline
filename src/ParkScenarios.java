package com.atari.mobile.rct4m;

import org.json.*;

/** Offline objectives for the pinned scenario catalog. Never edits a park or a reward. */
final class ParkScenarios {
    static final String CACHE = "LDH_challenges_config";

    private static JSONArray offered(JSONObject shop, String category) {
        JSONObject group = shop.optJSONObject(category);
        return group != null && "show".equals(group.optString("mode"))
                ? group.optJSONArray("buildings_list") : null;
    }

    private static boolean canReplace(JSONObject catalog, String old, String replacement) {
        // A fresh response comes from the pinned base. Respect additional items
        // and partial catalogs if a cached configuration has been customized.
        return catalog == null || (!catalog.has(old) && catalog.optJSONObject(replacement) != null);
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

    private static boolean update(JSONObject row, JSONObject catalog) throws JSONException {
        int id = row.optInt("id", -1);
        if (id < 0 || id >= 50 || !("mission_" + (id + 1)).equals(row.optString("name")))
            return false;
        JSONObject shop = row.optJSONObject("shop_config");
        if (shop == null) return false;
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

    static String fresh(String raw) { return adapt(raw, null); }

    static String adapt(String raw, JSONObject catalog) {
        if (raw == null || raw.isEmpty()) return raw;
        try {
            JSONObject wrapper = new JSONObject(raw);
            JSONArray rows = wrapper.getJSONArray("data");
            boolean changed = false;
            for (int i = 0; i < rows.length(); ++i)
                changed |= update(rows.getJSONObject(i), catalog);
            return changed ? wrapper.toString() : raw;
        } catch (JSONException invalid) {
            return raw;
        }
    }
}
