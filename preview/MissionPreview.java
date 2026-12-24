package com.atari.mobile.rct4m;

import java.io.*;
import java.util.*;
import org.json.*;

/** Early missions on a disposable profile. Never compiled into the installer. */
final class MissionPreview {
    static final String MAPS = "Bundle/Tycoon/challenge_maps_config.json";
    static final String ACTIVE = "LDH_challenge_state";
    static final Startup STARTUP = new Startup();
    static final int COUNT = 20;
    static final int PAGE = 7;
    private static final String[] SCENERY = {
        "bench_1", "flag_1", "flower_pot", "flower_pot_2", "lamp_post", "terrace_1", "tree_3"
    };

    // Generate these from the player's own sheets on the existing extraction
    // worker. A failed first visit can leave a zero-byte PNG beside a good ZIP.
    static String[] texturePacks(String[] starters) {
        Set<String> packs = new LinkedHashSet<>(Arrays.asList(starters));
        Collections.addAll(packs, SCENERY);
        Collections.addAll(packs, "fancy_retro_car_1", "bench_2", "bush_2", "asian_restaurant",
                "bump_cars_up", "hostel_luxury", "merry_go_round_up", "chain_carousel_up",
                "bump_cars", "chain_carousel", "pirate_ship", "roundabout", "octopus_ride",
                "ferris_wheel", "bush", "tree", "coffee_stand", "kids_restaurant",
                "hotdog_stand", "photo_booth", "centrifuge", "centrifuge_up", "daycare",
                "statue_2", "flower_pot_3", "billiards_pool_hall");
        return packs.toArray(new String[0]);
    }

    // Placed scenery and ride variants have no shop cards. Leave them in the
    // renderer's configuration, but exclude them when checking mission goals.
    // The caller verifies the remaining stock IDs before using this view.
    static JSONObject shopCatalog(JSONObject buildings) throws JSONException {
        JSONObject catalog = new JSONObject();
        List<String> scenery = Arrays.asList(SCENERY);
        for (Iterator<String> keys = buildings.keys(); keys.hasNext();) {
            String id = keys.next();
            if (scenery.contains(id) || MissionTemplates.isAlias(id)) {
                JSONObject item = buildings.optJSONObject(id);
                if (item == null || !id.equals(item.optString("id"))
                        || !id.equals(item.optString("asset_path"))) return buildings;
                continue;
            }
            catalog.put(id, buildings.get(id));
        }
        return catalog;
    }

    // Only bridge the initial home load. The client clears its local challenge
    // between the V2 response and the first map, before it can offer Resume.
    // Leave the native save untouched and never keep a second copy on disk.
    static final class Startup {
        private boolean started, finished;
        private String pending;
        boolean finished() { return finished; }
        boolean awaitingHome() { return !started && !finished; }

        String restore(String name, String reply, String current) {
            if (finished) return null;
            boolean map = "getWorldMap".equals(name);
            if (!started && "v2PullState".equals(name)) {
                started = true;
                if (current == null || current.isEmpty()) return null;
                try {
                    JSONObject home = new JSONObject(reply);
                    if ("OK".equals(home.optString("status")) && "1".equals(home.optString("parkId"))
                            && "v2PullState".equals(home.optString("module"))) pending = current;
                } catch (JSONException invalid) {
                    pending = null;
                }
                return null;
            }
            if (!map && !"v3PushState".equals(name) && !"SetCompletedChallenges".equals(name)
                    && !"v2PullState".equals(name)) return null;
            finished = true;
            String original = pending;
            pending = null;
            if (!map || original == null || (current != null && !current.isEmpty())) return null;
            try {
                JSONObject world = new JSONObject(reply);
                if ("OK".equals(world.optString("status")) && "1".equals(world.optString("user_default_park")))
                    return original;
            } catch (JSONException invalid) {
                return null;
            }
            return null;
        }
    }

    // Only slots 2 through 8 are used. Move on after a full group has earned
    // at least one star. Completed IDs and their best scores remain on disk.
    static int firstMission(JSONArray completed) throws JSONException {
        TreeMap<Integer, JSONObject> best = new TreeMap<>();
        collect(best, completed, false);
        for (int id = 0; id < COUNT; ++id) {
            if (!best.containsKey(id)) return id - id % PAGE;
        }
        return (COUNT - 1) / PAGE * PAGE;
    }

