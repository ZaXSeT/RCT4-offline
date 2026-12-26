package com.atari.mobile.rct4m;

import java.io.*;
import java.nio.file.*;
import org.json.*;

/** Run with assertions enabled and an org.json implementation on the classpath. */
public final class ParkRulesTest {
    private static final long NOW = 1798023000L;

    private static JSONObject item(int rate, int cap) {
        return new JSONObject().put("profit_per_minute", rate).put("money_capacity", cap);
    }

    private static JSONObject building(String id) {
        return new JSONObject().put("id", id).put("state", 64);
    }

    private static void progression() throws Exception {
        JSONObject round = item(15, 200).put("type", "attraction").put("price_money", 1500)
                .put("build_time", 30).put("completion_xp", 30);
        JSONObject ride = item(100, 0).put("type", "attraction").put("price_money", 2000)
                .put("build_time", 100).put("completion_xp", 0);
        JSONObject large = item(200, 1500).put("type", "business").put("price_money", 18000)
                .put("price_premium", 10).put("build_time", 2000).put("completion_xp", 300);
        JSONObject road = item(0, 0).put("type", "decoration").put("price_money", 50)
                .put("build_time", 0).put("completion_xp", 3);
        JSONObject levels = new JSONObject().put("1", new JSONObject().put("xp", 0));
        for (int i = 2; i <= 60; i++)
            levels.put("" + i, new JSONObject().put("xp", 7021000).put("award_premium", 0));
        levels.getJSONObject("10").put("award_money", 750).put("award_premium", 20);
        JSONObject config = new JSONObject().put("buildings_list", new JSONObject()
                .put("round", round).put("ride", ride).put("large", large).put("road", road))
                .put("level_xp_table", levels);
        ParkRules.prices(config);
        String first = config.toString();
        ParkRules.prices(config);
        assert first.equals(config.toString());
        assert round.getInt("build_time") == 15 && round.getInt("money_capacity") == 750;
        assert round.getInt("completion_xp") == 30;
        assert ride.getInt("build_time") == 20 && ride.getInt("money_capacity") == 1000;
        assert ride.getInt("completion_xp") == 33;
        assert large.getInt("price_money") == 20500 && large.getInt("price_premium") == 0;
        assert large.getInt("build_time") == 60 && large.getInt("money_capacity") == 10250;
        assert large.getInt("completion_xp") == 300;
        assert road.getInt("build_time") == 0 && road.getInt("completion_xp") == 3;
        int expectedXp = 100, gap = 150;
        assert levels.length() == 84 && !levels.has("85");
        for (int i = 2; i <= 84; i++) {
            JSONObject row = levels.getJSONObject("" + i);
            assert row.getInt("xp") == expectedXp : "Unexpected XP at row " + i;
            assert row.getInt("award_money") == (i == 10 ? 750 : 500);
            assert row.getInt("award_premium") == (i == 10 ? 20 : 15);
            expectedXp += gap;
            gap += 10;
        }
        // To reach level N the game checks row N-1, including the last base row.
        assert levels.getJSONObject("3").getInt("xp") == 250;
        assert levels.getJSONObject("59").getInt("xp") == 24610;
        assert levels.getJSONObject("60").getInt("xp") == 25330;
        assert levels.getJSONObject("61").getInt("xp") == 26060;
        assert levels.getJSONObject("82").getInt("xp") == 43700;
        assert levels.getJSONObject("83").getInt("xp") == 44650;
        assert levels.getJSONObject("84").getInt("xp") == 45610;
        assert !levels.getJSONObject("1").has("award_money");
        // Round-trip an extended table as the device does when reading a cache.
        JSONObject cache = new JSONObject(first);
        ParkRules.prices(cache);
        assert cache.similar(config);
        JSONObject custom = cache.getJSONObject("level_xp_table");
        custom.getJSONObject("59").put("xp", 24600);
        custom.getJSONObject("61").put("award_money", 900);
        custom.getJSONObject("84").put("award_premium", 50);
        JSONObject original = new JSONObject(custom.toString());
        ParkRules.prices(cache);
        ParkRules.prices(cache);
        assert cache.getJSONObject("level_xp_table").similar(original);
        for (int i = 61; i <= 84; ++i) levels.remove(Integer.toString(i));
        levels.remove("23");
        levels.put("99", new JSONObject().put("xp", 99999));
        ParkRules.prices(config);
        assert !levels.has("61") && levels.length() == 60;
    }

