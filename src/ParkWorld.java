package com.atari.mobile.rct4m;

import java.io.*;
import org.json.*;

/** The world map needs a slot definition and a serialized summary of its park. */
final class ParkWorld {
    static void configure(JSONObject settings) throws JSONException {
        // No online corporation, ocean trading or ship auction is available offline.
        settings.put("corporation_feature_enabled", 0);
        if (!settings.has("world_map_parks_config"))
            settings.put("world_map_parks_config", "{\"0\":1}");
        if (!settings.has("world_map_friends_config_1"))
            settings.put("world_map_friends_config_1", "[]");
    }

    // The V2 loader reads both ParkInfo and Player from player_data. The local
    // adapter keeps the park in a separate V3 block. Bridge only the response.
    static String restoreValue(String raw) {
        if (raw == null) return null;
        try {
            JSONObject reply = new JSONObject(raw);
            if (!"OK".equals(reply.opt("status")) || !"v2PullState".equals(reply.opt("module"))
                    || !(reply.opt("data") instanceof String)) return raw;
            String id = reply.optString("parkId");
            if (!id.matches("[1-9][0-9]{0,9}")) return raw;
            JSONObject save = new JSONObject(reply.getString("data"));
            JSONObject info = save.getJSONObject("park_info");
            JSONObject player = save.getJSONObject("player_data");
            if (info.has("park_id") && !id.equals(info.optString("park_id"))) return raw;
            boolean changed = false;
            // The client only lists goals after it has read this record. A starter
            // park has none, so its Goals window stayed empty until a restart.
            if (!player.has("quests_progress")) {
                player.put("quests_progress", new JSONObject().put("completed", new JSONArray())
                        .put("in_progress", new JSONArray()).put("in_progress_daily", new JSONArray()));
                changed = true;
            }
            // The ARM32 client reads a signed decimal long. Never substitute
            // tycoon_value, which can include more than one park.
            String value = info.optString("park_value");
            if (!player.has("park_value") && value.matches("[1-9][0-9]{0,9}")
                    && Long.parseLong(value) <= Integer.MAX_VALUE) {
                player.put("park_value", value);
                changed = true;
            }
            return changed ? reply.put("data", save.toString()).toString() : raw;
        } catch (JSONException invalid) {
            return raw;
        }
    }

    private static JSONObject details(File dir, String id, boolean starter) throws IOException, JSONException {
        File park = new File(dir, "rct4m_park_" + id + ".json");
        // The first map request can precede the first push. A missing summary
        // makes the guest offer to buy the slot it already owns.
        if (starter && !park.exists()) return new JSONObject();
        long length = park.length();
        if (length == 0 || length > 8 * 1024 * 1024) return null;
        byte[] bytes = new byte[(int) length];
        try (DataInputStream input = new DataInputStream(new FileInputStream(park))) {
            input.readFully(bytes);
            if (input.read() != -1) return null;
        }
        JSONObject info = new JSONObject(new String(bytes, "UTF-8")).getJSONObject("park_info");
        // A normal push omits park_id. The file name still identifies the slot.
        if (info.has("park_id") && !id.equals(info.optString("park_id"))) return null;
        return info;
    }

    static String adapt(String raw, File dir) {
        if (raw == null || dir == null) return raw;
        try {
            JSONObject result = new JSONObject(raw);
            if (!"OK".equals(result.optString("status"))) return raw;
            JSONArray parks = result.getJSONArray("userParks");
            JSONObject home = null;
            for (int i = 0; i < parks.length(); i++) {
                JSONObject row = parks.getJSONObject(i);
                if (!"0".equals(row.optString("slot_id"))) continue;
                if (home != null) return raw;
                home = row;
            }
            if (home == null || home.has("signature")) return raw;
            String id = home.optString("id");
            if (!id.matches("[0-9]{1,10}")) return raw;
            boolean starter = parks.length() == 1 && "1".equals(id)
                && id.equals(result.optString("user_default_park"));
            JSONObject info = details(dir, id, starter);
            if (info == null) return raw;
            String name = info.optString("encoded_park_name", "");
            // New parks can still have a blank name in the first saved state.
            if (name.isEmpty() && "Tycoon Park".equals(home.optString("name")))
                name = "VHljb29uIFBhcms=";
            JSONObject summary = new JSONObject()
                .put("park_value", info.optLong("park_value"))
                .put("encoded_park_name", name)
                .put("visitors", info.optInt("visitors"))
                .put("daily_joy_timestamp", info.optLong("joy_daily_timestamp"));
            home.put("signature", summary.toString());
            // The client reads this flag from the row. The adapter supplies a root ID.
            if (!home.has("user_default_park") && result.has("user_default_park"))
                home.put("user_default_park", id.equals(result.optString("user_default_park")) ? 1 : 0);
            return result.toString();
        } catch (IOException | JSONException | SecurityException invalid) {
            return raw;
        }
    }
}
