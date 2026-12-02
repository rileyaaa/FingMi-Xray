// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.mpvplayer.options;

import java.io.File;
import java.util.function.BiConsumer;

/** Defaults and explicit subtitle family selection, not font-file or face selection. */
public final class MpvFontPreferences {
  private MpvFontPreferences() {}

  public static String directory(File directory) {
    if (directory == null) return null;
    String path = directory.getPath();
    if (!directory.isAbsolute() || path.indexOf('\0') >= 0
        || (directory.exists() && !directory.isDirectory())) {
      throw new IllegalArgumentException("Invalid font directory");
    }
    return path;
  }

  public static String family(String family) {
    if (family == null) return null;
    if (family.trim().isEmpty()) throw new IllegalArgumentException("Empty font family");
    for (int i = 0; i < family.length(); i++) {
      if (Character.isISOControl(family.charAt(i))) {
        throw new IllegalArgumentException("Invalid font family");
      }
    }
    return family;
  }

  /** Write defaults before explicit options and native config loading. */
  public static void applyDefaultDirectories(String subtitle, String osd,
      BiConsumer<String, String> writer) {
    if (subtitle != null) writer.accept("sub-fonts-dir", subtitle);
    if (osd != null) writer.accept("osd-fonts-dir", osd);
  }

  /** The existing subtitle controller owns save/restore and per-file application. */
  public static void applyFamily(String family, BiConsumer<String, String> writer) {
    if (family != null) writer.accept("sub-font", family);
  }
}
