package com.atari.mobile.rct4m;

import org.json.*;

/** Preview-only templates for objects already placed on mission maps 0 through 19. */
final class MissionTemplates {
    // Keep the placed ID, local artwork and saved rotation. Borrow gameplay
    // parameters from a comparable, already balanced offline building.
    private static final String[][] ALIASES = {
        {"bench_2", "bush"},
        {"bush_2", "bush"},
        {"fancy_retro_car_1", "bush"},
        {"flower_pot_3", "bush"},
        {"statue_2", "bush"},
        {"hostel_luxury", "hostel"},
        {"daycare", "billiards_pool_hall"},
        {"bump_cars_up", "bump_cars"},
        {"chain_carousel_up", "chain_carousel"},
        {"merry_go_round_up", "merry_go_round"},
        {"centrifuge", "octopus_ride"},
        {"centrifuge_up", "centrifuge"}
    };
    // The sixth map starts with a centrifuge and Bumper Cars. The Octopus Ride's
    // rating of 6 would pass its highest goal, 5.2, before anything is built.
    private static final double CENTRIFUGE_RATING = 3.5;

    static boolean isAlias(String id) {
        for (String[] pair : ALIASES) if (pair[0].equals(id)) return true;
        return false;
    }

    private static boolean compatible(String id, JSONObject item) {
        if (item == null || !id.equals(item.optString("id"))) return false;
        String type;
        int width;
        switch (id) {
            case "bush": type = "decoration"; width = 1; break;
            case "hostel": type = "hotel"; width = 2; break;
            case "billiards_pool_hall": type = "business"; width = 3; break;
            case "merry_go_round": type = "attraction"; width = 2; break;
            default: type = "attraction"; width = 3; break;
        }
        JSONArray size = item.optJSONArray("size");
        return type.equals(item.optString("type")) && size != null && size.length() == 2
                && size.optInt(0) == width && size.optInt(1) == width;
    }

    static void configure(JSONObject buildings) throws JSONException {
        for (String[] pair : ALIASES) {
            String id = pair[0], base = pair[1];
            JSONObject original = buildings.optJSONObject(base);
            if (buildings.has(id) || !compatible(base, original)) continue;
            JSONObject item = new JSONObject(original.toString());
            item.put("id", id).put("asset_path", id).put("name", id.replace('_', ' '))
                    .put("price_premium", 0).put("sale", "").put("upgrade_id", "").put("upgrade_cost", 0);
            if ("decoration".equals(item.optString("type")))
                item.put("price_money", 0).put("completion_xp", 0).put("rotation", 0);
            // Its second entrance occupies row 2. All seven placements reserve
            // a 3x3 plot even though the offline base carousel is only 2x2.
            if ("merry_go_round_up".equals(id))
                item.put("size", new JSONArray().put(3).put(3));
            buildings.put(id, item);
        }
        rateCentrifuges(buildings);
    }

    // The game caches generated templates. Correct those from an earlier preview
    // too, but keep a rating or name that did not come from this class.
    private static void rateCentrifuges(JSONObject buildings) throws JSONException {
        JSONObject base = buildings.optJSONObject("octopus_ride");
        if (base == null || !base.has("excitement_rate")) return;
        double copied = base.getDouble("excitement_rate");
        for (String id : new String[]{"centrifuge", "centrifuge_up"}) {
            JSONObject item = buildings.optJSONObject(id);
            if (item != null && id.replace('_', ' ').equals(item.optString("name"))
                    && item.optDouble("excitement_rate") == copied)
                item.put("excitement_rate", CENTRIFUGE_RATING);
        }
    }
}
