package com.fongmi.android.tv.utils;

import android.content.Intent;
import android.os.CountDownTimer;
import android.os.SystemClock;

import com.fongmi.android.tv.App;
import com.fongmi.android.tv.event.ActionEvent;
import com.fongmi.android.tv.service.PlaybackService;

import java.util.concurrent.TimeUnit;

public class Timer {

    private CountDownTimer timer;
    private Callback callback;
    private long deadline;

    private static class Loader {
        static volatile Timer INSTANCE = new Timer();
    }

    public static Timer get() {
        return Loader.INSTANCE;
    }

    public boolean isRunning() {
        return timer != null;
    }

    public void setCallback(Callback callback) {
        this.callback = callback;
    }

    public void clearCallback(Callback callback) {
        if (this.callback == callback) this.callback = null;
    }

    public long getTick() {
        return isRunning() ? Math.max(0, deadline - SystemClock.elapsedRealtime()) : 0;
    }

    public void set(long t) {
        reset();
        deadline = SystemClock.elapsedRealtime() + t;
        timer = new CountDownTimer(t, 1000) {
            @Override
            public void onTick(long tick) {
                if (timer == this && callback != null) callback.onTick(tick);
            }

            @Override
            public void onFinish() {
                if (timer != this) return;
                reset();
                if (PlaybackService.isRunning()) sendPause();
                if (callback != null) callback.onFinish();
            }
        };
        timer.start();
    }

    private void sendPause() {
        Intent intent = new Intent(App.get(), PlaybackService.class);
        intent.setAction(ActionEvent.PAUSE);
        App.get().startService(intent);
    }

    public void delay() {
        if (isRunning()) set(getTick() + TimeUnit.MINUTES.toMillis(5));
    }

    public void reset() {
        if (timer != null) timer.cancel();
        timer = null;
        deadline = 0;
    }

    public interface Callback {

        void onTick(long tick);

        void onFinish();
    }
}
