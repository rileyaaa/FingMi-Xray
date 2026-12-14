package androidx.media3.common;

/** The same duration, target, restart and buffered calculations used by the TV session. */
public final class CatchUpWindowCheck {
    private static int count;

    private static void same(long expected, long actual) {
        if (actual != expected) throw new AssertionError(expected + " != " + actual);
        count++;
    }

    public static void main(String[] args) {
        var w = new CatchUpWindow();
        long first = 1_800_000_000_000L;
        long span = 60 * 60 * 1000;
        w.update(first, first + span);
        same(span, w.duration());
        same(first + span, w.target(C.TIME_UNSET));
        same(first + span, w.target(C.TIME_END_OF_SOURCE));
        same(first, w.target(-1));
        same(first + span, w.target(Long.MAX_VALUE));
        same(span - 9000, w.position(400, 9000, true));
        same(span, w.position(400, C.TIME_UNSET, true));
        same(0, w.position(400, Long.MAX_VALUE, true));
        long original = w.target(1000);
        w.update(first + 5000, first + span + 5000);
        w.resolved(original);
        same(0, w.position(40000, 15000, false));
        same(0, w.position(3000, 15000, true));
        same(6000, w.position(10000, 15000, true));
        w.restart();
        same(6000, w.position(0, 15000, false));
        same(6000, w.position(10000, 15000, true));
        same(6000, w.position(C.TIME_UNSET, 15000, false));
        for (int advance = 0; advance < 1000; advance++) {
            long start = first + 5000 + advance * 1000L;
            w.update(start, start + span);
            long relative = w.position(10000 + advance * 1000L, 0, true);
            same(6000, relative);
            same(6000, w.buffered(relative, -1));
            same(span, w.buffered(relative, Long.MAX_VALUE));
            same(6010, w.buffered(relative, 10));
        }
        same(span, w.position(Long.MAX_VALUE, 0, true));
        w.clear();
        same(0, w.duration());
        if (w.replaying()) throw new AssertionError("Old replay route");
        w.update(first + 2000, first);
        same(0, w.duration());
        w.update(1, Long.MAX_VALUE);
        w.resolved(Long.MAX_VALUE - 5);
        same(Long.MAX_VALUE - 1, w.position(50, 0, true));
        System.out.println("OPEN_TV_CATCH_UP " + count + " actual sliding window operations");
    }
}
