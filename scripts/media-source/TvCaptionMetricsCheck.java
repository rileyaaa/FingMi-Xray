package androidx.media3.ui;

public final class TvCaptionMetricsCheck {
    private static int passed;
    private static void check(boolean ok) {
        if (!ok) throw new AssertionError("Caption metric " + passed);
        passed++;
    }
    public static void main(String[] args) {
        var main = new TvCaptionMetrics();
        var other = new TvCaptionMetrics();
        int[] heights = {0, 120, 719, 1080, 2160, 4320};
        for (int height : heights) {
            for (int i = -100; i <= 100; i++) {
                main.position(i / 100f);
                other.position((100 - (100 + i)) / 100f);
                check(Math.abs(main.shift(height) + i * height / 100.0) <= .501);
                check(Math.abs(other.shift(height) - i * height / 100.0) <= .501);
                check(Math.abs(main.shift(height) + other.shift(height)) <= 1);
            }
            for (int i = 5; i <= 40; i++) {
                check(Math.abs(main.size(i / 10f, .046f) * height - .0046 * i * height) < .001);
                check(main.embedded(10) == i && other.embedded(10) == 10);
                check(main.embedded(-Float.MAX_VALUE) == -Float.MAX_VALUE);
            }
        }
        for (int i = 5; i <= 20; i++) {
            main.brightness(i / 10f);
            float[] m = TvCaptionMetrics.rgb(main.brightness());
            for (int j = 0; j < m.length; j++)
                check(m[j] == (j == 18 ? 1 : j == 0 || j == 6 || j == 12 ? i / 10f : 0));
            check(other.brightness() == 1f);
        }
        main.position(Float.NaN);
        main.brightness(Float.POSITIVE_INFINITY);
        check(main.shift(1080) == 0 && main.brightness() == 1f);
        check(TvCaptionMetrics.width(0) == 0f && TvCaptionMetrics.width(7) == 6f);
        check(TvCaptionMetrics.shadow(0) == 0f && TvCaptionMetrics.shadow(9) == 8f);
        check(TvCaptionMetrics.shadow(Float.NaN) == 2f && TvCaptionMetrics.width(Float.NaN) == 2f);
        System.out.println("TV_CAPTION_METRICS " + passed + " checks; two layers / RGB only / size / geometry");
    }
}
