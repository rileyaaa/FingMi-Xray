/* GPL-3.0 source port; original repository license preserved.
 * Adapted from FongMi/TV@c616c0aa3613e87529791587a9f71b78c278c991
 * app/src/main/java/com/fongmi/android/tv/player/effect/video/ColorToneAdjustShaderProgram.java (Git blob 3363a2cfa392585df8a08d72442df014ab4925b1).
 * Original GPL-3.0 text: repository LICENSE.md.
 * Fixed TV 5.9 host contract; not the unavailable original 5.9 producer.
 */
package androidx.media3.effect;

import androidx.media3.common.VideoFrameProcessingException;

final class ColorToneAdjustShaderProgram extends VideoAdjustShaderProgram {

    private static final String FRAGMENT_SHADER = "precision highp float;\n" +
            "uniform sampler2D uTexSampler;\n" +
            "uniform mat4 uColorMatrix;\n" +
            "uniform float uGamma;\n" +
            "uniform float uHue;\n" +
            "varying vec2 vTexSamplingCoord;\n" +
            "vec3 rotateHue(vec3 color, float hue) {\n" +
            "  float angle = radians(hue);\n" +
            "  float s = sin(angle);\n" +
            "  float c = cos(angle);\n" +
            "  float y = dot(color, vec3(0.299, 0.587, 0.114));\n" +
            "  float i = dot(color, vec3(0.596, -0.274, -0.322));\n" +
            "  float q = dot(color, vec3(0.211, -0.523, 0.312));\n" +
            "  float ii = i * c - q * s;\n" +
            "  float qq = i * s + q * c;\n" +
            "  return clamp(vec3(y + 0.956 * ii + 0.621 * qq, y - 0.272 * ii - 0.647 * qq, y - 1.106 * ii + 1.703 * qq), 0.0, 1.0);\n" +
            "}\n" +
            "void main() {\n" +
            "  vec4 sample = texture2D(uTexSampler, vTexSamplingCoord);\n" +
            "  vec3 color = clamp((uColorMatrix * vec4(sample.rgb, 1.0)).rgb, 0.0, 1.0);\n" +
            "  if (abs(uGamma - 1.0) > 0.0001) color = pow(color, vec3(1.0 / max(uGamma, 0.0001)));\n" +
            "  if (abs(uHue) > 0.0001) color = rotateHue(color, uHue);\n" +
            "  gl_FragColor = vec4(color, sample.a);\n" +
            "}\n";

    private final ColorToneAdjustEffect effect;

    ColorToneAdjustShaderProgram(boolean useHdr, ColorToneAdjustEffect effect) throws VideoFrameProcessingException {
        super(useHdr, FRAGMENT_SHADER);
        this.effect = effect;
    }

    @Override
    protected void bindUniforms() {
        ColorToneAdjustEffect.Parameters parameters = effect.getParameters();
        glProgram.setFloatsUniform("uColorMatrix", parameters.colorMatrix);
        glProgram.setFloatUniform("uGamma", parameters.gamma);
        glProgram.setFloatUniform("uHue", parameters.hue);
    }
}
