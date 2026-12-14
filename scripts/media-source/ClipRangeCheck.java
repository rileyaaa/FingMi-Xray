package androidx.media3.transformer;

public final class ClipRangeCheck {
    public static void main(String[] args) {
        int count = 0;
        for (long offset : new long[]{0L, 37L, 11_000_999L, 21_000_000_000L}) {
            for (int pos = 0; pos < 10_000; pos += 7) {
                long end = offset + 9_999_999L;
                long startUs = offset + 1000L * pos;
                long endUs = startUs + 2_321_000L;
                ClipRange bounded = new ClipRange(offset, end, pos, pos + 2321L);
                ClipRange open = new ClipRange(offset, Long.MIN_VALUE, pos, pos + 2321L);
                if (bounded.fromUs != startUs || open.fromUs != startUs || bounded.untilUs != Math.min(end, endUs) ||
                        open.untilUs != endUs) throw new AssertionError("Window drift");
                count += 2;
            }
        }
        for (long[] args4 : new long[][]{
                {0, 2000, 2, 3}, {0, 10, -1, 0}, {0, 10, 2, 1}, {0, 10, 0, 0}, {-1, 9000, 0, 1},
                {8000, 8000, 0, 1}, {0, Long.MIN_VALUE, 0, Long.MAX_VALUE}, {Long.MAX_VALUE, Long.MIN_VALUE, 0, 1}}) {
            try {
                new ClipRange(args4[0], args4[1], args4[2], args4[3]);
                throw new AssertionError("Invalid clip accepted");
            } catch (IllegalArgumentException | ArithmeticException expected) {
                count++;
            }
        }
        System.out.println("OPEN_TV_SPEECH_WINDOW " + count + " item-relative windows and bounds");
    }
}
