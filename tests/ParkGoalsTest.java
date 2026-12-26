package com.atari.mobile.rct4m;

import java.util.HashSet;
import java.util.Set;
import org.json.*;

public final class ParkGoalsTest {
    private static void building(JSONObject items, String type, int price, int income, String... ids)
            throws JSONException {
        for (String id : ids)
            items.put(id, new JSONObject().put("id", id).put("type", type)
                    .put("price_money", price).put("profit_per_minute", income));
    }

    private static JSONObject catalog() throws JSONException {
        JSONObject items = new JSONObject();
        building(items, "attraction", 2000, 100, "roundabout", "ferris_wheel", "octopus_ride",
                "pirate_ship", "haunted_house", "bump_cars");
        building(items, "attraction", 0, 0, "unfinished_ride");
        building(items, "business", 4000, 30, "italian_restaurant", "french_restaurant", "asian_restaurant",
                "kids_restaurant", "seafood_restaurant", "steakhouse_restaurant", "souvenir_shop", "photo_booth",
                "baloon_stand", "atm", "billiards_pool_hall", "restrooms");
        building(items, "stand", 150, 10, "ice_cream_stand", "hotdog_stand", "coffee_stand", "pizza_stand");
        building(items, "stand", 150, 0, "base_foodstand");
        building(items, "hotel", 1250, 15, "hostel", "small_hotel", "medium_hotel", "hotel_3", "hotel_4");
        building(items, "decoration", 50, 0, "flower", "bush", "tree", "small_fountain", "large_fountain", "fountain");
        return items;
    }

    private static JSONObject task(JSONObject quests, int id) throws JSONException {
        return quests.getJSONObject("data").getJSONObject("s" + id).getJSONArray("actions_queue").getJSONObject(0);
    }

    public static void main(String[] args) throws Exception {
        JSONObject items = catalog();
        JSONObject config = new JSONObject().put("buildings_list", items);
        ParkGoals.configure(config);
        JSONObject quests = config.getJSONObject("quests");
        String first = quests.toString();
        ParkGoals.configure(config);
        assert config.getJSONObject("quests").similar(quests);
        assert quests.similar(new JSONObject(first));

        JSONArray sequence = quests.getJSONArray("sequence");
        JSONObject data = quests.getJSONObject("data");
        assert sequence.length() == 25 && data.length() == 25;
        Set<Integer> seen = new HashSet<>();
        for (int i = 0; i < sequence.length(); ++i) {
            int id = sequence.getInt(i);
            // Four means "tutorial finished" and 187 a mission in the client.
            assert id > 1000 && seen.add(id);
            JSONObject goal = data.getJSONObject("s" + id);
            assert goal.getInt("id") == id && "normal".equals(goal.getString("type"));
            assert goal.getInt("level") == 1 && goal.getInt("weight") == 1;
            assert goal.getInt("award_money") >= 300 && goal.getInt("award_money") <= 5000;
            assert goal.getInt("award_premium") == 0;
            assert goal.getInt("completion_xp") > 0 && goal.getInt("completion_xp") <= 100;
            assert goal.getInt("npc") >= 1 && goal.getInt("npc") <= 3;
            assert goal.getString("icon").endsWith(".png");
            assert goal.getString("name").length() <= 24 && goal.getString("description").length() <= 48;
            JSONObject task = task(quests, id);
            JSONArray known = task.optJSONArray("structure_id");
            if (known != null) {
                assert known.length() > 0;
                for (int n = 0; n < known.length(); ++n) assert items.has(known.getString(n));
            }
            JSONArray link = goal.optJSONArray("link");
            if (link != null) {
                assert "marketplace".equals(link.getJSONObject(0).getString("target"));
                int page = link.getJSONObject(1).getJSONObject("params").getInt("shop_type");
                assert page >= 1 && page <= 6 && page != 5;
                assert !link.getJSONObject(1).getString("target").isEmpty();
            }
        }
        JSONArray rides = task(quests, 1002).getJSONArray("structure_id");
        assert rides.length() == 6 && "bump_cars".equals(rides.getString(0)) && "roundabout".equals(rides.getString(5));
        assert "different".equals(task(quests, 1019).getString("build_type")) && task(quests, 1019).getInt("count") == 5;
        assert !task(quests, 1025).has("build_type");
        assert task(quests, 1004).getJSONArray("structure_id").length() == 6 + 12 + 4 + 5;
        assert task(quests, 1005).getJSONArray("material").length() == 4;
        assert task(quests, 1015).getInt("value") == 25000;

        // Goals that a reduced catalog cannot complete are left out.
        for (String gone : new String[] {"haunted_house", "coffee_stand", "bump_cars"}) items.remove(gone);
        ParkGoals.configure(config);
        data = config.getJSONObject("quests").getJSONObject("data");
        assert !data.has("s1014") && !data.has("s1016") && !data.has("s1019") && data.has("s1008");
        assert config.getJSONObject("quests").getJSONArray("sequence").length() == 22;
        JSONObject empty = new JSONObject();
        ParkGoals.configure(empty);
        assert !empty.has("quests");
    }
}
