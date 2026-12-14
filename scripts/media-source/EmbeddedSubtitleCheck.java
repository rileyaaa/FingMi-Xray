package androidx.media3.exoplayer.text;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;

public final class EmbeddedSubtitleCheck {
    private static int checks;
    private static void expect(boolean ok) {
        if (!ok) throw new AssertionError("Embedded check " + checks);
        checks++;
    }
    private static byte[] bytes(String text) { return text.getBytes(StandardCharsets.UTF_8); }
    private static String text(byte[] data) { return new String(data, StandardCharsets.UTF_8); }
    public static void main(String[] args) throws Exception {
        String template = Files.readString(Path.of(args[0]));
        byte[] header = bytes(template.substring(0, template.indexOf("Dialogue:")));
        String source = text(Files.readAllBytes(Path.of(args[1])));
        String output = "Dialogue: 0:00:00:00,0:00:00:38," + source;
        var ass = new EmbeddedAss(header);
        ass.accept(bytes(output), 280000);
        String restored = text(ass.finish());
        expect(restored.contains(template.substring(template.indexOf("Dialogue:")).trim()));
        Files.write(Path.of(args[2]), ass.finish());
        var unicode = new EmbeddedAss(header);
        unicode.accept(bytes("Dialogue: 0:00:00:00,0:00:01:25,32,3,Default,,0,1,0,,{\\i1}字幕,示例\\N你好"), 37_799_930_000L);
        expect(text(unicode.finish()).endsWith("Dialogue: 3,10:29:59.93,10:30:01.18,Default,,0,1,0,,{\\i1}字幕,示例\\N你好\n"));
        for (byte[] invalid : List.of(bytes(""), bytes("Dialogue: 0,0,wrong"),
                bytes(output + "\nDialogue: bad"), bytes(output + "\u0000"), bytes(output.replace(":38,",":66:38,")),
                bytes(output.replace(":38,", ":00,")), new byte[]{(byte) 0xff}, new byte[256 * 1024 + 1])) {
            try { new EmbeddedAss(header).accept(invalid, 0); throw new AssertionError("Parsed invalid ASS sample"); }
            catch (IOException good) { checks++; }
        }
        try { new EmbeddedAss(header).accept(bytes(output), Long.MAX_VALUE); throw new AssertionError(); }
        catch (IOException good) { checks++; }
        try { new EmbeddedAss(header).finish(); throw new AssertionError(); }
        catch (IOException good) { checks++; }
        List<String> seen = new ArrayList<>();
        var frames = new EmbeddedWindows<String>((s,from,to) -> seen.add(s + ":" + from + "-" + to));
        frames.accept("A", 100, -1);
        frames.accept(null, 305, -1);
        frames.accept("B", 350, 30);
        frames.accept("C", 400, -1);
        frames.accept("D", 500, -1);
        frames.finish(600);
        frames.finish(600);
        expect(seen.equals(List.of("A:100-305", "B:350-380", "C:400-500", "D:500-600")));
        try { frames.accept("out of order", 300, -1); throw new AssertionError(); } catch (IOException good) { checks++; }
        try { frames.accept("overflow", Long.MAX_VALUE, 1); throw new AssertionError(); } catch (IOException good) { checks++; }
        var late = new EmbeddedWindows<Integer>((i,a,b) -> { throw new AssertionError(); });
        late.accept(3, 120, -1);
        try { late.finish(-1); throw new AssertionError(); } catch (IOException good) { checks++; }
        System.out.println("OPEN_MKV_SUBTITLE " + checks + " checks; real ASS payload, Unicode, display and clear windows");
    }
}
