package com.atari.mobile.rct4m;

import org.json.*;
import java.util.Iterator;

/**
 * Goals for the client's own quest system. The original list came from the online
 * service, so these goals, texts and rewards are new. The client keeps the progress
 * and the finished IDs in the park save. Never reuse or renumber an ID.
 */
final class ParkGoals {
    private static final String[] PLANTS = {"flower", "bush", "tree"};
    private static final String[] STANDS =
            {"base_foodstand", "ice_cream_stand", "hotdog_stand", "coffee_stand", "pizza_stand"};
    private static final String[] TABLES = {"italian_restaurant", "french_restaurant", "asian_restaurant",
            "kids_restaurant", "seafood_restaurant", "steakhouse_restaurant"};
    private static final String[] SHOPS =
            {"souvenir_shop", "photo_booth", "baloon_stand", "atm", "billiards_pool_hall"};
    private static final String[] FOUNTAINS = {"small_fountain", "large_fountain", "fountain"};
    private static final String[] HOTELS = {"hostel", "small_hotel", "medium_hotel", "hotel_3", "hotel_4"};
    private static final String[] LARGE_HOTELS = {"hotel_3", "hotel_4"};

    // Shop pages of the client.
    private static final int RIDES = 1, BUSINESS = 2, HOTEL = 3, DECORATION = 4, COASTERS = 6;

    private final JSONObject items;
    private final JSONArray sequence = new JSONArray();
    private final JSONObject data = new JSONObject();

    private ParkGoals(JSONObject items) { this.items = items; }

    static void configure(JSONObject config) throws JSONException {
        JSONObject items = config.optJSONObject("buildings_list");
        if (items != null) config.put("quests", new ParkGoals(items).list());
    }

    private JSONObject list() throws JSONException {
        JSONArray rides = ids("attraction"), income = ids(null);
        add(1001, "Green fingers", "Plant 5 flowers, bushes or trees.", "flowery_rest_stop", 300, 10,
                shop(DECORATION, "greenhouse"), build(PLANTS, 5));
        add(1002, "First thrills", "Build a new ride.", "Ico0002", 500, 20, shop(RIDES, "all"), build(rides, 1));
        add(1003, "Snack time", "Build 2 food stands.", "hold_the_pickles", 300, 10,
                shop(BUSINESS, "food_stands"), build(STANDS, 2));
        add(1004, "Payday", "Collect coins from your buildings 5 times.", "welcome_to_fun", 500, 15, null,
                structures("harvest", income, 5));
        add(1005, "On the rails", "Build a roller coaster and open it.", "Ico01", 1000, 40,
                shop(COASTERS, "all"), coaster("wooden", "steel", "titanium", "carbon_fiber"));
        add(1006, "Room for the night", "Build a hotel.", "Ico0001", 500, 20, shop(HOTEL, "all"), build(HOTELS, 1));
        add(1007, "Clean and tidy", "Build 2 restrooms.", "Ico0011", 500, 15,
                shop(BUSINESS, "businesses"), build(new String[] {"restrooms"}, 2));
        add(1008, "Something for everyone", "Build 2 different rides.", "Ico0007", 1000, 30,
                shop(RIDES, "all"), different(build(rides, 2)));
        add(1009, "Cool water", "Build 2 fountains.", "wilderness_preserve", 500, 15,
                shop(DECORATION, "stone"), build(FOUNTAINS, 2));
        add(1010, "Dinner is served", "Build a restaurant.", "Ico0008", 1000, 30,
                shop(BUSINESS, "restaurants"), build(TABLES, 1));
        add(1011, "Nerves of steel", "Build a Steel Coaster and open it.", "Ico10", 1000, 40,
                shop(COASTERS, "all"), coaster("steel"));
        add(1012, "Shopping trip", "Build 2 shops, for example a Souvenir Shop.", "dream_car", 1000, 20,
                shop(BUSINESS, "businesses"), build(SHOPS, 2));
        add(1013, "Shade for everyone", "Plant 10 trees.", "resting_spot", 1000, 15,
                shop(DECORATION, "greenhouse"), build(new String[] {"tree"}, 10));
        add(1014, "Coffee break", "Build 2 Coffee Stands.", "coffee_time", 300, 10,
                shop(BUSINESS, "food_stands"), build(new String[] {"coffee_stand"}, 2));
        add(1015, "Worth a visit", "Reach a park value of $25,000.", "queens_residence", 2000, 40,
                shop(RIDES, "all"), value(25000));
        add(1016, "Ghost stories", "Build a Haunted House.", "enchanted_forest", 1000, 25,
                shop(RIDES, "all"), build(new String[] {"haunted_house"}, 1));
        add(1017, "The big sleep", "Build a Large Hotel or a Plaza.", "Ico0005", 2000, 40,
                shop(HOTEL, "all"), build(LARGE_HOTELS, 1));
        add(1018, "Titanium dream", "Build a Titanium Coaster and open it.", "Ico11", 1000, 50,
                shop(COASTERS, "all"), coaster("titanium"));
        add(1019, "Ride collector", "Build 5 different rides.", "Ico07", 3000, 60,
                shop(RIDES, "all"), different(build(rides, 5)));
        add(1020, "World kitchen", "Build 3 different restaurants.", "quiero_burrito", 4000, 60,
                shop(BUSINESS, "restaurants"), different(build(TABLES, 3)));
        add(1021, "Lighter than air", "Build a Carbon Fiber Coaster and open it.", "blast_off", 2000, 50,
                shop(COASTERS, "all"), coaster("carbon_fiber"));
        add(1022, "Busy hands", "Collect coins from your buildings 50 times.", "Ico15", 3000, 50, null,
                structures("harvest", income, 50));
        add(1023, "A sea of flowers", "Plant 25 flowers.", "rosey_outlook", 2000, 30,
                shop(DECORATION, "greenhouse"), build(new String[] {"flower"}, 25));
        add(1024, "Worth a fortune", "Reach a park value of $100,000.", "bright_idea", 5000, 100,
                shop(RIDES, "all"), value(100000));
        add(1025, "Park of dreams", "Build 10 new rides.", "paradise_park", 5000, 100,
                shop(RIDES, "all"), build(rides, 10));
        return new JSONObject().put("sequence", sequence).put("data", data);
    }

