package com.atari.mobile.rct4m;

import java.io.ByteArrayInputStream;
import java.util.*;
import org.json.*;

public final class MissionPreviewTest {
    private static final class History implements MissionPreview.Responder {
        String saved = "[]";
        int writes;

        public String respond(String name, Map<String,String> fields) {
            if ("SetCompletedChallenges".equals(name)) {
                saved = fields.get("completedChallenges");
                writes++;
            }
            return "{\"status\":\"OK\",\"completedChallenges\":" + saved + "}";
        }

        JSONObject send(String data) throws JSONException {
            Map<String, String> fields = new HashMap<>();
            fields.put("requestId", "sync");
            fields.put("completedChallenges", data);
            JSONObject result = new JSONObject(MissionPreview.respond("SetCompletedChallenges", fields, this));
            assert fields.get("completedChallenges").equals(data);
            assert result.getString("requestId").equals("sync");
            return result;
        }
    }

    private static void testHistory() throws Exception {
        History h = new History();
        h.send("[{\"challengeId\":0,\"rating\":3}]");
        h.send("[{\"challengeId\":1,\"rating\":1}]");
        h.send("[{\"challengeId\":1,\"rating\":3},{\"challengeId\":0,\"rating\":1}]");
        JSONArray best = h.send("[]").getJSONArray("completedChallenges");
        assert best.length() == 2;
        for (int i = 0; i < 2; ++i) {
            assert best.getJSONObject(i).getInt("challengeId") == i;
            assert best.getJSONObject(i).getInt("rating") == 3;
        }
        String stable = h.saved;
        for (String bad : new String[]{"bad", "[{}]", "[{\"challengeId\":0,\"rating\":4}]",
                "[{\"challengeId\":0,\"rating\":1.2}]", "[{\"challengeId\":50,\"rating\":3}]"}) {
            try {
                h.send(bad);
                throw new AssertionError("Invalid result accepted");
            } catch (JSONException expected) {
                assert stable.equals(h.saved) && h.writes == 4;
            }
        }
        h.saved = "[{\"challengeId\":49,\"rating\":2,\"extra\":true}]";
        assert h.send("[]").getJSONArray("completedChallenges").getJSONObject(0).getBoolean("extra");
        h.saved = "[{}]";
        try {
            h.send("[]");
            throw new AssertionError("Corrupt history overwritten");
        } catch (JSONException expected) {
            assert h.saved.equals("[{}]") && h.writes == 5;
        }
    }

    private static void testStartup() {
        String home = "{\"module\":\"v2PullState\",\"status\":\"OK\",\"parkId\":1}";
        String world = "{\"status\":\"OK\",\"user_default_park\":\"1\"}";
        MissionPreview.Startup boot = new MissionPreview.Startup();
        assert boot.restore("Login", "{}", "active") == null;
        assert boot.restore("v2PullState", home, "active") == null;
        assert "active".equals(boot.restore("getWorldMap", world, ""));
        assert boot.finished();
        assert boot.restore("v2PullState", home, "stale") == null;
        assert boot.restore("getWorldMap", world, "") == null;
        for (String end : new String[]{"v3PushState", "SetCompletedChallenges", "v2PullState"}) {
            boot = new MissionPreview.Startup();
            assert boot.restore("v2PullState", home, "saved") == null;
            assert boot.restore(end, home, "") == null && boot.finished();
            assert boot.restore("getWorldMap", world, "") == null;
        }
        for (String invalid : new String[]{"{}", "bad", home.replace(":1", ":2")}) {
            boot = new MissionPreview.Startup();
            assert boot.restore("v2PullState", invalid, "saved") == null;
            assert boot.restore("getWorldMap", world, "") == null;
        }
        boot = new MissionPreview.Startup();
        assert boot.restore("v2PullState", home, "saved") == null;
        assert boot.restore("getWorldMap", world, "replacement") == null;
        assert boot.restore("getWorldMap", world, "") == null;
        boot = new MissionPreview.Startup();
        assert boot.restore("v2PullState", home, "saved") == null;
        assert boot.restore("getWorldMap", world.replace("1", "2"), "") == null;
    }

    private static void testTransfer() throws Exception {
        java.nio.file.Path root = java.nio.file.Files.createTempDirectory("mission-test");
        java.io.File dir = root.toFile();
        try {
            java.nio.file.Files.write(root.resolve("rct4m_park_1.json"), new byte[]{1});
            java.nio.file.Files.write(root.resolve("rct4m_state_1.txt"), new byte[]{1});
            String active = "opaque state";
            java.nio.file.Files.write(root.resolve(MissionTransfer.ACTIVE_FILE), active.getBytes("UTF-8"));
            assert MissionTransfer.initial(dir, "").isEmpty();
            java.nio.file.Files.write(root.resolve("rct4m_challenges.json"), "[]".getBytes("UTF-8"));
            assert MissionTransfer.initial(dir, "").equals(active);
            assert MissionTransfer.initial(dir, "new").equals("new");
            java.nio.file.Files.createFile(root.resolve("rct4m_lastpush.json"));
            assert MissionTransfer.initial(dir, "").isEmpty();
            String key = "1234567890abcdef1234567890abcdef";
            String park = new JSONObject().put("status", "OK").put("data", "{}").toString();
            History history = new History();
            for (String invalid : new String[]{"", "../", key}) {
                try {
                    MissionTransfer.export(dir, invalid, park, active, history);
                    throw new AssertionError("Missing transfer request");
                } catch (java.io.IOException expected) { }
            }
            java.nio.file.Files.createDirectory(root.resolve("mission-" + key));
            JSONObject save = new JSONObject(MissionTransfer.export(dir, key, park, active, history));
            assert save.getString("activeMission").equals(active);
            assert save.getJSONArray("missionHistory").length() == 0;
            assert history.writes == 0;
        } finally {
            for (java.io.File f : dir.listFiles()) java.nio.file.Files.delete(f.toPath());
            java.nio.file.Files.delete(root);
        }
    }

