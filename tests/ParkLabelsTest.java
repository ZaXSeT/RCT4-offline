package com.atari.mobile.rct4m;

import org.json.*;

public final class ParkLabelsTest {
    public static void main(String[] args) throws Exception {
        String value = "WORLD_MAP_SLOT_VALUE_LABEL";
        String visitors = "WORLD_MAP_SLOT_VISITORS_LABEL";
        JSONObject english = new JSONObject().put(value, "Value").put(visitors, "Visitors")
                .put("OTHER_LABEL", "Value").put("QUESTS_BUTTON_LBL_GO", "GO!");
        JSONObject translations = new JSONObject().put("en", english)
                .put("other", new JSONObject(english.toString()));
        String raw = translations.toString();
        assert ParkLabels.apply(translations);
        assert "Value @".equals(english.getString(value));
        assert "Visitors @".equals(english.getString(visitors));
        assert "Value".equals(english.getString("OTHER_LABEL"));
        assert "Visitors".equals(translations.getJSONObject("other").getString(visitors));
        assert "Progress".equals(english.getString("QUESTS_BUTTON_LBL_IN_PROGRESS"));
        assert !ParkLabels.apply(translations);
        String cached = ParkLabels.adapt(raw);
        assert new JSONObject(cached).similar(translations);
        assert cached.equals(ParkLabels.adapt(cached));
        english.remove("QUESTS_BUTTON_LBL_IN_PROGRESS");
        assert cached.equals(ParkLabels.adapt(translations.toString()));
        english.put(value, "Worth @").put(visitors, "Visitors");
        assert ParkLabels.apply(translations);
        assert "Worth @".equals(english.getString(value));
        assert "Visitors @".equals(english.getString(visitors));
        assert ParkLabels.adapt(null) == null;
        for (String unchanged : new String[] {"", "{", "{}", "{ \"en\": null }",
                "{ \"en\": { \"WORLD_MAP_SLOT_VALUE_LABEL\": 12 } }"}) {
            assert unchanged.equals(ParkLabels.adapt(unchanged));
        }
    }
}
