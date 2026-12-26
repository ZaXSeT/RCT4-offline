package com.atari.mobile.rct4m;

import org.json.*;

/** Keep shopping filters independent of guest demand and road subtypes. */
final class ParkCatalog {
    private ParkCatalog() {}

    private static void classify(JSONObject items, JSONObject shops, String name) throws JSONException {
        JSONObject category = shops.optJSONObject(name);
        JSONArray cards = category == null ? null : category.optJSONArray("items");
        if (cards == null) return;
        for (int i = 0; i < cards.length(); i++) {
            JSONObject card = cards.optJSONObject(i);
            if (card == null) continue;
            String id = card.optString("id");
            JSONObject item = items.optJSONObject(id);
            if (item == null || !item.optString("filter").isEmpty()) continue;
            String group;
            if (name.equals("decorations")) {
                if (id.equals("tree") || id.equals("flower") || id.equals("bush")) group = "greenhouse";
                else if (id.endsWith("fountain") || id.equals("exhibition")) group = "stone";
                else if (id.startsWith("road_") || id.equals("water_id")) group = "other";
                else continue;
            } else if (name.equals("food_stands") || id.equals("base_foodstand")) group = "food_stands";
            else if (id.endsWith("_restaurant")) group = "restaurants";
            else group = "businesses";
            item.put("filter", group);
        }
    }

    static void configure(JSONObject items, JSONObject shops) throws JSONException {
        if (shops == null) return;
        classify(items, shops, "businesses");
        classify(items, shops, "food_stands");
        classify(items, shops, "decorations");
        addQueues(items);
    }

    // Every finished coaster is stored as an upload for sharing. The shop expects
    // a card with a material instead and the client closes without one, for example
    // on the Steel tab. Leave the stored file alone and send only complete cards.
    static String templates(String raw) {
        try {
            JSONObject reply = new JSONObject(raw);
            JSONArray stored = reply.optJSONArray("templates");
            if (stored == null) return raw;
            JSONArray cards = new JSONArray();
            for (int i = 0; i < stored.length(); i++) {
                JSONObject card = stored.optJSONObject(i);
                if (card != null && !card.optString("material").isEmpty()) cards.put(card);
            }
            return cards.length() == stored.length() ? raw : reply.put("templates", cards).toString();
        } catch (JSONException invalid) {
            return raw;
        }
    }

    private static void addQueues(JSONObject items) throws JSONException {
        JSONObject road = items.optJSONObject("road_1_0");
        if (road == null || !"road".equals(road.optString("type"))
                || !"road_1_0".equals(road.optString("id"))) return;
        // The local queue art contains endpoints and bends but no intersections.
        int[] masks = {0, 1, 2, 3, 4, 5, 6, 8, 9, 10, 12};
        for (int style = 1; style <= 3; ++style) {
            String line = "queue_line_" + style;
            for (int mask : masks)
                queuePiece(items, road, line + "_" + mask, line, "Queue " + style, 10 * style);
            String in = "entrance_booth_" + style;
            String out = "exit_booth_" + style;
            queuePiece(items, road, in, in, "Entrance", 0);
            queuePiece(items, road, out, out, "Exit", 0);
        }
        // The center is a building, separate from the road segments.
        if (!items.has("queue_line_center")) {
            String center = "queue_line_center";
            queuePiece(items, road, center, center, "Queue Center", 0);
            JSONObject hub = items.getJSONObject(center);
            hub.put("type", "research").put("subtype", "").put("size", new JSONArray().put(3).put(3));
            hub.remove("road");
        }
    }

    private static void queuePiece(JSONObject items, JSONObject road, String id, String pack,
                                   String title, int cost) throws JSONException {
        if (items.has(id)) return;
        JSONObject item = new JSONObject(road.toString());
        item.put("id", id).put("asset_path", pack).put("name", title)
            .put("subtype", "queue_line").put("level_gate", 0).put("level_gate_displayed", 0)
            .put("price_money", cost).put("price_premium", 0)
            .put("completion_xp", 0).put("build_time", 0).put("visitors_attraction", 0)
            .put("money_capacity", 0).put("profit_per_minute", 0);
        items.put(id, item);
    }
}
