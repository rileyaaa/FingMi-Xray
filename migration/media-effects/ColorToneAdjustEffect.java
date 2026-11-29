/* GPL-3.0 source port; original repository license preserved.
 * Adapted from FongMi/TV@c616c0aa3613e87529791587a9f71b78c278c991
 * app/src/main/java/com/fongmi/android/tv/player/effect/video/ColorToneAdjustEffect.java (Git blob 59144016814d854280a44f1c22c2dce7dc1d5c19).
 * Original GPL-3.0 text: repository LICENSE.md.
 * Fixed TV 5.9 host contract; not the unavailable original 5.9 producer.
 */
package androidx.media3.effect;

import android.content.Context;

import androidx.annotation.NonNull;
import androidx.media3.common.VideoFrameProcessingException;
import androidx.media3.effect.GlEffect;
import androidx.media3.effect.GlShaderProgram;

public final class ColorToneAdjustEffect implements GlEffect {

    private static final float LUMA_R = 0.2126f;
    private static final float LUMA_G = 0.7152f;
    private static final float LUMA_B = 0.0722f;

    private volatile Parameters parameters;

    public ColorToneAdjustEffect() {
        setAdjustment(VideoAdjustment.DEFAULT);
    }

    private static float[] createColorMatrix(VideoAdjustment profile) {
        float saturation = profile.saturation;
        float contrast = profile.contrast;
        float brightness = profile.brightness;
        float redGain = profile.redGain;
        float blueGain = profile.blueGain;
        float invSat = 1.0f - saturation;
        float offset = brightness + 0.5f * (1.0f - contrast);
        float rr = (LUMA_R * invSat + saturation) * contrast * redGain;
        float rg = (LUMA_G * invSat) * contrast * redGain;
        float rb = (LUMA_B * invSat) * contrast * redGain;
        float gr = (LUMA_R * invSat) * contrast;
        float gg = (LUMA_G * invSat + saturation) * contrast;
        float gb = (LUMA_B * invSat) * contrast;
        float br = (LUMA_R * invSat) * contrast * blueGain;
        float bg = (LUMA_G * invSat) * contrast * blueGain;
        float bb = (LUMA_B * invSat + saturation) * contrast * blueGain;
        return new float[]{rr, gr, br, 0.0f, rg, gg, bg, 0.0f, rb, gb, bb, 0.0f, offset * redGain, offset, offset * blueGain, 1.0f};
    }

    public void setAdjustment(VideoAdjustment profile) {
        if (profile == null) throw new NullPointerException("adjustment");
        parameters = new Parameters(profile, createColorMatrix(profile));
    }

    Parameters getParameters() {
        return parameters;
    }

    @NonNull
    @Override
    public GlShaderProgram toGlShaderProgram(@NonNull Context context, boolean useHdr) throws VideoFrameProcessingException {
        return new ColorToneAdjustShaderProgram(useHdr, this);
    }

    @Override
    public boolean isNoOp(int inputWidth, int inputHeight) {
        // This instance is mutable while a graph is live. A neutral snapshot
        // cannot prove a no-op at all future timestamps (including redraw).
        return false;
    }

    static final class Parameters {

        final float[] colorMatrix;
        final float gamma;
        final float hue;
        final boolean noOp;

        Parameters(VideoAdjustment profile, float[] colorMatrix) {
            this.colorMatrix = colorMatrix;
            this.gamma = profile.gamma;
            this.hue = profile.hue;
            this.noOp = profile.isColorNoOp() && profile.isToneNoOp();
        }
    }
}
