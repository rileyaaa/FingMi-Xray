// SPDX-License-Identifier: GPL-3.0-only
package com.fingmi593.tv;

import android.Manifest;
import android.app.Activity;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;

import java.util.Collections;
import java.util.IdentityHashMap;
import java.util.Set;
import java.util.function.Consumer;
import java.util.function.Predicate;

/** Main-thread Leanback owner of the renderer start request, not CastActivity's service binding. */
public final class TvRendererLifecycle {
    private static final Set<Activity> homes = Collections.newSetFromMap(new IdentityHashMap<>());
    private static final Set<Activity> started = Collections.newSetFromMap(new IdentityHashMap<>());
    private static final Set<Activity> resumed = Collections.newSetFromMap(new IdentityHashMap<>());
    private static final Handler main = new Handler(Looper.getMainLooper());
    private static final int WAKE_CHECKS = 3;
    private static Runnable pendingWake;
    private static Context app;
    private static Predicate<Context> start;
    private static Consumer<Context> stop;
    private static BroadcastReceiver receiver;
    private static boolean requested, screenOff;

    private TvRendererLifecycle() {}

    public static void permission(Activity home, boolean granted, Predicate<Context> onStart, Consumer<Context> onStop) {
        if (home.isDestroyed() || home.isFinishing()) return;
        if (granted) {
            homes.add(home);
            app = home.getApplicationContext();
            start = onStart;
            stop = onStop;
        } else {
            homes.remove(home);
        }
        update(granted ? WAKE_CHECKS : 0);
    }

    public static void started(Activity page) {
        started.add(page);
        update();
    }

    public static void resumed(Activity page) {
        boolean firstResume = started.contains(page) && resumed.add(page);
        update(firstResume ? WAKE_CHECKS : 0);
    }

    public static void paused(Activity page) {
        resumed.remove(page);
        if (resumed.isEmpty()) cancelWake();
    }

    public static void stopped(Activity page) {
        paused(page);
        started.remove(page);
        update();
    }

    public static void destroyed(Activity page) {
        homes.remove(page);
        stopped(page);
    }

    public static void release() {
        homes.clear();
        update();
    }

    private static void cancelWake() {
        if (pendingWake != null) main.removeCallbacks(pendingWake);
        pendingWake = null;
    }

    private static void update() {
        update(0);
    }

    private static boolean localNetworkGranted() {
        if (Build.VERSION.SDK_INT < 37) return true;
        try {
            return app.checkSelfPermission(Manifest.permission.ACCESS_LOCAL_NETWORK) == PackageManager.PERMISSION_GRANTED;
        } catch (RuntimeException unavailable) {
            return false; // Do not rely on a past grant when Android cannot confirm it.
        }
    }

    private static void update(int wakeChecks) {
        if (app == null) return;
        if (homes.isEmpty() || started.isEmpty()) {
            cancelWake();
            stopIfRequested();
            if (receiver != null) {
                try { app.unregisterReceiver(receiver); }
                catch (IllegalArgumentException ignored) { }
                receiver = null;
            }
            screenOff = false;
            if (homes.isEmpty()) {
                app = null;
                start = null;
                stop = null;
            }
            return;
        }
        if (receiver == null) observeScreen();
        if (!localNetworkGranted()) {
            cancelWake();
            stopIfRequested();
            return;
        }
        if (requested || screenOff || resumed.isEmpty()) return;
        boolean interactive = false;
        try {
            PowerManager power = app.getSystemService(PowerManager.class);
            interactive = power != null && power.isInteractive();
        } catch (SecurityException denied) {
            cancelWake();
            return;
        } catch (RuntimeException unavailable) {
            // Keep the renderer stopped; allow only the existing bounded wake checks.
        }
        if (!interactive) {
            // SCREEN_ON can precede onResume or the permission result while power still lags.
            if (wakeChecks > 0 && pendingWake == null) {
                pendingWake = () -> {
                    pendingWake = null;
                    update(wakeChecks - 1);
                };
                main.postDelayed(pendingWake, 200L * (WAKE_CHECKS + 1 - wakeChecks));
            }
            return;
        }
        cancelWake();
        for (Activity page : resumed) {
            if (page.isFinishing() || page.isDestroyed()) continue;
            try { requested = start.test(app); }
            catch (SecurityException | IllegalStateException ignored) { /* Retry only at another foreground opportunity. */ }
            return;
        }
    }

    private static void stopIfRequested() {
        if (!requested) return;
        requested = false;
        try { stop.accept(app); }
        catch (SecurityException | IllegalStateException ignored) { }
    }

    private static void observeScreen() {
        IntentFilter filter = new IntentFilter();
        filter.addAction(Intent.ACTION_SCREEN_OFF);
        filter.addAction(Intent.ACTION_SCREEN_ON);
        BroadcastReceiver listener = new BroadcastReceiver() {
            @Override public void onReceive(Context context, Intent intent) {
                if (receiver != this) return;
                if (Intent.ACTION_SCREEN_OFF.equals(intent.getAction())) {
                    screenOff = true;
                    cancelWake();
                    stopIfRequested();
                } else if (Intent.ACTION_SCREEN_ON.equals(intent.getAction())) {
                    screenOff = false;
                    update(WAKE_CHECKS);
                }
            }
        };
        try {
            if (Build.VERSION.SDK_INT >= 33) app.registerReceiver(listener, filter, Context.RECEIVER_NOT_EXPORTED);
            else app.registerReceiver(listener, filter);
            receiver = listener;
        } catch (SecurityException | IllegalArgumentException ignored) { /* Activity callbacks still bound the service. */ }
    }
}
