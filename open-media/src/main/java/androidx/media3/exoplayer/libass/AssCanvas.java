package androidx.media3.exoplayer.libass;

import androidx.media3.common.text.SubtitleFontFile;

import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;

/** Per-track libass state, serialized with seek, replacement and close. */
final class AssCanvas implements AutoCloseable {
    static { System.loadLibrary("fingmi593-caption"); }
    private static final int LIMIT = 16 * 1024 * 1024;
    private final int maxPixels;
    private long id;

    AssCanvas(LibassConfiguration config, SubtitleFontFile selected) throws IOException {
        if (selected == null) selected = config.resolve();
        var faces = LibassFontFile.listFaces(selected.file);
        if (selected.faceIndex >= faces.size()) throw new IOException("Missing font face");
        maxPixels = config.maxPixels;
        id = nOpen(encoded(selected.file.getPath()), encoded(faces.get(selected.faceIndex).familyName),
                config.glyphs, config.bitmapMb);
        if (id == 0) throw new IOException("Could not initialize libass");
    }

    private static byte[] encoded(String s) { return s.getBytes(StandardCharsets.UTF_8); }

    private long opened() {
        if (id == 0) throw new IllegalStateException("Caption canvas closed");
        return id;
    }

    private static void checkInput(byte[] data) {
        if (data == null || data.length == 0 || data.length > LIMIT)
            throw new IllegalArgumentException("Invalid subtitle bytes");
    }

    synchronized boolean replace(byte[] data, boolean embeddedHeader) {
        checkInput(data);
        return nReplace(opened(), data, embeddedHeader);
    }

    synchronized boolean packet(byte[] chunk, long startMs, long durationMs) {
        checkInput(chunk);
        if (durationMs <= 0 || startMs > Long.MAX_VALUE - durationMs) return false;
        return nPacket(opened(), chunk, startMs, durationMs);
    }

    /** Premultiplied RGBA bytes, tightly packed at offset zero, suitable for ARGB_8888 on Android. */
    synchronized boolean draw(ByteBuffer target, int width, int height, long timeMs,
                              float scale, float bottomFraction) {
        long size = (long) width * height;
        if (width <= 0 || height <= 0 || size > maxPixels || !target.isDirect() || target.isReadOnly()
                || target.capacity() < size * 4 || !Float.isFinite(scale) || scale <= 0 || scale > 16
                || !(bottomFraction >= 0 && bottomFraction <= 1))
            throw new IllegalArgumentException("Invalid subtitle frame");
        target.clear();
        target.limit((int) size * 4);
        return nDraw(opened(), target, width, height, timeMs, scale, bottomFraction);
    }

    @Override public synchronized void close() {
        if (id != 0) nClose(id);
        id = 0;
    }

    private static native long nOpen(byte[] font, byte[] family, int glyphs, int bitmapMb);
    private static native boolean nReplace(long handle, byte[] data, boolean header);
    private static native boolean nPacket(long handle, byte[] data, long start, long duration);
    private static native boolean nDraw(long handle, ByteBuffer out, int width, int height,
                                       long at, float scale, float bottom);
    private static native void nClose(long handle);
}