    private static void ratings() throws Exception {
        JSONObject rides = new JSONObject();
        String[] ids = {"merry_go_round", "roundabout", "panorama_tower", "chain_carousel",
            "bump_cars", "ferris_wheel", "4d_cinema", "haunted_house", "pirate_ship",
            "octopus_ride", "spinning_hammer", "freefall_dropzone"};
        for (String id : ids) rides.put(id, new JSONObject().put("type", "attraction"));
        rides.put("custom", new JSONObject().put("type", "attraction"));
        JSONObject materials = new JSONObject();
        String[] types = {"wooden", "steel", "titanium", "carbon_fiber"};
        for (String type : types) materials.put(type, new JSONObject());
        JSONObject config = new JSONObject().put("buildings_list", rides)
                .put("coaster_material_settings", materials);
        ParkRules.prices(config);
        String stable = config.toString();
        ParkRules.prices(config);
        assert config.toString().equals(stable);
        for (String id : ids) {
            double score = rides.getJSONObject(id).getDouble("excitement_rate");
            assert score >= 3 && score <= 10;
        }
        assert !rides.getJSONObject("custom").has("excitement_rate");
        for (int i = 0; i < types.length; i++) {
            JSONObject settings = materials.getJSONObject(types[i]);
            assert settings.getInt("ratio_max") == (i == 0 ? 7 : 10);
            assert settings.getDouble("ratio_min") == 0.5;
            int total = 0;
            for (String stat : new String[]{"length", "avg_deviation", "avg_force", "max_force", "avg_speed", "max_speed"}) {
                assert settings.getInt("stats_" + stat) > 0;
                total += settings.getInt("stats_" + stat + "_influence");
            }
            assert total == 100;
        }
        rides.getJSONObject("roundabout").put("excitement_rate", 4.25);
        materials.put("wooden", new JSONObject().put("stats_length", 2400));
        ParkRules.prices(config);
        assert rides.getJSONObject("roundabout").getDouble("excitement_rate") == 4.25;
        assert !materials.getJSONObject("wooden").has("ratio_min");
    }

    private static void foodTypes() throws Exception {
        JSONObject cafe = item(15, 75).put("type", "stand"), offer = item(15, 75).put("type", "stand")
                .put("valid_from", 100).put("valid_to", 200), hotel = item(15, 1000).put("type", "hotel");
        JSONObject config = new JSONObject().put("buildings_list",
                new JSONObject().put("cafe", cafe).put("offer", offer).put("hotel", hotel));
        ParkRules.prices(config);
        assert cafe.getInt("valid_from") == 0 && cafe.getInt("valid_to") == 0;
        assert offer.getInt("valid_from") == 100 && offer.getInt("valid_to") == 200;
        assert !hotel.has("valid_from") && !hotel.has("valid_to");
    }

