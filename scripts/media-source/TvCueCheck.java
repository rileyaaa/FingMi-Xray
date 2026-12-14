package androidx.media3.exoplayer.source;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;

public final class TvCueCheck {
    private static int n;
    private static void check(byte[] input, byte[] expected) throws IOException {
        for (int chunk : new int[]{1, 7, 65536}) {
            var source = new ByteArrayInputStream(input) {
                @Override public int read(byte[] b, int off, int len) {
                    return super.read(b, off, Math.min(chunk, len));
                }
            };
            var actual = TvCueBreaks.filter(source).readAllBytes();
            if (!Arrays.equals(expected, actual)) throw new AssertionError("cue case " + n);
            n++;
        }
    }

    private static void check(String input, String expected) throws IOException {
        check(input.getBytes(StandardCharsets.UTF_8), expected.getBytes(StandardCharsets.UTF_8));
    }

    public static void main(String[] args) throws IOException {
        String head = "#EXTM3U\n#EXT-X-TARGETDURATION:10\n#EXT-X-MEDIA-SEQUENCE:11\n";
        String one = "#EXTINF:9.0,节目\npart-1.ts\n";
        String two = "#EXTINF:8.0,\npart-2.ts?q=a%2Bb\n";
        String end = "#EXT-X-ENDLIST\n";
        String cut = "#EXT-X-DISCONTINUITY\n";
        String ad = "#EXT-X-CUE-OUT:10\n#EXTINF:5,\nclip-a.ts\n#EXTINF:5,\nclip-b.ts\n#EXT-X-CUE-IN\n";
        String body = one + ad + two;
        String complete = head + body + end;
        check(complete, head + one + cut + two + end);
        check(head + ad + one + ad + end, head + one + end);
        check(head + one + cut + ad + cut + two + end, head + one + cut + two + end);
        check(head + body + ad + two + end, head + one + cut + two + cut + two + end);
        for (String ending : new String[]{"\r", "\r\n"}) check(complete.replace("\n", ending), head + one + cut + two + end);
        for (String unchanged : new String[]{head + body, head + ad + end, head + one + cut + two + end,
                complete.replace("#EXT-X-CUE-IN", ""), complete.replace("#EXT-X-CUE-OUT:10", ""),
                complete.replace("#EXT-X-CUE-OUT:10", "#EXT-X-CUE-OUT\n#EXT-X-CUE-OUT"),
                complete.replace("part-1.ts", ""), complete.replace("clip-b.ts", ""),
                complete.replace(ad, "#EXT-X-CUE-OUT\n#EXT-X-CUE-IN\n"),
                complete + one, "not HLS\n" + complete}) check(unchanged, unchanged);
        for (String tag : new String[]{"KEY:METHOD=NONE", "MAP:", "BYTERANGE:", "PART:",
                "STREAM-INF:", "PLAYLIST-TYPE:EVENT", "PROGRAM-DATE-TIME:", "DATERANGE:", "DEFINE:"}) {
            String unchanged = head + "#EXT-X-" + tag + "\n" + body + end;
            check(unchanged, unchanged);
        }
        byte[] bad = complete.getBytes(StandardCharsets.UTF_8);
        bad[20] = (byte) 0xff;
        check(bad, bad);
        var large = (head + "#" + "x".repeat(1048576) + "\n" + body + end).getBytes(StandardCharsets.UTF_8);
        check(large, large);
        System.out.println("TV_CUE_BREAKS " + n);
    }
}
