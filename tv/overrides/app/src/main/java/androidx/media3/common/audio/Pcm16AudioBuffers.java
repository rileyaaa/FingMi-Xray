package androidx.media3.common.audio;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.Objects;

/** Frame-aligned little-endian PCM16 operations; caller positions are never changed. */
public final class Pcm16AudioBuffers {
    private Pcm16AudioBuffers() {}

    private static int frames(ByteBuffer data, int sampleRate, int channels) {
        Objects.requireNonNull(data);
        if (sampleRate <= 0 || channels <= 0 || channels > Integer.MAX_VALUE / 2)
            throw new IllegalArgumentException("Invalid PCM format");
        int bytes = channels * 2;
        if (data.remaining() % bytes != 0) throw new IllegalArgumentException("Partial PCM frame");
        return data.remaining() / bytes;
    }

    public static ByteBuffer downmixStereo(ByteBuffer data, int sampleRate) {
        int count = frames(data, sampleRate, 2);
        ByteBuffer source = data.duplicate().order(ByteOrder.LITTLE_ENDIAN);
        ByteBuffer result = ByteBuffer.allocate(count * 2).order(ByteOrder.LITTLE_ENDIAN);
        while (source.hasRemaining()) {
            int left = source.getShort(), right = source.getShort();
            result.putShort((short) ((left + right) / 2));
        }
        ((java.nio.Buffer) result).flip();
        return result;
    }

    public static ByteBuffer slice(ByteBuffer data, int sampleRate, int channels, long startMs, long endMs) {
        int count = frames(data, sampleRate, channels);
        if (startMs < 0 || endMs < startMs) throw new IllegalArgumentException("Invalid PCM interval");
        int start = frameAt(startMs, sampleRate, count);
        int end = frameAt(endMs, sampleRate, count);
        int stride = channels * 2;
        ByteBuffer source = data.duplicate().order(ByteOrder.LITTLE_ENDIAN);
        int base = source.position();
        ((java.nio.Buffer) source).limit(base + end * stride);
        ((java.nio.Buffer) source).position(base + start * stride);
        return source.slice().order(ByteOrder.LITTLE_ENDIAN);
    }

    private static int frameAt(long milliseconds, int rate, int available) {
        long whole = milliseconds / 1000;
        if (whole > available / (long) rate) return available;
        long frame = whole * rate + (milliseconds % 1000) * (long) rate / 1000;
        return (int) Math.min(frame, available);
    }
}
