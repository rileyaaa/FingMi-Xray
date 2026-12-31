package androidx.media3.exoplayer.source;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.SequenceInputStream;
import java.nio.ByteBuffer;
import java.nio.charset.CharacterCodingException;
import java.nio.charset.StandardCharsets;

/** Only complete, explicitly bracketed ad breaks in simple finalized VOD playlists. */
final class TvCueBreaks {
    private static final int LIMIT = 1024 * 1024;

    static InputStream filter(InputStream original) throws IOException {
        byte[] buffer = new byte[8192];
        var bytes = new ByteArrayOutputStream();
        while (bytes.size() <= LIMIT) {
            int n = original.read(buffer, 0, Math.min(buffer.length, LIMIT + 1 - bytes.size()));
            if (n < 0) break;
            if (n == 0) {
                int value = original.read();
                if (value < 0) break;
                bytes.write(value);
            } else bytes.write(buffer, 0, n);
        }
        byte[] raw = bytes.toByteArray();
        if (raw.length > LIMIT)
            return new SequenceInputStream(new ByteArrayInputStream(raw), original);
        return new ByteArrayInputStream(rewrite(raw));
    }

    private static byte[] rewrite(byte[] raw) {
        String data;
        try {
            data = StandardCharsets.UTF_8.newDecoder().decode(ByteBuffer.wrap(raw)).toString();
        } catch (CharacterCodingException invalid) {
            return raw;
        }
        if (!data.startsWith("#EXTM3U") || !data.contains("#EXT-X-CUE-OUT") ||
                !data.contains("#EXT-X-ENDLIST")) return raw;
        StringBuilder out = new StringBuilder(data.length());
        boolean inside = false, pending = false, removed = false, ended = false;
        boolean discontinuity = false;
        int kept = 0, dropped = 0;
        for (String line : data.split("\\r\\n|\\r|\\n", -1)) {
            String s = line.trim();
            if (s.isEmpty()) continue;
            if (ended) return raw;
            if (s.equals("#EXT-X-CUE-OUT") || s.startsWith("#EXT-X-CUE-OUT:")) {
                if (inside || pending) return raw;
                inside = true;
                dropped = 0;
            } else if (s.equals("#EXT-X-CUE-IN")) {
                if (!inside || pending || dropped == 0) return raw;
                inside = false;
                removed = true;
                discontinuity = kept != 0;
            } else if (s.equals("#EXT-X-DISCONTINUITY")) {
                if (pending) return raw;
                if (!inside) discontinuity = true;
            } else if (s.startsWith("#EXTINF:")) {
                if (pending) return raw;
                pending = true;
                if (!inside) {
                    if (discontinuity) out.append("#EXT-X-DISCONTINUITY\n");
                    discontinuity = false;
                    out.append(line).append('\n');
                }
            } else if (!s.startsWith("#")) {
                if (!pending) return raw;
                pending = false;
                if (inside) dropped++;
                else {
                    kept++;
                    out.append(line).append('\n');
                }
            } else if (s.equals("#EXT-X-ENDLIST")) {
                if (pending || inside) return raw;
                ended = true;
                out.append(line).append('\n');
            } else if (s.equals("#EXTM3U") || s.startsWith("#EXT-X-TARGETDURATION:") ||
                    s.startsWith("#EXT-X-VERSION:") || s.equals("#EXT-X-PLAYLIST-TYPE:VOD") ||
                    s.equals("#EXT-X-INDEPENDENT-SEGMENTS") || s.startsWith("#EXT-X-MEDIA-SEQUENCE:")) {
                if (inside || pending || kept != 0 || removed) return raw;
                out.append(line).append('\n');
            } else if (s.startsWith("#EXT")) {
                // Includes KEY, MAP, BYTERANGE, DATERANGE, low-latency/live and master tags.
                return raw;
            } else if (!inside) out.append(line).append('\n');
        }
        return removed && ended && kept > 0 ? out.toString().getBytes(StandardCharsets.UTF_8) : raw;
    }

    private TvCueBreaks() {}
}