    private static void testTextureList() {
        String[] starter = {"hostel", "ice_cream_stand", "gift_shop", "road_1"};
        List<String> packs = Arrays.asList(MissionPreview.texturePacks(starter));
        assert packs.subList(0, 4).equals(Arrays.asList(starter));
        assert packs.size() == new HashSet<>(packs).size();
        for (String id : packs) assert id.matches("[a-z0-9_]{1,48}");
        for (String id : new String[]{"fancy_retro_car_1", "bench_2", "bush_2", "asian_restaurant",
                "bump_cars_up", "hostel_luxury", "chain_carousel", "pirate_ship", "hotdog_stand",
                "photo_booth"}) assert packs.contains(id);
    }

    private static void testShopCatalog() throws Exception {
        JSONObject catalog = new JSONObject();
        for (String id : new String[]{"bush", "water_id", "chain_carousel", "custom_ride",
                                      "flag_1", "centrifuge", "centrifuge_up"})
            catalog.put(id, new JSONObject().put("id", id).put("asset_path", id));
        String original = catalog.toString();
        JSONObject stock = MissionPreview.shopCatalog(catalog);
        assert stock.length() == 4 && stock.has("bush") && stock.has("water_id");
        assert stock.has("chain_carousel") && stock.has("custom_ride");
        assert !stock.has("flag_1") && !stock.has("centrifuge") && !stock.has("centrifuge_up");
        assert catalog.toString().equals(original);
        assert MissionPreview.shopCatalog(stock).toString().equals(stock.toString());
        catalog.getJSONObject("flag_1").put("asset_path", "another");
        assert MissionPreview.shopCatalog(catalog) == catalog;
    }

    public static void main(String[] args) throws Exception {
        testTextureList();
        testShopCatalog();
        testTransfer();
        testStartup();
        testHistory();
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
        MissionPreview.configure(config, null);
        MissionPreview.configure(config, null);
        assert buildings.length() == 8;
        assert buildings.has("flower_pot") && buildings.has("flower_pot_2");
        assert buildings.getJSONObject("bench_1").getInt("keep") == 1;
        assert bush.getInt("price_money") == 30;
        assert buildings.getJSONObject("tree_3").getInt("price_money") == 0;
        JSONObject settings = config.getJSONObject("settings");
        JSONObject slots = new JSONObject(settings.getString("world_map_challenge_slots_config_v1_10_0"));
        assert !slots.has("0") && !slots.has("1");
        assert slots.getInt("2") == 0 && slots.getInt("3") == 1;
        JSONArray chapter = new JSONArray(settings.getString("world_map_chapters_config_v1_10_0"));
        assert chapter.getJSONObject(0).getJSONArray("challengeIds").toString().equals("[0,1,2,3,4,5,6]");
        JSONArray complete = new JSONArray();
        for (int i = 0; i < 20; ++i) {
            assert MissionPreview.firstMission(complete) == i / 7 * 7;
            complete.put(new JSONObject().put("challengeId", i).put("rating", 1));
        }
        assert MissionPreview.firstMission(complete) == 14;
        MissionPreview.configurePage(config, 14);
        slots = new JSONObject(settings.getString("world_map_challenge_slots_config_v1_10_0"));
        assert slots.getInt("2") == 14 && slots.getInt("7") == 19 && !slots.has("8");
        JSONObject first = new JSONObject().put("id", 0).put("name", "mission_01").put("minLevel", 8);
        JSONObject second = new JSONObject().put("id", 1).put("name", "mission_02").put("minLevel", 10);
        JSONObject rows = new JSONObject().put("data", new JSONArray().put(first).put(second).put(new JSONObject()));
        JSONObject configBlock = new JSONObject().put("data", rows).put("checksum", "keep");
        String raw = new JSONObject().put("challengesConfig", configBlock)
                .put("challengeMapsConfig", new JSONObject()).put("home", 1).toString();
        JSONObject map = new JSONObject().put("challengeId", 0)
                .put("state", new JSONObject().put("parkState", "synthetic"));
        JSONObject other = new JSONObject(map.toString()).put("challengeId", 1);
        JSONObject maps = new JSONObject().put("data", new JSONArray().put(map).put(other).put(new JSONObject()));
        for (int i = 2; i < MissionPreview.COUNT; ++i) {
            rows.getJSONArray("data").put(i, new JSONObject().put("id", i)
                    .put("name", String.format(Locale.ROOT, "mission_%02d", i + 1)));
            maps.getJSONArray("data").put(i, new JSONObject(other.toString()).put("challengeId", i));
        }
        raw = new JSONObject(raw).put("challengesConfig", configBlock).toString();
        JSONObject result = new JSONObject(MissionPreview.adapt(raw,
                new ByteArrayInputStream(maps.toString().getBytes("UTF-8"))));
        JSONObject scenarios = result.getJSONObject("challengesConfig");
        assert scenarios.getString("checksum").equals("keep");
        assert scenarios.getJSONArray("data").length() == MissionPreview.COUNT;
        assert scenarios.getJSONArray("data").getJSONObject(0).getInt("minLevel") == 8;
        assert scenarios.getJSONArray("data").getJSONObject(1).getInt("minLevel") == 10;
        assert result.getJSONObject("challengeMapsConfig").getJSONArray("data").length() == MissionPreview.COUNT;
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
