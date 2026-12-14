package androidx.media3.exoplayer.text;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.util.Locale;

/** Restore Matroska ASS dialogue in file coordinates. Media3 prepends relative times. */
final class EmbeddedAss {
    private static final int MAX_BYTES = 16 * 1024 * 1024;
    private final ByteArrayOutputStream script = new ByteArrayOutputStream();
    private int events;

    EmbeddedAss(byte[] header) throws IOException {
        if (header == null || header.length == 0 || header.length > 1024 * 1024) throw new IOException("Missing ASS header");
        String info = utf8(header);
        if (!info.contains("[Events]")) info += "\n[Events]\n";
        write(info + "\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n");
    }

    private void write(String text) throws IOException {
        byte[] bytes = text.getBytes(StandardCharsets.UTF_8);
        if (bytes.length > MAX_BYTES - script.size()) throw new IOException("Subtitle script too large");
        script.write(bytes);
    }

    private static String utf8(byte[] data) throws IOException {
        return StandardCharsets.UTF_8.newDecoder().decode(ByteBuffer.wrap(data)).toString();
    }

    private static long relative(String text) throws IOException {
        try {
            String[] parts = text.trim().split("[:.]", -1);
            if (parts.length != 4) throw new IOException("Bad ASS time");
            int h = Integer.parseInt(parts[0]), m = Integer.parseInt(parts[1]);
            int s = Integer.parseInt(parts[2]), cs = Integer.parseInt(parts[3]);
            if (h < 0 || h > 999 || m < 0 || m > 59 || s < 0 || s > 59 || cs < 0 || cs > 99)
                throw new IOException("Invalid ASS time");
            return (((h * 60L + m) * 60 + s) * 100 + cs) * 10000L;
        } catch (NumberFormatException e) {
            throw new IOException("Bad ASS timestamp", e);
        }
    }

    private static String clock(long us) {
        long cs = us / 10_000;
        return String.format(Locale.ROOT, "%d:%02d:%02d.%02d", cs / 360000L, cs / 6000 % 60, cs / 100 % 60, cs % 100);
    }

    void accept(byte[] packet, long timeUs) throws IOException {
        if (++events > 20000 || packet.length > 256 * 1024 || timeUs < 0) throw new IOException("Bad ASS sample");
        String sample = utf8(packet);
        if (!sample.startsWith("Dialogue:") || sample.indexOf(0) >= 0 || sample.indexOf('\n') >= 0 || sample.indexOf('\r') >= 0)
            throw new IOException("Invalid ASS dialogue");
        // Start, End, ReadOrder, Layer (or legacy Marked), then the untouched payload.
        String[] parts = sample.substring(9).split(",", 5);
        if (parts.length != 5 || parts[4].split(",", 7).length != 7) throw new IOException("Missing ASS fields");
        long start = relative(parts[0]), end = relative(parts[1]);
        if (end <= start || timeUs > Long.MAX_VALUE - end) throw new IOException("Invalid ASS duration");
        write("Dialogue: " + parts[3] + "," + clock(timeUs + start) + "," + clock(timeUs + end) + "," + parts[4] + "\n");
    }

    byte[] finish() throws IOException {
        if (events == 0) throw new IOException("No embedded ASS dialogue");
        return script.toByteArray();
    }
}
