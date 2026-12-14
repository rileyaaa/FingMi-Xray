package androidx.media3.exoplayer.libass;

import androidx.media3.common.text.SubtitleFontFile;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.LinkedHashSet;
import java.util.Locale;

/** Application font settings, independent of system fontconfig availability. */
public final class LibassConfiguration {
    public final int maxPixels, glyphs, bitmapMb;
    final String fontConfig, directory, family;

    private LibassConfiguration(Builder b) {
        maxPixels = b.pixels;
        glyphs = b.glyphs;
        bitmapMb = b.bitmapMb;
        fontConfig = b.config;
        directory = b.directory;
        family = b.family;
    }

    public static final class Builder {
        private int pixels = 1920 * 1080, glyphs = 4096, bitmapMb = 48;
        private String config, directory, family;

        public Builder setFontConfig(String s) { config = s; return this; }
        public Builder setFontsDirectory(String s) { directory = s; return this; }
        public Builder setDefaultFontFamily(String s) { family = s; return this; }
        public Builder setMaximumRenderPixels(int n) { pixels = n; return this; }
        public Builder setMaximumGlyphCount(int n) { glyphs = n; return this; }
        public Builder setMaximumBitmapCacheSizeMb(int n) { bitmapMb = n; return this; }

        public LibassConfiguration build() {
            if (pixels < 1 || pixels > 4096 * 4096 || glyphs < 1 || glyphs > 65536 ||
                    bitmapMb < 1 || bitmapMb > 512) throw new IllegalArgumentException("Invalid libass limits");
            return new LibassConfiguration(this);
        }
    }

    private LinkedHashSet<File> directories() {
        var roots = new LinkedHashSet<File>();
        if (directory != null && !directory.isEmpty()) roots.add(new File(directory));
        if (fontConfig != null) {
            File input = new File(fontConfig);
            // Only the explicit absolute paths written by AndroidFontConfig. No XML includes,
            // DTDs, network or shell expansion. The native stack is built without fontconfig.
            if (input.isFile() && input.length() <= 65536) {
                try (var lines = new BufferedReader(new InputStreamReader(
                        new FileInputStream(input), StandardCharsets.UTF_8))) {
                    for (String line; (line = lines.readLine()) != null;) {
                        line = line.trim();
                        if (!line.startsWith("<dir>/") || !line.endsWith("</dir>")) continue;
                        String value = line.substring(5, line.length() - 6).replace("&lt;", "<")
                                .replace("&gt;", ">").replace("&quot;", "\"").replace("&apos;", "'")
                                .replace("&amp;", "&");
                        roots.add(new File(value));
                    }
                } catch (IOException ignored) {
                    // A removed external storage volume must not disable system fonts.
                }
            }
        }
        roots.add(new File("/system/fonts"));
        return roots;
    }

    // This scans metadata on the decoder thread, never when opening the settings screen.
    SubtitleFontFile resolve() throws IOException {
        SubtitleFontFile fallback = null;
        File system = new File("/system/fonts");
        for (File root : directories()) {
            boolean platform = system.equals(root);
            if (platform && family == null) {
                for (String file : new String[]{"NotoSansCJK-Regular.ttc", "DroidSansFallback.ttf", "Roboto-Regular.ttf"}) {
                    File candidate = new File(root, file);
                    if (candidate.isFile() && candidate.canRead()) return new SubtitleFontFile(candidate, 0);
                }
            }
            File[] files = root.listFiles();
            if (files == null) continue;
            Arrays.sort(files);
            for (File f : files) {
                String name = f.getName().toLowerCase(Locale.ROOT);
                if (!f.isFile() || !(name.endsWith(".ttf") || name.endsWith(".ttc") ||
                        name.endsWith(".otf") || name.endsWith(".otc"))) continue;
                try {
                    for (var face : LibassFontFile.listFaces(f)) {
                        if (family != null && family.equalsIgnoreCase(face.familyName))
                            return new SubtitleFontFile(f, face.index);
                        if (fallback == null) fallback = new SubtitleFontFile(f, face.index);
                    }
                } catch (IOException ignored) {
                    // May be an incomplete download. Keep looking for a usable face.
                }
            }
        }
        if (fallback == null) throw new IOException("No usable subtitle font");
        return fallback;
    }
}
