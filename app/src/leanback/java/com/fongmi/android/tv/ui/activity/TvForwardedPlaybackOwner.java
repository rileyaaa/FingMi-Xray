package com.fongmi.android.tv.ui.activity;

/** Tracks only the current ordinary forwarded child request, never its result data. */
final class TvForwardedPlaybackOwner {
    private boolean pending;
    private Object owner;

    boolean awaiting() {
        return pending;
    }

    boolean begin(Object source) {
        if (pending || source == null) return false;
        pending = true;
        owner = source;
        return true;
    }

    boolean owns(Object source) {
        return pending && source != null && owner == source;
    }

    void retire() {
        // The framework can still return the old fixed request code. Do not
        // let a new forwarded child reuse that code until it has been consumed.
        owner = null;
    }

    boolean consume(Object source) {
        boolean accepted = owns(source);
        clear();
        return accepted;
    }

    void clear() {
        pending = false;
        owner = null;
    }

    void restore(boolean waiting, boolean current, Object source) {
        pending = waiting;
        owner = waiting && current ? source : null;
    }
}
