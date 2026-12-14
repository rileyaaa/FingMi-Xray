package androidx.media3.exoplayer;

import androidx.media3.common.MediaChapter;
import java.util.List;

public final class ChapterCatalogCheck {
    private static int count;
    private static void expect(boolean v) {
        if (!v) throw new AssertionError("chapter assertion " + count);
        count++;
    }
    private static ChapterCatalog example() {
        ChapterCatalog c = new ChapterCatalog(1_000_250, 4_000_000);
        c.add(3000, -1, false, "片尾 🎥");
        c.add(1250, 3000, false, "下一段");
        c.add(1250, 3000, false, "duplicate on another track");
        c.add(1200, 1250, true, "hidden");
        c.add(4000, -1, false, "excluded");
        c.add(500, 1250, false, "序幕");
        c.add(100, -1, false, "previous");
        c.add(Long.MAX_VALUE, -1, false, "overflow");
        c.add(-1, -1, false, "negative");
        return c;
    }
    public static void main(String[] args) {
        ChapterCatalog c = example();
        List<MediaChapter> before = c.at(249);
        expect(before.size() == 3 && before.get(0).selected && before.get(0).label.equals("序幕"));
        expect(before.get(1).label.equals("下一段") && before.get(1).timeUs == 249750);
        expect(before.get(2).label.equals("片尾 🎥") && before.get(2).timeUs == 1999750);
        expect(c.seekMs(before.get(1)) == 250 && c.seekMs(before.get(2)) == 2000);
        for (int ms = 3000; ms >= 0; ms--) {
            var current = c.at(ms);
            int selected = ms >= 2000 ? 2 : ms >= 250 ? 1 : 0;
            for (int i = 0; i < 3; i++) expect(current.get(i).selected == (i == selected));
            expect(c.seekMs(current.get(selected)) == c.seekMs(before.get(selected)));
        }
        ChapterCatalog other = example();
        expect(other.seekMs(before.get(1)) < 0);
        expect(other.at(1000).get(1).selected && other.seekMs(before.get(1)) < 0);
        expect(other.seekMs(null) < 0);
        var expired = new ChapterCatalog(1000000L, -1);
        expired.add(0, 1000, false, "expired");
        expired.add(1200, -1, false, "");
        expect(expired.at(199).size() == 1 && !expired.at(199).get(0).selected);
        expect(expired.at(200).get(0).label.equals("1") && expired.at(200).get(0).selected);
        var bounded = new ChapterCatalog(0, Long.MIN_VALUE);
        for (int i = 4999; i >= 0; i--) bounded.add(i, -1, false, "sample");
        expect(bounded.at(4999).size() == 4096 && bounded.at(4999).get(4095).timeUs == 4095000L);
        try { before.clear(); throw new AssertionError("mutable menu"); } catch (UnsupportedOperationException expected) { count++; }
        System.out.println("OPEN_TV_CHAPTERS " + count + " checks: clip, hidden, duplicate, bounds, rewind, stale owner");
    }
}
