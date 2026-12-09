package com.fongmi.android.tv.player.audio;

import java.util.Objects;
import java.util.function.BooleanSupplier;

/** Ownership shared by playback PCM and the subtitle consumer, independent of the backend. */
public final class AudioSubtitleCaptureScope {
    public enum Mode {
        PCM, PENDING, PASSTHROUGH, TUNNELING, NATIVE_UNAVAILABLE, UNSUPPORTED, ERROR
    }

    /** This object is the identity token handed to the producing backend. */
    public static final class Capture {
        private final Object period;
        private Capture(Object period) { this.period = period; }
    }

    /** A synchronous or delayed drain callback may consume this ticket only once. */
    public static final class Drain {
        public final Capture capture;
        private final long revision;
        private Drain(Capture capture, long revision) { this.capture = capture; this.revision = revision; }
    }

    private Capture current;
    private Drain requested;
    private boolean completed;
    private Mode observed = Mode.PENDING;
    private long revision;

    public synchronized Capture open(Object period, Mode mode) {
        if (period == null || (mode != Mode.PCM && mode != Mode.PENDING)) return null;
        if (current != null) return null;
        current = new Capture(period);
        revision++;
        observed = mode;
        requested = null;
        completed = false;
        return current;
    }

    public synchronized Capture current() { return current; }

    public synchronized boolean sameOwner(Capture capture, Object currentPeriod) {
        return current != null && current == capture && Objects.equals(current.period, currentPeriod);
    }

    /** Publish an actual application-looper output transition, independent of delayed PCM callbacks. */
    public synchronized boolean observe(Capture capture, Object period, Mode mode) {
        if (mode == null || !sameOwner(capture, period)) return false;
        if (observed != mode) { observed = mode; revision++; }
        return true;
    }

    public synchronized boolean admits(Object token, Object sourcePeriod, Object currentPeriod, Mode mode) {
        return !completed && mode == Mode.PCM && observed == Mode.PCM && current != null && current == token &&
                Objects.equals(current.period, sourcePeriod) && Objects.equals(current.period, currentPeriod);
    }

    public synchronized BooleanSupplier admission(Object token, Object sourcePeriod, Object currentPeriod, Mode mode) {
        final long receipt = revision;
        return () -> currentAdmission(receipt, token, sourcePeriod, currentPeriod, mode);
    }

    private synchronized boolean currentAdmission(long receipt, Object token, Object sourcePeriod,
                                                  Object currentPeriod, Mode mode) {
        return receipt == revision && admits(token, sourcePeriod, currentPeriod, mode);
    }

    public synchronized Drain requestDrain(Capture capture, Object period, Mode mode) {
        if (requested != null || !admits(capture, period, period, mode)) return null;
        requested = new Drain(capture, revision);
        return requested;
    }

    public synchronized boolean hasDrain() { return requested != null; }
    public synchronized boolean draining() { return requested != null && !completed; }

    public synchronized boolean canFinish(Drain drain, Object period, Mode mode) {
        return drain != null && drain == requested && revision == drain.revision && admits(drain.capture, period, period, mode);
    }

    public synchronized boolean complete(Drain drain, Object period, Mode mode) {
        if (!canFinish(drain, period, mode)) return false;
        completed = true;
        return true;
    }

    public synchronized boolean stillCompleted(Drain drain, Object period) {
        return completed && observed == Mode.PCM && drain != null && drain == requested &&
                revision == drain.revision && sameOwner(drain.capture, period);
    }

    public synchronized boolean revoke(Capture capture) {
        if (capture == null || capture != current) return false;
        current = null;
        revision++;
        observed = Mode.PENDING;
        requested = null;
        completed = false;
        return true;
    }
}
