package com.fingmi593.tv;

import androidx.media3.mpvplayer.MpvSubtitleOptions;
import androidx.media3.mpvplayer.video.MpvVideoEqualizer;

import androidx.media3.mpvplayer.MpvAndroidOptions;
import androidx.media3.mpvplayer.MpvDecoderMode;
import androidx.media3.common.text.SubtitleOffsets;
import androidx.media3.common.audio.PlaybackPcmCapture;
import androidx.media3.common.audio.PlaybackPcmCapture.Status;
import androidx.media3.common.C;
import androidx.media3.common.MediaChapter;
import java.util.List;
import java.util.ArrayList;
import java.nio.charset.StandardCharsets;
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
    private final int dolby;
    private final Thread worker = Thread.currentThread();
    private final long[] lease = new long[3]; // unadopted handle, JNI global surface, decoder tap
    private MpvOwnedBridge player;
    private Object audioReceipt, audioPeriod, generation;
    private long epoch, entry;
    private long requestedStartUs, lastPacketUs = -1, previousEndUs;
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
        return open(surface, startPaused, mode, MpvAndroidOptions.DEFAULT);
    }

    static MpvOpenSession open(Object surface, boolean startPaused, MpvDecoderMode mode, MpvAndroidOptions options) {
        Objects.requireNonNull(surface);
        androidx.media3.mpvplayer.MpvLibrary.requireBundled();
        return new MpvOpenSession(surface, startPaused, Objects.requireNonNull(mode), Objects.requireNonNull(options));
    }

    private MpvOpenSession(Object surface, boolean startPaused, MpvDecoderMode mode, MpvAndroidOptions options) {
        dolby = options.dolbyVisionOutputPolicy;
        if (!nativePrepare(surface, lease, startPaused, mode.nativeCode(), options.useGpuNext(),
                options.audioPassthroughEnabled, options.dolbyVisionOutputPolicy, options.shaderDirectoryUtf8()))
            throw new IllegalStateException("Cannot open MPV output");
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

    List<MediaChapter> chapters(MpvOwnedBridge.RenderTicket ticket) {
        if (!player().current(ticket)) return List.of();
        long[] startsUs = new long[4096];
        byte[][] text = nativeChapterTitles(lease[2], startsUs);
        if (text == null || text.length == 0 || !player().current(ticket)) return List.of();
        Object item = new Object();
        var result = new ArrayList<MediaChapter>(text.length);
        for (int i = 0; i < text.length; i++) {
            if (i > 0 && startsUs[i] < startsUs[i - 1]) return List.of();
            result.add(new MediaChapter(item, i, new String(text[i], StandardCharsets.UTF_8), startsUs[i], false));
        }
        return java.util.Collections.unmodifiableList(result);
    }

    boolean subtitleOptions(MpvOwnedBridge.RenderTicket ticket, MpvSubtitleOptions value) {
        return player().current(ticket) && value != null && nativeCaptionStyle(lease[2], value.options(), true)
                && player().current(ticket);
    }

    String[] subtitleOptions(MpvOwnedBridge.RenderTicket ticket) {
        byte[][] values = new byte[MpvSubtitleOptions.COUNT][];
        if (!player().current(ticket) || !nativeCaptionStyle(lease[2], values, false) ||
                !player().current(ticket)) return null;
        String[] result = new String[values.length];
        for (int i = 0; i < result.length; i++) result[i] = new String(values[i], StandardCharsets.UTF_8);
        return result;
    }

    int[] trackOrigins(MpvOwnedBridge.RenderTicket ticket) {
        if (!player().current(ticket)) return null;
        int[] values = nativeTrackOrigins(lease[2]);
        return player().current(ticket) ? values : null;
    }

    boolean sidecar(MpvOwnedBridge.RenderTicket ticket, int token, byte[] document) {
        return player().current(ticket) && nativeSidecar(lease[2], token, document) && player().current(ticket);
    }

    record Line(int track, long startUs, long endUs, String text) { }
    Line subtitleLine(MpvOwnedBridge.RenderTicket ticket, int track, boolean secondary) {
        if (!player().current(ticket) || track <= 0) return null;
        long[] times = new long[2];
        byte[] text = nativeSubtitleLine(lease[2], secondary, track, times);
        return text == null || times[1] <= times[0] || !player().current(ticket) ? null
                : new Line(track, times[0], times[1], new String(text, StandardCharsets.UTF_8));
    }

    boolean playbackFilter(MpvOwnedBridge.RenderTicket ticket, boolean video, int[] controls) {
        return player().current(ticket) && controls != null && nativePlaybackFilter(lease[2], video, dolby, controls)
                && player().current(ticket);
    }

    boolean videoEqualizer(MpvOwnedBridge.RenderTicket ticket, MpvVideoEqualizer value) {
        return player().current(ticket) && value != null && nativeVideoEqualizer(lease[2], value.options(), true)
                && player().current(ticket);
    }

    double[] videoEqualizer(MpvOwnedBridge.RenderTicket ticket) {
        double[] options = new double[6];
        return player().current(ticket) && nativeVideoEqualizer(lease[2], options, false) && player().current(ticket)
                ? options : null;
    }

    boolean loop(MpvOwnedBridge.RenderTicket ticket, boolean enable) {
        var owner = player();
        return owner.current(ticket) && nativeLoop(lease[2], enable) && owner.current(ticket);
    }

    float gain(MpvOwnedBridge.RenderTicket ticket) {
        var owner = player();
        if (!owner.current(ticket)) return -1;
        float result = nativeGain(lease[2], 0, false);
        return owner.current(ticket) ? result : -1;
    }

    boolean setGain(MpvOwnedBridge.RenderTicket ticket, float gain) {
        if (!(gain >= 0 && gain <= 1) || !player().current(ticket)) return false;
        float actual = nativeGain(lease[2], gain, true);
        return (gain == 0 ? actual == 0 : Math.abs(actual - gain) < 0.000001f) && player().current(ticket);
    }

    long audioOffsetMs(MpvOwnedBridge.RenderTicket ticket) {
        var owner = player();
        if (!owner.current(ticket)) return Long.MIN_VALUE;
        long value = nativeAudioDelay(lease[2], 0, false);
        return owner.current(ticket) ? value : Long.MIN_VALUE;
    }

    boolean setAudioOffsetMs(MpvOwnedBridge.RenderTicket ticket, long value) {
        var owner = player();
        return value >= -10000 && value <= 10000 && owner.current(ticket) &&
                nativeAudioDelay(lease[2], value, true) == value && owner.current(ticket);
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

    boolean visibility(MpvOwnedBridge.RenderTicket ticket, boolean main, boolean second) {
        var owner = player();
        if (!owner.current(ticket)) return false;
        var old = owner.subtitlePresentation(ticket.request, ticket.entry);
        if (old == null) return false;
        var next = new MpvOwnedBridge.SubtitlePresentation(old.primaryMs(), old.secondaryMs(), main, second);
        return owner.setSubtitlePresentation(ticket.request, ticket.entry, next) &&
                next.equals(owner.subtitlePresentation(ticket.request, ticket.entry));
    }

    void seekStart(long ms) {
        requireWorker();
        requestedStartUs = ms < 0 ? 0 : Math.multiplyExact(ms, 1000);
        lastPacketUs = -1;
        previousEndUs = 0;
    }

    // MPV can supply decoded pre-roll around an exact seek, even for a fresh
    // subscription. Skip only whole interleaved samples. Never move the start
    // timestamp forward without also trimming bytes. Use packet duration (rate
    // changes affect its media interval), not the wall clock or sample rate.
    static int trimPacket(ByteBuffer data, int stride, long startUs, long endUs, long minimumUs) {
        if (stride < 1 || data.remaining() % stride != 0 || startUs < 0 || endUs <= startUs)
            throw new IllegalArgumentException("Invalid native PCM packet");
        int frames = data.remaining() / stride;
        if (frames == 0 || endUs <= minimumUs) return -1;
        if (startUs >= minimumUs) return 0;
        // Native post-clip tap bounds the timeline to 10^15 us. Calculate the ceiling
        // via BigInteger here only for a straddling packet, not on normal reads.
        var amount = java.math.BigInteger.valueOf(minimumUs - startUs)
                .multiply(java.math.BigInteger.valueOf(frames));
        var duration = java.math.BigInteger.valueOf(endUs - startUs);
        int skip = amount.add(duration).subtract(java.math.BigInteger.ONE).divide(duration).intValue();
        if (skip >= frames) return -1;
        data.position(data.position() + skip * stride);
        return skip;
    }

    static long sampleTime(long startUs, long endUs, int skip, int frames) {
        if (skip == 0) return startUs;
        long duration = endUs - startUs;
        return startUs + duration / frames * skip + duration % frames * skip / frames;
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
                lastPacketUs = -1;
                previousEndUs = 0;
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
            var packet = ByteBuffer.wrap(samples, 0, bytes);
            int stride = (int) metadata[2] * (encoding == C.ENCODING_PCM_16BIT ? 2 : 4);
            // Adjacent MKV timestamps can be rounded independently; only discard
            // already published data if the start actually failed to advance.
            long floor = metadata[3] <= lastPacketUs ? Math.max(requestedStartUs, previousEndUs) : requestedStartUs;
            int skip = trimPacket(packet, stride, metadata[3], metadata[4], floor);
            if (skip < 0) continue;
            long start = sampleTime(metadata[3], metadata[4], skip, bytes / stride);
            if (!capture.publish(audioReceipt, period, generation, (int) metadata[1], (int) metadata[2], encoding,
                    packet, start, metadata[4])) break;
            lastPacketUs = start;
            previousEndUs = metadata[4];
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

    private static native boolean nativePrepare(Object surface, long[] lease, boolean startPaused, int mode,
                                                 boolean next, boolean passthrough, int dolby, byte[] shaderDirectory);
    private static native void nativeRelease(long unadopted, long globalSurface, long tap);
    private static native byte[][] nativeChapterTitles(long tap, long[] startsUs);
    private static native boolean nativeCaptionStyle(long tap, byte[][] options, boolean write);
    private static native int[] nativeTrackOrigins(long tap);
    private static native boolean nativeSidecar(long tap, int token, byte[] payload);
    private static native byte[] nativeSubtitleLine(long tap, boolean second, int track, long[] bounds);
    private static native boolean nativePlaybackFilter(long tap, boolean video, int dolby, int[] controls);
    private static native boolean nativeLoop(long tap, boolean enable);
    private static native float nativeGain(long tap, float gain, boolean write);
    private static native long nativeAudioDelay(long tap, long milliseconds, boolean write);
    private static native boolean nativeVideoEqualizer(long tap, double[] options, boolean write);
    private static native long nativePcmEnable(long tap, boolean enabled);
    private static native boolean nativePcmSealed(long tap, long epoch);
    private static native int nativePcmRead(long tap, long epoch, long entry, int track, boolean end,
                                             byte[] output, long[] info);
}
