package androidx.media3.decoder.ffmpeg;

import androidx.media3.decoder.DecoderException;

import java.nio.ByteBuffer;
import java.util.List;

/** Single-owner FFmpeg video packet adapter. The caller supplies demuxed clear samples only. */
final class TvVideoFrames implements AutoCloseable {
    static final int READY = 1, INPUT = 0, END = -1;
    private static final int MAX_INIT = 4 * 1024 * 1024;
    private final long[] info = new long[4]; // width, height, presentation us, colorspace
    private long handle;
    private int rate, heightLimit = 480;
    private boolean held, draining, ended;

    TvVideoFrames(String mime, List<byte[]> init) throws DecoderException {
        int id = codec(mime);
        if (id == 0) throw new DecoderException("Unsupported TV video type");
        int size = 0;
        for (byte[] bytes : init) {
            if (bytes.length > MAX_INIT - size) throw new DecoderException("Excessive video initialization");
            size += bytes.length;
        }
        ByteBuffer extra = ByteBuffer.allocate(size);
        for (byte[] bytes : init) extra.put(bytes);
        try {
            System.loadLibrary("ffmpeg");
            System.loadLibrary("fingmi593-video");
            handle = open(id, extra.array());
        } catch (LinkageError missing) {
            throw new DecoderException("FFmpeg TV video native library unavailable", missing);
        }
        if (handle == 0) throw new DecoderException("FFmpeg video open failed");
    }

    static int codec(String mime) {
        if (mime == null) return 0;
        return switch (mime) {
            case "video/avc" -> 1;
            case "video/hevc" -> 2;
            case "video/x-vnd.on2.vp8" -> 3;
            case "video/x-vnd.on2.vp9" -> 4;
            case "video/mpeg2" -> 5;
            case "video/mp4v-es" -> 6;
            default -> 0;
        };
    }

    private long live() {
        if (handle == 0) throw new IllegalStateException("Video decoder closed");
        return handle;
    }

    /** null signals end of input. A blocked packet is retained by the caller and retried unchanged. */
    synchronized boolean offer(ByteBuffer data, long ptsUs) throws DecoderException {
        if (draining) throw new IllegalStateException("Already draining");
        if (data != null && (!data.isDirect() || !data.hasRemaining()))
            throw new DecoderException("Expected a nonempty direct video packet");
        int status = send(live(), data, data == null ? 0 : data.position(),
                data == null ? 0 : data.remaining(), ptsUs);
        if (status < 0) throw new DecoderException("FFmpeg rejected video packet: " + status);
        if (status == 0) return false;
        draining = data == null;
        return true;
    }

    synchronized void motion(int fps, int maxHeight) {
        if ((fps != 0 && fps != 60 && fps != 120) || maxHeight < 32 || maxHeight > 1080)
            throw new IllegalArgumentException("Unsupported TV motion parameters");
        rate = fps;
        heightLimit = maxHeight;
    }

    synchronized int poll() throws DecoderException {
        long token = live();
        if (ended) return END;
        if (held) return READY;
        int status = receive(token, info, rate, heightLimit);
        if (status == READY) held = true;
        else if (status == END && draining) ended = true;
        else if (status != INPUT) throw new DecoderException("FFmpeg video receive failed: " + status);
        return status;
    }

    synchronized int width() { return (int) info[0]; }
    synchronized int height() { return (int) info[1]; }
    synchronized long timeUs() { return info[2]; }
    synchronized int color() { return (int) info[3]; }

    synchronized void copy(ByteBuffer output) throws DecoderException {
        if (!held || !output.isDirect() || output.isReadOnly() || !copyPixels(live(), output))
            throw new DecoderException("Cannot transfer decoded YUV frame");
        held = false;
    }

    synchronized void reset() {
        flush(live());
        held = draining = ended = false;
    }

    @Override public synchronized void close() {
        if (handle != 0) destroy(handle);
        handle = 0;
        held = false;
    }

    // Object is a checked Android Surface in the renderer. A host-side RGBA buffer
    // exercises the very same color conversion and stride handling without Android.
    static boolean draw(Object surface, ByteBuffer pixels, int width, int height, int color) {
        return surface != null && present(surface, pixels, width, height, color);
    }

    private static native long open(int codec, byte[] init);
    private static native int send(long nativeContext, ByteBuffer data, int offset, int size, long ptsUs);
    private static native int receive(long nativeContext, long[] metadata, int fps, int cap);
    private static native boolean copyPixels(long nativeContext, ByteBuffer pixels);
    private static native boolean present(Object target, ByteBuffer pixels, int width, int height, int color);
    private static native void flush(long nativeContext);
    private static native void destroy(long nativeContext);
}
