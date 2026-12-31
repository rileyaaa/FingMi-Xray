package androidx.media3.mpvplayer;

import androidx.media3.common.text.SubtitleFontFile;
import androidx.media3.exoplayer.libass.LibassFontFile;
import java.io.File;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.Locale;
import java.util.Objects;

/** Numeric appearance and font choices only; no untrusted option names or expressions. */
public final class MpvSubtitleOptions {
    public static final int COUNT = 16;
    private final String[] values;
    private final SubtitleFontFile font;

    public static final class Builder {
        private double position = 100, offset, second = 100, other = 10, scale = 1, brightness = 1;
        private double fontSize = 720 * .046;
        private int margin = 29;
        private String family = "sans-serif";
        private SubtitleFontFile file;
        private boolean forced, forceSecond, explicitFamily;
        private int foreground = -1, background, edge = 1, edgeColor = 0xff000000;
        private float width = 2f, shadow = 2f;

        public Builder setPosition(double value) { position = value; return this; }
        public Builder setVerticalOffset(double value) { offset = value; return this; }
        public Builder setScale(double value) { scale = value; return this; }
        public Builder setBitmapSubtitleBrightness(double value) { brightness = value; return this; }
        public Builder setSecondarySubtitlePosition(double value) { second = value; return this; }
        public Builder setSecondaryVerticalOffset(double value) { other = value; return this; }
        public Builder setSecondaryAssStyleOverride(boolean value) { forceSecond = value; return this; }
        public Builder setFontFamily(String value) { family = Objects.requireNonNull(value); explicitFamily = true; return this; }
        public Builder setFontFile(SubtitleFontFile value) { file = Objects.requireNonNull(value); return this; }
        public Builder setAndroidSubtitleLayoutDefaults(double size, int bottomMargin) { return setLayout(size, bottomMargin); }
        public Builder setLayout(double size, int bottomMargin) { fontSize = size; margin = bottomMargin; return this; }

        public Builder setDefaultStyle(int text, int back, int type, int color, float stroke, float drop) {
            foreground = text;
            background = back;
            edge = type;
            edgeColor = color;
            width = stroke;
            shadow = drop;
            forced = false;
            return this;
        }

        public Builder setCustomStyle(int text, int back, int type, int color, float stroke, float drop) {
            setDefaultStyle(text, back, type, color, stroke, drop);
            forced = true;
            return this;
        }

        public MpvSubtitleOptions build() { return new MpvSubtitleOptions(this); }
    }

    private static String color(int argb) { return String.format(Locale.ROOT, "#%08X", argb); }

    private static String number(double value, double min, double max) {
        if (!Double.isFinite(value) || value < min || value > max)
            throw new IllegalArgumentException("Invalid caption parameter");
        return Double.toString(value);
    }

    record SystemFont(SubtitleFontFile file, String family) {}

    /** Only fixed OS font directories; no app-private discovery or font redistribution. */
    static SystemFont findSystemFont(File... directories) {
        for (File directory : directories) {
            for (String name : new String[]{"Roboto-Regular.ttf", "NotoSans-Regular.ttf", "DroidSans.ttf",
                    "NotoSansCJK-Regular.ttc"}) {
                File file = new File(directory, name);
                if (!file.isFile() || !file.canRead()) continue;
                try {
                    return new SystemFont(new SubtitleFontFile(file, 0), LibassFontFile.getFamilyName(file));
                } catch (IOException | SecurityException malformed) {
                    // A bad preferred font must not hide another available system font.
                }
            }
        }
        return null;
    }

    private static final class AndroidDefault {
        static final SystemFont FONT = findSystemFont(new File("/system/fonts"), new File("/product/fonts"),
                new File("/system_ext/fonts"), new File("/vendor/fonts"));
    }

    private MpvSubtitleOptions(Builder b) { this(b, AndroidDefault.FONT); }

    // Package-private pure construction seam; never changes a running player's state.
    MpvSubtitleOptions(Builder b, SystemFont fallback) {

        if (b.edge < 0 || b.edge > 4 || b.margin < 0 || b.family.isEmpty() ||
                b.family.indexOf('\0') != -1 || b.family.getBytes(StandardCharsets.UTF_8).length > 1024)
            throw new IllegalArgumentException("Invalid subtitle style");
        // This libass build has no system font provider. An empty sub-fonts-dir
        // plus generic sans-serif can accept a track but render no glyphs.
        // Keep an explicitly selected font/family; only the unset default uses
        // an actual OS font family and its directory.
        boolean useSystem = b.file == null && !b.explicitFamily && fallback != null;
        font = useSystem ? fallback.file() : b.file;
        String family = useSystem ? fallback.family() : b.family;
        // Font collection faces are selected by family by libass, not by raw file index.
        String directory = font == null ? "" : Objects.requireNonNull(font.file.getParent());
        boolean box = (b.background >>> 24) != 0;
        boolean outline = b.edge == 1;
        boolean shadow = b.edge == 2;
        values = new String[] {
            number(b.position - b.offset, 0, 200), number(b.second - b.other, 0, 200),
            number(b.scale, .5, 4), number(b.brightness, .5, 2),
            b.forced ? "force" : "scale", b.forceSecond ? "force" : "scale",
            color(b.foreground), color(shadow && !box ? b.edgeColor : b.background), color(b.edgeColor),
            number(outline ? b.width : 0f, 0, 6), number(shadow ? b.shadow : 0f, 0, 8),
            box ? "background-box" : "outline-and-shadow", family, directory,
            number(b.fontSize, 1, 9000), Integer.toString(b.margin)
        };
    }

    public byte[][] options() {
        byte[][] copy = new byte[COUNT][];
        for (int i = 0; i < COUNT; i++) copy[i] = values[i].getBytes(StandardCharsets.UTF_8);
        return copy;
    }

    public SubtitleFontFile fontFile() { return font; }
}
