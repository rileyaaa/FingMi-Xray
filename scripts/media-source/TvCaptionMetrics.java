package androidx.media3.ui;

/** Per layer, in TV setting units; only the bitmap plane is brightness adjusted. */
final class TvCaptionMetrics {
    private float scale = 1f;
    private float position;
    private float brightness = 1f;

    private static float within(float value, float lo, float hi, float fallback) {
        return Float.isFinite(value) ? Math.min(hi, Math.max(lo, value)) : fallback;
    }

    float size(float value, float fraction) {
        scale = within(value, 0.5f, 4f, 1f);
        return scale * within(fraction, 0.001f, 1f, 0.046f);
    }

    float embedded(float size) {
        // Never turn DIMEN_UNSET or an absent size into a real font size.
        return size > 0f ? size * scale : size;
    }

    void position(float value) { position = within(value, -1f, 1f, 0f); }
    int shift(int height) { return -Math.round(Math.max(0, height) * position); }
    void brightness(float value) { brightness = within(value, 0.5f, 2f, 1f); }
    float brightness() { return brightness; }

    static float[] rgb(float factor) {
        return new float[] {
            factor, 0, 0, 0, 0,
            0, factor, 0, 0, 0,
            0, 0, factor, 0, 0,
            0, 0, 0, 1, 0
        };
    }

    static float width(float dp) { return within(dp, 0f, 6f, 2f); }
    static float shadow(float dp) { return within(dp, 0f, 8f, 2f); }
}
