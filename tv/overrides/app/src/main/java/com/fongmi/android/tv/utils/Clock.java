package com.fongmi.android.tv.utils;

import android.widget.TextView;

import com.fongmi.android.tv.App;

import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.util.Locale;
import java.util.Timer;
import java.util.TimerTask;

public class Clock {

    private DateTimeFormatter format;
    private Callback callback;
    private TextView view;
    private Timer timer;
    private long generation;
    private Tick pendingTick;
    private boolean released;

    public static Clock create() {
        return new Clock();
    }

    public static Clock create(TextView view) {
        return new Clock().view(view).format("HH:mm:ss");
    }

    public Clock() {
    }

    public synchronized Clock view(TextView view) {
        if (!released) this.view = view;
        return this;
    }

    public synchronized Clock format(String format) {
        if (!released) this.format = DateTimeFormatter.ofPattern(format, Locale.getDefault());
        return this;
    }

    public synchronized void setCallback(Callback callback) {
        if (!released) this.callback = callback;
    }

    public synchronized void start() {
        if (released) return;
        stop();
        long owner = generation;
        timer = new Timer();
        timer.schedule(new TimerTask() {
            @Override
            public void run() {
                enqueue(owner);
            }
        }, 0, 1000);
    }

    private synchronized void enqueue(long owner) {
        if (released || timer == null || generation != owner || pendingTick != null) return;
        pendingTick = new Tick(owner);
        App.post(pendingTick);
    }

    private final class Tick implements Runnable {
        private final long owner;
        private Tick(long owner) { this.owner = owner; }
        @Override public void run() { doJob(this); }
    }

    private synchronized void doJob(Tick tick) {
        if (released || timer == null || generation != tick.owner || pendingTick != tick) return;
        pendingTick = null;
        try {
            long time = System.currentTimeMillis();
            // Never derive history or playhead progress from the timer.
            // The existing callback continues to read the real player.
            if (callback != null) callback.onTimeChanged(time);
            if (!released && generation == tick.owner && timer != null && view != null)
                view.setText(format.format(LocalDateTime.now()));
        } catch (Exception ignored) {
        }
    }

    public synchronized Clock stop() {
        generation++;
        if (timer != null) timer.cancel();
        timer = null;
        if (pendingTick != null) App.removeCallbacks(pendingTick);
        pendingTick = null;
        return this;
    }

    public synchronized void release() {
        stop();
        released = true;
        callback = null;
        view = null;
        format = null;
    }

    public interface Callback {

        void onTimeChanged(long time);
    }
}
