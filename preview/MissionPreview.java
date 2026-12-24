package com.atari.mobile.rct4m;

import java.io.*;
import org.json.*;

/** One experimental mission on a disposable profile. Never compiled into the installer. */
final class MissionPreview {
    static final String MAPS = "Bundle/Tycoon/challenge_maps_config.json";
    private static final String[] SCENERY = {
        "bench_1", "flag_1", "flower_pot_2", "lamp_post", "terrace_1", "tree_3"
    };

    static void configure(JSONObject config) throws JSONException {
        JSONObject settings = config.getJSONObject("settings");
        JSONObject buildings = config.getJSONObject("buildings_list");
        JSONObject bush = buildings.getJSONObject("bush");
        if (!"decoration".equals(bush.optString("type"))) throw new JSONException("Unknown scenery");
        for (String id : SCENERY) {
            if (buildings.has(id)) continue;
            // Resolve placed objects without adding new shop cards or earning XP.
            JSONObject item = new JSONObject(bush.toString());
            item.put("id", id).put("name", id.replace('_', ' ')).put("asset_path", id)
                    .put("completion_xp", 0).put("price_money", 0).put("price_premium", 0)
                    .put("rotation", 0);
            buildings.put(id, item);
        }
        settings.put("challenges_feature_enabled", 1);
        settings.put("world_map_challenge_slots_config_v1_10_0", "{\"1\":0}");
        settings.put("world_map_chapters_config_v1_10_0",
                "[{\"id\":1,\"challengeIds\":[0],\"dependentByChapterIds\":[],\"rewards\":[]}]");
    }

    // The client ignores challenge replies that do not match its outstanding request.
    static String correlate(String module, String requestId, String raw) throws JSONException {
        if (!("GetCompletedChallenges".equals(module) || "SetCompletedChallenges".equals(module))
                || requestId == null || requestId.length() > 256 || raw == null) return raw;
        JSONObject response = new JSONObject(raw);
        if (!"OK".equals(response.optString("status")) || response.has("requestId")) return raw;
        return response.put("requestId", requestId).toString();
    }

    static String adapt(String raw, InputStream localMaps) throws IOException, JSONException {
        ByteArrayOutputStream copy = new ByteArrayOutputStream();
        try (InputStream in = localMaps) {
            byte[] buffer = new byte[16384];
            int count;
            while ((count = in.read(buffer)) != -1) copy.write(buffer, 0, count);
        }
        JSONObject first = new JSONObject(copy.toString("UTF-8")).getJSONArray("data").getJSONObject(0);
        JSONObject reply = new JSONObject(raw);
        JSONObject scenarios = reply.getJSONObject("challengesConfig");
        JSONObject maps = reply.getJSONObject("challengeMapsConfig");
        JSONObject mission = scenarios.getJSONObject("data").getJSONArray("data").getJSONObject(0);
        if (mission.getInt("id") != 0 || !"mission_01".equals(mission.getString("name"))
                || first.getInt("challengeId") != 0 || !first.getJSONObject("state").has("parkState"))
            throw new JSONException("Unexpected mission or map");
        // This client expects parallel arrays, without the inner checksum envelope.
        scenarios.put("data", new JSONArray().put(mission));
        maps.put("data", new JSONArray().put(first));
        return reply.toString();
    }
}
