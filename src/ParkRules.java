package com.atari.mobile.rct4m;

import org.json.*;
import java.util.Iterator;

/** Offline policy for one active park. Times in player saves are Unix seconds. */
final class ParkRules {
    static final long LIMIT = 8 * 3600;
    static final long MIN_DATE = 1577836800L;
    static final int COINS_PER_TICKET = 250;
    static final int SERVICE_SECONDS = 4 * 3600;
    private static final int BASE_LEVELS = 60;
    private static final int LAST_CHALLENGE_LEVEL = 84;

    static int income(long seconds, int perMinute, int capacity) {
        if (seconds < 1 || perMinute <= 0 || capacity <= 0) return 0;
        return (int)Math.min(capacity, Math.min(seconds, LIMIT) * perMinute / 60L);
    }

    private static void serviceInterval(JSONObject item) throws JSONException {
        if (item.optInt("breakdown_time_init") <= 0) item.put("breakdown_time_init", SERVICE_SECONDS);
        if (item.optInt("breakdown_time_min") <= 0)
            item.put("breakdown_time_min", Math.min(3600, item.getInt("breakdown_time_init")));
        if (!item.has("breakdown_decay")) item.put("breakdown_decay", 0);
    }

    // This runs both on fresh server data and on already tuned device caches.
    // Absolute limits keep prices, rewards and timers stable across restarts.
    private static void balanceBuilding(JSONObject item, String type) throws JSONException {
        switch (type) {
            case "attraction": case "business": case "stand": case "hotel":
            case "decoration": case "booth": case "gift": case "coaster":
                break;
            default: return;
        }
        int coins = item.optInt("price_money");
        int duration = item.optInt("build_time");
        if (duration > 0)
            item.put("build_time", Math.min(duration, Math.max(5, Math.min(60, coins / 100))));
        int rate = item.optInt("profit_per_minute");
        if (rate <= 0 || coins <= 0) return;
        // Provide room for up to half the price or an hour of earnings.
        int minimum = (int)Math.min((coins + 1L) / 2, rate * 60L);
        item.put("money_capacity", Math.max(minimum, item.optInt("money_capacity")));
        int xp = Math.min(100, Math.max(5, coins / 60));
        item.put("completion_xp", Math.max(xp, item.optInt("completion_xp")));
    }

    private static int levelThreshold(int number) {
        int n = number - 2;
        return 100 + 150 * n + 5 * n * (n - 1);
    }

    private static void balanceLevels(JSONObject levels) throws JSONException {
        if (levels == null) return;
        boolean complete = levels.length() == BASE_LEVELS && levels.optJSONObject("1") != null;
        for (int number = 2; number <= BASE_LEVELS; ++number) {
            JSONObject level = levels.optJSONObject(Integer.toString(number));
            if (level == null) {
                complete = false;
                continue;
            }
            int ceiling = levelThreshold(number);
            if (level.optInt("xp") > ceiling) level.put("xp", ceiling);
            if (!level.has("xp")) complete = false;
            level.put("award_money", Math.max(500, level.optInt("award_money")));
            level.put("award_premium", Math.max(15, level.optInt("award_premium")));
        }
        // The bundled scenario gates reach 84. Only extend the complete base
        // table. Leave partial tables, custom extensions and saved XP alone.
        if (!complete) return;
        for (int number = BASE_LEVELS + 1; number <= LAST_CHALLENGE_LEVEL; ++number) {
            levels.put(Integer.toString(number), new JSONObject().put("xp", levelThreshold(number))
                    .put("award_money", 500).put("award_premium", 15));
        }
    }

    // Offline ride balance. The stock adapter omits these fields, so every
    // attraction reads zero and the coaster scorer has no usable weights.
    private static void attractionRating(String id, JSONObject item) throws JSONException {
        if (item.has("excitement_rate")) return;
        double rating;
        switch (id) {
            case "merry_go_round": rating = 3; break;
            case "roundabout": rating = 3.5; break;
            case "panorama_tower": rating = 4; break;
            case "chain_carousel": case "bump_cars": rating = 4.5; break;
            case "ferris_wheel": case "4d_cinema": rating = 5; break;
            case "haunted_house": rating = 5.5; break;
            case "pirate_ship": case "octopus_ride": rating = 6; break;
            case "spinning_hammer": rating = 7; break;
            case "freefall_dropzone": rating = 7.5; break;
            default: return;
        }
        item.put("excitement_rate", rating);
    }

