package com.atari.mobile.rct4m;

import android.content.Context;
import android.util.Log;
import java.io.*;
import java.net.*;

/** App entry point. Only the current Android device can connect. */
public final class OfflineServer {
    public static final int PORT = 8192;
    public static final String TAG = "ParkLocal";
    static Context ctx;
    private static ServerSocket listener;

    static File filesDir() { return ctx.getFilesDir(); }

    public static synchronized void start(Context context) {
        if (listener != null) return;
        ctx = context.getApplicationContext();
        try {
            listener = new ServerSocket(PORT, 16, InetAddress.getByName("127.0.0.1"));
        } catch (IOException error) {
            Log.e(TAG, "Local server unavailable", error);
            return;
        }
        Assets.unpackInBackground();
        Thread worker = new Thread(OfflineServer::run, "park-local");
        worker.setDaemon(true);
        worker.start();
    }

    private static void run() {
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
            ParkHttp.reply(out, "200 OK", "{\"service\":\"park-local\",\"ready\":true}");
            return;
        }
        if (req.path.endsWith(".zip") && !req.path.contains("..")
                && req.path.matches("/[a-zA-Z0-9_/.-]+") && Assets.serve(client, req.path))
            return;
        String name = req.fields.get("module");
        if (req.path.equals("/debug") || name == null || !name.matches("[a-zA-Z0-9_]{1,80}")) {
            ParkHttp.reply(out, "404 Not Found", "{}");
            return;
        }
        Log.i(TAG, "RPC " + name);
        String result = Modules.respond(name, req.fields);
        ParkHttp.reply(out, "200 OK", result);
    }
}