    // The window lays its reward list out for XP and coins together.
    private void add(int id, String name, String text, String icon, int coins, int xp,
                     JSONArray link, JSONObject task) throws JSONException {
        if (task == null) return;
        JSONObject goal = new JSONObject().put("id", id).put("type", "normal").put("level", 1)
                .put("name", name).put("description", text).put("aim", text).put("icon", icon + ".png")
                .put("npc", id % 3 + 1).put("weight", 1).put("award_money", coins).put("award_premium", 0)
                .put("completion_xp", xp).put("actions_queue", new JSONArray().put(task));
        if (link != null) goal.put("link", link);
        data.put("s" + id, goal);
        sequence.put(id);
    }

    private static JSONArray shop(int page, String filter) throws JSONException {
        String[] targets = {"", "attraction", "business", "hotel", "decoration", "", "coaster"};
        return new JSONArray().put(new JSONObject().put("target", "marketplace"))
                .put(new JSONObject().put("target", targets[page])
                        .put("params", new JSONObject().put("shop_type", page).put("filter", filter)));
    }

    // Building IDs in a fixed order: one type that has a price, or everything with an income.
    private JSONArray ids(String type) throws JSONException {
        String[] found = new String[items.length()];
        int size = 0;
        for (Iterator<String> keys = items.keys(); keys.hasNext();) {
            String id = keys.next();
            JSONObject item = items.optJSONObject(id);
            if (item == null || (type == null ? item.optInt("profit_per_minute") <= 0
                    : !type.equals(item.optString("type")) || item.optInt("price_money") <= 0)) continue;
            int at = size++;
            for (; at > 0 && found[at - 1].compareTo(id) > 0; --at) found[at] = found[at - 1];
            found[at] = id;
        }
        JSONArray list = new JSONArray();
        for (int i = 0; i < size; ++i) list.put(found[i]);
        return list;
    }

    private JSONObject build(String[] ids, int count) throws JSONException {
        JSONArray known = new JSONArray();
        for (int i = 0; i < ids.length; ++i) if (items.has(ids[i])) known.put(ids[i]);
        return build(known, count);
    }

    private static JSONObject build(JSONArray ids, int count) throws JSONException {
        return structures("build_complete", ids, count);
    }

    // A goal without any known building could never be finished.
    private static JSONObject structures(String action, JSONArray ids, int count) throws JSONException {
        return ids.length() == 0 ? null : new JSONObject().put("type", "task_structure").put("action", action)
                .put("structure_id", ids).put("count", count);
    }

    private static JSONObject different(JSONObject task) throws JSONException {
        return task == null || task.getJSONArray("structure_id").length() < task.getInt("count")
                ? null : task.put("build_type", "different");
    }

    private static JSONObject coaster(String... materials) throws JSONException {
        JSONArray list = new JSONArray();
        for (int i = 0; i < materials.length; ++i) list.put(materials[i]);
        return new JSONObject().put("type", "task_coaster").put("action", "complete")
                .put("material", list).put("count", 1);
    }

    private static JSONObject value(int amount) throws JSONException {
        return new JSONObject().put("type", "task_park").put("action", "park_value").put("value", amount);
    }
}
