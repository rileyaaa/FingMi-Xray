/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.common.text;

import java.io.File;
import java.util.Objects;

/** A concrete font file and its zero-based face in a TrueType/OpenType collection. */
public final class SubtitleFontFile {
  public final File file;
  public final int faceIndex;

  public SubtitleFontFile(File file, int faceIndex) {
    if (faceIndex < 0) throw new IllegalArgumentException("Negative font face index");
    this.file = Objects.requireNonNull(file).getAbsoluteFile();
    this.faceIndex = faceIndex;
  }

  @Override public boolean equals(Object value) {
    if (value == this) return true;
    if (!(value instanceof SubtitleFontFile)) return false;
    SubtitleFontFile other = (SubtitleFontFile) value;
    return faceIndex == other.faceIndex && file.equals(other.file);
  }

  @Override public int hashCode() {
    return 31 * file.hashCode() + faceIndex;
  }
}
