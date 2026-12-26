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

    private static void templates() throws Exception {
        JSONObject upload = new JSONObject().put("module", "SetCoasterForBlueprint").put("cdata", "{}");
        JSONObject card = new JSONObject().put("id", "1").put("material", "steel");
        JSONObject reply = new JSONObject().put("status", "OK")
                .put("templates", new JSONArray().put(upload).put(card).put("text"));
        JSONObject sent = new JSONObject(ParkCatalog.templates(reply.toString()));
        assert "OK".equals(sent.getString("status")) && sent.getJSONArray("templates").length() == 1;
        assert sent.getJSONArray("templates").getJSONObject(0).similar(card);
        assert reply.getJSONArray("templates").length() == 3;
        for (String raw : new String[] {"", "{", "{}", "{\"templates\":[]}", sent.toString()})
            assert raw.equals(ParkCatalog.templates(raw));
    }

    public static void main(String[] args) throws Exception {
        templates();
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
        JSONObject road = new JSONObject().put("type", "decoration").put("road", 1);
        buildings.put("road_1_12", road);
        buildings.put("road_custom", new JSONObject(road.toString()));
        buildings.put("road_4", new JSONObject().put("type", "decoration"));
        buildings.put("booth", new JSONObject().put("type", "booth"));
        JSONArray cards = new JSONArray();
        JSONObject settings = new JSONObject().put("peep_ratio", 0).put("peep_limit", 12);
        JSONObject config = new JSONObject().put("buildings_list", buildings).put("settings", settings)
                .put("shop_list", new JSONObject().put("decorations", new JSONObject().put("items", cards)));
        StarterPond.configure(config);
        buildings.getJSONObject("water_id").put("price_money", 10);
        cards.getJSONObject(0).put("cost", "10$");
        StarterPond.configure(config);
        assert "road".equals(road.getString("type")) && "".equals(road.getString("subtype"));
        assert "decoration".equals(buildings.getJSONObject("road_custom").getString("type"));
        assert "decoration".equals(buildings.getJSONObject("road_4").getString("type"));
        assert buildings.getJSONObject("booth").getJSONArray("size").getInt(0) == 3;
        assert "0$".equals(cards.getJSONObject(0).getString("cost"));
        assert cards.length() == 1 && "water_id".equals(cards.getJSONObject(0).getString("id"));
        JSONObject waterItem = buildings.getJSONObject("water_id");
        assert settings.getInt("peep_ratio") == 5 && settings.getInt("peep_limit") == 12;
        assert waterItem.getInt("price_money") == 0 && waterItem.getInt("price_premium") == 0;
        assert "decoration".equals(waterItem.getString("type"));
        assert "other".equals(waterItem.getString("filter"));
        assert "bush".equals(decoration.getString("id")) && !decoration.has("price_money");
        JSONObject custom = new JSONObject().put("description", "Custom");
        buildings.put("water_id", custom);
        StarterPond.configure(config);
        assert buildings.getJSONObject("water_id") == custom;
        buildings.remove("water_id");
        StarterPond.configure(config);
        assert cards.length() == 1;
        testCatalog();
        assert new JSONObject(OfflineProgress.config(config.toString()))
                .getJSONObject("buildings_list").getJSONObject("water_id").getInt("price_money") == 0;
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
        JSONObject paths = sample();
        JSONArray layout = paths.getJSONArray("buildings_data");
        for (int i = 0; i < layout.length(); i++) {
            JSONObject entry = layout.getJSONObject(i);
            entry.getJSONObject("ownerCell").put("cellX", i + 2);
            if (i < 2) {
                entry.put("id", "road_1_2");
                entry.getJSONObject("ownerCell").put("cellX", 1).put("cellY", 8 + 2 * i);
            }
        }
        JSONObject visited = new JSONObject(StarterPond.apply(paths.toString()));
        JSONArray placed = visited.getJSONArray("buildings_data");
        assert placed.length() == 42 && placed.getJSONObject(41).getString("id").equals("booth");
        assert placed.getJSONObject(41).getJSONObject("ownerCell").getInt("cellX") == -2;
        unchanged(visited);
        layout.getJSONObject(1).put("id", "other");
        assert new JSONObject(StarterPond.apply(paths.toString())).getJSONArray("buildings_data").length() == 41;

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

    private static void testCatalog() throws Exception {
        JSONObject road = new JSONObject().put("type", "road").put("id", "road_1_0")
            .put("subtype", "").put("price_money", 50).put("completion_xp", 3);
        JSONObject items = new JSONObject().put("road_1_0", road);
        JSONObject shops = new JSONObject();
        String[] ids = {"pizza_stand", "base_foodstand", "kids_restaurant", "atm", "bush", "fountain", "road_2"};
        String[] expected = {"food_stands", "food_stands", "restaurants", "businesses", "greenhouse", "stone", "other"};
        for (int i = 0; i < ids.length; ++i) {
            String category = i == 0 ? "food_stands" : i < 4 ? "businesses" : "decorations";
            if (!shops.has(category)) shops.put(category, new JSONObject().put("items", new JSONArray()));
            shops.getJSONObject(category).getJSONArray("items").put(new JSONObject().put("id", ids[i]));
            items.put(ids[i], new JSONObject().put("demand_group", "1").put("subtype", ""));
        }
        ParkCatalog.configure(items, shops);
        for (int i = 0; i < ids.length; ++i) {
            JSONObject item = items.getJSONObject(ids[i]);
            assert expected[i].equals(item.getString("filter"));
            assert "1".equals(item.getString("demand_group")) && item.getString("subtype").isEmpty();
        }
        assert items.length() == ids.length + 41;
        assert !items.has("queue_line_2_7") && !items.has("queue_line_1_15");
        assert items.getJSONObject("queue_line_2_9").getInt("price_money") == 20;
        assert items.getJSONObject("entrance_booth_3").getInt("price_money") == 0;
        assert items.getJSONObject("exit_booth_1").getInt("completion_xp") == 0;
        JSONObject center = items.getJSONObject("queue_line_center");
        assert "research".equals(center.getString("type")) && !center.has("road");
        assert center.getJSONArray("size").getInt(0) == 3 && center.getJSONArray("size").getInt(1) == 3;
        assert "queue_line".equals(items.getJSONObject("queue_line_1_0").getString("subtype"));
        assert "road".equals(items.getJSONObject("entrance_booth_1").getString("type"));
        assert road.getInt("price_money") == 50 && road.getInt("completion_xp") == 3;
        items.getJSONObject("atm").put("filter", "local");
        items.getJSONObject("queue_line_center").put("name", "local");
        JSONObject before = new JSONObject(items.toString());
        ParkCatalog.configure(items, shops);
        assert before.similar(items);
    }
}