    public static void main(String[] args) throws Exception {
        ratings();
        foodTypes();
        progression();
        JSONObject player = new JSONObject().put("money", 94750).put("premium", 1000);
        JSONObject items = new JSONObject()
                .put("hotel", item(15, 1000).put("price_money", 1000).put("price_premium", 1))
                .put("stand", item(25, 50))
                .put("wheel", item(50, 800).put("type", "attraction"))
                .put("wood", item(0, 0).put("type", "coaster").put("breakdown_time_init", 900));
        JSONObject config = new JSONObject().put("buildings_list", items);
        JSONObject material = new JSONObject();
        config.put("coaster_material_settings", new JSONObject().put("wooden", material));
        JSONObject row = new JSONObject().put("id", "hotel").put("cost", "1T");
        config.put("shop_list", new JSONObject().put("hotels",
                new JSONObject().put("items", new JSONArray().put(row))));
        JSONObject levels = new JSONObject().put("1", new JSONObject().put("award_premium", 0))
                .put("2", new JSONObject().put("award_premium", 2))
                .put("3", new JSONObject().put("award_premium", 7));
        config.put("level_xp_table", levels);
        ParkRules.prices(config);
        ParkRules.prices(config);
        assert items.getJSONObject("hotel").getInt("price_money") == 1250;
        assert items.getJSONObject("hotel").getInt("price_premium") == 0;
        assert row.getString("cost").equals("1250$");
        assert items.getJSONObject("wheel").getInt("breakdown_time_init") == 4 * 3600;
        assert items.getJSONObject("wood").getInt("breakdown_time_init") == 900;
        assert items.getJSONObject("wood").getInt("breakdown_time_min") == 900;
        assert !items.getJSONObject("hotel").has("breakdown_time_init");
        assert material.getInt("breakdown_time_init") == 14400;
        assert levels.getJSONObject("1").getInt("award_premium") == 0;
        assert levels.getJSONObject("2").getInt("award_premium") == 15;
        assert levels.getJSONObject("3").getInt("award_premium") == 15;
        JSONObject site = building("wheel").put("state", 32).put("buildingTimeStamp", NOW - 1000)
                .put("build_time", 180);
        JSONArray buildings = new JSONArray().put(building("hotel")).put(building("stand"))
                .put(building("wheel").put("state", 128))
                .put(building("hotel").put("breakdownStart", NOW - 44))
                .put(building("stand").put("isUpgrade", true)).put(building("missing")).put(site);
        JSONObject park = new JSONObject().put("buildings_data", buildings)
                .put("park_info", new JSONObject().put("park_opened", true));
        assert ParkRules.income(9 * 3600, 10, 99999) == 4800;
        assert ParkRules.income(-1, 10, 100) == 0;
        assert ParkRules.income(120, 25, 50) == 50;
        assert ParkRules.income(60, 500, 0) == 0;
        assert ParkRules.income(60, Integer.MAX_VALUE, 1000) == 1000;
        assert ParkRules.income(3, 15, 1000) == 0;
        assert ParkRules.income(4, 15, 1000) == 1;
        JSONObject pending = building("wheel").put("state", 32).put("buildingTimeStamp", NOW - 59)
                .put("build_time", 180);
        buildings.put(pending);
        assert ParkRules.settle(park, player, config, 0, NOW) == 0;
        assert ParkRules.settle(park, player, config, NOW + 60, NOW) == 0;
        assert ParkRules.settle(park, player, config, NOW - 900, NOW) == 275;
        assert player.getInt("money") == 95025 && player.getInt("premium") == 1000;
        assert site.getLong("buildingTimeStamp") + site.getInt("build_time") <= NOW;
        assert pending.getLong("buildingTimeStamp") == NOW - 59;
        assert ParkRules.settle(park, player, config, NOW - 900, NOW) == 0;
        assert ParkRules.settle(park, player, config, NOW, NOW + 30000) == 1050;
        park.getJSONObject("park_info").put("park_opened", false);
        assert ParkRules.settle(park, player, config, NOW, NOW + 40000) == 0;
        park.getJSONObject("park_info").put("park_opened", true);
        player.put("money", Integer.MAX_VALUE - 1);
        assert ParkRules.settle(park, player, config, NOW, NOW + 40000) == 1;
        assert player.getInt("money") == Integer.MAX_VALUE;

        JSONObject repaired = building("wheel").put("breakdownStart", NOW - 800)
                .put("break_started", NOW - 720).put("last_maintained", NOW - 60);
        JSONObject ridePark = new JSONObject().put("park_info", park.getJSONObject("park_info"))
                .put("buildings_data", new JSONArray().put(repaired));
        player.put("money", 5000);
        assert ParkRules.settle(ridePark, player, config, NOW - 900, NOW) == 50;
        repaired.put("break_started", NOW + 1);
        assert ParkRules.settle(ridePark, player, config, NOW, NOW + 60) == 0;
        repaired.put("last_maintained", NOW + 2).put("forceBreakdown", true);
        assert ParkRules.settle(ridePark, player, config, NOW, NOW + 60) == 0;
        repaired.put("forceBreakdown", false).put("state", 128);
        assert ParkRules.settle(ridePark, player, config, NOW, NOW + 60) == 0;
        assert player.getInt("money") == 5050;

        Path dir = Files.createTempDirectory("park-test");
        Path file = dir.resolve("park.json");
        try {
            ParkFiles.replace(file.toFile(), "previous");
            // A publishing failure must leave the original bytes readable.
            try {
                ParkFiles.replace(dir.toFile(), "replacement");
                throw new AssertionError("Expected failure");
            } catch (IOException expected) {
                assert Files.readString(file).equals("previous");
            }
        } finally {
            Files.deleteIfExists(file);
            Files.deleteIfExists(dir);
        }
        System.out.println("Offline payout, clock, capacity, construction, pricing and write checks passed");
    }
}
