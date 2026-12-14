package androidx.media3.exoplayer.source.preload;

import androidx.media3.common.C;

public final class PreloadSlotCheck {
    private static int count;
    private static void require(boolean condition) {
        count++;
        if (!condition) throw new AssertionError("Preload #" + count);
    }
    private record Item(Object marker, String uri) {}
    public static void main(String[] args) {
        var slot = new PreloadSlot<Item, Object>((l, r) -> l.marker == r.marker && l.uri.equals(r.uri));
        for (long resume : new long[]{C.TIME_UNSET, 0, 37, 12_000, 43_200_000}) {
            Object old = new Object(), token = new Object(), media = new Object();
            var first = new Item(old, "episode");
            var next = new Item(token, "episode");
            var wrong = new Item(token, "other");
            require(!slot.setStart(resume));
            slot.expect(first);
            require(slot.consume(first) == null);
            require(slot.setStart(resume));
            slot.reset();
            slot.expect(next);
            require(!slot.queue(first, new Object(), 12));
            require(!slot.queue(wrong, new Object(), 12));
            require(slot.expected(next) && !slot.expected(null));
            require(slot.setStart(resume));
            require(slot.queue(next, media, 490) && slot.start() == resume);
            require(!slot.queue(next, new Object(), 400));
            require(!slot.setStart(-3) && slot.start() == resume);
            require(slot.consume(first) == null && slot.consume(wrong) == null);
            require(slot.source() == media && slot.start() == resume);
            require(slot.setStart(10) && slot.start() == 10);
            require(slot.consume(new Item(token, "episode")) == media);
            require(slot.consume(next) == null && slot.source() == null && slot.start() == C.TIME_UNSET);
            slot.expect(first);
            require(slot.queue(first, media, resume) && slot.start() == resume);
            slot.reset();
            require(slot.consume(first) == null);
        }
        System.out.println("OPEN_TV_PRELOAD_SLOT " + count + " checks");
    }
}
