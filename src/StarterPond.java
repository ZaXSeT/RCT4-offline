package com.atari.mobile.rct4m;

import android.content.Context;
import android.content.SharedPreferences;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import org.json.*;

/** Optional terrain for the first empty slot. Never writes a save or preferences. */
final class StarterPond {
    private static volatile boolean enabled;

    static void enable() { enabled = true; }

    // The client looks up a temporary decoration when the player taps water.
    // Terrain saves contain only the cells, never an owned building or income.
    static void configure(JSONObject config) throws JSONException {
        if (!enabled) return;
        JSONObject settings = config.optJSONObject("settings");
        if (settings != null) {
            ParkWorld.configure(settings);
            // The guest director divides visitor count by this ratio on reload.
            if (settings.optInt("peep_ratio") <= 0) settings.put("peep_ratio", 5);
            if (settings.optInt("peep_limit") <= 0) settings.put("peep_limit", 32);
            if (!settings.has("initial_booth_coins")) settings.put("initial_booth_coins", 0);
            if (!settings.has("booth_max_yield")) settings.put("booth_max_yield", 500);
            if (!settings.has("booth_peep_yield")) settings.put("booth_peep_yield", 1);
        }
        JSONObject buildings = config.optJSONObject("buildings_list");
        if (buildings == null) return;
        // The booth occupies x = -2..0. Guest entry roads begin at x = 1.
        JSONObject booth = buildings.optJSONObject("booth");
        if (booth != null && "booth".equals(booth.optString("type")))
            booth.put("size", new JSONArray().put(3).put(3));
        for (java.util.Iterator<String> keys = buildings.keys(); keys.hasNext();) {
            String id = keys.next();
            JSONObject road = buildings.optJSONObject(id);
            if (road != null && id.matches("road_[0-9]+(_[0-9]+)?")
                    && "decoration".equals(road.optString("type")) && road.optInt("road") == 1)
                road.put("type", "road").put("subtype", "");
        }
        JSONObject source = buildings.optJSONObject("bush");
        JSONObject cached = buildings.optJSONObject("water_id");
        if (cached != null && !"Add or remove water one tile at a time.".equals(cached.optString("description"))) return;
        if (source == null || !"decoration".equals(source.optString("type"))) return;
        JSONObject water = new JSONObject(source.toString());
        water.put("id", "water_id").put("asset_path", "water_id").put("name", "Water")
            .put("description", "Add or remove water one tile at a time.").put("filter", "other")
            .put("build_time", 0).put("price_money", 0).put("price_premium", 0)
            .put("completion_xp", 0).put("boost_area", 0).put("boost_volume", 0)
            .put("global_boost_volume", 0).put("movable", false)
            .put("size", new JSONArray().put(1).put(1));
        buildings.put("water_id", water);
        JSONObject shop = config.optJSONObject("shop_list");
        ParkCatalog.configure(buildings, shop);
        JSONObject group = shop == null ? null : shop.optJSONObject("decorations");
        JSONArray items = group == null ? null : group.optJSONArray("items");
        if (items == null) return;
        for (int i = 0; i < items.length(); i++) {
            JSONObject item = items.optJSONObject(i);
            if (item != null && "water_id".equals(item.optString("id"))) {
                item.put("cost", "0$");
                return;
            }
        }
        items.put(new JSONObject().put("id", "water_id").put("cost", "0$")
                .put("icon", "Bundle/Tycoon/Textures/Particles/water/water64.png")
                .put("subtype", "").put("type", "Water"));
    }

    // Compare with the bundled map rather than guessing whether a map is pristine
    // from the number of cells. Run only on the server's new-park branch.
    private static boolean originalMap(JSONObject map) throws IOException, JSONException {
        if (map.has("Cells")) return false;
        try (InputStream input = OfflineServer.ctx.getAssets().open("Bundle/Tycoon/map.txt")) {
            ByteArrayOutputStream bytes = new ByteArrayOutputStream();
            byte[] block = new byte[4096];
            int size;
            while ((size = input.read(block)) != -1) bytes.write(block, 0, size);
            JSONObject original = new JSONObject(bytes.toString("UTF-8")).getJSONObject("map");
            return original.toString().equals(map.toString());
        }
    }

    static String apply(String raw) {
        if (!enabled) return raw;
        try {
            if (!"com.atari.mobile.rct4m".equals(OfflineServer.ctx.getPackageName())
                    || OfflineProgress.hasSave()) return raw;
            SharedPreferences prefs = OfflineServer.ctx.getSharedPreferences("rct", Context.MODE_PRIVATE);
            if (prefs.contains("LDH_local_data_bundle") || prefs.contains("player_data")
                    || prefs.contains("local_progress_clock_1")) return raw;

            JSONObject park = new JSONObject(raw);
            JSONObject player = park.getJSONObject("player_data");
            if (!"1".equals(park.getJSONObject("park_info").getString("park_id"))
                    || player.getInt("level") != 1 || player.getInt("xp_points") != 0
                    || player.getInt("gameplay_time") != 0
                    || park.getJSONArray("coasters_data").length() != 0
                    || park.getJSONObject("crates").length() != 0) return raw;

            // The pinned starter's entire layout begins at row 6. Reject any
            // earlier placement, even if only part of its footprint could overlap.
            JSONArray buildings = park.getJSONArray("buildings_data");
            if (buildings.length() != 41) return raw;
            for (int i = 0; i < buildings.length(); i++) {
                JSONObject cell = buildings.getJSONObject(i).getJSONObject("ownerCell");
                if (!(cell.opt("cellX") instanceof Integer) || !(cell.opt("cellY") instanceof Integer)
                        || cell.getInt("cellY") < 6) return raw;
            }
            JSONObject map = park.getJSONObject("map_data");
            if (!originalMap(map)) return raw;
            JSONArray water = new JSONArray();
            for (int x = 3; x <= 6; ++x)
                for (int y = 3; y <= 5; ++y)
                    water.put(new JSONObject().put("x", x).put("y", y).put("wtr", true));
            map.put("Cells", water);
            // The starter selection drops the entrance outside the buildable
            // grid. Restore its original reserved position between both paths.
            boolean leftPath = false, rightPath = false;
            for (int i = 0; i < buildings.length(); i++) {
                JSONObject item = buildings.getJSONObject(i);
                int x = item.getJSONObject("ownerCell").getInt("cellX");
                int y = item.getJSONObject("ownerCell").getInt("cellY");
                if (x < 1 || "booth".equals(item.optString("id"))
                        || "ticket_booth".equals(item.optString("id"))) return park.toString();
                if (x == 1 && item.optString("id").startsWith("road_")) {
                    leftPath |= y == 8;
                    rightPath |= y == 10;
                }
            }
            if (leftPath && rightPath) {
                JSONObject entrance = new JSONObject().put("cellX", -2).put("cellY", 8);
                buildings.put(new JSONObject().put("id", "booth").put("state", 64)
                        .put("ownerCell", entrance).put("build_time", 10)
                        .put("buildingWorkStartTime", 0).put("buildingTimeStamp", 0)
                        .put("boughtForCoins", 0).put("boughtForPremium", 0)
                        .put("rotation", 0).put("collectedXp", true).put("isUpgrade", false)
                        .put("is_initial_booth_coins_updated", true)
                        .put("purchased_for_free", false));
            }
            return park.toString();
        } catch (Exception unavailable) {
            // Do not block the original park when the optional terrain check fails.
            return raw;
        }
    }
}
