package com.atari.mobile.rct4m;

import java.io.ByteArrayInputStream;
import org.json.*;

public final class MissionPreviewTest {
    public static void main(String[] args) throws Exception {
        String completed = new JSONObject().put("status", "OK").put("completedChallenges",
                new JSONArray().put(new JSONObject().put("challengeId", 0).put("rating", 3))).toString();
        for (String module : new String[]{"GetCompletedChallenges", "SetCompletedChallenges"}) {
            String reply = MissionPreview.correlate(module, "request-1", completed);
            JSONObject parsed = new JSONObject(reply);
            assert parsed.getString("requestId").equals("request-1");
            assert parsed.getJSONArray("completedChallenges").getJSONObject(0).getInt("rating") == 3;
            assert MissionPreview.correlate(module, "other", reply).equals(reply);
            assert MissionPreview.correlate(module, null, completed).equals(completed);
            String failed = new JSONObject().put("status", "ERROR").toString();
            assert MissionPreview.correlate(module, "id", failed).equals(failed);
        }
        assert MissionPreview.correlate("v3PullState", "request-1", completed).equals(completed);
        JSONObject bush = new JSONObject().put("type", "decoration").put("price_money", 30);
        JSONObject buildings = new JSONObject().put("bush", bush).put("bench_1", new JSONObject().put("keep", 1));
        JSONObject config = new JSONObject().put("settings", new JSONObject()).put("buildings_list", buildings);
        MissionPreview.configure(config);
        MissionPreview.configure(config);
        assert buildings.length() == 7;
        assert buildings.getJSONObject("bench_1").getInt("keep") == 1;
        assert bush.getInt("price_money") == 30;
        assert buildings.getJSONObject("tree_3").getInt("price_money") == 0;
        JSONObject settings = config.getJSONObject("settings");
        assert new JSONObject(settings.getString("world_map_challenge_slots_config_v1_10_0")).getInt("1") == 0;
        JSONObject first = new JSONObject().put("id", 0).put("name", "mission_01").put("minLevel", 8);
        JSONObject rows = new JSONObject().put("data", new JSONArray().put(first).put(new JSONObject()));
        JSONObject configBlock = new JSONObject().put("data", rows).put("checksum", "keep");
        String raw = new JSONObject().put("challengesConfig", configBlock)
                .put("challengeMapsConfig", new JSONObject()).put("home", 1).toString();
        JSONObject map = new JSONObject().put("challengeId", 0)
                .put("state", new JSONObject().put("parkState", "synthetic"));
        JSONObject maps = new JSONObject().put("data", new JSONArray().put(map).put(new JSONObject()));
        JSONObject result = new JSONObject(MissionPreview.adapt(raw,
                new ByteArrayInputStream(maps.toString().getBytes("UTF-8"))));
        JSONObject scenarios = result.getJSONObject("challengesConfig");
        assert scenarios.getString("checksum").equals("keep");
        assert scenarios.getJSONArray("data").length() == 1;
        assert scenarios.getJSONArray("data").getJSONObject(0).getInt("minLevel") == 8;
        assert result.getJSONObject("challengeMapsConfig").getJSONArray("data").length() == 1;
        assert result.getInt("home") == 1;
        map.put("challengeId", 4);
        try {
            MissionPreview.adapt(raw, new ByteArrayInputStream(maps.toString().getBytes("UTF-8")));
            throw new AssertionError("Mismatched map accepted");
        } catch (JSONException expected) {
            assert expected.getMessage().contains("Unexpected mission");
        }
    }
}
