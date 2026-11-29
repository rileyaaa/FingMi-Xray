/* GPL-3.0 source port; original repository license preserved.
 * Adapted from FongMi/TV@c616c0aa3613e87529791587a9f71b78c278c991
 * app/src/main/java/com/fongmi/android/tv/player/effect/video/VideoEffectProfile.java (Git blob dcc512ff82b64e7a5febe2d1c0b01e9d2fab3d5e).
 * Original GPL-3.0 text: repository LICENSE.md.
 * Fixed TV 5.9 host contract; not the unavailable original 5.9 producer.
 */
package androidx.media3.effect;

/** Immutable SDR adjustment snapshot for a live video effect graph. */
public final class VideoAdjustment {
    public static final VideoAdjustment DEFAULT = new Builder().build();
    final float saturation, contrast, brightness, gamma, hue, redGain, blueGain;
    final float sharpness, threshold, shadowLift;

    private VideoAdjustment(Builder b) {
        saturation = b.saturation;
        contrast = b.contrast;
        brightness = b.brightness;
        gamma = b.gamma;
        hue = b.hue;
        redGain = b.redGain;
        blueGain = b.blueGain;
        sharpness = b.sharpness;
        threshold = b.threshold;
        shadowLift = b.shadowLift;
    }

    public static final class Builder {
        private float saturation = 1f, contrast = 1f, brightness, gamma = 1f, hue;
        private float redGain = 1f, blueGain = 1f, sharpness, threshold = .03f, shadowLift;
        public Builder setSaturation(float v) { saturation = nonnegative(v); return this; }
        public Builder setContrast(float v) { contrast = nonnegative(v); return this; }
        public Builder setBrightness(float v) { brightness = finite(v); return this; }
        public Builder setGamma(float v) { gamma = positive(v); return this; }
        public Builder setHue(float v) { hue = finite(v); return this; }
        public Builder setRedGain(float v) { redGain = positive(v); return this; }
        public Builder setBlueGain(float v) { blueGain = positive(v); return this; }
        public Builder setSharpness(float v) { sharpness = nonnegative(v); return this; }
        public Builder setThreshold(float v) { threshold = nonnegative(v); return this; }
        public Builder setShadowLift(float v) {
            v = nonnegative(v);
            if (v > 1f) throw new IllegalArgumentException("Shadow lift outside [0,1]");
            shadowLift = v;
            return this;
        }
        public VideoAdjustment build() { return new VideoAdjustment(this); }
    }

    private static float finite(float v) {
        if (!Float.isFinite(v)) throw new IllegalArgumentException("Non-finite video parameter");
        return v;
    }

    private static float nonnegative(float v) {
        if (finite(v) < 0) throw new IllegalArgumentException("Negative video parameter");
        return v;
    }

    private static float positive(float v) {
        if (finite(v) <= 0) throw new IllegalArgumentException("Non-positive video parameter");
        return v;
    }

    boolean isColorNoOp() {
        return saturation == 1f && contrast == 1f && brightness == 0f && redGain == 1f && blueGain == 1f;
    }

    boolean isToneNoOp() { return gamma == 1f && hue == 0f; }
    boolean isDetailNoOp() { return sharpness == 0f && shadowLift == 0f; }
}
