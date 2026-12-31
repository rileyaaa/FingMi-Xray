package com.fingmi593.policy;

/** Binder commands can arrive from different activity clients and in either order. */
public final class TransportEpoch {
    private long newest;
    private long active;

    public boolean claim(long candidate) {
        if (candidate <= newest) return false;
        newest = candidate;
        return true;
    }

    public boolean markActive(long candidate) {
        if (candidate == 0 || candidate != newest || active != 0) return false;
        active = candidate;
        return true;
    }

    public boolean owns(long candidate) { return candidate > 0 && active == candidate; }

    public long retire() {
        long previous = active;
        active = 0;
        return previous;
    }
}
