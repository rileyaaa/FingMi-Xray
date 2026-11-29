/* GPL-3.0 source port; original repository license preserved.
 * Adapted from FongMi/TV@c616c0aa3613e87529791587a9f71b78c278c991
 * app/src/main/java/com/fongmi/android/tv/player/effect/video/DetailAdjustShaderProgram.java (Git blob 924ecce06a8c122c61776cf49eb3d6f5a956c408).
 * Original GPL-3.0 text: repository LICENSE.md.
 * Fixed TV 5.9 host contract; not the unavailable original 5.9 producer.
 */
package androidx.media3.effect;

import androidx.annotation.NonNull;
import androidx.media3.common.VideoFrameProcessingException;
import androidx.media3.common.util.Size;

final class DetailAdjustShaderProgram extends VideoAdjustShaderProgram {

    private static final String FRAGMENT_SHADER = "precision highp float;\n" +
            "uniform sampler2D uTexSampler;\n" +
            "uniform vec2 uTexelSize;\n" +
            "uniform float uSharpness;\n" +
            "uniform float uThreshold;\n" +
            "uniform float uShadowLift;\n" +
            "varying vec2 vTexSamplingCoord;\n" +
            "const vec3 LUMA = vec3(0.2126, 0.7152, 0.0722);\n" +
            "const float SHADOW_START = 0.08;\n" +
            "const float SHADOW_END = 0.55;\n" +
            "void main() {\n" +
            "  vec4 center = texture2D(uTexSampler, vTexSamplingCoord);\n" +
            "  vec3 color = center.rgb;\n" +
            "  if (uSharpness > 0.0) {\n" +
            "    vec3 left = texture2D(uTexSampler, vTexSamplingCoord + vec2(-uTexelSize.x, 0.0)).rgb;\n" +
            "    vec3 right = texture2D(uTexSampler, vTexSamplingCoord + vec2(uTexelSize.x, 0.0)).rgb;\n" +
            "    vec3 up = texture2D(uTexSampler, vTexSamplingCoord + vec2(0.0, -uTexelSize.y)).rgb;\n" +
            "    vec3 down = texture2D(uTexSampler, vTexSamplingCoord + vec2(0.0, uTexelSize.y)).rgb;\n" +
            "    vec3 edge = color * 4.0 - left - right - up - down;\n" +
            "    float edgeStrength = max(max(abs(edge.r), abs(edge.g)), abs(edge.b));\n" +
            "    float mask = smoothstep(uThreshold, uThreshold * 2.0 + 0.0001, edgeStrength);\n" +
            "    color = clamp(color + edge * uSharpness * mask, 0.0, 1.0);\n" +
            "  }\n" +
            "  if (uShadowLift > 0.0) {\n" +
            "    float luma = dot(color, LUMA);\n" +
            "    float shadow = 1.0 - smoothstep(SHADOW_START, SHADOW_END, luma);\n" +
            "    color = clamp(color + (1.0 - color) * uShadowLift * shadow, 0.0, 1.0);\n" +
            "  }\n" +
            "  gl_FragColor = vec4(color, center.a);\n" +
            "}\n";

    private final DetailAdjustEffect effect;

    DetailAdjustShaderProgram(boolean useHdr, DetailAdjustEffect effect) throws VideoFrameProcessingException {
        super(useHdr, FRAGMENT_SHADER);
        this.effect = effect;
    }

    @NonNull
    @Override
    public Size configure(int inputWidth, int inputHeight) {
        glProgram.setFloatsUniform("uTexelSize", new float[]{1.0f / inputWidth, 1.0f / inputHeight});
        return super.configure(inputWidth, inputHeight);
    }

    @Override
    protected void bindUniforms() {
        VideoAdjustment profile = effect.getAdjustment();
        glProgram.setFloatUniform("uSharpness", profile.sharpness);
        glProgram.setFloatUniform("uThreshold", profile.threshold);
        glProgram.setFloatUniform("uShadowLift", profile.shadowLift);
    }
}
