package androidx.media3.ui.danmaku;

import java.io.IOException;
import java.util.List;
import java.util.Random;

public final class DanmakuCheck {
    private static int checks;
    private static void check(boolean ok) {
        if (!ok) throw new AssertionError("Comment check " + (checks + 1));
        checks++;
    }

    public static void main(String[] args) throws IOException {
        List<Danmaku> items = DanmakuXml.parse("<i><d p=\"1.250,1,25,16777215,stamp\">late</d>"
                + "<d p=\"0.019,2,18,255\">早 &amp; 🎵</d><d p=\"0.019,6,18,0\">reverse</d>"
                + "<d p=\"1,4,25,7\">低</d><d p=\"1,5,16,42\">高</d>"
                + "<d p=\"NaN,4,10,1\">ignored</d><d p=\"99,7,25,-1\">bad</d>"
                + "<d p=\"123,4,12,0\">" + "y".repeat(4097) + "</d></i>");
        check(items.size() == 5);
        check(items.get(0).text.equals("早 & 🎵") && items.get(0).timeMs == 19);
        check(items.get(0).type == 1 && items.get(1).type == 6);
        check(items.get(2).type == 4 && items.get(3).type == 5 && items.get(4).timeMs == 1250);
        check(items.get(0).color == 0xff0000ff && items.get(4).color == 0xffffffff);
        check(DanmakuLanes.clock(18, 19) == -1 && DanmakuLanes.clock(0, -19) == 19);
        check(DanmakuLanes.clock(19, 19) == 0 && DanmakuLanes.clock(120, -10) == 130);
        check(DanmakuLanes.clock(0, Long.MIN_VALUE) == -1 && DanmakuLanes.clock(Long.MAX_VALUE, 0) == -1);
        for (int ms = -30; ms <= 1330; ms++) {
            int first = 0;
            while (first < items.size() && items.get(first).timeMs < ms) first++;
            check(DanmakuLanes.lowerBound(items, ms) == first);
        }
        try { DanmakuXml.parse("<i><d>"); throw new AssertionError("Partial document accepted"); }
        catch (IOException expected) { checks++; }
        Thread.currentThread().interrupt();
        try { DanmakuXml.parse("<i><d p=\"0,1,1,1\">a</d></i>"); throw new AssertionError("Retired input accepted"); }
        catch (IOException expected) { checks++; }
        finally { Thread.interrupted(); }
        int[] colors = {0xff80ff80, 0xffde80ff};
        Danmaku tagged = new Danmaku("b", 7, 7, 0xff0000, 12, colors).positioned("定位", 341, 219).at(82);
        colors[0] = 0;
        tagged.gradient()[1] = 0;
        check(tagged.text.equals("定位") && tagged.x == .5f && tagged.y == .5f && tagged.timeMs == 82);
        check(tagged.gradient()[0] == 0xff80ff80 && tagged.gradient()[1] == 0xffde80ff);
        var lanes = new DanmakuLanes();
        check(lanes.add(items.get(2), 0, 5000, 720, 38, 15, 4, 1, 2, 2, 24));
        check(lanes.rows().get(0).lane() == 3);
        check(lanes.add(items.get(3), 0, 5000, 720, 38, 40, 4, 1, 2, 2, 24));
        check(lanes.rows().get(1).lane() == 0 && lanes.rows().get(1).span() == 2);
        check(!lanes.add(items.get(0), 0, 5000, 720, 38, 15, 4, 3, 2, 2, 24));
        check(!lanes.add(items.get(0), 0, 5000, 720, 38, 15, 4, 2, 20, 2, 24));
        check(lanes.add(items.get(0), 0, 5000, 720, 38, 15, 4, 3, 20, 2, 24));
        lanes.advance(4999);
        check(lanes.rows().size() == 3);
        lanes.advance(5000);
        check(lanes.rows().isEmpty());
        Random random = new Random(593);
        for (int index = 0; index < 2; index++) {
            Danmaku item = items.get(index);
            for (int k = 0; k < 2000; k++) {
                lanes.clear();
                float a = random.nextInt(650) + 4;
                float b = random.nextInt(650) + 4;
                int start = random.nextInt(7999);
                int duration = 3000 + random.nextInt(12000);
                check(lanes.add(item, 0, 8000, 1280, a, 18, 1, 1, 2, 2, 32));
                boolean fits = lanes.add(item, start, duration, 1280, b, 18, 1, 1, 2, 2, 32);
                double initialGap = (1280 + a) * start / 8000d - a;
                int end = Math.min(8000, start + duration);
                double finalGap = (1280 + a) * end / 8000d - a - (1280 + b) * (end - start) / duration;
                check(fits == (initialGap >= 2 && finalGap >= 2));
                if (!fits) continue;
                var first = lanes.rows().get(0);
                var second = lanes.rows().get(1);
                for (int ms = start; ms < end; ms += 97) {
                    check(index == 0 ? second.x(1280, ms) >= first.x(1280, ms) + a + 1.999f
                            : first.x(1280, ms) >= second.x(1280, ms) + b + 1.999f);
                }
            }
        }
        System.out.println("OPEN_DANMAKU checks=" + checks + " timedXML=5 forwardReverseTrials=4000 source=host");
    }
}
