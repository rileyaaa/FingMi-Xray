package androidx.media3.common.audio;

import java.nio.ByteBuffer;
import java.util.ArrayDeque;
import java.util.Objects;
import java.util.function.LongConsumer;

/**
 * One translation stream; audio-thread writes and a single asynchronous
 * consumer. Retire the whole queue on a discontinuity, never silently drop
 * or rewrite the oldest samples already visible to the consumer.
 */
public final class TimedPcmBuffer {
    private static final int LIMIT = 4 * 1024 * 1024, MAX_CHUNKS = 2048;
    public record Chunk(long startUs, long endUs, byte[] pcm) { }

    public final Object token;
    private final ArrayDeque<Chunk> pending = new ArrayDeque<>();
    private int bytes;
    private boolean overflowed;
    private LongConsumer listener;

    public TimedPcmBuffer(Object owner) { token = Objects.requireNonNull(owner); }

    public synchronized Chunk peek() { return pending.peekFirst(); }

    public synchronized void remove() {
        var head = pending.removeFirst();
        bytes -= head.pcm.length;
    }

    public synchronized boolean hasOverflowed() { return overflowed; }

    public void setInputListener(LongConsumer callback) {
        final long first;
        synchronized (this) {
            listener = Objects.requireNonNull(callback);
            if (pending.isEmpty() && !overflowed) return;
            first = firstEndUs();
        }
        callback.accept(first);
    }

    public synchronized void clearInputListener(LongConsumer callback) {
        if (listener == callback) listener = null;
    }

    private long firstEndUs() { return pending.isEmpty() ? 0 : pending.getFirst().endUs; }

    private static long micros(long frame, int rate) {
        return Math.addExact(Math.multiplyExact(frame / rate, 1_000_000L), frame % rate * 1_000_000L / rate);
    }

    public boolean offer(ByteBuffer input, long firstFrame, AudioProcessor.AudioFormat format, long originUs) {
        return offerFrames(input, firstFrame, format.bytesPerFrame, format.sampleRate, originUs);
    }

    boolean offerFrames(ByteBuffer input, long firstFrame, int width, int rate, long originUs) {
        if (firstFrame < 0 || width < 1 || rate < 1 || rate > 1_000_000 || input.remaining() % width != 0)
            throw new IllegalArgumentException("Invalid PCM frames");
        long start = Math.addExact(originUs, micros(firstFrame, rate));
        long last = Math.addExact(firstFrame, input.remaining() / width);
        return offerTimed(input, start, Math.addExact(originUs, micros(last, rate)));
    }

    /** Copy only the current position..limit, preserving a playback processor's read position. */
    public boolean offerTimed(ByteBuffer input, long startUs, long endUs) {
        var pcm = input.slice();
        if (!pcm.hasRemaining()) return false;
        if (endUs <= startUs) throw new IllegalArgumentException("Invalid PCM timestamp");
        final long first;
        final LongConsumer notify;
        final boolean accepted;
        synchronized (this) {
            if (overflowed) return false;
            accepted = pending.size() < MAX_CHUNKS && pcm.remaining() <= LIMIT - bytes;
            if (accepted) {
                var copy = new byte[pcm.remaining()];
                pcm.get(copy);
                pending.addLast(new Chunk(startUs, endUs, copy));
                bytes += copy.length;
            } else {
                overflowed = true;
            }
            first = firstEndUs();
            notify = listener;
        }
        if (notify != null) notify.accept(first);
        return accepted;
    }
}
