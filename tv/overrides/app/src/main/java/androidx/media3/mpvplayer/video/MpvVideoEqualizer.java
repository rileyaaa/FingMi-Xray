package androidx.media3.mpvplayer.video;

/**
 * The TV stores neutral contrast, saturation and gamma as 1. MPV stores zero.
 * Invert mpv v0.41.0 video/csputils.c's mp_csp_copy_equalizer_values() conversion;
 * hue is in degrees in the TV menu. The gpu renderer's sharpen is a raw amount.
 */
public record MpvVideoEqualizer(double brightness, double contrast, double saturation,
                                double gamma, double hue, double sharpen) {
    public static final MpvVideoEqualizer DEFAULT = new MpvVideoEqualizer(0, 0, 0, 0, 0, 0);

    public MpvVideoEqualizer {
        if (!(Math.abs(brightness) <= 100 && Math.abs(contrast) <= 100 && Math.abs(saturation) <= 100
                && Math.abs(gamma) <= 100 && Math.abs(hue) <= 100 && sharpen >= 0 && sharpen <= 1))
            throw new IllegalArgumentException("Invalid MPV video controls");
    }

    public static MpvVideoEqualizer fromSdrAdjustments(float brightness, float contrast, float saturation,
                                                        float gamma, float hue, float sharpness) {
        return new MpvVideoEqualizer(brightness * 100d, (contrast - 1d) * 100d, (saturation - 1d) * 100d,
                Math.log(gamma) * 100 / Math.log(8), hue / 1.8d, sharpness);
    }

    public double[] options() { return new double[]{brightness, contrast, saturation, gamma, hue, sharpen}; }
}
