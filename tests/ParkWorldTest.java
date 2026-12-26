package com.atari.mobile.rct4m;

import java.nio.file.*;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import org.json.*;

public final class ParkWorldTest {
    private static void unchanged(String raw) {
        assert raw.equals(ParkWorld.restoreValue(raw));
    }

    private static void restoreValue() throws Exception {
        JSONObject info = new JSONObject().put("park_value", "12300").put("visitors", 42);
        JSONObject player = new JSONObject().put("money", 401).put("premium", 62)
                .put("tycoon_value", "90000").put("xp_points", 25).put("quests_progress", new JSONObject());
        JSONObject save = new JSONObject().put("park_info", info).put("player_data", player)
                .put("buildings_data", new JSONArray().put(new JSONObject().put("id", "test")));
        JSONObject reply = new JSONObject().put("status", "OK").put("module", "v2PullState")
                .put("parkId", "1").put("request_id", "synthetic").put("data", save.toString());
        String result = ParkWorld.restoreValue(reply.toString());
        JSONObject restored = new JSONObject(result);
        JSONObject state = new JSONObject(restored.getString("data"));
        assert "12300".equals(state.getJSONObject("player_data").remove("park_value"));
        assert state.similar(save);
        assert restored.put("data", state.toString()).similar(reply);
        unchanged(result);

        assert ParkWorld.restoreValue(null) == null;
        unchanged("invalid");
        unchanged(reply.put("status", "ERROR").toString());
        unchanged(reply.put("status", "OK").put("module", "v3PullState").toString());
        unchanged(reply.put("module", "v2PullState").put("parkId", "../1").toString());
        unchanged(reply.put("parkId", 1).put("data", save).toString());
        unchanged(reply.put("data", "invalid").toString());
        unchanged(reply.put("data", new JSONObject().put("player_data", player).toString()).toString());
        info.put("park_id", 2);
        unchanged(reply.put("data", save.toString()).toString());
        info.put("park_id", 1);
        player.put("park_value", "300");
        unchanged(reply.put("data", save.toString()).toString());
        player.remove("park_value");
        for (Object invalid : new Object[]{null, JSONObject.NULL, true, 0, -1, 0.5, "", "009", "1e3",
                "10 ", "2147483648", "999999999999999999999999"}) {
            info.put("park_value", invalid);
            unchanged(reply.put("data", save.toString()).toString());
        }
        info.put("park_value", 30);
        restored = new JSONObject(ParkWorld.restoreValue(reply.put("data", save.toString()).toString()));
        state = new JSONObject(restored.getString("data"));
        assert "30".equals(state.getJSONObject("player_data").get("park_value"));

        // A starter park has no goal record and no value yet.
        info.remove("park_value");
        player.remove("quests_progress");
        result = ParkWorld.restoreValue(reply.put("data", save.toString()).toString());
        state = new JSONObject(new JSONObject(result).getString("data"));
        JSONObject goals = (JSONObject) state.getJSONObject("player_data").remove("quests_progress");
        assert goals.length() == 3 && goals.getJSONArray("completed").length() == 0;
        assert goals.getJSONArray("in_progress").length() == 0;
        assert state.similar(save);
        unchanged(result);
        info.put("park_id", 2);
        unchanged(reply.put("data", save.toString()).toString());
        info.remove("park_id");
    }

