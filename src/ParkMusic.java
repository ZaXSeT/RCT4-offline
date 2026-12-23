package com.atari.mobile.rct4m;

import android.app.Activity;
import android.app.Application;
import android.content.Context;
import android.content.SharedPreferences;
import android.content.res.AssetFileDescriptor;
import android.media.AudioAttributes;
import android.media.MediaPlayer;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.util.Log;
import android.view.ViewTreeObserver;

import java.io.IOException;

/** Foreground park music. Player, lifecycle and preference state live on the main thread. */
final class ParkMusic implements Application.ActivityLifecycleCallbacks,
        ViewTreeObserver.OnWindowFocusChangeListener,
        SharedPreferences.OnSharedPreferenceChangeListener {
    private static final String GAME = "com.atari.mobile.rct4m";
    private static final String TRACK = "Bundle/Tycoon/Music/rct_funky_disco_music_v5_128k.mp3";
    private static final String VOLUME = "MusicVolume";
    private static final String TAG = "ParkMusic";
    private static final Handler MAIN = new Handler(Looper.getMainLooper());
    private static ParkMusic instance;
    private static boolean parkReady;

    private Activity activity;
    private SharedPreferences preferences;
    private MediaPlayer player;
    private boolean resumed, focused, prepared;

    static void start(Context context) {
        if (!GAME.equals(context.getPackageName())) return;
        Runnable register = () -> {
            if (instance != null) return;
            try {
                Application app = context instanceof Activity
                        ? ((Activity) context).getApplication()
                        : (Application) context.getApplicationContext();
                ParkMusic music = new ParkMusic();
                app.registerActivityLifecycleCallbacks(music);
                instance = music;
            } catch (RuntimeException e) {
                Log.w(TAG, "Music lifecycle unavailable", e);
            }
        };
        // The normal call is inside onCreate, before the first onResume.
        if (Looper.myLooper() == MAIN.getLooper()) register.run();
        else MAIN.post(register);
    }

    static void ready() {
        MAIN.post(() -> {
            if (parkReady) return;
            parkReady = true;
            if (instance != null) instance.update();
        });
    }

    @Override public void onActivityResumed(Activity current) {
        if (!(GAME + ".rct").equals(current.getClass().getName())) return;
        try {
            if (activity != current) {
                detach();
                activity = current;
                preferences = current.getSharedPreferences("rct", Context.MODE_PRIVATE);
                preferences.registerOnSharedPreferenceChangeListener(this);
                current.getWindow().getDecorView().getViewTreeObserver()
                        .addOnWindowFocusChangeListener(this);
            }
            resumed = true;
            focused = current.hasWindowFocus();
            update();
        } catch (RuntimeException e) {
            Log.w(TAG, "Music unavailable for this window", e);
            detach();
        }
    }

    @Override public void onWindowFocusChanged(boolean hasFocus) {
        focused = hasFocus;
        update();
    }

    @Override public void onActivityPaused(Activity current) {
        if (activity == current) {
            resumed = false;
            update();
        }
    }

    @Override public void onActivityStopped(Activity current) { onActivityPaused(current); }
    @Override public void onActivityStarted(Activity current) {}
    @Override public void onActivityCreated(Activity current, Bundle state) {}
    @Override public void onActivitySaveInstanceState(Activity current, Bundle state) {}

    @Override public void onActivityDestroyed(Activity current) {
        if (activity == current) {
            detach();
            if (!current.isChangingConfigurations()) parkReady = false;
        }
    }

    private void detach() {
        resumed = focused = false;
        release();
        if (preferences != null) preferences.unregisterOnSharedPreferenceChangeListener(this);
        preferences = null;
        if (activity != null && activity.getWindow() != null) {
            ViewTreeObserver observer = activity.getWindow().getDecorView().getViewTreeObserver();
            if (observer.isAlive()) observer.removeOnWindowFocusChangeListener(this);
        }
        activity = null;
    }

    @Override public void onSharedPreferenceChanged(SharedPreferences prefs, String key) {
        if (key == null || VOLUME.equals(key)) MAIN.post(this::update);
    }

    private void update() {
        try {
            float volume = 0;
            if (parkReady && resumed && focused && preferences != null) {
                float value = preferences.getFloat(VOLUME, 0.5f);
                if (value > 0) volume = Math.min(value, 1f);
            }
            if (volume == 0) {
                if (prepared && player.isPlaying()) player.pause();
            } else if (player == null) {
                prepare();
            } else if (prepared) {
                player.setVolume(volume, volume);
                if (!player.isPlaying()) {
                    player.start();
                    Log.i(TAG, "Playing local park music");
                }
            }
        } catch (IOException | RuntimeException e) {
            Log.w(TAG, "Local music unavailable", e);
            release();
        }
    }

    private void prepare() throws IOException {
        player = new MediaPlayer();
        // Share the game's audio routing. A second focus request can interrupt effects.
        player.setAudioAttributes(new AudioAttributes.Builder()
                .setUsage(AudioAttributes.USAGE_GAME)
                .setContentType(AudioAttributes.CONTENT_TYPE_MUSIC).build());
        try (AssetFileDescriptor file = activity.getAssets().openFd(TRACK)) {
            player.setDataSource(file.getFileDescriptor(), file.getStartOffset(), file.getLength());
        }
        player.setLooping(true);
        player.setOnPreparedListener(source -> {
            if (source != player) return;
            prepared = true;
            update();
        });
        player.setOnErrorListener((source, what, extra) -> {
            if (source == player) {
                Log.w(TAG, "Music playback error " + what + "/" + extra);
                release();
            }
            return true;
        });
        player.prepareAsync();
    }

    private void release() {
        MediaPlayer previous = player;
        player = null;
        prepared = false;
        if (previous != null) {
            try {
                previous.release();
            } catch (RuntimeException e) {
                Log.w(TAG, "Music release failed", e);
            }
        }
    }
}
