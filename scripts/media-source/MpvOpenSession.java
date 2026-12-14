package com.fingmi593.tv;

import androidx.media3.common.text.SubtitleOffsets;

import java.util.Objects;

/**
 * Opens one player on its playback worker. The Android native entry accepts only a valid
 * android.view.Surface; keeping Object here lets the same ownership code run on a host JVM.
 * Stop/close on the same worker before the framework releases or replaces that Surface.
 */
final class MpvOpenSession implements AutoCloseable {
    private final Thread worker = Thread.currentThread();
    private final long[] lease = new long[2]; // unadopted handle, JNI global surface
    private MpvOwnedBridge player;

    static MpvOpenSession open(Object surface) {
        return open(surface, false);
    }

    static MpvOpenSession open(Object surface, boolean startPaused) {
        Objects.requireNonNull(surface);
        System.loadLibrary("fingmi593-open-session");
        return new MpvOpenSession(surface, startPaused);
    }

    private MpvOpenSession(Object surface, boolean startPaused) {
        if (!nativePrepare(surface, lease, startPaused)) throw new IllegalStateException("Cannot open MPV output");
        try {
            var offer = new MpvOwnedBridge.Initialization(lease[0]);
            try {
                player = MpvOwnedBridge.adopt(offer);
            } finally {
                lease[0] = offer.takeUnadopted();
            }
        } finally {
            // On a failed handoff no binding owns the initialized player.
            if (player == null) releaseOutput();
        }
    }

    MpvOwnedBridge player() {
        requireWorker();
        if (player == null) throw new IllegalStateException("Player already closed");
        return player;
    }

    SubtitleOffsets getSubtitleOffsets(MpvOwnedBridge.RenderTicket ticket) {
        var owner = player();
        if (!owner.current(ticket)) return null;
        var state = owner.subtitlePresentation(ticket.request, ticket.entry);
        return state == null ? null : new SubtitleOffsets(state.primaryMs(), state.secondaryMs());
    }

    boolean setSubtitleOffsets(MpvOwnedBridge.RenderTicket ticket, SubtitleOffsets values) {
        Objects.requireNonNull(values);
        var owner = player();
        if (!owner.current(ticket)) return false;
        var old = owner.subtitlePresentation(ticket.request, ticket.entry);
        if (old == null) return false;
        final MpvOwnedBridge.SubtitlePresentation next;
        try {
            next = new MpvOwnedBridge.SubtitlePresentation(values.primaryMs, values.secondaryMs,
                    old.primaryVisible(), old.secondaryVisible());
        } catch (IllegalArgumentException invalidTiming) {
            return false;
        }
        return owner.setSubtitlePresentation(ticket.request, ticket.entry, next) &&
                next.equals(owner.subtitlePresentation(ticket.request, ticket.entry));
    }

    @Override public void close() {
        requireWorker();
        MpvOwnedBridge closing = player;
        if (closing == null) return;
        player = null;
        try {
            closing.close(); // revoke inputs, then join the player while the Surface is still valid
        } finally {
            releaseOutput();
        }
    }

    private void releaseOutput() {
        nativeRelease(lease[0], lease[1]);
        lease[0] = lease[1] = 0;
    }

    private void requireWorker() {
        if (worker != Thread.currentThread()) throw new IllegalStateException("Wrong MPV worker");
    }

    private static native boolean nativePrepare(Object surface, long[] lease, boolean startPaused);
    private static native void nativeRelease(long unadopted, long globalSurface);
}
