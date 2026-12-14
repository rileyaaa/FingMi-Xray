package androidx.media3.mpvplayer;

import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Objects;

public final class MpvFontsCheck {
    private static int count;
    private static void expect(Path root, String text, Path result) throws Exception {
        if (text != null) Files.writeString(root.resolve("mpv.conf"), text, StandardCharsets.UTF_8);
        File actual = new MpvConfigFileInspector(root.toFile()).readSubtitleFontsDirectory();
        if (!Objects.equals(result == null ? null : result.toFile().getCanonicalFile(), actual)) {
            throw new AssertionError("Incorrect MPV font path in " + count);
        }
        count++;
    }

    public static void main(String[] args) throws Exception {
        Path root = Files.createDirectory(Path.of(args[0]));
        Path fallback = Files.createDirectory(root.resolve("預設字體"));
        Path special = Files.createDirectory(root.resolve("TV 字體 #1"));
        String first = "\ufeff--sub-fonts-dir = ~~/" + fallback.getFileName() + " # base\r\n";
        String key = "sub-fonts-dir=";
        String quoted = key + "'" + special.getFileName() + "'";
        String value = special.getFileName().toString();
        String bytes = key + "%" + value.getBytes(StandardCharsets.UTF_8).length + "%" + value;
        expect(root, null, null);
        expect(root, first, fallback);
        expect(root, first + "[movie]\n" + quoted, fallback);
        expect(root, first + "[movie]\n[default] # resume\n" + quoted, special);
        expect(root, first + key + "\"" + special + "\" # last", special);
        expect(root, first + bytes + "  # label", special);
        expect(root, first + quoted + " trailing", fallback);
        expect(root, first + key + "'unclosed", fallback);
        expect(root, first + key + "%4%" + value, fallback);
        expect(root, first + key + "%99999999999999%" + value, fallback);
        expect(root, first + key + "absent", null);
        expect(root, first + key + "\"\"", null);
        expect(root, first + key + "https://invalid.example/fonts", null);
        expect(root, first + "include=unknown.conf\n# " + quoted, fallback);
        expect(root, first + "#" + "a".repeat(1024 * 1024), null);
        System.out.println("OPEN_MPV_FONT_SELECTOR " + count + " local paths, UTF-8 quoting, profile and missing directory cases");
    }
}
