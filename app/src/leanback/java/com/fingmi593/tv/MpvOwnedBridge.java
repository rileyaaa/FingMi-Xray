package com.fingmi593.tv;

import java.security.SecureRandom;
import java.util.Objects;

/**
 * JNI ownership boundary for the independently linked progressive MPV runtime.
 * Inactive until the existing engine can offer its exclusive initialized handle and matching
 * verified sidecar; does not load a library or select an engine.
 */
final class MpvOwnedBridge implements AutoCloseable {
    private static final int INVALID_PARAMETER = -4;
    private static final int UNINITIALIZED = -3;
    private static final SecureRandom NONCE = new SecureRandom();

    /** One-shot handoff from the same native-player worker. Never give another owner this pointer. */
    static final class Initialization {
        private final Thread worker = Thread.currentThread();
        private long unowned;

        Initialization(long initializedMpvHandle) {
            if (initializedMpvHandle == 0) throw new IllegalArgumentException("Missing initialized player");
            unowned = initializedMpvHandle;
        }

        /** If native adoption fails, the original engine still owns termination. */
        long takeUnadopted() {
            requireWorker(worker);
            long returned = unowned;
            unowned = 0;
            return returned;
        }
    }

    private final Thread worker;
    private long owned;
    private long lastRequest;
    private MpvProgressiveInput current;

    private MpvOwnedBridge(Thread worker) {
        this.worker = worker;
    }

    static MpvOwnedBridge adopt(Initialization offer) {
        Objects.requireNonNull(offer);
        requireWorker(offer.worker);
        if (offer.unowned == 0) throw new IllegalStateException("Player handoff already used");
        // Allocate first: ownership cannot be stranded if creating a Java object fails.
        var binding = new MpvOwnedBridge(offer.worker);
        binding.owned = nativeAdopt(offer.unowned);
        if (binding.owned == 0) throw new IllegalStateException("Owned player unavailable");
        offer.unowned = 0;
        return binding;
    }

    /**
     * A non-negative result is submission, not readiness. Caller's existing event owner must
     * correlate command reply, playlist entry and media generation before exposing playback.
     * The lifetime owner can cancel this exact source on another thread, even before submission.
     */
    int load(MpvProgressiveInput input, long request) {
        requireWorker(worker);
        Objects.requireNonNull(input);
        if (owned == 0) return UNINITIALIZED;
        if (request <= lastRequest || !input.maySubmitToNative()) return INVALID_PARAMETER;
        byte[] nonce = new byte[16];
        NONCE.nextBytes(nonce);
        lastRequest = request;
        int result = nativeLoad(owned, input, nonce, request);
        // Never cancel input if it was refused: it may already belong to another lease.
        if (result >= 0) current = input;
        return result;
    }

    int stop(long request) {
        requireWorker(worker);
        if (owned == 0) return UNINITIALIZED;
        if (request <= lastRequest) return INVALID_PARAMETER;
        lastRequest = request;
        current = null; // Native stop revokes its registration before queueing stop.
        return nativeStop(owned, request);
    }

    /**
     * Calls this worker's terminal native join after the Java lease is revoked. Do not call
     * from the TV UI thread or hold a lock needed by DataSource/MPV callbacks.
     */
    @Override public void close() {
        requireWorker(worker);
        long closing = owned;
        if (closing == 0) return;
        owned = 0;
        try {
            retireCurrent();
        } finally {
            nativeTerminate(closing);
        }
    }

    private void retireCurrent() {
        MpvProgressiveInput closing = current;
        current = null;
        if (closing != null) closing.cancel();
    }

    private static void requireWorker(Thread worker) {
        if (worker != Thread.currentThread()) throw new IllegalStateException("Wrong player worker");
    }

    private static native long nativeAdopt(long initialized);
    private static native int nativeLoad(long owned, MpvProgressiveInput input, byte[] nonce, long request);
    private static native int nativeStop(long owned, long request);
    private static native void nativeTerminate(long owned);
}
