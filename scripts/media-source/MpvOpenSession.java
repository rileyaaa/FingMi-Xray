package com.fingmi593.tv;

import androidx.media3.mpvplayer.MpvDecoderMode;
import androidx.media3.common.text.SubtitleOffsets;
import androidx.media3.common.audio.PlaybackPcmCapture;
import androidx.media3.common.audio.PlaybackPcmCapture.Status;
import androidx.media3.common.C;
import com.fongmi.android.tv.probe.MpvTrackSnapshot;
import java.nio.ByteBuffer;
import java.util.function.BooleanSupplier;

import java.util.Objects;

/**
 * Opens one player on its playback worker. The Android native entry accepts only a valid
 * android.view.Surface; keeping Object here lets the same ownership code run on a host JVM.
 * Stop/close on the same worker before the framework releases or replaces that Surface.
 */
final class MpvOpenSession implements AutoCloseable {
    private final Thread worker = Thread.currentThread();
    private final long[] lease = new long[3]; // unadopted handle, JNI global surface, decoder tap
    private MpvOwnedBridge player;
    private Object audioReceipt, audioPeriod, generation;
    private long epoch, entry;
    private int selected;
    private final long[] metadata = new long[5];
    private byte[] samples;

    static MpvOpenSession open(Object surface) {
        return open(surface, false);
    }

    static MpvOpenSession open(Object surface, boolean startPaused) {
        return open(surface, startPaused, MpvDecoderMode.AUTO);
    }

    static MpvOpenSession open(Object surface, boolean startPaused, MpvDecoderMode mode) {
        Objects.requireNonNull(surface);
        System.loadLibrary("fingmi593-open-session");
        return new MpvOpenSession(surface, startPaused, Objects.requireNonNull(mode));
    }

    private MpvOpenSession(Object surface, boolean startPaused, MpvDecoderMode mode) {
        if (!nativePrepare(surface, lease, startPaused, mode.nativeCode())) throw new IllegalStateException("Cannot open MPV output");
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

    private void revoke() {
        if (epoch != 0) nativePcmEnable(lease[2], false);
        epoch = entry = selected = 0;
        audioReceipt = audioPeriod = generation = null;
    }

    void resetAudio(PlaybackPcmCapture capture) {
        requireWorker();
        revoke();
        capture.changeOutput(Status.PENDING);
    }

    private static int currentAudio(MpvTrackSnapshot snapshot) {
        int id = 0;
        if (snapshot != null) for (var t : snapshot.tracks) {
            if (t.type != MpvTrackSnapshot.AUDIO || (t.flags & 1) == 0) continue;
            if (id != 0) return 0;
            id = t.id;
        }
        return id;
    }

    /** Called solely by the owning event pump; no pointer or direct decoder memory leaves the session. */
    void feedAudio(MpvOwnedBridge.RenderTicket ticket, MpvTrackSnapshot tracks, PlaybackPcmCapture capture,
                   Object period, BooleanSupplier current, boolean naturalEnd) {
        requireWorker();
        if (lease[2] == 0) {
            if (capture.getStatus() != Status.NATIVE_CAPTURE_UNAVAILABLE)
                capture.changeOutput(Status.NATIVE_CAPTURE_UNAVAILABLE);
            return;
        }
        if (ticket == null || period == null || !current.getAsBoolean()) return;
        if (!naturalEnd) {
            if (!player.current(ticket)) return;
            int track = currentAudio(tracks);
            // MPV can clear track-list between sealing its final PCM and delivering END_FILE.
            // Keep only that exact subscription; do not discard the completed transcript tail.
            if (track == 0 && epoch != 0 && ticket.entry == entry && Objects.equals(period, audioPeriod) &&
                    capture.ticket() == audioReceipt && nativePcmSealed(lease[2], epoch)) return;
            if (track != selected || !Objects.equals(period, audioPeriod) || ticket.entry != entry) {
                if (epoch != 0) resetAudio(capture);
                selected = track;
                audioPeriod = period;
                entry = ticket.entry;
            }
            if (track <= 0) return;
            if (capture.getStatus() == Status.PENDING) capture.changeOutput(Status.AVAILABLE);
            var receipt = capture.ticket();
            if (receipt != audioReceipt) {
                if (receipt == null) { revoke(); return; }
                // A new consumer never reads the previous consumer's buffered packets.
                audioReceipt = receipt;
                epoch = nativePcmEnable(lease[2], true);
                if (epoch == 0) { capture.changeOutput(Status.NATIVE_CAPTURE_UNAVAILABLE); return; }
                generation = new Object();
                if (samples == null) samples = new byte[65536];
            }
        }
        if (epoch == 0 || ticket.entry != entry || !Objects.equals(period, audioPeriod)) return;
        // Eight slots in the source ring. Never starve commands or re-open an
        // ended stream. Ordinary polling may not consume the sealed EOF tail.
        for (int i = 0; i < 8 && current.getAsBoolean() && capture.ticket() == audioReceipt; i++) {
            int bytes = nativePcmRead(lease[2], epoch, entry, selected, naturalEnd, samples, metadata);
            if (bytes == 0) break;
            if (bytes < 0) {
                revoke();
                capture.changeOutput(bytes == -1 ? Status.PENDING : Status.NATIVE_CAPTURE_UNAVAILABLE);
                break;
            }
            if ((!naturalEnd && !player.current(ticket)) || !current.getAsBoolean()) break;
            int encoding = metadata[0] == 1 ? C.ENCODING_PCM_16BIT : C.ENCODING_PCM_FLOAT;
            if (!capture.publish(audioReceipt, period, generation, (int) metadata[1], (int) metadata[2], encoding,
                    ByteBuffer.wrap(samples, 0, bytes), metadata[3], metadata[4])) break;
        }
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
        nativeRelease(lease[0], lease[1], lease[2]);
        lease[0] = lease[1] = lease[2] = 0;
        samples = null;
    }

    private void requireWorker() {
        if (worker != Thread.currentThread()) throw new IllegalStateException("Wrong MPV worker");
    }

    private static native boolean nativePrepare(Object surface, long[] lease, boolean startPaused, int mode);
    private static native void nativeRelease(long unadopted, long globalSurface, long tap);
    private static native long nativePcmEnable(long tap, boolean enabled);
    private static native boolean nativePcmSealed(long tap, long epoch);
    private static native int nativePcmRead(long tap, long epoch, long entry, int track, boolean end,
                                             byte[] output, long[] info);
}
