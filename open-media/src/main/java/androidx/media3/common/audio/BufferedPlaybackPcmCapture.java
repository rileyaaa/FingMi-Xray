package androidx.media3.common.audio;

import java.util.Objects;

/** Capture subscription, not an independent copy of the decoder or a second queue. */
public final class BufferedPlaybackPcmCapture implements AudioPcmSource {
    private final PlaybackPcmCapture input;

    public BufferedPlaybackPcmCapture(PlaybackPcmCapture input) {
        this.input = Objects.requireNonNull(input);
    }

    @Override public boolean capture(Object owner) { return input.capture(this, owner); }
    @Override public Stream stream() { return input.stream(this); }

    @Override public void drain(Runnable completion) {
        // All accepted writes are synchronous, serialized against seal. After
        // it wins the consumer can read the tail but no later callback can append.
        if (input.seal(this)) completion.run();
    }
}
