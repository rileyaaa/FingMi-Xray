package com.fingmi593.tv;

import androidx.media3.common.C;

import java.security.SecureRandom;
import java.util.Objects;
import java.util.function.BooleanSupplier;

/**
 * JNI ownership boundary for the independently linked progressive MPV runtime.
 * Inactive until the existing engine can offer its exclusive initialized handle and matching
 * verified sidecar; does not load a library or select an engine.
 */
final class MpvOwnedBridge implements AutoCloseable {
    private static final int EVENT_OWNER_CONTRACT = 0x05930004;
    private static final int INVALID_PARAMETER = -4;
    private static final int UNINITIALIZED = -3;
    private static final int START_UNAVAILABLE = -4096; // Private pre-submission JNI result.
    private static final long MAX_START_MS = (1L << 42) - 1;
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
    // A second core can have the same request and playlist IDs, but not this live handle.
    private final long initializedIdentity;
    private long owned;
    private long lastRequest;
    private BooleanSupplier currentOwner;
    private Runnable cancelCurrent;

    private MpvOwnedBridge(Thread worker, long initializedIdentity) {
        this.worker = worker;
        this.initializedIdentity = initializedIdentity;
    }

    static MpvOwnedBridge adopt(Initialization offer) {
        Objects.requireNonNull(offer);
        requireWorker(offer.worker);
        if (offer.unowned == 0) throw new IllegalStateException("Player handoff already used");
        // Allocate first: ownership cannot be stranded if creating a Java object fails.
        var binding = new MpvOwnedBridge(offer.worker, offer.unowned);
        try {
            // An old installed MPV can be usable for its own legacy path without providing
            // this contract. Do not transfer or terminate its handle in that case.
            if (nativeContract() == EVENT_OWNER_CONTRACT) binding.owned = nativeAdopt(offer.unowned);
        } catch (LinkageError unavailable) {
            // Optional dependency unavailable; the old engine still owns this handle.
        }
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
        return loadAt(input, request, C.TIME_UNSET);
    }

    /** Optional strict start position. An unavailable extension never changes the current lease. */
    int loadAt(MpvProgressiveInput input, long request, long startMs) {
        requireWorker(worker);
        Objects.requireNonNull(input);
        if (owned == 0) return UNINITIALIZED;
        boolean useDefault = startMs == C.TIME_UNSET;
        if ((!useDefault && (startMs < 0 || startMs > MAX_START_MS)) ||
                request <= lastRequest || !input.maySubmitToNative()) return INVALID_PARAMETER;
        byte[] nonce = new byte[16];
        NONCE.nextBytes(nonce);
        final int result;
        if (useDefault) {
            lastRequest = request;
            result = nativeLoad(owned, input, nonce, request);
        } else {
            try {
                result = nativeLoadAt(owned, input, nonce, request, startMs);
            } catch (UnsatisfiedLinkError legacySidecar) {
                return MpvProgressiveInput.MPV_UNSUPPORTED;
            }
            if (result == START_UNAVAILABLE) return MpvProgressiveInput.MPV_UNSUPPORTED;
            lastRequest = request;
        }
        // Never cancel input if it was refused: it may already belong to another lease.
        if (result >= 0) {
            currentOwner = input::stillOwned;
            cancelCurrent = input::cancel;
        }
        return result;
    }

    /**
     * Same-owner group of progressive sources, not raw URL/EDL text. Keep the
     * group entitlement separate from the end/closure of any individual part.
     */
    static final class Edl {
        static final int MAX_PARTS = 32;
        private static final long MAX_DURATION_MS = (1L << 42) - 1;
        private final MpvProgressiveInput[] parts;
        private final long[] durationMs;
        private final long totalMs;
        private final BooleanSupplier owner;

        Edl(MpvProgressiveInput[] parts, long[] durationMs, BooleanSupplier owner) {
            this.owner = Objects.requireNonNull(owner);
            this.parts = Objects.requireNonNull(parts).clone();
            this.durationMs = Objects.requireNonNull(durationMs).clone();
            if (this.parts.length < 2 || this.parts.length > MAX_PARTS || this.parts.length != this.durationMs.length)
                throw new IllegalArgumentException("Invalid media group");
            long total = 0;
            for (int i = 0; i < this.parts.length; i++) {
                if (this.parts[i] == null || !this.parts[i].belongsTo(owner) ||
                        this.durationMs[i] <= 0 || this.durationMs[i] > MAX_DURATION_MS - total)
                    throw new IllegalArgumentException("Invalid media group");
                total += this.durationMs[i];
                for (int j = 0; j < i; j++)
                    if (this.parts[i] == this.parts[j]) throw new IllegalArgumentException("Invalid media group");
            }
            totalMs = total;
        }