    public static void main(String[] args) throws Exception {
        restoreValue();
        JSONObject settings = new JSONObject();
        ParkWorld.configure(settings);
        ParkWorld.configure(settings);
        assert settings.length() == 3;
        assert settings.getInt("corporation_feature_enabled") == 0;
        settings.put("corporation_feature_enabled", 1);
        assert new JSONObject(settings.getString("world_map_parks_config")).similar(new JSONObject().put("0", 1));
        assert new JSONArray(settings.getString("world_map_friends_config_1")).length() == 0;
        settings.put("world_map_parks_config", "custom").put("world_map_friends_config_1", "[42]");
        ParkWorld.configure(settings);
        assert settings.getString("world_map_parks_config").equals("custom");
        assert settings.getString("world_map_friends_config_1").equals("[42]");
        assert settings.getInt("corporation_feature_enabled") == 0;

        Path dir = Files.createTempDirectory("world-");
        Path park = dir.resolve("rct4m_park_1.json");
        try {
            JSONObject other = new JSONObject().put("id", "2").put("slot_id", 1);
            JSONObject home = new JSONObject().put("id", "1").put("slot_id", 0).put("name", "Tycoon Park");
            JSONArray rows = new JSONArray().put(other).put(home);
            JSONObject world = new JSONObject().put("status", "OK").put("user_default_park", 1).put("userParks", rows);
            String raw = world.toString();
            assert ParkWorld.adapt(null, dir.toFile()) == null;
            assert "invalid".equals(ParkWorld.adapt("invalid", dir.toFile()));
            assert raw.equals(ParkWorld.adapt(raw, dir.toFile()));
            String initial = new JSONObject().put("status", "OK").put("user_default_park", 1)
                .put("userParks", new JSONArray().put(home)).toString();
            JSONObject first = new JSONObject(ParkWorld.adapt(initial, dir.toFile()))
                .getJSONArray("userParks").getJSONObject(0);
            assert first.getInt("user_default_park") == 1;
            assert new JSONObject(first.getString("signature")).getInt("visitors") == 0;
            assert Files.notExists(park);
            Files.write(park, new byte[]{'{'});
            assert raw.equals(ParkWorld.adapt(raw, dir.toFile()));
            assert initial.equals(ParkWorld.adapt(initial, dir.toFile()));

            JSONObject info = new JSONObject().put("park_value", "1200").put("visitors", 42)
                .put("encoded_park_name", "").put("joy_daily_timestamp", 1700000000);
            JSONObject save = new JSONObject().put("park_info", info).put("private_field", "omit");
            byte[] bytes = save.toString().getBytes(StandardCharsets.UTF_8);
            Files.write(park, bytes);
            String changed = ParkWorld.adapt(raw, dir.toFile());
            assert changed.equals(ParkWorld.adapt(changed, dir.toFile()));
            JSONObject result = new JSONObject(changed);
            assert result.getInt("user_default_park") == 1;
            JSONArray slots = result.getJSONArray("userParks");
            assert slots.length() == 2 && slots.getJSONObject(0).similar(other);
            JSONObject slot = slots.getJSONObject(1);
            assert slot.getInt("user_default_park") == 1;
            JSONObject stats = new JSONObject(slot.getString("signature"));
            assert stats.similar(new JSONObject().put("park_value", 1200).put("visitors", 42)
                .put("daily_joy_timestamp", 1700000000).put("encoded_park_name", "VHljb29uIFBhcms="));
            assert Arrays.equals(bytes, Files.readAllBytes(park));

            info.put("encoded_park_name", "T2Fr").put("park_id", "1");
            Files.write(park, save.toString().getBytes(StandardCharsets.UTF_8));
            world.put("user_default_park", 2);
            slot = new JSONObject(ParkWorld.adapt(world.toString(), dir.toFile())).getJSONArray("userParks").getJSONObject(1);
            assert slot.getInt("user_default_park") == 0;
            assert "T2Fr".equals(new JSONObject(slot.getString("signature")).getString("encoded_park_name"));
            info.put("park_id", "2");
            Files.write(park, save.toString().getBytes(StandardCharsets.UTF_8));
            assert raw.equals(ParkWorld.adapt(raw, dir.toFile()));

            Files.write(park, bytes);
            for (String invalid : new String[]{"", "abc", "../1", "12345678910"}) {
                home.put("id", invalid);
                String bad = world.toString();
                assert bad.equals(ParkWorld.adapt(bad, dir.toFile()));
            }
            home.put("id", "1");
            rows.put(home);
            assert world.toString().equals(ParkWorld.adapt(world.toString(), dir.toFile()));
        } finally {
            Files.deleteIfExists(park);
            Files.delete(dir);
        }
    }
}
