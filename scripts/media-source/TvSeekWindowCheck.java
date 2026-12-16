package androidx.media3.ui;

public final class TvSeekWindowCheck {
    private static int cases;

    private static void expect(boolean condition) {
        if (!condition) throw new AssertionError("Seek assertion " + cases);
        cases++;
    }

    public static void main(String[] args) {
        Object first = new String("same"), second = new String("same");
        TvSeekWindow w = new TvSeekWindow();
        for (long total : new long[]{Long.MIN_VALUE, -1L, 0L, 1L, 2537L, 25_200_000L, Long.MAX_VALUE}) {
            for (long point : new long[]{Long.MIN_VALUE, -1L, 0L, 37L, 60000L, Long.MAX_VALUE}) {
                for (int flags=0; flags<32; flags++) {
                    boolean ready = (flags & 1) != 0;
                    boolean cancel = (flags & 2) != 0;
                    boolean swapped = (flags & 4) != 0;
                    boolean interrupted = (flags & 8) != 0;
                    boolean revoked = (flags & 16) != 0;
                    w.bind(first);
                    w.update(total, ready);
                    w.begin();
                    expect(w.scrubbing() == (ready && total > 0));
                    expect(w.buffer(0, point) >= w.progress(point));
                    if (swapped) w.bind(second);
                    if (interrupted) w.interrupt();
                    w.update(total, !revoked);
                    boolean ok = ready && total > 0 && !(cancel || swapped || interrupted || revoked);
                    expect(w.end(point, cancel) == (ok ? Math.max(0, Math.min(point, total)) : -1));
                    expect(w.end(point, false) == -1 && !w.scrubbing());
                }
            }
        }
        w.bind(first);
        w.update(2500, true);
        w.begin();
        w.update(1400, true);
        expect(w.end(2000, false) == 1400);
        w.bind(null);
        w.update(2500, true);
        w.begin();
        expect(!w.enabled() && w.end(500, false) == -1);
        w.bind(first);
        w.update(20_000, true);
        boolean[] current = {true};
        w.begin(() -> current[0]);
        current[0] = false;
        expect(w.end(5_000, false) == -1 && !w.scrubbing());
        expect(w.end(5_000, false) == -1);
        current[0] = true;
        w.begin(() -> current[0]);
        expect(w.end(30_000, false) == 20_000);
        w.begin(() -> { throw new AssertionError("a canceled gesture must not read its owner"); });
        expect(w.end(5_000, true) == -1);
        System.out.println("OPEN_TV_SEEK " + cases + " checks: Web, gesture ownership, supersession, position and bounds");
    }
}
