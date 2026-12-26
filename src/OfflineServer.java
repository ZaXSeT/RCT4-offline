package com.atari.mobile.rct4m;

import android.content.Context;
import android.os.SystemClock;
import android.util.Log;
import java.io.*;
import java.net.*;

/** App entry point. Only the current Android device can connect. */
public final class OfflineServer {
    public static final int PORT = 8192;
    public static final String TAG = "ParkLocal";
    static Context ctx;
    private static ServerSocket listener;
    private static boolean modern;
    private static long startup;
    private static boolean firstPush;

    static File filesDir() { return ctx.getFilesDir(); }

    private static void timing(String phase, long from) {
        Log.i(TAG, "Startup " + phase + " " + (SystemClock.elapsedRealtime() - from) + " ms");
    }

    public static synchronized void start(Context context) {
        if (listener != null) return;
        startup = SystemClock.elapsedRealtime();
        ctx = context.getApplicationContext();
        configureAudio(context);
        timing("audio", startup);
        // The native client reads preferences immediately after onCreate.
        long progress = SystemClock.elapsedRealtime();
        try {
            OfflineProgress.start(ctx);
        } catch (Exception e) {
            Log.e(TAG, "Offline progress unavailable: " + e.getClass().getSimpleName());
        }
        timing("progress", progress);
        try {
            listener = new ServerSocket(PORT, 16, InetAddress.getByName("127.0.0.1"));
        } catch (IOException error) {
            Log.e(TAG, "Local server unavailable", error);
            return;
        }
        timing("listener", startup);
        Thread worker = new Thread(OfflineServer::run, "park-local");
        worker.setDaemon(true);
        worker.start();
    }

    // Called on the client's common exit after every extraction attempt.
    public static void closeArchive(java.util.zip.ZipFile archive) {
        if (archive == null) return;
        try {
            archive.close();
        } catch (IOException error) {
            Log.w(TAG, "Archive close failed after extraction", error);
        }
    }

    // Called on the base's unpack worker, never on the UI thread.
    static void finishTextures() {
        try {
            int count = TextureCache.prepare(filesDir(), Assets::synthesize);
            if (count > 0) Log.i(TAG, "Prepared starter texture files: " + count);
        } catch (IOException | RuntimeException error) {
            Log.w(TAG, "Starter textures unavailable: " + error.getClass().getSimpleName());
        } finally {
            timing("textures", startup);
        }
    }

    private static void configureAudio(Context context) {
        try (InputStream config = ctx.getAssets().open("park-audio.conf")) {
            BufferedReader profile = new BufferedReader(new InputStreamReader(config, "UTF-8"));
            String mode = profile.readLine();
            if ("# park-music-v1".equals(mode) && profile.readLine() == null) {
                // The modern profile keeps OpenAL effects and replaces only OpenSL music.
                modern = true;
                StarterPond.enable();
                ParkMusic.start(context);
                return;
            }
            if (!"[general]".equals(mode) || !"drivers = null".equals(profile.readLine())
                    || profile.readLine() != null) return;
            File file = new File(filesDir(), "park-audio.conf");
            try (FileOutputStream output = new FileOutputStream(file)) {
                output.write("[general]\ndrivers = null\n".getBytes("UTF-8"));
            }
            android.system.Os.setenv("ALSOFT_CONF", file.getAbsolutePath(), true);
            Log.i(TAG, "Requested silent OpenAL backend");
        } catch (FileNotFoundException normalBuild) {
            // Standard builds leave the system audio settings unchanged.
        } catch (IOException | android.system.ErrnoException error) {
            Log.w(TAG, "Could not configure audio", error);
        }
    }

    private static void run() {
        // The bound socket queues requests while the worker checks even a warm
        // cache. The base also scans stale files before spawning its unpacker.
        long recovery = SystemClock.elapsedRealtime();
        try {
            int repaired = TextureCache.recover(filesDir());
            if (repaired > 0) Log.i(TAG, "Restored building textures: " + repaired);
        } catch (IOException | RuntimeException error) {
            Log.w(TAG, "Could not check the building texture cache");
        }
        timing("recovery", recovery);
        try {
            Assets.unpackInBackground();
        } catch (RuntimeException error) {
            Log.w(TAG, "Could not start texture extraction");
        }
        Log.i(TAG, "Ready on 127.0.0.1:8192");
        // Preserve the order of game writes and reads across all connections.
        while (!listener.isClosed()) {
            try (Socket client = listener.accept()) {
                client.setSoTimeout(5000);
                try {
                    handle(client);
                } catch (Exception error) {
                    Log.w(TAG, "Request rejected: " + error.getClass().getSimpleName());
                    ParkHttp.reply(client.getOutputStream(), "400 Bad Request", "{}");
                }
            } catch (IOException error) {
                Log.w(TAG, "Connection closed");
            }
        }
    }

    private static void handle(Socket client) throws Exception {
        ParkHttp req = new ParkHttp(client.getInputStream());
        OutputStream out = client.getOutputStream();
        if (req.path.equals("/health")) {
            ParkHttp.reply(out, "200 OK", OfflineProgress.health(ctx));
            return;
        }
        if (req.path.endsWith(".zip") && !req.path.contains("..")
                && req.path.matches("/[a-zA-Z0-9_/.-]+") && Assets.serve(client, req.path))
            return;
        String name = req.fields.get("module");
        if (req.fields.containsKey("restoreTest") && (!"dev.park.localtest".equals(ctx.getPackageName())
                || !"v3PushState".equals(name) || !"1".equals(req.fields.get("restoreTest"))
                || OfflineProgress.hasSave())) {
            ParkHttp.reply(out, "409 Conflict", "{}");
            return;
        }
        if (req.path.equals("/debug") || name == null || !name.matches("[a-zA-Z0-9_]{1,80}")) {
            ParkHttp.reply(out, "404 Not Found", "{}");
            return;
        }
        Log.i(TAG, "RPC " + name);
        String result = Modules.respond(name, req.fields);
        if ("GetCoasterTemplates".equals(name)) result = ParkCatalog.templates(result);
        if (modern && "v2PullState".equals(name)) result = ParkWorld.restoreValue(result);
        if (modern && "getWorldMap".equals(name)) result = ParkWorld.adapt(result, filesDir());
        if ("v3PushState".equals(name)) {
            if (!firstPush) {
                firstPush = true;
                timing("firstPush", startup);
            }
            if (modern) ParkMusic.ready();
        }
        ParkHttp.reply(out, "200 OK", result);
    }
}