        boolean ownerCurrent() { return owner.getAsBoolean(); }

        private boolean maySubmit() {
            if (!owner.getAsBoolean()) return false;
            for (var part : parts) if (!part.maySubmitToNative()) return false;
            return true;
        }

        private void cancel() {
            for (var part : parts) part.cancel();
        }
    }

    int loadEdl(Edl item, long request) {
        return loadEdlAt(item, request, C.TIME_UNSET);
    }

    // Optional start, never a fallback to zero. A missing extension cannot consume a lease.
    int loadEdlAt(Edl item, long request, long startMs) {
        requireWorker(worker);
        Objects.requireNonNull(item);
        if (owned == 0) return UNINITIALIZED;
        final boolean defaults = startMs == C.TIME_UNSET;
        if ((!defaults && (startMs < 0 || startMs >= item.totalMs))
                || request <= lastRequest || !item.maySubmit()) return INVALID_PARAMETER;
        byte[] nonce = new byte[16 * item.parts.length];
        NONCE.nextBytes(nonce);
        final int result;
        if (defaults) {
            lastRequest = request;
            result = nativeLoadEdl(owned, item.parts, nonce, item.durationMs, request);
        } else {
            try {
                result = nativeLoadEdlAt(owned, item.parts, nonce, item.durationMs, request, startMs);
            } catch (UnsatisfiedLinkError unavailable) {
                return MpvProgressiveInput.MPV_UNSUPPORTED;
            }
            if (result == START_UNAVAILABLE) return MpvProgressiveInput.MPV_UNSUPPORTED;
            lastRequest = request;
        }
        if (result >= 0) {
            currentOwner = item.owner;
            cancelCurrent = item::cancel;
        }
        return result;
    }

    /**
     * Read the current transport's exact loaded entry. A future native player dispatcher uses
     * the owned event reader on this same worker; a submitted operation alone cannot pass.
     * Never cache this answer through media replacement, retirement or a UI-thread handoff.
     */
    long readyEntry(long request) {
        requireWorker(worker);
        if (owned == 0 || request <= 0 || request != lastRequest || currentOwner == null) return 0;
        if (!currentOwner.getAsBoolean()) {
            retireCurrent(); // observing revocation cannot be undone by a later readiness sample
            return 0;
        }
        long entry = nativeReadyEntry(owned, request);
        if (!currentOwner.getAsBoolean()) {
            retireCurrent();
            return 0;
        }
        return entry > 0 ? entry : 0;
    }

    /** Immutable matching source, event request and playlist entry for this one render worker. */
    static final class RenderTicket {
        final long request;
        final long entry;
        private final MpvOwnedBridge player;

        private RenderTicket(MpvOwnedBridge player, long request, long entry) {
            this.player = player;
            this.request = request;
            this.entry = entry;
        }

        boolean accepts(long rendererPlayer, long request, long entry) {
            return rendererPlayer == player.initializedIdentity && request == this.request &&
                    entry == this.entry && player.readyEntry(request) == entry;
        }
    }

    RenderTicket renderTicket(long request) {
        long entry = readyEntry(request);
        return entry > 0 ? new RenderTicket(this, request, entry) : null;
    }

    /**
     * Typed timing and visibility of two independent text tracks. The existing
     * engine must resolve its own track IDs before using this presentation control.
     */
    record SubtitlePresentation(long primaryMs, long secondaryMs, boolean primaryVisible, boolean secondaryVisible) {
        private static final long MAX_OFFSET_MS = 300_000;
        SubtitlePresentation {
            if (primaryMs < -MAX_OFFSET_MS || primaryMs > MAX_OFFSET_MS ||
                    secondaryMs < -MAX_OFFSET_MS || secondaryMs > MAX_OFFSET_MS)
                throw new IllegalArgumentException("Subtitle offset outside the TV range");
        }
    }

    SubtitlePresentation subtitlePresentation(long request, long entry) {
        if (entry <= 0 || readyEntry(request) != entry) return null;
        var state = nativeGetSubtitlePresentation(owned, request, entry);
        if (state == null || state.length != 4 || readyEntry(request) != entry) return null;
        return new SubtitlePresentation(state[0], state[1], state[2] != 0, state[3] != 0);
    }

