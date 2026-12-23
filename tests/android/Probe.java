package dev.park.localtest;

import android.app.Activity;
import java.io.*;
import java.util.zip.*;
import android.content.Context;
import android.os.Bundle;
import android.widget.TextView;

public class Probe extends Activity {
    public void onCreate(Bundle saved) {
        super.onCreate(saved);
        TextView text = new TextView(this);
        text.setPadding(32, 96, 32, 32);
        text.setTextSize(19);
        setContentView(text);
        text.setText("Loading offline data...");
        new Thread(() -> {
        try {
            File root = new File(getFilesDir(), "Bundle/Tycoon");
            File done = new File(getFilesDir(), "ready");
            if (!done.exists()) {
                try (ZipInputStream in = new ZipInputStream(
                        new BufferedInputStream(getAssets().open("obb/main.168.obb")))) {
                    byte[] buf = new byte[65536];
                    ZipEntry entry;
                    while ((entry = in.getNextEntry()) != null) {
                        if (entry.isDirectory()) continue;
                        File f = new File(root, entry.getName());
                        if (!f.getCanonicalPath().startsWith(root.getCanonicalPath() + "/"))
                            throw new IOException("Unexpected file path");
                        f.getParentFile().mkdirs();
                        try (OutputStream out = new FileOutputStream(f)) {
                            int count;
                            while ((count = in.read(buf)) >= 0) out.write(buf, 0, count);
                        }
                    }
                }
                done.createNewFile();
            }
            Class.forName("com.atari.mobile.rct4m.OfflineServer")
                 .getMethod("start", Context.class).invoke(null, this);
            runOnUiThread(() -> text.setText("Park Local  /  Server test\n\n127.0.0.1:8192/health\n\nGame engine excluded."));
        } catch (Exception e) {
            runOnUiThread(() -> text.setText(e.toString()));
        }
        }).start();
    }
}
