package com.atari.mobile.rct4m;

import android.content.Context;
import android.content.SharedPreferences;
import android.util.Log;
import java.io.*;
import org.json.*;

final class OfflineProgress {
    private static final String BUNDLE = "LDH_local_data_bundle";
    private static final String PLAYER = "LDH_player_data_2";
    private static final String PARK = "LDH_park_info";
    private static final String CONFIG = "UserConfigDataKey";
    private static final String PENDING = "local_progress_pending";
    private static final String TAG = "ParkLocal";
    private static int coins;
    private static long seconds;

    static synchronized void write(String name, String content) throws IOException {
        ParkFiles.replace(new File(OfflineServer.filesDir(), name), content);
    }

    static boolean hasSave() {
        File[] saves = OfflineServer.filesDir().listFiles((dir, name) ->
            name.startsWith("rct4m_state_") || name.startsWith("rct4m_park_")
                || name.equals("rct4m_player_state.txt"));
        return saves == null || saves.length != 0;
    }

    static String health(Context ctx) throws JSONException {
        return new JSONObject().put("service", "park-local").put("ready", true)
                .put("package", ctx.getPackageName()).put("hasSave", hasSave())
                .put("starterPacks", TextureCache.available(ctx.getFilesDir()))
                .put("offlineCoins", coins).put("awaySeconds", seconds).toString();
    }

    static String config(String raw) {
        try {
            JSONObject parsed = new JSONObject(raw);
            ParkRules.prices(parsed);
            StarterPond.configure(parsed);
            ParkGoals.configure(parsed);
            return parsed.toString();
        } catch (JSONException invalid) {
            Log.w(TAG, "Unexpected configuration format");
            return raw;
        }
    }

    private static void mirror(SharedPreferences prefs, JSONObject bundle) throws Exception {
        String id = bundle.getString("LDH_park_id");
        if (!id.matches("[0-9]{1,10}")) throw new IOException("Unsupported park ID");
        write("rct4m_park_" + id + ".json", bundle.getString(PARK));
        write("rct4m_state_" + id + ".txt", bundle.getString(PLAYER));
        if (!prefs.edit().remove(PENDING).commit()) throw new IOException("Missing checkpoint");
    }

    // The native client saves a blank park ID while it loads. If it dies then, the
    // file name still identifies the slot. Never guess between several parks.
    private static String onlyPark() {
        String[] states = OfflineServer.filesDir().list((dir, name) ->
            name.matches("rct4m_state_[0-9]{1,10}\\.txt"));
        return states == null || states.length != 1 ? ""
                : states[0].substring("rct4m_state_".length(), states[0].length() - ".txt".length());
    }

    // Runs on a cold activity start before the native client reads its local park.
    // A single SharedPreferences transaction owns the balance and its time marker.
    // If the process dies while mirroring it, replay the values, never the award.
    static void start(Context ctx) throws Exception {
        if (!"com.atari.mobile.rct4m".equals(ctx.getPackageName())) return;
        SharedPreferences prefs = ctx.getSharedPreferences("rct", Context.MODE_PRIVATE);
        if (prefs.getBoolean(PENDING, false))
            mirror(prefs, new JSONObject(prefs.getString(BUNDLE, "{}")));
        if (!prefs.contains(CONFIG)) return;
        JSONObject config = new JSONObject(prefs.getString(CONFIG, "{}"));
        ParkRules.prices(config);
        StarterPond.configure(config);
        ParkGoals.configure(config);
        SharedPreferences.Editor edit = prefs.edit().putString(CONFIG, config.toString());
        if (prefs.contains(ParkLabels.CACHE)) {
            String text = prefs.getString(ParkLabels.CACHE, "");
            String adjusted = ParkLabels.adapt(text);
            if (text != null && !text.equals(adjusted)) edit.putString(ParkLabels.CACHE, adjusted);
        }
        JSONObject catalog = config.optJSONObject("buildings_list");
        if (catalog != null && prefs.contains(ParkScenarios.CACHE)) {
            String cached = prefs.getString(ParkScenarios.CACHE, "");
            String adjusted = ParkScenarios.adapt(cached, catalog);
            if (!cached.equals(adjusted)) edit.putString(ParkScenarios.CACHE, adjusted);
        }
        if (!prefs.contains(BUNDLE) || Modules.unlimited()) {
            edit.apply();
            return;
        }
        JSONObject bundle = new JSONObject(prefs.getString(BUNDLE, "{}"));
        String id = bundle.optString("LDH_park_id");
        if (id.isEmpty()) {
            id = onlyPark();
            bundle.put("LDH_park_id", id);
        }
        if (!id.matches("[0-9]{1,10}") || !bundle.has(PARK) || !bundle.has(PLAYER)) return;
        JSONObject park = new JSONObject(bundle.getString(PARK));
        JSONObject player = new JSONObject(bundle.getString(PLAYER));
        File save = new File(OfflineServer.filesDir(), "rct4m_state_" + id + ".txt");
        String clock = "local_progress_clock_" + id;
        long now = System.currentTimeMillis() / 1000L;
        long since = Math.max(save.lastModified() / 1000L, prefs.getLong(clock, 0));
        since = Math.max(since, park.optLong("park_sync_timestamp"));
        if (!save.isFile() || since < ParkRules.MIN_DATE || now <= since || now > Integer.MAX_VALUE) {
            edit.apply();
            return;
        }
        seconds = now - since;
        coins = ParkRules.settle(park, player, config, since, now);
        bundle.put(PARK, park.toString()).put(PLAYER, player.toString());
        JSONObject full = new JSONObject(park.toString()).put("player_data", player).put("sync_timestamp", now);
        edit.putString("player_data", full.toString()).putString(BUNDLE, bundle.toString())
                .putLong(clock, now).putBoolean(PENDING, true);
        if (!edit.commit()) throw new IOException("Could not persist offline progress");
        mirror(prefs, bundle);
        Log.i(TAG, "Offline seconds " + seconds + ", coins " + coins);
    }
}
