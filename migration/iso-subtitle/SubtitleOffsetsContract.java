package androidx.media3.common.text;

public final class SubtitleOffsetsContract {
    public static void main(String[] args) {
        long[] values = {Long.MIN_VALUE, -300000, -1, 0, 1, 300000, Long.MAX_VALUE};
        int checked = 0;
        for (long a : values) {
            for (long b : values) {
                SubtitleOffsets x = new SubtitleOffsets(a, b);
                SubtitleOffsets y = new SubtitleOffsets(a, b);
                if (x.primaryMs != a || x.secondaryMs != b || !x.equals(y)
                        || x.hashCode() != y.hashCode() || x.equals(null)
                        || x.equals(new SubtitleOffsets(a ^ 1L, b))
                        || x.equals(new SubtitleOffsets(a, b ^ 1L))) {
                    throw new AssertionError("offset value contract");
                }
                checked++;
            }
        }
        if (!SubtitleOffsets.ZERO.equals(new SubtitleOffsets(0, 0))) {
            throw new AssertionError("zero");
        }
        System.out.println("PASS_SUBTITLE_OFFSETS_ACTUAL_AAR_VALUE_CONTRACT " + checked);
    }
}
