package com.atari.mobile.rct4m;

import android.content.Context;
import org.json.*;

public final class ParkScenariosTest {
    private static JSONObject offer(String id) throws JSONException {
        return new JSONObject().put("mode", "show").put("buildings_list", new JSONArray().put(id));
    }

    private static void optionalFilters() throws Exception {
        JSONObject catalog = new JSONObject().put("a", new JSONObject()).put("b", new JSONObject());
        JSONObject shops = new JSONObject()
            .put("businesses", offer("missing")).put("attractions", offer("absent"))
            .put("specials", offer("unknown")).put("hotels", offer("unlisted").put("mode", "hide"))
            .put("roller_coasters", offer("coaster_pipe")).put("decorations", offer("required"));
        shops.getJSONObject("businesses").getJSONArray("buildings_list")
            .put("b").put("missing").put("a").put("b");
        shops.getJSONObject("attractions").getJSONArray("buildings_list").put("unknown");
        shops.getJSONObject("hotels").getJSONArray("buildings_list").put("a");
        shops.getJSONObject("roller_coasters").getJSONArray("buildings_list").put("b");
        shops.getJSONObject("decorations").getJSONArray("buildings_list").put("missing").put("a");
        JSONArray goals = new JSONArray().put(new JSONObject().put("parkValue", 123))
            .put(new JSONObject().put("build", new JSONObject().put("required", 2)));
        JSONObject row = new JSONObject().put("id", 2).put("name", "mission_03")
            .put("goals", goals).put("shop_config", shops);
        String raw = new JSONObject().put("data", new JSONArray().put(row)).toString();
        // Seeing one valid ID in a partial catalog is insufficient to narrow a real cache.
        assert raw.equals(ParkScenarios.adapt(raw, catalog));
        assert raw.equals(ParkScenarios.fresh(raw, new JSONObject().put("buildings_list", catalog).toString()));
        JSONObject expected = new JSONObject(shops.toString());
        expected.getJSONObject("businesses").put("buildings_list", new JSONArray().put("b").put("a").put("b"));
        expected.getJSONObject("decorations").put("buildings_list", new JSONArray().put("required").put("a"));
        expected.put("roller_coasters", offer("b"));
        assert ParkScenarios.trimChoices(shops, goals, catalog);
        assert shops.similar(expected);
        assert !ParkScenarios.trimChoices(shops, goals, catalog);
    }

    public static void main(String[] args) throws Exception {
        for (int type = 1; type <= 3; ++type) {
            for (int direction = 0; direction <= 15; ++direction) {
                boolean valid = direction < 7 || direction == 8 || direction == 9
                        || direction == 10 || direction == 12;
                assert ParkScenarios.queueEntry("queue_line_" + type + "_" + direction) == valid;
            }
            assert ParkScenarios.queueEntry("entrance_booth_" + type);
            assert ParkScenarios.queueEntry("exit_booth_" + type);
        }
        assert ParkScenarios.queueEntry("queue_line_center");
        for (String unknown : new String[]{"queue_line_center_1", "queue_line_4_0", "queue_line_1_00",
                                          "exit_booth_0", "entrance_booth_4", "custom_queue_line_1_1"})
            assert !ParkScenarios.queueEntry(unknown);
        optionalFilters();
        JSONObject booths = new JSONObject().put("attractions", offer("roundabout"));
        JSONObject target = new JSONObject().put("bouncy_castle", 2).put("other", 5);
        JSONObject row = new JSONObject().put("id", 19).put("name", "mission_20").put("shop_config", booths)
            .put("goals", new JSONArray().put(new JSONObject().put("build", target)));
        JSONObject track = new JSONObject().put("id", 25).put("name", "mission_26")
            .put("shop_config", new JSONObject().put("roller_coasters", offer("coaster_pipe")));
        JSONObject original = new JSONObject().put("data", new JSONArray().put(row).put(track))
            .put("checksum", "local");
        String raw = original.toString();
        JSONObject items = new JSONObject().put("roundabout", new JSONObject())
            .put("coaster_titanium", new JSONObject());
        String changed = ParkScenarios.adapt(raw, items);
        assert changed.equals(ParkScenarios.adapt(changed, items));
        String config = new JSONObject().put("buildings_list", items).toString();
        assert new JSONObject(changed).similar(new JSONObject(ParkScenarios.fresh(raw, config)));
        JSONArray adapted = new JSONObject(changed).getJSONArray("data");
        JSONObject goal = adapted.getJSONObject(0).getJSONArray("goals").getJSONObject(0).getJSONObject("build");
        assert goal.getInt("roundabout") == 2 && goal.getInt("other") == 5 && !goal.has("bouncy_castle");
        assert "coaster_titanium".equals(adapted.getJSONObject(1).getJSONObject("shop_config")
            .getJSONObject("roller_coasters").getJSONArray("buildings_list").getString(0));
        assert "local".equals(new JSONObject(changed).getString("checksum"));
        assert raw.equals(ParkScenarios.adapt(raw, new JSONObject()));
        assert "invalid".equals(ParkScenarios.fresh("invalid", config));
        assert ParkScenarios.fresh(null, config) == null;
        assert raw.equals(ParkScenarios.fresh(raw, "invalid"));
        // Cold-start migrations update configuration only.
        Context ctx = new Context();
        ctx.store.edit().putString(ParkScenarios.CACHE, raw)
            .putString("UserConfigDataKey", new JSONObject().put("buildings_list", items).toString())
            .putString("player_data", "untouched").commit();
        OfflineProgress.start(ctx);
        assert changed.equals(ctx.store.getString(ParkScenarios.CACHE, ""));
        assert "untouched".equals(ctx.store.getString("player_data", ""));
        items.put("bouncy_castle", new JSONObject()).put("coaster_pipe", new JSONObject());
        assert raw.equals(ParkScenarios.adapt(raw, items));
        booths.getJSONObject("attractions").put("mode", "hide");
        track.getJSONObject("shop_config").getJSONObject("roller_coasters")
            .getJSONArray("buildings_list").put("coaster_steel");
        assert original.toString().equals(ParkScenarios.fresh(original.toString(), config));
        target.put("roundabout", 3);
        booths.getJSONObject("attractions").put("mode", "show");
        assert original.toString().equals(ParkScenarios.fresh(original.toString(), config));
    }
}
