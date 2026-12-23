package dev.zaxset.rct4offline.installer;

import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.util.Log;
import android.view.Gravity;
import android.view.View;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.security.MessageDigest;
import java.util.Locale;
import java.util.concurrent.atomic.AtomicBoolean;

public final class MainActivity extends Activity {
    private static final int PICK = 1, SAVE = 2;
    private static final String BASE =
            "3fe88eeb8f129d6c6fce7dd2dfbdc0b2b224b278bd6452d25a31811002ab0915";
    private static final int SIZE = 206846769;
    private static final String NAME = "RCT4-Offline.apk";
    private static final int DARK = 0xff0c1721, PANEL = 0xff192b3a, INK = 0xfff4f9fb,
            SOFT = 0xffb3c7d5, MINT = 0xff79efd0, GOLD = 0xffffcc85;
    private static final AtomicBoolean WORKING = new AtomicBoolean();
    private File ready;
    private TextView status;
    private Button select, save;
    private ProgressBar progress;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        PackageInfo installer;
        try {
            installer = getPackageManager().getPackageInfo(getPackageName(), 0);
        } catch (PackageManager.NameNotFoundException e) {
            throw new IllegalStateException("Cannot read installer version", e);
        }
        // A cache entry can survive an installer update. Only offer this release's build.
        ready = new File(getCacheDir(), "v" + installer.versionCode + "-" + NAME);
        ScrollView scroll = new ScrollView(this);
        scroll.setBackgroundColor(DARK);
        scroll.setFitsSystemWindows(true);
        LinearLayout body = column();
        int gutter = dp(24);
        body.setPadding(gutter, dp(26), gutter, dp(26));
        scroll.addView(body);
        label(body, "OFFLINE INSTALLER   /   " + installer.versionName, 12, MINT, true).setLetterSpacing(0.11f);
        label(body, "RCT4 Offline", 34, INK, true);
        label(body, "Create a game APK on this device using your own offline base. No internet needed.", 16, SOFT, false);
        LinearLayout panel = column();
        panel.setPadding(dp(18), dp(15), dp(18), dp(18));
        panel.setBackground(shape(PANEL, 20));
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, -2);
        params.setMargins(0, dp(20), 0, dp(14));
        body.addView(panel, params);
        label(panel, "01   /   SOURCE FILE", 12, MINT, true).setLetterSpacing(0.09f);
        label(panel, "Offline base 1.13.5", 21, INK, true);
        label(panel, "Unlimited edition  •  206.8 MB\nThe original store APK lacks the offline data.", 14, SOFT, false);
        select = action(panel, "Choose base APK", true);
        select.setOnClickListener(v -> startActivityForResult(new Intent(Intent.ACTION_OPEN_DOCUMENT)
                .addCategory(Intent.CATEGORY_OPENABLE).setType("*/*"), PICK));
        progress = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        progress.setIndeterminate(true);
        progress.setIndeterminateTintList(android.content.res.ColorStateList.valueOf(MINT));
        panel.addView(progress, -1, dp(18));
        status = label(panel, "", 14, SOFT, false);
        status.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        save = action(panel, "Save RCT4-Offline.apk", false);
        save.setOnClickListener(v -> startActivityForResult(new Intent(Intent.ACTION_CREATE_DOCUMENT)
                .addCategory(Intent.CATEGORY_OPENABLE).setType("application/vnd.android.package-archive")
                .putExtra(Intent.EXTRA_TITLE, NAME), SAVE));
        boolean arm = false;
        for (String abi : Build.SUPPORTED_32_BIT_ABIS) {
            if (abi.equals("armeabi") || abi.equals("armeabi-v7a")) arm = true;
        }
        label(body, "02   /   DEVICE SUPPORT", 12, arm ? MINT : GOLD, true).setLetterSpacing(0.09f);
        if (arm) {
            label(body, "ARM32 detected", 20, INK, true);
            label(body, "Open the saved APK in Files to install. Compatibility varies by device.", 15, SOFT, false);
        } else if (Build.VERSION.SDK_INT >= 31
                && java.util.Arrays.asList(Build.SUPPORTED_64_BIT_ABIS).contains("arm64-v8a")) {
            label(body, "ARM64 only", 20, INK, true);
            label(body, "To try the game, tap + in Armbat and choose the saved APK. Armbat requests access to all files. Tested only in an Android 17 emulator.", 15, SOFT, false);
        } else {
            label(body, "ARM32 required to play", 20, INK, true);
            label(body, "You can build here. Transfer the saved APK to a compatible ARM32 device or guest.", 15, SOFT, false);
        }
        label(body, "Standard economy  •  Music, effects and water", 14, INK, true);
        label(body, "Keep this installer for updates. Removing it erases its signing key. Back up any existing park before changing installations.", 14, SOFT, false);
        setContentView(scroll);
        finishStep(ready.isFile() ? "Your build for version " + installer.versionName + " is ready to save." :
                "Allow 900 MB of free space. Your source stays unchanged.", false);
    }

    private void setBusy(boolean busy) {
        select.setEnabled(!busy);
        select.setAlpha(busy ? 0.45f : 1f);
        progress.setVisibility(busy ? View.VISIBLE : View.GONE);
        save.setVisibility(!busy && ready.isFile() ? View.VISIBLE : View.GONE);
        if (busy) getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        else getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
    }

    private void finishStep(String message, boolean failed) {
        setBusy(WORKING.get());
        status.setTextColor(failed ? GOLD : SOFT);
        status.setText(message);
    }

    private void stage(String message) {
        runOnUiThread(() -> {
            status.setTextColor(MINT);
            status.setText(message);
        });
    }

    @Override protected void onResume() {
        super.onResume();
        refreshControls();
    }

    private void refreshControls() {
        if (isDestroyed() || isFinishing()) return;
        boolean running = WORKING.get();
        setBusy(running);
        if (running) status.postDelayed(this::refreshControls, 1000);
    }

    @Override public void onBackPressed() {
        if (!WORKING.get()) super.onBackPressed();
    }

    @Override protected void onActivityResult(int request, int result, Intent intent) {
        super.onActivityResult(request, result, intent);
        if (result != RESULT_OK || intent == null || intent.getData() == null
                || (request != PICK && request != SAVE) || !WORKING.compareAndSet(false, true)) return;
        Uri uri = intent.getData();
        setBusy(true);
        new Thread(() -> {
            try {
                if (request == PICK) {
                    createGame(uri);
                    done("Ready. Save the APK to Downloads, then follow the device instructions below.", false);
                } else {
                    stage("Saving your game APK…");
                    try (InputStream in = new FileInputStream(ready);
                         OutputStream out = getContentResolver().openOutputStream(uri, "wt")) {
                        copy(in, out, null);
                    }
                    done("Saved. Keep a backup of the APK and your park.", false);
                }
            } catch (BadBase bad) {
                done("File not supported. Choose the 206,846,769-byte offline base 1.13.5 (unlimited)."
                        + (ready.isFile() ? " Save still refers to your previous build." : ""), true);
            } catch (Exception | LinkageError error) {
                Log.e("OfflineInstaller", "Local operation failed", error);
                done("Could not " + (request == PICK ? "build" : "save")
                        + " the APK. Check available space and file access. "
                        + error.getClass().getSimpleName(), true);
            } finally {
                WORKING.set(false);
                runOnUiThread(() -> setBusy(false));
            }
        }, "local-build").start();
    }

    private void done(String message, boolean failed) {
        runOnUiThread(() -> finishStep(message, failed));
    }

    private void createGame(Uri uri) throws Exception {
        File base = new File(getCacheDir(), "base.tmp");
        File unsigned = new File(getCacheDir(), "unsigned.tmp");
        File signed = new File(getCacheDir(), "signed.tmp");
        try {
            stage("1 of 3   •   Checking your offline base…");
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            try (InputStream in = getContentResolver().openInputStream(uri);
                 OutputStream out = new FileOutputStream(base)) {
                copy(in, out, digest);
            }
            StringBuilder actual = new StringBuilder();
            for (byte b : digest.digest()) actual.append(String.format(Locale.ROOT, "%02x", b & 255));
            if (!BASE.contentEquals(actual)) throw new BadBase();
            stage("2 of 3   •   Applying changes. Keep this screen open…");
            try (InputStream delta = getAssets().open("changes.bin")) {
                Patcher.apply(base, delta, unsigned);
            }
            base.delete();
            stage("3 of 3   •   Signing with your device key…");
            LocalSigner.sign(unsigned, signed);
            if (!signed.renameTo(ready)) throw new IOException("Cannot store build");
        } finally {
            base.delete();
            unsigned.delete();
            signed.delete();
        }
    }

    private static final class BadBase extends IOException {}

    private static void copy(InputStream in, OutputStream out, MessageDigest hash) throws IOException {
        if (in == null || out == null) throw new IOException("File provider unavailable");
        byte[] block = new byte[256 * 1024];
        long size = 0;
        int n;
        while ((n = in.read(block)) != -1) {
            size += n;
            if (hash != null) {
                if (size > SIZE) throw new BadBase();
                hash.update(block, 0, n);
            }
            out.write(block, 0, n);
        }
        if (hash != null && size != SIZE) throw new BadBase();
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    private LinearLayout column() {
        LinearLayout layout = new LinearLayout(this);
        layout.setOrientation(LinearLayout.VERTICAL);
        return layout;
    }

    private GradientDrawable shape(int color, int radius) {
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(color);
        shape.setCornerRadius(dp(radius));
        return shape;
    }

    private TextView label(LinearLayout parent, String text, int sp, int color, boolean bold) {
        TextView view = new TextView(this);
        view.setText(text);
        view.setTextColor(color);
        view.setTextSize(sp);
        view.setPadding(0, dp(5), 0, dp(5));
        view.setLineSpacing(dp(2), 1f);
        if (bold) view.setTypeface(Typeface.create("sans-serif-medium", Typeface.NORMAL));
        parent.addView(view, -1, -2);
        return view;
    }

    private Button action(LinearLayout parent, String text, boolean primary) {
        Button button = new Button(this);
        button.setText(text);
        button.setAllCaps(false);
        button.setTextSize(16);
        button.setGravity(Gravity.CENTER);
        button.setTextColor(primary ? DARK : MINT);
        button.setBackground(shape(primary ? MINT : DARK, 14));
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, -2);
        params.topMargin = dp(10);
        button.setMinHeight(dp(52));
        parent.addView(button, params);
        return button;
    }
}
