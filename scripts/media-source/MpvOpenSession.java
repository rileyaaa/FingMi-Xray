package com.fingmi593.tv;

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
        Objects.requireNonNull(surface);
        System.loadLibrary("fingmi593-open-session");
        return new MpvOpenSession(surface);
    }

    private MpvOpenSession(Object surface) {
        if (!nativeOpen(surface, lease)) throw new IllegalStateException("Cannot open MPV output");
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

    private static native boolean nativeOpen(Object surface, long[] lease);
    private static native void nativeRelease(long unadopted, long globalSurface);
}
