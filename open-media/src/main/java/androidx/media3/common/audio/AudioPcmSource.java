package androidx.media3.common.audio;

import java.util.Objects;

/** Decoded playback only. Neither the source nor its clients open a microphone. */
public interface AudioPcmSource {
    boolean capture(Object owner);
    Stream stream();
    void drain(Runnable completion);

    final class Stream {
        private final Object periodUid, generation;
        private final int rate, channels, encoding;
        private final TimedPcmBuffer queue;

        Stream(Object owner, Object period, Object epoch, int rate, int channels, int encoding) {
            this.periodUid = Objects.requireNonNull(period);
            this.generation = Objects.requireNonNull(epoch);
            this.rate = rate;
            this.channels = channels;
            this.encoding = encoding;
            queue = new TimedPcmBuffer(owner);
        }

        boolean matches(Object period, Object epoch, int rate, int channels, int encoding) {
            return periodUid.equals(period) && generation == epoch && this.rate == rate &&
                    this.channels == channels && this.encoding == encoding;
        }

        public Object periodUid() { return periodUid; }
        public Object generation() { return generation; }
        public TimedPcmBuffer queue() { return queue; }
        public AudioProcessor.AudioFormat format() { return new AudioProcessor.AudioFormat(rate, channels, encoding); }
    }
}
