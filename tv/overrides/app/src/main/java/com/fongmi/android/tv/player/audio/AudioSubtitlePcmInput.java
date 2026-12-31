package com.fongmi.android.tv.player.audio;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.Objects;
import java.util.function.BooleanSupplier;

/**
 * Native playback ingress for one capture/period, not a device-output or encoder API.
 * One ordered consumer delivers callbacks. No payload is queued here; later sink work
 * must revalidate the supplied guard before using a frame or finalizing a session.
 */
public final class AudioSubtitlePcmInput {
    public static final int PCM_S16 = 1, PCM_F32 = 2;
    private static final int MAX_BYTES = 65536;
    private static final long ROUNDING_US = 2_000;

    public interface Sink {
        void samples(Frame frame, boolean discontinuity, BooleanSupplier current);
        void finish(Terminal end);
    }

    /** Constructed only after same-source PCM was delivered and the once-only drain was accepted. */
    public static final class Terminal {
        public final AudioSubtitleCaptureScope.Drain drain;
        public final long lastSourceEndUs;
        private final BooleanSupplier current;
        private Terminal(AudioSubtitleCaptureScope.Drain drain, long lastSourceEndUs, BooleanSupplier current) {
            this.drain = drain;
            this.lastSourceEndUs = lastSourceEndUs;
            this.current = current;
        }
        public boolean isCurrent() { return current.getAsBoolean(); }
    }

    public static final class Frame {
        public final long media, entry, seek, epoch, startUs, endUs;
        public final int track, format, channels, rate, frames;
        private final ByteBuffer pcm;
        public Frame(long media, long entry, long seek, long epoch, int track, int format, int channels,
                     int rate, int frames, long startUs, long endUs, ByteBuffer ownedPcm) {
            this.media = media;
            this.entry = entry;
            this.seek = seek;
            this.epoch = epoch;
            this.track = track;
            this.format = format;
            this.channels = channels;
            this.rate = rate;
            this.frames = frames;
            this.startUs = startUs;
            this.endUs = endUs;
            pcm = Objects.requireNonNull(ownedPcm).slice().asReadOnlyBuffer();
        }
        public ByteBuffer samples() { return pcm.asReadOnlyBuffer().order(ByteOrder.nativeOrder()); }
        private boolean valid() {
            final int width = format == PCM_S16 ? 2 : format == PCM_F32 ? 4 : 0;
            return media > 0 && entry > 0 && seek >= 0 && epoch > 0 && track > 0 && width > 0 &&
                    channels > 0 && channels <= 2 && rate >= 8000 && rate <= 192000 &&
                    frames > 0 && frames <= MAX_BYTES / (width * channels) &&
                    pcm.remaining() == frames * width * channels && startUs >= 0 && endUs > startUs &&
                    Math.abs(endUs - startUs - frames * 1_000_000L / rate) <= ROUNDING_US;
        }
    }

    private final AudioSubtitleCaptureScope scope;
    private final AudioSubtitleCaptureScope.Capture owner;
    private final Object period;
    private final long media, seek;
    private final int track;
    private final Sink sink;
    private long entry, epoch, lastStart = -1, lastEnd = -1;

    public AudioSubtitlePcmInput(AudioSubtitleCaptureScope scope, AudioSubtitleCaptureScope.Capture owner,
                                 Object period, long media, long seek, int track, Sink sink) {
        if (media <= 0 || seek < 0 || track <= 0 || !scope.sameOwner(owner, period))
            throw new IllegalArgumentException("A confirmed capture owner and media/audio identity are required");
        this.scope = scope;
        this.owner = owner;
        this.period = period;
        this.media = media;
        this.seek = seek;
        this.track = track;
        this.sink = Objects.requireNonNull(sink);
    }

    /** Native callback on one ordered consumer looper; currentMode/period are app-owner snapshots. */
    public boolean offer(Frame frame, Object currentPeriod, AudioSubtitleCaptureScope.Mode currentMode,
                         boolean discontinuity, BooleanSupplier nativeCurrent) {
        if (frame == null || !frame.valid() || frame.media != media || frame.seek != seek || frame.track != track)
            return false;
        final BooleanSupplier admission = scope.admission(owner, period, currentPeriod, currentMode);
        final BooleanSupplier admissible = () -> nativeCurrent.getAsBoolean() && admission.getAsBoolean();
        if (!admissible.getAsBoolean()) return false;
        if (entry != 0 && (entry != frame.entry || epoch != frame.epoch || lastStart >= frame.startUs)) return false;
        final boolean gap = lastEnd < 0 || Math.abs(lastEnd - frame.startUs) > ROUNDING_US;
        if (!admissible.getAsBoolean()) return false;
        sink.samples(frame, discontinuity || gap, admissible);
        entry = frame.entry;
        epoch = frame.epoch;
        lastStart = frame.startUs;
        lastEnd = frame.endUs;
        return true;
    }

    /** Only an acknowledged same-generation native end can finish this input. */
    public boolean finish(AudioSubtitleCaptureScope.Drain drain, long endedMedia, long endedEntry, long endedSeek,
                          int endedTrack, long endedEpoch, long lastSourceEndUs, Object currentPeriod,
                          AudioSubtitleCaptureScope.Mode currentMode, BooleanSupplier nativeCurrent) {
        if (drain == null || drain.capture != owner || entry == 0 || endedMedia != media || endedEntry != entry ||
                endedSeek != seek || endedTrack != track || endedEpoch != epoch || lastSourceEndUs != lastEnd ||
                !nativeCurrent.getAsBoolean() || !scope.complete(drain, currentPeriod, currentMode))
            return false;
        final Terminal end = new Terminal(drain, lastSourceEndUs,
                () -> nativeCurrent.getAsBoolean() && scope.stillCompleted(drain, currentPeriod));
        if (!end.isCurrent()) return false;
        sink.finish(end);
        return true;
    }
}
