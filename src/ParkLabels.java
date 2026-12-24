package com.atari.mobile.rct4m;

import org.json.*;

/** World map slot text uses a single @ for the preformatted number. */
final class ParkLabels {
    static final String CACHE = "UserTranslationDataKey";

    private ParkLabels() {}

    private static boolean restore(JSONObject language, String key, String label) throws JSONException {
        if (!label.equals(language.opt(key))) return false;
        language.put(key, label + " @");
        return true;
    }

    static boolean apply(JSONObject translations) throws JSONException {
        JSONObject english = translations.optJSONObject("en");
        if (english == null) return false;
        boolean value = restore(english, "WORLD_MAP_SLOT_VALUE_LABEL", "Value");
        boolean visitors = restore(english, "WORLD_MAP_SLOT_VISITORS_LABEL", "Visitors");
        return value || visitors;
    }

    static String adapt(String raw) {
        if (raw == null || raw.isEmpty()) return raw;
        // Avoid parsing the translation table again on a normal warm-cache launch.
        if (raw.contains("\"WORLD_MAP_SLOT_VALUE_LABEL\":\"Value @\"")
                && raw.contains("\"WORLD_MAP_SLOT_VISITORS_LABEL\":\"Visitors @\"")) return raw;
        try {
            JSONObject translations = new JSONObject(raw);
            return apply(translations) ? translations.toString() : raw;
        } catch (JSONException invalid) {
            return raw;
        }
    }
}
