/*
 * Copyright (C) 2026 The Android Open Source Project
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *      http://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 *
 * Adapted from FongMi/media MpvAndroidFontConfig at 3c2cbe8a, for the
 * TV 5.9.0 LibassFontConfig.write contract and caller-owned atomic rename.
 */
package androidx.media3.exoplayer.libass;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.OutputStreamWriter;
import java.io.Writer;
import java.nio.charset.StandardCharsets;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;

/** Writes the Fontconfig search paths used for Android subtitle fonts. */
public final class LibassFontConfig {

  private LibassFontConfig() {}

  /** Writes complete UTF-8 XML; the caller owns publication/rename and cleanup. */
  public static void write(File output, File cacheDirectory, List<File> fontDirectories)
      throws IOException {
    if (output == null || cacheDirectory == null || fontDirectories == null) {
      throw new IOException("Missing font configuration input");
    }
    Set<String> directories = new LinkedHashSet<>();
    directories.add("/system/fonts");
    directories.add("/product/fonts");
    for (File directory : fontDirectories) {
      if (directory == null) {
        throw new IOException("Missing font directory");
      }
      directories.add(directory.getAbsolutePath());
    }
    // Validate all XML before opening the caller's temporary file.
    // No DTD, includes, or external entities.
    StringBuilder xml = new StringBuilder();
    xml.append("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<fontconfig>\n");
    for (String directory : directories) {
      textTag(xml, "dir", directory);
    }
    textTag(xml, "cachedir", cacheDirectory.getAbsolutePath());
    alias(xml, "serif", "Noto Serif");
    alias(xml, "sans-serif", "Roboto", "Noto Sans");
    alias(xml, "monospace", "Droid Sans Mono");
    xml.append("</fontconfig>\n");

    if (!cacheDirectory.isDirectory() && !cacheDirectory.mkdirs()
        && !cacheDirectory.isDirectory()) {
      throw new IOException("Unable to create font cache directory");
    }
    try (Writer out =
        new OutputStreamWriter(new FileOutputStream(output, false), StandardCharsets.UTF_8)) {
      out.write(xml.toString());
    }
  }

  private static void alias(StringBuilder xml, String family, String... preferred)
      throws IOException {
    xml.append("  <alias>\n");
    textTag(xml, "family", family);
    xml.append("    <prefer>\n");
    for (String value : preferred) {
      textTag(xml, "family", value);
    }
    xml.append("    </prefer>\n  </alias>\n");
  }

  private static void textTag(StringBuilder xml, String name, String value) throws IOException {
    xml.append("  <").append(name).append(">");
    for (int offset = 0; offset < value.length(); ) {
      int cp = value.codePointAt(offset);
      offset += Character.charCount(cp);
      if (!(cp == 0x9 || cp == 0xa || cp == 0xd
          || (cp >= 0x20 && cp <= 0xd7ff)
          || (cp >= 0xe000 && cp <= 0xfffd)
          || (cp >= 0x10000 && cp <= 0x10ffff))) {
        throw new IOException("Invalid XML character in font configuration path");
      }
      switch (cp) {
        case '&': xml.append("&amp;"); break;
        case '<': xml.append("&lt;"); break;
        case '>': xml.append("&gt;"); break;
        case 0xd: xml.append("&#13;"); break;
        default: xml.appendCodePoint(cp);
      }
    }
    xml.append("</").append(name).append(">\n");
  }
}
