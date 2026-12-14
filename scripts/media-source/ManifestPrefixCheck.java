package androidx.media3.exoplayer.source;

import androidx.media3.common.DataReader;
import androidx.media3.common.MimeTypes;
import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.List;
import java.util.Map;
import java.util.Objects;

public final class ManifestPrefixCheck {
    static int checks;
    static void probe(String text, String header, String type) throws IOException {
        for (int width : new int[]{1,2,3,8,15,27,73,4096}) {
            byte[] src = text.getBytes(StandardCharsets.UTF_8);
            var raw = new ByteArrayInputStream(src);
            DataReader rdr = (data, start, length) -> raw.read(data, start, Math.min(length, width));
            var prefix = new ManifestPrefix();
            String result = prefix.readType(header == null ? Map.of() : Map.of("CONTeNT-TYPE", List.of(header)), rdr);
            if (!Objects.equals(result,type) || src.length - raw.available() > 2048) throw new AssertionError(text.substring(0, Math.min(20, text.length())) + ": " + width + " -> " + result);
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] bytes = new byte[111];
            int n;
            while ((n = prefix.read(rdr, bytes, 7, 99)) != -1) {
                if (n <= 0 || prefix.read(rdr, bytes, 99, 0) != 0) throw new AssertionError("invalid length");
                out.write(bytes,7,n);
            }
            if (!Arrays.equals(src, out.toByteArray())) throw new AssertionError("lost bytes");
            checks++;
        }
    }
    public static void main(String[] args) throws IOException {
        probe("\ufeff \r\n#EXTM3U\n#EXT-X-VERSION:3", null, MimeTypes.APPLICATION_M3U8);
        probe("#EXTM3U\n" + "a".repeat(4096), "text/plain", MimeTypes.APPLICATION_M3U8);
        probe("garbage", " application/vnd.apple.mpegURL; charset=utf-8", MimeTypes.APPLICATION_M3U8);
        probe("#EXTM3Uxyz\n", null, null);
        probe("<?xml version=\"1.0\"?>\n<!--example--><c:MPD xmlns:c='urn:mpeg:dash:schema:mpd:2011'/>", null, MimeTypes.APPLICATION_MPD);
        probe("<MPD\n><Period/></MPD>", null, MimeTypes.APPLICATION_MPD);
        probe("<SmoothStreamingMedia TimeScale=\"1\">", "application/octet-stream", MimeTypes.APPLICATION_SS);
        probe("<HTML><MPD /></HTML>", null, null);
        probe("<!--" + "a".repeat(2050) + "--><MPD />", null, null);
        probe("\0\0\0\u001cftyp" + "v".repeat(4096), null, null);
        probe("G" + "ts".repeat(2048), null, null);
        probe("", null, null);
        try {
            new ManifestPrefix().readType(Map.of(), (buffer, offset, count) -> 0);
            throw new AssertionError("No progress accepted");
        } catch (IOException expected) {
            checks++;
        }
        if (checks != 97) throw new AssertionError(checks);
        System.out.println("OPEN_TV_MANIFEST " + checks + "/" + checks + " bounded detection + lossless replay");
    }
}