    private static void coasterRating(String material, JSONObject item) throws JSONException {
        int ceiling;
        switch (material) {
            case "wooden": ceiling = 7; break;
            // The offline substitutes must cover 8.8 on steel and 9 on titanium.
            case "steel":
            case "titanium":
            case "carbon_fiber": ceiling = 10; break;
            default: return;
        }
        // The client scales each track statistic, then averages the six
        // contributions. Preserve any custom rating curve as a unit.
        if (item.has("ratio_max") || item.has("ratio_min")) return;
        String[] names = {"length", "avg_deviation", "avg_force", "max_force", "avg_speed", "max_speed"};
        int[] targets = {3000, 12, 3, 6, 40, 80};
        int[] weights = {30, 15, 10, 10, 15, 20};
        for (String name : names)
            if (item.has("stats_" + name) || item.has("stats_" + name + "_influence")) return;
        item.put("ratio_min", 0.5).put("ratio_max", ceiling);
        for (int i = 0; i < names.length; i++) {
            item.put("stats_" + names[i], targets[i]);
            item.put("stats_" + names[i] + "_influence", weights[i]);
        }
    }

    // Apply the same prices to the downloaded configuration and the device cache.
    static void prices(JSONObject config) throws JSONException {
        JSONObject items = config.optJSONObject("buildings_list");
        if (items == null) return;
        for (Iterator<String> keys = items.keys(); keys.hasNext();) {
            String id = keys.next();
            JSONObject item = items.optJSONObject(id);
            if (item == null) continue;
            // The legacy configuration omits the breakdown interval, causing
            // newly repaired rides to break again within seconds.
            String type = item.optString("type");
            if ("attraction".equals(type)) attractionRating(id, item);
            if ("attraction".equals(type) || "coaster".equals(type)) serviceInterval(item);
            // The food type panel reads both dates without checking for them. The
            // game closed there. They only matter for limited offers.
            if ("stand".equals(type) && !item.has("valid_from")) item.put("valid_from", 0);
            if ("stand".equals(type) && !item.has("valid_to")) item.put("valid_to", 0);
            int tickets = item.optInt("price_premium");
            if (tickets > 0) {
                long coins = item.optInt("price_money") + (long)tickets * COINS_PER_TICKET;
                item.put("price_money", (int)Math.min(Integer.MAX_VALUE, coins));
                item.put("price_premium", 0);
            }
            balanceBuilding(item, type);
        }
        JSONObject materials = config.optJSONObject("coaster_material_settings");
        if (materials != null) for (Iterator<String> keys = materials.keys(); keys.hasNext();) {
            String name = keys.next();
            JSONObject material = materials.optJSONObject(name);
            if (material != null) {
                serviceInterval(material);
                coasterRating(name, material);
            }
        }
        JSONObject shops = config.optJSONObject("shop_list");
        if (shops != null) for (Iterator<String> keys = shops.keys(); keys.hasNext();) {
            JSONObject category = shops.optJSONObject(keys.next());
            JSONArray rows = category == null ? null : category.optJSONArray("items");
            if (rows == null) continue;
            for (int i = 0; i < rows.length(); ++i) {
                JSONObject row = rows.optJSONObject(i);
                JSONObject item = row == null ? null : items.optJSONObject(row.optString("id"));
                if (item != null && item.optInt("price_money") > 0 && item.optInt("price_premium") == 0)
                    row.put("cost", item.optInt("price_money") + "$");
            }
        }
        balanceLevels(config.optJSONObject("level_xp_table"));
    }

    static int settle(JSONObject park, JSONObject player, JSONObject config, long since, long now)
            throws JSONException {
        if (since < MIN_DATE || now <= since || now > Integer.MAX_VALUE) return 0;
        JSONArray buildings = park.getJSONArray("buildings_data");
        JSONObject items = config.getJSONObject("buildings_list");
        boolean open = park.getJSONObject("park_info").optBoolean("park_opened", false);
        int balance = player.getInt("money");
        if (balance < 0) return 0;
        int paid = 0;
        for (int i = 0; i < buildings.length(); ++i) {
            JSONObject b = buildings.getJSONObject(i);
            int state = b.optInt("state");
            if (state == 32) {
                // The engine owns the finish button and XP. Keep the original start
                // instant so the full time away counts, even beyond the income cap.
                long start = b.optLong("buildingTimeStamp");
                int duration = b.optInt("build_time");
                if (start >= MIN_DATE && start <= since && duration > 0 && now - start >= duration) {
                    b.put("buildingTimeStamp", now - duration);
                }
                continue;
            }
            if (!open || state != 64 || b.optBoolean("forceBreakdown") || b.optBoolean("isUpgrade"))
                continue;
            // A repaired ride can keep both historical breakdown timestamps.
            long broken = Math.max(b.optLong("breakdownStart"), b.optLong("break_started"));
            long maintained = b.optLong("last_maintained");
            if (broken > 0 && (maintained <= broken || maintained > now)) continue;
            JSONObject item = items.optJSONObject(b.optString("id"));
            if (item == null) continue;
            long from = Math.max(since, b.optLong("collectTimeStamp"));
            if (broken > 0) from = Math.max(from, maintained);
            int coins = income(now - from, item.optInt("profit_per_minute"), item.optInt("money_capacity"));
            coins = Math.min(coins, Integer.MAX_VALUE - balance - paid);
            if (coins > 0) {
                paid += coins;
                b.put("collectTimeStamp", now);
            }
        }
        if (paid > 0) player.put("money", balance + paid);
        return paid;
    }
}
