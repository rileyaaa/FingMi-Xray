package com.fongmi.android.tv.probe;

/** Single-threaded state for one Media3 application's output and media generations. */
final class MpvMedia3FrameGate {
    private long surface, media;
    private boolean sent, pending;

    void reset(long surface, long media) {
        this.surface = surface;
        this.media = media;
        sent = false;
        pending = false;
    }

    boolean offer(long actualSurface, long actualMedia) {
        if (surface == 0 || media == 0 || sent || surface != actualSurface || media != actualMedia)
            return false;
        sent = true;
        pending = true;
        return true;
    }

    boolean take() {
        boolean event = pending;
        pending = false;
        return event;
    }
}
