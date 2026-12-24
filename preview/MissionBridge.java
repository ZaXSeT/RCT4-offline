package com.atari.mobile.rct4m;

import android.content.SharedPreferences;
import android.util.Log;
import java.io.*;
import java.util.Map;

/** Android hooks for the isolated preview build. */
final class MissionBridge {
    static String respond(String name, Map<String, String> fields) throws Exception {
        String result = MissionPreview.respond(name, fields, Modules::respond);
        if ("v2Checksums".equals(name))
            return MissionPreview.adapt(result, OfflineServer.ctx.getAssets().open(MissionPreview.MAPS));
        MissionPreview.Startup boot = MissionPreview.STARTUP;
        if ("v3PullState".equals(name) && fields.containsKey("missionExport")) {
            if (!boot.finished()) throw new IOException("Wait for the park to finish loading");
            String active = preferences().getString(MissionPreview.ACTIVE, "");
            return MissionTransfer.export(OfflineServer.filesDir(), fields.get("missionExport"),
                    result, active, Modules::respond);
        }
        if (!boot.finished()) {
            SharedPreferences prefs = preferences();
            String current = prefs.getString(MissionPreview.ACTIVE, "");
            File dir = OfflineServer.filesDir();
            if (boot.awaitingHome() && "v2PullState".equals(name)) {
                try {
                    current = MissionTransfer.initial(dir, current);
                } catch (IOException invalid) {
                    Log.w(OfflineServer.TAG, "Skipped invalid staged mission");
                }
            }
            String state = boot.restore(name, result, current);
            if (state != null) {
                if (!prefs.edit().putString(MissionPreview.ACTIVE, state).commit())
                    Log.w(OfflineServer.TAG, "Mission preference write failed");
                else {
                    File staged = new File(dir, MissionTransfer.ACTIVE_FILE);
                    if (staged.exists() && !staged.delete())
                        Log.w(OfflineServer.TAG, "Staged mission file retained");
                }
            }
        }
        return result;
    }

    private static SharedPreferences preferences() {
        return OfflineServer.ctx.getSharedPreferences("rct", 0);
    }
}
