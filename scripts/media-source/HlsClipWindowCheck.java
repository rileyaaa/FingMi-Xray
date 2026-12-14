package androidx.media3.exoplayer.hls;

public final class HlsClipWindowCheck {
    private record Segments(int size, int changed, long shift) implements HlsClipWindow.Segments {
        @Override public long start(int i) { return i * 10_000_000L + (i == changed ? shift : 0L); }
        @Override public boolean equalAt(int i, HlsClipWindow.Segments other) {
            return (i == changed) == (i == ((Segments) other).changed);
        }
    }

    private static void require(boolean ok) { if (!ok) throw new AssertionError("Stale HLS audio"); }

    public static void main(String[] args) {
        Segments all = new Segments(80, -1, 0);
        HlsClipWindow old = new HlsClipWindow("example.invalid/master", 42, 1, all);
        int cases = 0;
        for (int i = 0; i < 80; i++) {
            long boundary = all.start(i);
            for (int shift : new int[]{-1, 0, 1}) {
                HlsClipWindow changed = new HlsClipWindow(old.origin, 42, 1, new Segments(80, i, shift));
                for (long offset : new long[]{-1, 0, 1, 2, 9_999_999}) {
                    long horizon = boundary + offset;
                    boolean compatible = horizon <= 0 || horizon <= boundary + Math.min(0, shift);
                    require(old.preserves(changed, horizon) == compatible);
                    require(changed.preserves(old, horizon) == compatible);
                    cases += 2;
                }
            }
            HlsClipWindow shortList = new HlsClipWindow(old.origin, 42, 1, new Segments(i, -1, 0));
            require(old.preserves(shortList, boundary));
            require(shortList.preserves(old, boundary));
            require(!shortList.preserves(old, boundary + 1));
            require(!old.preserves(shortList, boundary + 1));
            cases += 4;
        }
        require(old.preserves(old, Long.MAX_VALUE));
        require(!old.preserves(new HlsClipWindow(old.origin, 43, 1, all), 1));
        require(!old.preserves(new HlsClipWindow(old.origin, 42, 2, all), 1));
        require(!old.preserves(new HlsClipWindow("example.invalid/other", 42, 1, all), 1));
        System.out.println("OPEN_TV_HLS_CLIP " + (cases + 4) + " prefix revisions, truncations and sequence changes");
    }
}
