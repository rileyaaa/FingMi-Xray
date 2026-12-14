package androidx.media3.exoplayer.audio;

import androidx.media3.common.C;
import java.util.ArrayDeque;
import java.util.Objects;

/** Exo output for one renderers factory. Never infer passthrough from the input codec. */
public final class TvAudioOutput {
    public static final int UNAVAILABLE = 0, PCM = 1, PASSTHROUGH = 2, OTHER = 3;

    /** Used by other engines exposing their own audio clock rather than Exo's sink. */
    public interface Offset {
        long getAudioOffsetMs();
        void setAudioOffsetMs(long value);
    }

    // DefaultAudioSink reports releases asynchronously using a NEW config object.
    // Consume the oldest matching initialization, not the most recent notification.
    private final ArrayDeque<AudioSink.AudioTrackConfig> live = new ArrayDeque<>();
    private AudioSink.AudioTrackConfig current;
    private volatile long shiftUs;

    public void initialized(AudioSink.AudioTrackConfig config) {
        live.addLast(Objects.requireNonNull(config));
        current = config;
    }

    public void released(AudioSink.AudioTrackConfig config) {
        var iterator = live.iterator();
        while (iterator.hasNext()) {
            var old = iterator.next();
            if (old.encoding != config.encoding || old.sampleRate != config.sampleRate ||
                    old.channelConfig != config.channelConfig || old.tunneling != config.tunneling ||
                    old.offload != config.offload || old.bufferSize != config.bufferSize) continue;
            iterator.remove();
            if (current == old && !live.contains(old)) current = null;
            return;
        }
    }

    public int processing() {
        var active = current;
        if (active == null) return UNAVAILABLE;
        if (active.offload || active.tunneling || active.sampleRate <= 0 ||
                active.encoding == C.ENCODING_INVALID || active.encoding == C.ENCODING_PCM_FLOAT)
            return OTHER;
        // DefaultAudioSink's user processor chain runs on converted 16-bit PCM.
        if (active.encoding == C.ENCODING_PCM_16BIT)
            return active.sampleRate >= 8000 && active.sampleRate <= 192000 &&
                    Integer.bitCount(active.channelConfig) >= 1 && Integer.bitCount(active.channelConfig) <= 8 ? PCM : OTHER;
        return switch (active.encoding) {
            case C.ENCODING_PCM_8BIT, C.ENCODING_PCM_24BIT, C.ENCODING_PCM_32BIT,
                 C.ENCODING_PCM_16BIT_BIG_ENDIAN, C.ENCODING_PCM_24BIT_BIG_ENDIAN,
                 C.ENCODING_PCM_32BIT_BIG_ENDIAN, C.ENCODING_PCM_DOUBLE,
                 C.ENCODING_PCM_DOUBLE_BIG_ENDIAN, C.ENCODING_PCM_FLOAT_BIG_ENDIAN -> OTHER;
            default -> PASSTHROUGH;
        };
    }

    public boolean supportsSkipSilence() { return processing() == PCM; }
    public long getAudioOffsetMs() { return shiftUs / 1000; }
    public void setAudioOffsetMs(long value) {
        if (value < -10000 || value > 10000) throw new IllegalArgumentException("TV audio delay outside slider range");
        shiftUs = value * 1000;
    }

    // Positive audio delay means that video is ahead of audio. Keep all original
    // PCM, encoded sample timestamps and subtitle capture receipts intact.
    long shifted(long positionUs) {
        long delta = shiftUs;
        if (delta == 0 || positionUs == AudioSink.CURRENT_POSITION_NOT_SET || positionUs == C.TIME_UNSET) return positionUs;
        if (delta > 0 && positionUs > Long.MAX_VALUE - delta) return Long.MAX_VALUE;
        return positionUs < -delta ? 0 : positionUs + delta;
    }

    public AudioSink attach(AudioSink output) { return new ClockSink(output); }

    private final class ClockSink extends ForwardingAudioSink {
        ClockSink(AudioSink sink) { super(sink); }

        @Override public long getCurrentPositionUs(boolean sourceEnded) {
            return shifted(super.getCurrentPositionUs(sourceEnded));
        }
    }
}
