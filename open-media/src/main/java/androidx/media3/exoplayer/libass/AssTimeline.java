package androidx.media3.exoplayer.libass;

import androidx.media3.common.text.SubtitleFontFile;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;

/** One immutable source/header and a seek-safe, bounded set of Matroska events. */
final class AssTimeline {
    private static final int MAX_BYTES = 16 * 1024 * 1024, MAX_EVENTS = 20000;
    private final byte[] script;
    private final boolean embedded;
    private record Event(int order, byte[] chunk, long start, long duration) {}
    private final ArrayList<Event> log = new ArrayList<>();
    private final HashMap<Integer, Event> byOrder = new HashMap<>();
    private int remaining;
    private boolean overflow;

    AssTimeline(byte[] script, boolean embedded) {
        if (script.length == 0 || script.length > MAX_BYTES) throw new IllegalArgumentException();
        this.script = script.clone();
        this.embedded = embedded;
        remaining = MAX_BYTES - script.length;
    }

    private synchronized void append(Event event) {
        if (overflow || !embedded) return;
        Event existing = byOrder.get(event.order);
        if (existing != null) {
            // Repeated demux after seeking is normal; a conflicting order cannot be safely merged.
            if (existing.start != event.start || existing.duration != event.duration ||
                    !Arrays.equals(existing.chunk, event.chunk)) overflow = true;
            return;
        }
        if (log.size() >= MAX_EVENTS || event.chunk.length > remaining) {
            overflow = true;
            return;
        }
        remaining -= event.chunk.length;
        log.add(event);
        byOrder.put(event.order, event);
    }

    /** Media3 prepends Start and End to a Matroska chunk. Do not parse times from this
     * rewritten string: they are sample-relative, whereas TrackOutput has the final PTS. */
    static byte[] chunk(byte[] bytes, int offset, int length) {
        if (length < 12 || length > 256 * 1024 || offset < 0 || length > bytes.length - offset) return null;
        int end = offset + length;
        while (end > offset && (bytes[end - 1] == 0 || bytes[end - 1] == '\r' || bytes[end - 1] == '\n')) --end;
        String prefix = "Dialogue:";
        if (end - offset < prefix.length()) return null;
        for (int i = 0; i < prefix.length(); ++i) if (bytes[offset + i] != prefix.charAt(i)) return null;
        int start = -1, commas = 0;
        for (int i = offset + prefix.length(); i < end; ++i) {
            if (bytes[i] == '\n' || bytes[i] == '\r' || bytes[i] == 0) return null;
            if (bytes[i] == ',' && ++commas == 2) start = i + 1;
        }
        return commas < 10 ? null : Arrays.copyOfRange(bytes, start, end);
    }

    void add(byte[] chunk, long startUs, long durationUs) {
        if (chunk == null || durationUs <= 0 || startUs < 0 || durationUs > Long.MAX_VALUE - startUs) return;
        int comma = 0;
        while (comma < chunk.length && chunk[comma] != ',') comma++;
        if (comma < 1 || comma > 10 || comma == chunk.length) return;
        int order;
        try { order = Integer.parseInt(new String(chunk, 0, comma, StandardCharsets.US_ASCII)); }
        catch (NumberFormatException ignored) { return; }
        if (order < 0) return;
        long start = startUs / 1000;
        append(new Event(order, chunk.clone(), start, Math.max(1, (startUs + durationUs) / 1000 - start)));
    }

    synchronized int count() { return overflow ? -1 : log.size(); }

    /** Each displayed lane owns its own renderer, independent of demux and other views. */
    final class Reader implements AutoCloseable {
        private final AssCanvas canvas;
        private int cursor;

        Reader(LibassConfiguration config, SubtitleFontFile font) throws IOException {
            canvas = new AssCanvas(config, font);
            if (!canvas.replace(script, embedded)) {
                canvas.close();
                throw new IOException("Unavailable ASS header");
            }
        }

        boolean draw(ByteBuffer output, int width, int height, long at, float scale, float bottom) {
            while (true) {
                Event event;
                synchronized (AssTimeline.this) {
                    if (overflow) return false;
                    if (cursor == log.size()) break;
                    event = log.get(cursor++);
                }
                canvas.packet(event.chunk, event.start, event.duration);
            }
            return canvas.draw(output, width, height, at, scale, bottom);
        }

        @Override public void close() { canvas.close(); }
    }
}
