package androidx.media3.common.util;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.LinkedHashSet;
import java.util.List;

/** Publish an entire config in one rename. No directory scanning or font copying here. */
public final class AndroidFontConfig {
    private AndroidFontConfig() {}

    private static String escape(String value) throws IOException {
        if (value.chars().anyMatch(Character::isISOControl)) throw new IOException("Invalid font directory");
        return value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                .replace("\"", "&quot;").replace("'", "&apos;");
    }

    public static synchronized File writeForNative(File target, File cache, List<File> directories)
            throws IOException {
        File parent = target.getAbsoluteFile().getParentFile();
        if (parent == null || !parent.isDirectory() && !parent.mkdirs()) throw new IOException("Missing output directory");
        if (!cache.isDirectory() && !cache.mkdirs()) throw new IOException("Missing font cache");
        var paths = new LinkedHashSet<String>();
        for (File dir : directories) if (dir != null) paths.add(dir.getCanonicalPath());
        for (String root : new String[]{"/system/fonts", "/product/fonts", "/system_ext/fonts", "/vendor/fonts"})
            if (new File(root).isDirectory()) paths.add(root);
        var xml = new StringBuilder("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<fontconfig>\n");
        for (String path : paths) xml.append("  <dir>").append(escape(path)).append("</dir>\n");
        xml.append("  <cachedir>").append(escape(cache.getCanonicalPath())).append("</cachedir>\n</fontconfig>\n");
        File tmp = File.createTempFile("fonts-", ".tmp", parent);
        try {
            try (var out = new FileOutputStream(tmp)) {
                out.write(xml.toString().getBytes(StandardCharsets.UTF_8));
                out.getFD().sync();
            }
            if (!tmp.renameTo(target)) throw new IOException("Could not publish font configuration");
        } finally {
            if (tmp.exists()) tmp.delete();
        }
        return target;
    }
}
