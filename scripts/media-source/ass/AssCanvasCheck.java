package androidx.media3.exoplayer.libass;

import androidx.media3.common.text.SubtitleFontFile;
import androidx.media3.common.util.AndroidFontConfig;

import java.io.File;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.List;
import javax.xml.parsers.DocumentBuilderFactory;

public final class AssCanvasCheck {
    private static final String HEADER = """
            [Script Info]
            ScriptType: v4.00+
            PlayResX: 640
            PlayResY: 360
            [V4+ Styles]
            Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
            Style: Default,DejaVu Sans,34,&H400000FF,&H00000000,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,2,10,10,8,1
            [Events]
            Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
            """;
    private static final String SCRIPT = HEADER + "Dialogue: 0,0:00:00.40,0:00:01.60,Default,,0,0,0,,593 Testing\n";
    private static final String CHUNK = "42,0,Default,,0,0,0,,593 Testing";
    private static final int W = 640, H = 360;
    private static final ByteBuffer BUFFER = ByteBuffer.allocateDirect(W * H * 4);
    private static int frames;

    private static void check(boolean ok) { if (!ok) throw new AssertionError(); }
    private static byte[] bytes(String s) { return s.getBytes(StandardCharsets.UTF_8); }

    private static long render(AssCanvas canvas, long pos, boolean visible, float scale, float bottom) {
        check(canvas.draw(BUFFER, W, H, pos, scale, bottom) == visible);
        check(BUFFER.limit() == W * H * 4 && BUFFER.position() == 0);
        long count = 0;
        int top = H, max = 0;
        for (int i = 0; i < BUFFER.limit(); i += 4) {
            int alpha = BUFFER.get(i + 3) & 255;
            check((BUFFER.get(i) & 255) == alpha && BUFFER.get(i + 1) == 0 && BUFFER.get(i + 2) == 0);
            if (alpha == 0) continue;
            top = Math.min(top, i / (W * 4));
            count++;
            max = Math.max(max, alpha);
        }
        if (visible) check(max == 191 && count > 100);
        else check(count == 0);
        frames++;
        return count * 1000 + top;
    }

    private static byte[] collection(byte[] single) {
        ByteBuffer ttc = ByteBuffer.allocate(single.length + 20);
        ttc.putInt(0x74746366).putInt(0x10000).putInt(2).putInt(20).putInt(20).put(single);
        for (int i = 0; i < (ttc.getShort(24) & 65535); ++i) {
            int offset = 20 + 12 + i * 16 + 8;
            ttc.putInt(offset, ttc.getInt(offset) + 20);
        }
        return ttc.array();
    }

    private static void testPts(LibassConfiguration config) throws Exception {
        byte[] packet = bytes("!!Dialogue: 0:00:00:00,0:00:01:20," + CHUNK + ", more\r\n\0~");
        byte[] raw = AssTimeline.chunk(packet, 2, packet.length - 3);
        check(Arrays.equals(raw, bytes(CHUNK + ", more")));
        check(AssTimeline.chunk(packet, 2, 20) == null);
        var stream = new AssTimeline(bytes(HEADER), true);
        long pos = 12L * 3600000 + 37;
        stream.add(raw, -1, 1200000);
        stream.add(raw, pos * 1000 + 30, 1200000);
        stream.add(raw, pos * 1000 + 30, 1200000);
        check(stream.count() == 1);
        try (var reader = stream.new Reader(config, null)) {
            for (long at : new long[]{0, pos - 1, pos, pos + 1199, pos + 1200, pos}) {
                check(reader.draw(BUFFER, W, H, at, 1, 0) == (at >= pos && at < pos + 1200));
                frames++;
            }
            byte[] next = bytes("43,0,Default,,0,0,0,,Other");
            stream.add(next, pos * 1000 + 3000000, 500000);
            check(stream.count() == 2);
            check(reader.draw(BUFFER, W, H, pos + 3010, 1, 0));
            stream.add(next, pos * 1000 + 3400000, 100000);
            check(stream.count() == -1);
            check(!reader.draw(BUFFER, W, H, pos + 3010, 1, 0));
            frames += 2;
        }
    }

    private static void testPlanes(LibassConfiguration config) throws Exception {
        var pending = new java.util.concurrent.LinkedBlockingQueue<Runnable>();
        var captions = new AssTimeline(bytes(SCRIPT), false);
        var scene = new AssFrames.Scene(captions, captions, null, W, H, 1, .02f, .80f, 37, -115);
        var seen = new java.util.ArrayList<Integer>();
        AssFrames.Output view = (a, b, w, h) -> {
            if (w == W && h == H) {
                check(a == null || a != b);
                seen.add((a == null ? 0 : 1) + (b == null ? 0 : 2));
            } else check(a == null && b == null);
        };
        try (var renderer = new AssFrames(config, pending::add)) {
            check(renderer.render(scene, 285, view));
            // Delay the view and flood its worker with a burst of seeks; only the last is queued.
            for (int t = 285; t <= 437; t++) check(!renderer.render(scene, t, view));
            for (int i = 0; i < 2; i++) pending.poll(4, java.util.concurrent.TimeUnit.SECONDS).run();
            check(seen.equals(List.of(2, 3)));
            check(renderer.render(scene, 1485, view));
            pending.poll(4, java.util.concurrent.TimeUnit.SECONDS).run();
            check(seen.equals(List.of(2, 3, 1)));
            check(renderer.render(scene, 1637, view));
            pending.poll(4, java.util.concurrent.TimeUnit.SECONDS).run();
            check(seen.equals(List.of(2, 3, 1, 0)));
            check(renderer.render(scene, 440, view));
            renderer.detach();
            pending.poll(4, java.util.concurrent.TimeUnit.SECONDS).run();
            check(seen.size() == 4);
            check(renderer.render(scene, 500, view));
        }
        pending.poll(4, java.util.concurrent.TimeUnit.SECONDS).run();
        check(seen.size() == 4);
        System.out.println("OPEN_ASS_PLANES +37/-115ms " + seen + " coalesced 153 seeks; detach/close stale=0");
    }

