/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.exoplayer;

import androidx.media3.common.text.SubtitleOffsets;
import java.util.Objects;
import java.util.function.Predicate;

/** Dispatches offsets by logical text renderer order, not physical prewarming renderer. */
final class SubtitleOffsetDispatch {
  private SubtitleOffsetDispatch() {}

  static SubtitleOffsets checked(SubtitleOffsets offsets) {
    Objects.requireNonNull(offsets);
    Math.multiplyExact(offsets.primaryMs, 1000L);
    Math.multiplyExact(offsets.secondaryMs, 1000L);
    return offsets;
  }

  interface Sink<T, E extends Exception> {
    void accept(T renderer, long offsetMs) throws E;
  }

  static <T, E extends Exception> void apply(T[] renderers, SubtitleOffsets offsets,
      Predicate<T> isText, Sink<T, E> sink) throws E {
    checked(offsets);
    int slot = 0;
    for (T renderer : renderers) {
      if (isText.test(renderer)) {
        sink.accept(renderer, slot++ == 1 ? offsets.secondaryMs : offsets.primaryMs);
      }
    }
  }
}
