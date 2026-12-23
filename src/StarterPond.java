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
        JSONObject buildings = config.optJSONObject("buildings_list");
        if (buildings == null || buildings.has("water_id")) return;
        JSONObject source = buildings.optJSONObject("bush");
        if (source == null || !"decoration".equals(source.optString("type"))) return;
        JSONObject water = new JSONObject(source.toString());
        water.put("id", "water_id").put("asset_path", "water_id").put("name", "Water")
            .put("description", "Add or remove water one tile at a time.")
            .put("build_time", 0).put("price_money", 10).put("price_premium", 0)
            .put("completion_xp", 0).put("boost_area", 0).put("boost_volume", 0)
            .put("global_boost_volume", 0).put("movable", false)
            .put("size", new JSONArray().put(1).put(1));
        buildings.put("water_id", water);
        JSONObject shop = config.optJSONObject("shop_list");
        JSONObject group = shop == null ? null : shop.optJSONObject("decorations");
        JSONArray items = group == null ? null : group.optJSONArray("items");
        if (items == null) return;
        for (int i = 0; i < items.length(); i++) {
            JSONObject item = items.optJSONObject(i);
            if (item != null && "water_id".equals(item.optString("id"))) return;
        }
        items.put(new JSONObject().put("id", "water_id").put("cost", "10$")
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
            return park.toString();
        } catch (Exception unavailable) {
            // Do not block the original park when the optional terrain check fails.
            return raw;
        }
    }
}
