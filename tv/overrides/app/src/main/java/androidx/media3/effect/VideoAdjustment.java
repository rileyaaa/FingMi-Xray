package androidx.media3.effect;

/** All TV picture controls in a single unscaled pass; hue is in degrees. */
public record VideoAdjustment(float saturation, float contrast, float brightness, float gamma, float hue,
                              float redGain, float blueGain, float sharpness, float threshold, float shadowLift) {
    public static final class Builder {
        private float saturation = 1, contrast = 1, brightness, gamma = 1, hue;
        private float red = 1, blue = 1, sharpness, threshold, shadows;
        public Builder setSaturation(float v) { saturation = v; return this; }
        public Builder setContrast(float v) { contrast = v; return this; }
        public Builder setBrightness(float v) { brightness = v; return this; }
        public Builder setGamma(float v) { gamma = v; return this; }
        public Builder setHue(float v) { hue = v; return this; }
        public Builder setRedGain(float v) { red = v; return this; }
        public Builder setBlueGain(float v) { blue = v; return this; }
        public Builder setSharpness(float v) { sharpness = v; return this; }
        public Builder setThreshold(float v) { threshold = v; return this; }
        public Builder setShadowLift(float v) { shadows = v; return this; }
        public VideoAdjustment build() {
            return new VideoAdjustment(saturation, contrast, brightness, gamma, hue, red, blue, sharpness, threshold, shadows);
        }
    }

    public VideoAdjustment {
        for (float v : new float[]{saturation, contrast, brightness, gamma, hue, redGain, blueGain,
                sharpness, threshold, shadowLift})
            if (!Float.isFinite(v)) throw new IllegalArgumentException("Non-finite TV adjustment");
        if (gamma <= 0 || threshold < 0) throw new IllegalArgumentException("Invalid gamma / edge threshold");
    }

    boolean neutral() {
        return saturation == 1 && contrast == 1 && brightness == 0 && gamma == 1 && hue == 0
                && redGain == 1 && blueGain == 1 && sharpness == 0 && shadowLift == 0;
    }

    float[] tone() { return new float[]{saturation, contrast, brightness, 1f / gamma}; }
    float[] tint() { return new float[]{(float) Math.cos(Math.toRadians(hue)), (float) Math.sin(Math.toRadians(hue)),
            redGain, blueGain}; }
    float[] edge() { return new float[]{sharpness, threshold, shadowLift, 0}; }

    static final String VERTEX = """
            attribute vec4 aPosition;
            varying vec2 vCoord;
            void main() {
                gl_Position = aPosition;
                vCoord = aPosition.xy * 0.5 + 0.5;
            }
            """;
    static final String FRAGMENT = """
            #ifdef GL_FRAGMENT_PRECISION_HIGH
            precision highp float;
            #else
            precision mediump float;
            #endif
            precision mediump sampler2D;
            uniform sampler2D uSource;
            uniform vec2 uPixel;
            uniform vec4 uTone;
            uniform vec4 uTint;
            uniform vec4 uEdge;
            varying vec2 vCoord;
            void main() {
                vec4 original = texture2D(uSource, vCoord);
                vec3 rgb = original.rgb;
                if (uEdge.x != 0.0) {
                    vec2 dx = vec2(uPixel.x, 0.0);
                    vec2 dy = vec2(0.0, uPixel.y);
                    vec3 neighbours = texture2D(uSource, vCoord - dx).rgb + texture2D(uSource, vCoord + dx).rgb
                                    + texture2D(uSource, vCoord - dy).rgb + texture2D(uSource, vCoord + dy).rgb;
                    vec3 detail = rgb - 0.25 * neighbours;
                    rgb += uEdge.x * sign(detail) * max(abs(detail) - vec3(uEdge.y), vec3(0.0));
                }
                float y = dot(rgb, vec3(0.2126, 0.7152, 0.0722));
                vec2 uv = (rgb.br - vec2(y)) / vec2(1.8556, 1.5748);
                vec2 rot = uTone.x * vec2(dot(uv, vec2(uTint.x, -uTint.y)), dot(uv, uTint.yx));
                rgb.br = y + rot * vec2(1.8556, 1.5748);
                rgb.g = (y - dot(rgb.br, vec2(0.0722, 0.2126))) / 0.7152;
                float shadow = 1.0 - clamp(y, 0.0, 1.0);
                rgb = (rgb - 0.5) * uTone.y + 0.5 + uTone.z + uEdge.z * shadow * shadow;
                rgb = pow(max(rgb, vec3(0.0)), vec3(uTone.w)) * vec3(uTint.z, 1.0, uTint.w);
                gl_FragColor = vec4(rgb, original.a);
            }
            """;
}
