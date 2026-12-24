package com.atari.mobile.rct4m;

import java.io.*;
import java.util.Collections;
import org.json.*;

/** Preview only. Export on the serial worker and consume a staged save once. */
final class MissionTransfer {
    static final String ACTIVE_FILE = "rct4m_resume.txt";
    private static final int LIMIT = 2 * 1024 * 1024;

    static String read(File file, int limit) throws IOException {
        long size = file.length();
        if (!file.isFile() || size < 1 || size > limit) throw new IOException("Invalid transfer size");
        byte[] bytes = new byte[(int)size];
        try (DataInputStream stream = new DataInputStream(new FileInputStream(file))) {
            stream.readFully(bytes);
            if (stream.read() != -1) throw new IOException("File changed during transfer");
        }
        String raw = new String(bytes, "UTF-8");
        if (!java.util.Arrays.equals(bytes, raw.getBytes("UTF-8")))
            throw new IOException("Invalid UTF-8 in transfer");
        return raw;
    }

    // Only the first pull on an empty, pre-staged profile can import a mission.
    // A later push or load must never revive a completed or abandoned park.
    static String initial(File dir, String current) throws IOException {
        File file = new File(dir, ACTIVE_FILE);
        if (!file.exists() || !current.isEmpty() || new File(dir, "rct4m_lastpush.json").exists()
                || !new File(dir, "rct4m_park_1.json").isFile()
                || !new File(dir, "rct4m_state_1.txt").isFile()
                || !new File(dir, "rct4m_challenges.json").isFile()) return current;
        return read(file, LIMIT);
    }

    static String export(File dir, String key, String park, String current,
                         MissionPreview.Responder server) throws JSONException, IOException {
        // The companion creates this empty directory via ADB for one request.
        // Other local clients cannot turn a normal pull into a mission export.
        if (key == null || !key.matches("[a-f0-9]{32}") || !new File(dir, "mission-" + key).isDirectory())
            throw new IOException("No local transfer request");
        JSONObject reply = new JSONObject(park);
        JSONObject history = new JSONObject(server.respond("GetCompletedChallenges",
                Collections.<String,String>emptyMap()));
        if (!"OK".equals(reply.optString("status")) || !"OK".equals(history.optString("status"))
                || !(reply.opt("data") instanceof String) || current.getBytes("UTF-8").length > LIMIT)
            throw new IOException("Mission export unavailable");
        return reply.put("activeMission", current)
                .put("missionHistory", history.getJSONArray("completedChallenges")).toString();
    }
}
