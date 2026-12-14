package androidx.media3.mpvplayer;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileInputStream;
import java.io.IOException;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.Objects;

/** Read the explicit global MPV font path for the two TV font selectors, without executing config. */
public final class MpvConfigFileInspector {
    private static final int MAX_BYTES = 1024 * 1024;
    private final File directory;

    public MpvConfigFileInspector(File directory) {
        this.directory = Objects.requireNonNull(directory);
    }

    public File readSubtitleFontsDirectory() {
        try {
            File config = new File(directory, "mpv.conf");
            if (!config.isFile() || config.length() > MAX_BYTES) return null;
            String path = null;
            boolean global = true;
            try (var reader = new BufferedReader(new InputStreamReader(
                    new FileInputStream(config), StandardCharsets.UTF_8.newDecoder()))) {
                int read = 0;
                for (String row; (row = reader.readLine()) != null;) {
                    if (read == 0 && row.startsWith("\ufeff")) row = row.substring(1);
                    read += row.length() + 1;
                    if (read > MAX_BYTES + 1) return null;
                    row = row.trim();
                    if (row.startsWith("[")) {
                        int end = row.indexOf(']');
                        if (end >= 0 && tail(row.substring(end + 1))) global = row.substring(1, end).equals("default");
                        continue;
                    }
                    if (!global) continue;
                    int equals = row.indexOf('=');
                    if (equals < 0) continue;
                    String key = row.substring(0, equals).trim();
                    if (!key.equals("sub-fonts-dir") && !key.equals("--sub-fonts-dir")) continue;
                    String candidate = value(row.substring(equals + 1).trim());
                    if (candidate != null) path = candidate;
                }
            }
            if (path == null || path.isEmpty() || path.indexOf(0) >= 0 || path.contains("://")) return null;
            if (path.startsWith("~~/")) path = path.substring(3);
            else if (path.startsWith("~")) return null;
            File result = new File(path);
            if (!result.isAbsolute()) result = new File(directory, path);
            return result.isDirectory() ? result.getCanonicalFile() : null;
        } catch (IOException | SecurityException ignored) {
            return null;
        }
    }

    private static boolean tail(String s) {
        String remainder = s.trim();
        return remainder.isEmpty() || remainder.startsWith("#");
    }

    private static String value(String s) {
        if (s.startsWith("\"") || s.startsWith("'")) {
            int end = s.indexOf(s.charAt(0), 1);
            return end > 0 && tail(s.substring(end + 1)) ? s.substring(1, end) : null;
        }
        if (s.startsWith("%")) {
            int end = s.indexOf('%', 1);
            if (end < 2) return null;
            int n;
            try { n = Integer.parseInt(s.substring(1, end)); }
            catch (NumberFormatException e) { return null; }
            byte[] bytes = s.substring(end + 1).getBytes(StandardCharsets.UTF_8);
            if (n < 0 || n > bytes.length) return null;
            if (n < bytes.length && (bytes[n] & 0xc0) == 0x80) return null;
            return tail(new String(bytes, n, bytes.length - n, StandardCharsets.UTF_8))
                    ? new String(bytes, 0, n, StandardCharsets.UTF_8) : null;
        }
        int hash = s.indexOf('#');
        return hash < 0 ? s : s.substring(0, hash).trim();
    }
}