    private static void testObservers() {
        var owners = new CueOwners<String, String>("");
        var first = new java.util.ArrayList<String>();
        var second = new java.util.ArrayList<String>();
        owners.change("abc", "def");
        var detach = owners.subscribe("abc", first::add);
        owners.subscribe("def", second::add);
        owners.update(false, "1");
        owners.update(true, "2");
        owners.change("def", "abc");
        owners.update(true, "3");
        owners.update(false, "4");
        detach.run();
        detach.run();
        owners.update(true, "5");
        owners.clear();
        owners.change("def", null);
        owners.update(false, "6");
        check(first.equals(List.of("", "1", "", "3")));
        check(second.equals(List.of("", "2", "", "4", "")));
        check(owners.second().isEmpty());
        System.out.println("OPEN_ASS_OBSERVERS track changes and detached media retained no previous cues");
    }

    public static void main(String[] args) throws Exception {
        var dir = Files.createDirectory(Path.of("字 & <593> 'x'")).toFile();
        var font = Files.copy(Path.of(args[0]), dir.toPath().resolve("字型.ttf")).toFile();
        var collection = new File(dir, "雙.ttc");
        Files.write(collection.toPath(), collection(Files.readAllBytes(font.toPath())));
        var faces = LibassFontFile.listFaces(collection);
        check(faces.size() == 2 && faces.get(1).index == 1 && faces.get(0).inCollection);
        check(faces.get(1).familyName.equals("DejaVu Sans") && faces.get(0).styleName.equals("Book"));
        check(!LibassFontFile.listFaces(font).get(0).inCollection);
        var other = new SubtitleFontFile(collection, 1);
        check(!other.equals(new SubtitleFontFile(collection, 0)));
        File shortFile = new File(dir, "0.ttf");
        Files.write(shortFile.toPath(), Arrays.copyOf(Files.readAllBytes(font.toPath()), 128));
        try { LibassFontFile.getFamilyName(shortFile); throw new AssertionError(); }
        catch (IOException expected) {}
        File xml = new File("config/fonts.conf"), cache = new File(dir, "cache");
        AndroidFontConfig.writeForNative(xml, cache, List.of());
        AndroidFontConfig.writeForNative(xml, cache, List.of(dir, new File(dir, ".")));
        var dirs = DocumentBuilderFactory.newInstance().newDocumentBuilder().parse(xml).getElementsByTagName("dir");
        check(dirs.item(0).getTextContent().equals(dir.getCanonicalPath()));
        for (int i = 1; i < dirs.getLength(); i++) check(!dirs.item(i).getTextContent().equals(dir.getCanonicalPath()));
        byte[] good = Files.readAllBytes(xml.toPath());
        try { AndroidFontConfig.writeForNative(xml, cache, List.of(new File("bad\npath"))); throw new AssertionError(); }
        catch (IOException expected) { check(Arrays.equals(good, Files.readAllBytes(xml.toPath()))); }

        var config = new LibassConfiguration.Builder().setFontConfig(xml.getPath())
                .setFontsDirectory("missing").setDefaultFontFamily("DejaVu Sans")
                .setMaximumRenderPixels(W * H).setMaximumGlyphCount(4096).setMaximumBitmapCacheSizeMb(48).build();
        testObservers();
        testPts(config);
        testPlanes(config);
        check(config.resolve().equals(new SubtitleFontFile(font, 0)));
        try (var first = new AssCanvas(config, null); var second = new AssCanvas(config, other)) {
            check(first.replace(bytes(SCRIPT), false));
            check(second.replace(bytes(HEADER), true));
            check(!first.packet(bytes(CHUNK), 363, 1200));
            check(second.packet(bytes(CHUNK), 363, 1200));
            check(!second.packet(bytes(CHUNK), 363, 1200));
            for (int at : new int[]{-1, 0, 362, 363, 399, 400, 999, 1562, 1563, 1599, 1600, 400}) {
                render(first, at, at >= 400 && at < 1600, 1, 0);
                render(second, at, at >= 363 && at < 1563, 1, 0);
            }
            long original = render(first, 415, true, 1, 0);
            check(render(first, 415, true, 1.5f, 0) / 1000 > original / 1000);
            check(render(first, 415, true, 1, .60f) % 1000 < original % 1000 - 90);
            check(!first.replace(bytes("not a subtitle"), false));
            check(render(first, 415, true, 1, 0) == original);
            check(second.replace(bytes(HEADER), true));
            render(second, 500, false, 1, 0);
            check(second.packet(bytes(CHUNK), 515, 1200));
            render(second, 514, false, 1, 0);
            render(second, 515, true, 1, 0);
            for (var bad : List.of(ByteBuffer.allocate(W * H * 4), BUFFER.asReadOnlyBuffer(), ByteBuffer.allocateDirect(4))) {
                try { first.draw(bad, W, H, 400, 1, 0); throw new AssertionError(); }
                catch (IllegalArgumentException expected) {}
            }
            first.close();
            try { first.replace(bytes(SCRIPT), false); throw new AssertionError(); }
            catch (IllegalStateException expected) {}
            render(second, 600, true, 1, 0);
            System.out.println("OPEN_ASS_CANVAS frames=" + frames + " alpha=191 pixels=" + original / 1000 +
                    " TTF/TTC config + external/embedded offset/seek/reset/dual ownership");
        }
    }
}