    static void configure(JSONObject config, File dir) throws JSONException {
        int first = 0;
        if (dir != null) {
            File history = new File(dir, "rct4m_challenges.json");
            if (history.isFile()) {
                try {
                    first = firstMission(new JSONArray(MissionTransfer.read(history, 128 * 1024)));
                } catch (IOException | JSONException malformed) {
                    // A partial history cannot unlock another page. Keep it untouched.
                }
            }
        }
        configurePage(config, first);
    }

    static void configurePage(JSONObject config, int first) throws JSONException {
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
        MissionTemplates.configure(buildings);
        JSONObject slots = new JSONObject();
        JSONArray ids = new JSONArray();
        for (int id = first; id < Math.min(COUNT, first + PAGE); ++id) {
            // Slot zero is home. The land purchase tutorial targets slot one.
            slots.put(Integer.toString(id - first + 2), id);
            ids.put(id);
        }
        JSONObject chapter = new JSONObject().put("id", 1).put("challengeIds", ids)
                .put("dependentByChapterIds", new JSONArray()).put("rewards", new JSONArray());
        settings.put("challenges_feature_enabled", 1);
        settings.put("world_map_challenge_slots_config_v1_10_0", slots.toString());
        settings.put("world_map_chapters_config_v1_10_0", new JSONArray().put(chapter).toString());
    }

    interface Responder {
        String respond(String name, Map<String, String> fields);
    }

    private static void collect(TreeMap<Integer, JSONObject> best, JSONArray rows, boolean incoming)
            throws JSONException {
        for (int i = 0; i < rows.length(); i++) {
            JSONObject row = rows.getJSONObject(i);
            if (!(row.opt("challengeId") instanceof Integer) || !(row.opt("rating") instanceof Integer))
                throw new JSONException("Invalid mission result");
            int id = row.getInt("challengeId");
            int stars = row.getInt("rating");
            if (id < 0 || id >= (incoming ? COUNT : 50) || stars < 1 || stars > 3)
                throw new JSONException("Unsupported mission result");
            JSONObject old = best.get(id);
            if (old == null || old.getInt("rating") < stars) best.put(id, row);
        }
    }

    static String respond(String name, Map<String, String> fields, Responder server) throws JSONException {
        // The built-in adapter replaces the whole list. The client can send a
        // single result. Read and merge on the same serial server worker.
        if ("SetCompletedChallenges".equals(name) && fields.containsKey("completedChallenges")) {
            String read = server.respond("GetCompletedChallenges", Collections.<String, String>emptyMap());
            JSONObject previous = new JSONObject(read);
            if (!"OK".equals(previous.optString("status"))) throw new JSONException("Cannot read mission history");
            TreeMap<Integer, JSONObject> best = new TreeMap<>();
            collect(best, previous.getJSONArray("completedChallenges"), false);
            collect(best, new JSONArray(fields.get("completedChallenges")), true);
            fields = new HashMap<>(fields);
            fields.put("completedChallenges", new JSONArray(best.values()).toString());
        }
        return correlate(name, fields.get("requestId"), server.respond(name, fields));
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
        JSONArray layouts = new JSONObject(copy.toString("UTF-8")).getJSONArray("data");
        JSONObject reply = new JSONObject(raw);
        JSONObject scenarios = reply.getJSONObject("challengesConfig");
        JSONObject maps = reply.getJSONObject("challengeMapsConfig");
        JSONArray all = scenarios.getJSONObject("data").getJSONArray("data");
        JSONArray selected = new JSONArray();
        JSONArray states = new JSONArray();
        for (int id = 0; id < COUNT; ++id) {
            JSONObject mission = all.getJSONObject(id);
            JSONObject layout = layouts.getJSONObject(id);
            String expected = String.format(Locale.ROOT, "mission_%02d", id + 1);
            if (mission.getInt("id") != id || !expected.equals(mission.getString("name"))
                    || layout.getInt("challengeId") != id || !layout.getJSONObject("state").has("parkState"))
                throw new JSONException("Unexpected mission or map");
            selected.put(mission);
            states.put(layout);
        }
        // This client expects parallel arrays, without the inner checksum envelope.
        scenarios.put("data", selected);
        maps.put("data", states);
        return reply.toString();
    }
}
