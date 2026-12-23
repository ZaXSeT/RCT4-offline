package com.atari.mobile.rct4m;

import android.content.Context;
import org.json.*;

public final class ParkScenariosTest {
    private static JSONObject offer(String id) throws JSONException {
        return new JSONObject().put("mode", "show").put("buildings_list", new JSONArray().put(id));
    }

    public static void main(String[] args) throws Exception {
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
        assert new JSONObject(changed).similar(new JSONObject(ParkScenarios.fresh(raw)));
        JSONArray adapted = new JSONObject(changed).getJSONArray("data");
        JSONObject goal = adapted.getJSONObject(0).getJSONArray("goals").getJSONObject(0).getJSONObject("build");
        assert goal.getInt("roundabout") == 2 && goal.getInt("other") == 5 && !goal.has("bouncy_castle");
        assert "coaster_titanium".equals(adapted.getJSONObject(1).getJSONObject("shop_config")
            .getJSONObject("roller_coasters").getJSONArray("buildings_list").getString(0));
        assert "local".equals(new JSONObject(changed).getString("checksum"));
        assert raw.equals(ParkScenarios.adapt(raw, new JSONObject()));
        assert "invalid".equals(ParkScenarios.fresh("invalid"));
        assert ParkScenarios.fresh(null) == null;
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
        assert original.toString().equals(ParkScenarios.fresh(original.toString()));
        target.put("roundabout", 3);
        booths.getJSONObject("attractions").put("mode", "show");
        assert original.toString().equals(ParkScenarios.fresh(original.toString()));
    }
}
