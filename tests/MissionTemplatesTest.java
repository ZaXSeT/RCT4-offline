package com.atari.mobile.rct4m;

import org.json.*;

public final class MissionTemplatesTest {
    private static JSONObject template(String id, String type, int width) throws JSONException {
        return new JSONObject().put("id", id).put("asset_path", id).put("type", type)
                .put("size", new JSONArray().put(width).put(width))
                .put("price_money", 400).put("price_premium", 2).put("completion_xp", 12)
                .put("upgrade_id", "other").put("upgrade_cost", 10).put("sale", "200");
    }

    private static JSONObject check(JSONObject buildings, String id, String type, int width)
            throws JSONException {
        JSONObject item = buildings.getJSONObject(id);
        assert item.getString("id").equals(id) && item.getString("asset_path").equals(id);
        assert item.getString("type").equals(type);
        JSONArray size = item.getJSONArray("size");
        assert size.length() == 2 && size.getInt(0) == width && size.getInt(1) == width;
        assert item.getInt("price_premium") == 0 && item.getString("sale").isEmpty();
        assert item.getString("upgrade_id").isEmpty() && item.getInt("upgrade_cost") == 0;
        boolean decoration = type.equals("decoration");
        assert item.getInt("price_money") == (decoration ? 0 : 400);
        assert item.getInt("completion_xp") == (decoration ? 0 : 12);
        return item;
    }

    public static void main(String[] args) throws Exception {
        JSONObject buildings = new JSONObject()
                .put("bush", template("bush", "decoration", 1))
                .put("hostel", template("hostel", "hotel", 2).put("max_visitors", 50))
                .put("billiards_pool_hall", template("billiards_pool_hall", "business", 3)
                        .put("profit_per_minute", 7))
                .put("merry_go_round", template("merry_go_round", "attraction", 2))
                .put("bump_cars", template("bump_cars", "attraction", 3))
                .put("chain_carousel", template("chain_carousel", "attraction", 3))
                .put("octopus_ride", template("octopus_ride", "attraction", 3)
                        .put("excitement_rate", 5.5).put("breakdown_time_init", 600));
        String before = buildings.toString();
        MissionTemplates.configure(buildings);
        assert buildings.length() == 19;
        for (String id : new String[]{"bench_2", "bush_2", "fancy_retro_car_1", "flower_pot_3", "statue_2"})
            check(buildings, id, "decoration", 1);
        assert check(buildings, "hostel_luxury", "hotel", 2).getInt("max_visitors") == 50;
        assert check(buildings, "daycare", "business", 3).getInt("profit_per_minute") == 7;
        for (String id : new String[]{"bump_cars_up", "chain_carousel_up", "merry_go_round_up",
                "centrifuge", "centrifuge_up"}) {
            JSONObject item = check(buildings, id, "attraction", 3);
            if (id.startsWith("centrifuge")) {
                assert item.getDouble("excitement_rate") == 3.5;
                assert item.getInt("breakdown_time_init") == 600;
            }
        }
        String once = buildings.toString();
        MissionTemplates.configure(buildings);
        assert once.equals(buildings.toString());

        // A cached template from an older preview still has the copied rating.
        buildings.getJSONObject("centrifuge").put("excitement_rate", 5.5);
        buildings.getJSONObject("centrifuge_up").put("excitement_rate", 4.25);
        MissionTemplates.configure(buildings);
        assert buildings.getJSONObject("centrifuge").getDouble("excitement_rate") == 3.5;
        assert buildings.getJSONObject("centrifuge_up").getDouble("excitement_rate") == 4.25;
        buildings.getJSONObject("centrifuge_up").put("excitement_rate", 5.5).put("name", "My ride");
        MissionTemplates.configure(buildings);
        assert buildings.getJSONObject("centrifuge_up").getDouble("excitement_rate") == 5.5;
        assert buildings.getJSONObject("octopus_ride").getDouble("excitement_rate") == 5.5;
        buildings.getJSONObject("centrifuge_up").getJSONArray("size").put(0, 1);
        assert buildings.getJSONObject("centrifuge").getJSONArray("size").getInt(0) == 3;
        JSONObject stock = new JSONObject(before);
        for (java.util.Iterator<String> keys = stock.keys(); keys.hasNext();) {
            String id = keys.next();
            assert stock.getJSONObject(id).toString().equals(buildings.getJSONObject(id).toString());
        }

        JSONObject existing = template("hostel_luxury", "hotel", 2).put("custom", true);
        JSONObject partial = new JSONObject().put("hostel_luxury", existing)
                .put("hostel", template("hostel", "hotel", 2))
                .put("bush", template("bush", "business", 1))
                .put("merry_go_round", template("merry_go_round", "attraction", 4))
                .put("octopus_ride", template("other", "attraction", 3));
        String unchanged = partial.toString();
        MissionTemplates.configure(partial);
        assert partial.getJSONObject("hostel_luxury") == existing;
        assert unchanged.equals(partial.toString());
    }
}
