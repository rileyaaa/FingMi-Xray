/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.ui.libass;

import androidx.media3.common.text.SubtitleFontFile;
import java.util.Objects;

/** One immutable settings publication shared by both ordinary slots and the native eligibility gate.
 * A resolved request identifies the actual selected file and face, not a matching family.
 * The host revision is cache metadata, not a hash of the font bytes or a native selection proof.
 * No file is opened here; only the fixed TV's existing font resolver may supply a face.
 */
final class SubtitleAppearance<S> {
  static final int NO_FONT = 0, UNRESOLVED_FONT = 1, RESOLVED_FONT = 2;
  final S ordinaryStyle;
  final boolean forcedStyle;
  final String family;
  final SubtitleFontFile face;
  final long revision;
  final int fontState;

  SubtitleAppearance(S style, boolean forced, boolean requested, String family,
      SubtitleFontFile face, long revision, boolean typefaceResolved) {
    ordinaryStyle = style;
    forcedStyle = forced;
    this.family = family;
    this.face = face;
    this.revision = face == null ? 0 : revision;
    // Do not conflate a missing/unreadable selected font with the user clearing the preference.
    boolean selected = requested || family != null || face != null;
    fontState = !selected ? NO_FONT : face != null && family != null && !family.trim().isEmpty()
        && typefaceResolved ? RESOLVED_FONT : UNRESOLVED_FONT;
  }

  static <S> SubtitleAppearance<S> original() {
    return new SubtitleAppearance<>(null, false, false, null, null, 0, false);
  }

  boolean nativeAllowed(boolean available, boolean canvas) {
    return SubtitleViewEpoch.nativeAllowed(available, canvas, forcedStyle, fontState != NO_FONT);
  }

  // A new settings publication (even equal values after a seek or scale adjustment) invalidates
  // previous callbacks. Never use the family, path, revision, or value equality as a ticket.
  boolean isCurrent(SubtitleAppearance<S> submitted) { return this == submitted; }

  boolean sameFontRequest(SubtitleAppearance<?> other) {
    return fontState == other.fontState && revision == other.revision
        && Objects.equals(face, other.face) && Objects.equals(family, other.family);
  }
}