    boolean setSubtitlePresentation(long request, long entry, SubtitlePresentation state) {
        Objects.requireNonNull(state);
        if (entry <= 0 || readyEntry(request) != entry) return false;
        return nativeSetSubtitlePresentation(owned, request, entry, state.primaryMs, state.secondaryMs,
                state.primaryVisible, state.secondaryVisible) && readyEntry(request) == entry;
    }

    /** Snapshot on the owning worker. An unknown duration is normal for live media. */
    record Clock(long positionMs, long durationMs, boolean paused, boolean seekable, float speed, float pitch) { }

    static boolean validRate(float speed, float pitch) {
        // The TV SpeedSetting slider is 0.1..5.0; libmpv accepts independent pitch.
        return speed >= 0.1f && speed <= 5f && pitch >= 0.01f && pitch <= 100f;
    }

    byte[] embeddedTracks(RenderTicket source) {
        if (!current(source)) return null;
        try {
            byte[] result = nativeTracks(owned, source.request, source.entry);
            return current(source) ? result : null;
        } catch (UnsatisfiedLinkError oldOwner) {
            return null;
        }
    }

    boolean select(RenderTicket source, int audio, int primary, int secondary) {
        if (!current(source) || audio < 0 || primary < 0 || secondary < 0 ||
                (primary != 0 && primary == secondary)) return false;
        try {
            return nativeSelect(owned, source.request, source.entry, audio, primary, secondary) && current(source);
        } catch (UnsatisfiedLinkError oldOwner) {
            return false;
        }
    }

    boolean rate(RenderTicket source, float speed, float pitch) {
        if (!current(source) || !validRate(speed, pitch)) return false;
        try {
            return nativeRate(owned, source.request, source.entry, speed, pitch) && current(source);
        } catch (UnsatisfiedLinkError oldOwner) {
            return false;
        }
    }

    boolean current(RenderTicket source) {
        requireWorker(worker);
        return source != null && source.player == this && source.entry == readyEntry(source.request);
    }

    Clock clock(RenderTicket source) {
        if (!current(source)) return null;
        try {
            long[] state = nativeClock(owned, source.request, source.entry);
            return state != null && state.length == 6 && current(source)
                    ? new Clock(state[0], state[1] < 0 ? C.TIME_UNSET : state[1], state[2] != 0, state[3] != 0,
                            Float.intBitsToFloat((int) state[4]), Float.intBitsToFloat((int) state[5]))
                    : null;
        } catch (UnsatisfiedLinkError oldOwner) {
            return null;
        }
    }

    boolean pause(RenderTicket source, boolean paused) {
        if (!current(source)) return false;
        try {
            return nativePause(owned, source.request, source.entry, paused) && current(source);
        } catch (UnsatisfiedLinkError oldOwner) {
            return false;
        }
    }

    /** Accepted absolute seek; the event loop must still observe playback restart and the new position. */
    boolean seek(RenderTicket source, long positionMs) {
        if (!current(source) || positionMs < 0 || positionMs > MAX_START_MS) return false;
        try {
            return nativeSeek(owned, source.request, source.entry, positionMs) && current(source);
        } catch (UnsatisfiedLinkError oldOwner) {
            return false;
        }
    }

    enum ResumeFenceState { PENDING, READY, STALE, STOPPED, TIMED_OUT, FAILED, CLOSED }

    static final class ResumeFence {
        private final MpvOwnedBridge player;
        private final long ticket;
        private ResumeFence(MpvOwnedBridge player, long ticket) {
            this.player = player;
            this.ticket = ticket;
        }
    }

    enum ResumeFenceAdmission { STARTED, UNAVAILABLE, STALE, BUSY, FAILED, CLOSED }
    record ResumeFenceStart(ResumeFenceAdmission admission, ResumeFence fence) { }

    /** Before revoking the old lease, tie the optional barrier to its exact render generation. */
    ResumeFenceStart beginResumeFence(RenderTicket prior) {
        requireWorker(worker);
        if (owned == 0) return new ResumeFenceStart(ResumeFenceAdmission.CLOSED, null);
        if (prior == null || prior.player != this || readyEntry(prior.request) != prior.entry)
            return new ResumeFenceStart(ResumeFenceAdmission.STALE, null);
        final long ticket;
        try {
            ticket = nativeBeginResumeFence(owned, prior.request, prior.entry);
        } catch (UnsatisfiedLinkError legacySidecar) {
            return new ResumeFenceStart(ResumeFenceAdmission.UNAVAILABLE, null);
        }
        if (ticket > 0) return new ResumeFenceStart(ResumeFenceAdmission.STARTED, new ResumeFence(this, ticket));
        return new ResumeFenceStart(switch ((int) ticket) {
            case 0 -> ResumeFenceAdmission.UNAVAILABLE;
            case -1 -> ResumeFenceAdmission.STALE;
            case -2 -> ResumeFenceAdmission.BUSY;
            default -> ResumeFenceAdmission.FAILED;
        }, null);
    }

