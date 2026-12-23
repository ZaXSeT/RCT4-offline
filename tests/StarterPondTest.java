package com.atari.mobile.rct4m;

import java.nio.file.*;
import java.util.HashSet;
import java.util.Set;
import org.json.*;

public final class StarterPondTest {
    private static JSONObject sample() throws JSONException {
        JSONArray buildings = new JSONArray();
        for (int i = 0; i < 41; ++i) {
            JSONObject cell = new JSONObject().put("cellX", i % 8).put("cellY", 6 + i / 8);
            buildings.put(new JSONObject().put("ownerCell", cell).put("id", "test"));
        }
        JSONObject grid = new JSONObject().put("x", 0).put("y", 0).put("owned", true);
        JSONObject map = new JSONObject().put("MapGrid", new JSONArray().put(grid));
        JSONObject player = new JSONObject().put("level", 1).put("xp_points", 0).put("gameplay_time", 0);
        return new JSONObject().put("player_data", player).put("map_data", map)
            .put("buildings_data", buildings).put("park_info", new JSONObject().put("park_id", "1"))
            .put("coasters_data", new JSONArray()).put("crates", new JSONObject());
    }

    private static void unchanged(JSONObject park) {
        String raw = park.toString();
        assert raw.equals(StarterPond.apply(raw));
    }

    public static void main(String[] args) throws Exception {
        Path dir = Files.createTempDirectory("park-pond");
        OfflineServer.root = dir.toFile();
        OfflineServer.reads = 4; // No simulated write errors in this test.
        try {
            testPond(dir);
        } finally {
            Files.deleteIfExists(dir.resolve("rct4m_state_1.txt"));
            Files.deleteIfExists(dir);
        }
    }

    private static void testPond(Path dir) throws Exception {
        JSONObject starter = sample();
        String template = new JSONObject().put("map", starter.getJSONObject("map_data")).toString();
        OfflineServer.ctx.template = template;
        unchanged(starter);  // Compatibility build.
        StarterPond.enable();
        JSONObject decoration = new JSONObject().put("type", "decoration").put("id", "bush");
        JSONObject buildings = new JSONObject().put("bush", decoration);
        JSONArray cards = new JSONArray();
        JSONObject config = new JSONObject().put("buildings_list", buildings)
                .put("shop_list", new JSONObject().put("decorations", new JSONObject().put("items", cards)));
        StarterPond.configure(config);
        StarterPond.configure(config);
        assert cards.length() == 1 && "water_id".equals(cards.getJSONObject(0).getString("id"));
        JSONObject waterItem = buildings.getJSONObject("water_id");
        assert waterItem.getInt("price_money") == 10 && waterItem.getInt("price_premium") == 0;
        assert "decoration".equals(waterItem.getString("type"));
        assert "bush".equals(decoration.getString("id")) && !decoration.has("price_money");
        buildings.remove("water_id");
        StarterPond.configure(config);
        assert cards.length() == 1;
        assert new JSONObject(OfflineProgress.config(config.toString()))
                .getJSONObject("buildings_list").getJSONObject("water_id").getInt("price_money") == 10;
        JSONObject result = new JSONObject(StarterPond.apply(starter.toString()));
        JSONArray water = result.getJSONObject("map_data").getJSONArray("Cells");
        assert water.length() == 12;
        Set<String> seen = new HashSet<>();
        for (int n = 0; n < water.length(); n++) {
            JSONObject cell = water.getJSONObject(n);
            assert cell.length() == 3 && cell.getBoolean("wtr");
            seen.add(cell.getInt("x") + "," + cell.getInt("y"));
        }
        for (int x = 3; x <= 6; ++x)
            for (int y = 3; y <= 5; ++y) assert seen.contains(x + "," + y);
        unchanged(result);
        result.getJSONObject("map_data").remove("Cells");
        assert starter.similar(result);

        Files.createFile(dir.resolve("rct4m_state_1.txt"));
        unchanged(starter);
        Files.delete(dir.resolve("rct4m_state_1.txt"));
        for (String key : new String[] {"LDH_local_data_bundle", "player_data", "local_progress_clock_1"}) {
            OfflineServer.ctx.store.edit().putString(key, "existing").commit();
            unchanged(starter);
            OfflineServer.ctx.store.edit().remove(key).commit();
        }
        OfflineServer.ctx.packageName = "dev.park.localtest";
        unchanged(starter);
        OfflineServer.ctx.packageName = "com.atari.mobile.rct4m";
        JSONObject modified = sample();
        modified.getJSONObject("map_data").getJSONArray("MapGrid").getJSONObject(0).put("owned", false);
        unchanged(modified);
        modified = sample();
        modified.getJSONObject("map_data").put("Cells", new JSONArray());
        unchanged(modified);
        modified = sample();
        modified.getJSONArray("buildings_data").getJSONObject(3).getJSONObject("ownerCell").put("cellY", 4);
        unchanged(modified);
        modified = sample();
        modified.getJSONObject("player_data").put("gameplay_time", 1);
        unchanged(modified);
        modified = sample();
        modified.getJSONObject("park_info").put("park_id", "2");
        unchanged(modified);
        unchanged(sample().put("coasters_data", new JSONArray().put(new JSONObject())));
        unchanged(sample().put("crates", new JSONObject().put("reward", true)));
        unchanged(sample().put("buildings_data", new JSONArray()));
        assert "bad".equals(StarterPond.apply("bad"));
        OfflineServer.ctx.template = null;
        unchanged(starter);
        System.out.println("Starter pond checks passed");
    }
}
