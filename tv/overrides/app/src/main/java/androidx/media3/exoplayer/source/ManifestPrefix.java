package androidx.media3.exoplayer.source;

import androidx.media3.common.DataReader;
import androidx.media3.common.MimeTypes;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.Map;

/** Non-destructive read-ahead for extensionless TV endpoints. */
final class ManifestPrefix {
    private static final int LIMIT = 2048;
    private final byte[] prefix = new byte[LIMIT];
    private int total;
    private int cursor;

    String readType(Map<String, List<String>> headers, DataReader reader) throws IOException {
        if (total != 0) throw new IllegalStateException("Prefix was already consumed");
        for (var field : headers.entrySet()) if ("Content-Type".equalsIgnoreCase(field.getKey())) {
            for (String raw : field.getValue()) {
                if (raw == null) continue;
                String type = raw.split(";", 2)[0].trim();
                if ("application/x-mpegurl".equalsIgnoreCase(type) || "audio/mpegurl".equalsIgnoreCase(type)
                        || "audio/x-mpegurl".equalsIgnoreCase(type) || "application/vnd.apple.mpegurl".equalsIgnoreCase(type))
                    return MimeTypes.APPLICATION_M3U8;
                if (MimeTypes.APPLICATION_MPD.equalsIgnoreCase(type)) return MimeTypes.APPLICATION_MPD;
                if (MimeTypes.APPLICATION_SS.equalsIgnoreCase(type)) return MimeTypes.APPLICATION_SS;
            }
        }
        while (total < LIMIT) {
            int amount = reader.read(prefix, total, LIMIT - total);
            if (amount < 0) break;
            if (amount == 0) throw new IOException("No progress reading TV stream");
            total += amount;
            int i = 0;
            if (prefix[0] == (byte) 0xef) {
                if (total < 3) continue;
                if (prefix[1] == (byte) 0xbb && prefix[2] == (byte) 0xbf) i += 3;
            }
            while (i < total && (prefix[i] == ' ' || prefix[i] == '\t' || prefix[i] == '\r' || prefix[i] == '\n')) i++;
            if (i == total) continue;
            if (prefix[i] != '#' && prefix[i] != '<') return null;
            String text = new String(prefix, i, total - i, StandardCharsets.UTF_8);
            if (text.startsWith("#")) {
                if ("#EXTM3U".startsWith(text)) continue;
                return text.matches("(?s)#EXTM3U[\\s].*") ? MimeTypes.APPLICATION_M3U8 : null;
            }
            while (text.startsWith("<?") || text.startsWith("<!--")) {
                String end = text.startsWith("<?") ? "?>" : "-->";
                int boundary = text.indexOf(end);
                if (boundary < 0) break;
                text = text.substring(boundary + end.length()).trim();
            }
            if (text.matches("(?s)<(?:[\\w.-]+:)?MPD[\\s/>].*")) return MimeTypes.APPLICATION_MPD;
            if (text.matches("(?s)<SmoothStreamingMedia[\\s/>].*")) return MimeTypes.APPLICATION_SS;
            if (text.matches("(?s)<[a-zA-Z][\\w.:-]*[\\s/>].*")) return null;
        }
        return null;
    }

    int read(DataReader reader, byte[] data, int offset, int length) throws IOException {
        if (length == 0) return 0;
        if (cursor == total) return reader.read(data, offset, length);
        int count = Math.min(length, total - cursor);
        System.arraycopy(prefix, cursor, data, offset, count);
        cursor += count;
        return count;
    }
}
