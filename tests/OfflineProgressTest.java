package com.atari.mobile.rct4m;

import android.content.Context;
import java.io.*;
import java.nio.file.*;
import org.json.*;

class Modules {
    static boolean unlimited() { return false; }
}

class OfflineServer {
    static final TestContext ctx = new TestContext();

    static class TestContext extends Context {
        String packageName = "com.atari.mobile.rct4m";
        String template;

        @Override public String getPackageName() { return packageName; }
        TestContext getAssets() { return this; }
        InputStream open(String name) throws IOException {
            assert name.equals("Bundle/Tycoon/map.txt");
            if (template == null) throw new FileNotFoundException();
            return new ByteArrayInputStream(template.getBytes("UTF-8"));
        }
    }

    static File root;
    static int reads;
    static File filesDir() {
        // Root lookup, first mirror, then an unavailable second destination.
        return ++reads == 3 ? new File(root, "unavailable") : root;
    }
}

public final class OfflineProgressTest {
    public static void main(String[] args) throws Exception {
        Path dir = Files.createTempDirectory("park-recovery");
        OfflineServer.root = dir.toFile();
        Path state = dir.resolve("rct4m_state_1.txt");
        Path layout = dir.resolve("rct4m_park_1.json");
        try {
            Context ctx = new Context();
            String player = new JSONObject().put("money", 200).put("premium", 4).toString();
            Files.writeString(state, player);
            assert state.toFile().setLastModified(System.currentTimeMillis() - 600_000);
            JSONObject item = new JSONObject().put("profit_per_minute", 25).put("money_capacity", 50);
            JSONObject config = new JSONObject().put("buildings_list", new JSONObject().put("stand", item));
            JSONObject stand = new JSONObject().put("id", "stand").put("state", 64);
            JSONObject park = new JSONObject().put("buildings_data", new JSONArray().put(stand))
                    .put("park_info", new JSONObject().put("park_opened", true));
            JSONObject bundle = new JSONObject().put("LDH_park_id", "1")
                    .put("LDH_player_data_2", player).put("LDH_park_info", park.toString());
            ctx.store.edit().putString("LDH_local_data_bundle", bundle.toString())
                    .putString("UserConfigDataKey", config.toString()).commit();
            try {
                OfflineProgress.start(ctx);
                throw new AssertionError("Expected inaccessible state file");
            } catch (IOException expected) {
                assert Files.exists(layout);
                assert Files.readString(state).equals(player);
                assert ctx.store.getBoolean("local_progress_pending", false);
                assert new JSONObject(ctx.store.getString("player_data", ""))
                        .getJSONObject("player_data").getInt("money") == 250;
            }
            // The second launch must copy the committed data without issuing another 50.
            // Simulate losing both mirror files, leaving only the committed preferences.
            // This also avoids relying on Android's replace-on-rename semantics on Windows.
            Files.delete(layout);
            Files.delete(state);
            OfflineProgress.start(ctx);
            assert !ctx.store.contains("local_progress_pending");
            JSONObject saved = new JSONObject(Files.readString(state));
            assert saved.getInt("money") == 250 && saved.getInt("premium") == 4;
            assert new JSONObject(Files.readString(layout)).getJSONArray("buildings_data")
                    .getJSONObject(0).getLong("collectTimeStamp") > 0;
            assert ctx.store.getLong("local_progress_clock_1", 0) > 0;
            // The native client blanks the park ID for a few seconds while loading.
            // Dying in that window must not lose the next offline payout.
            bundle.put("LDH_park_id", "");
            ctx.store.edit().putString("LDH_local_data_bundle", bundle.toString())
                    .putLong("local_progress_clock_1", 0).commit();
            assert state.toFile().setLastModified(System.currentTimeMillis() - 600_000);
            Path other = dir.resolve("rct4m_state_2.txt");
            Files.writeString(other, player);
            OfflineProgress.start(ctx);
            Files.delete(other);
            // With two parks on disk the owner of the bundle is unknown.
            assert new JSONObject(ctx.store.getString("LDH_local_data_bundle", ""))
                    .getString("LDH_park_id").isEmpty();
            assert new JSONObject(Files.readString(state)).getInt("money") == 250;
            assert ctx.store.getLong("local_progress_clock_1", 0) == 0;
            try {
                OfflineProgress.start(ctx);
            } catch (IOException windowsRename) {
                // Windows cannot rename over the state file. The award is already committed.
                assert ctx.store.getBoolean("local_progress_pending", false);
            }
            JSONObject recovered = new JSONObject(ctx.store.getString("LDH_local_data_bundle", ""));
            assert recovered.getString("LDH_park_id").equals("1");
            assert new JSONObject(recovered.getString("LDH_player_data_2")).getInt("money") == 250;
            assert ctx.store.getLong("local_progress_clock_1", 0) > 0;
            System.out.println("Interrupted mirror recovered with one payout");
        } finally {
            Files.deleteIfExists(layout);
            Files.deleteIfExists(state);
            Files.deleteIfExists(dir.resolve("rct4m_state_2.txt"));
            Files.deleteIfExists(dir);
        }
    }
}
