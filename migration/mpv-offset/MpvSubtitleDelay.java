/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.mpvplayer.core;

import androidx.media3.common.text.SubtitleOffsets;
import java.util.Objects;

/** Per-player requested offsets; never infer either value from the selected track or URI. */
public final class MpvSubtitleDelay {
  private SubtitleOffsets requested = SubtitleOffsets.ZERO;

  public SubtitleOffsets get() { return requested; }

  public void set(SubtitleOffsets offsets) {
    requested = Objects.requireNonNull(offsets);
  }

  /** Preserve the fixed MPV scalar API: it only changes the primary subtitle. */
  public void setPrimary(long offsetMs) {
    set(new SubtitleOffsets(offsetMs, requested.secondaryMs));
  }

  public interface Writer {
    void set(String property, double seconds);
  }

  /** Shared runtime/per-file mapping; positive seconds delay, including negative/zero values. */
  public static void write(SubtitleOffsets offsets, Writer writer) {
    Objects.requireNonNull(offsets);
    Objects.requireNonNull(writer);
    writer.set("sub-delay", offsets.primaryMs / 1000.0);
    writer.set("secondary-sub-delay", offsets.secondaryMs / 1000.0);
  }
}