    /** Non-blocking snapshot. Caller still owns the sole existing poll/dispatch loop. */
    ResumeFenceState resumeFenceState(ResumeFence fence) {
        requireWorker(worker);
        if (fence == null || fence.player != this) return ResumeFenceState.STALE;
        if (owned == 0) return ResumeFenceState.CLOSED;
        final int result;
        try {
            result = nativeReadResumeFence(owned, fence.ticket);
        } catch (UnsatisfiedLinkError incompleteSidecar) {
            return ResumeFenceState.FAILED; // After admission, never reinterpret as unavailable/start unsupported.
        }
        return switch (result) {
            case 0 -> ResumeFenceState.PENDING;
            case 1 -> ResumeFenceState.READY;
            case -1 -> ResumeFenceState.STALE;
            case -2 -> ResumeFenceState.STOPPED;
            case -3 -> ResumeFenceState.TIMED_OUT;
            default -> ResumeFenceState.FAILED;
        };
    }

    // Narrow Java transport driver, not a full player dispatch. An engine retaining raw event
    // payloads instead uses fm593_mpv_wait_owned on its native worker. Never both on one handle.
    int pollOwnedEvent(int waitMillis) {
        requireWorker(worker);
        return owned != 0 && waitMillis >= 0 && waitMillis <= 100 ? nativePollEvent(owned, waitMillis) : -4;
    }

    /** Exclusive, single-item pump: only a clean EOF is surfaced as END_FILE. */
    int pollPlaybackEvent(long request, int waitMillis) {
        requireWorker(worker);
        if (owned == 0 || request != lastRequest || request <= 0 || waitMillis < 0 || waitMillis > 100)
            return INVALID_PARAMETER;
        return nativePlaybackEvent(owned, request, waitMillis);
    }

    int stop(long request) {
        requireWorker(worker);
        if (owned == 0) return UNINITIALIZED;
        if (request <= lastRequest) return INVALID_PARAMETER;
        lastRequest = request;
        retireCurrent(); // Also revoke all siblings before queueing stop on the native worker.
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
        Runnable closing = cancelCurrent;
        currentOwner = null;
        cancelCurrent = null;
        if (closing != null) closing.run();
    }

    private static void requireWorker(Thread worker) {
        if (worker != Thread.currentThread()) throw new IllegalStateException("Wrong player worker");
    }

    private static native int nativeContract();
    private static native long nativeAdopt(long initialized);
    private static native int nativeLoad(long owned, MpvProgressiveInput input, byte[] nonce, long request);
    private static native int nativeLoadAt(long owned, MpvProgressiveInput input, byte[] nonce,
                                          long request, long startMs);
    private static native int nativeLoadEdl(long owned, MpvProgressiveInput[] parts, byte[] nonce, long[] timeMs, long request);
    private static native int nativeLoadEdlAt(long owned, MpvProgressiveInput[] parts, byte[] nonce,
                                             long[] timeMs, long request, long startMs);
    private static native long nativeReadyEntry(long owned, long request);
    private static native long[] nativeGetSubtitlePresentation(long owned, long request, long entry);
    private static native boolean nativeSetSubtitlePresentation(long owned, long request, long entry, long primaryMs,
                                                                long secondaryMs, boolean primary, boolean secondary);
    private static native long[] nativeClock(long owned, long request, long entry);
    private static native byte[] nativeTracks(long owned, long request, long entry);
    private static native boolean nativeSelect(long owned, long request, long entry, int audio, int primary, int secondary);
    private static native boolean nativeRate(long owned, long request, long entry, float speed, float pitch);
    private static native boolean nativePause(long owned, long request, long entry, boolean paused);
    private static native boolean nativeSeek(long owned, long request, long entry, long positionMs);
    private static native int nativePlaybackEvent(long owned, long request, int waitMillis);
    private static native int nativePollEvent(long owned, int waitMillis);
    private static native long nativeBeginResumeFence(long owned, long request, long entry);
    private static native int nativeReadResumeFence(long owned, long ticket);
    private static native int nativeStop(long owned, long request);
    private static native void nativeTerminate(long owned);
}
