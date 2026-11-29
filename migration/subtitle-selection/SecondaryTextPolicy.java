/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.exoplayer.trackselection;

/**
 * Deterministic slot policy used by the actual renderer selector. Candidate
 * indices refer to the original, ordered, supported media text tracks.
 * No codec, renderer, language or track ID is fabricated here.
 */
final class SecondaryTextPolicy {
  static final int NONE = -1;
  static final int INVALID_REQUEST = -2;

  static int secondary(int primary, int requested, boolean automatic, boolean enabled,
      boolean[] supported) {
    if (!enabled || primary < 0 || primary >= supported.length || !supported[primary])
      return NONE;
    if (requested != NONE) {
      return requested >= 0 && requested < supported.length
          && supported[requested] && requested != primary ? requested : NONE;
    }
    if (automatic) {
      for (int index = 0; index < supported.length; index++)
        if (index != primary && supported[index]) return index;
    }
    return NONE;
  }

  static int promoted(int primary, boolean explicitlyCleared, boolean textDisabled,
      boolean sameMedia, int formerlyActiveSecondary, boolean[] primarySupported) {
    if (primary != NONE || !explicitlyCleared || textDisabled || !sameMedia) return NONE;
    return formerlyActiveSecondary >= 0 && formerlyActiveSecondary < primarySupported.length
        && primarySupported[formerlyActiveSecondary] ? formerlyActiveSecondary : NONE;
  }

  private SecondaryTextPolicy() {}
}
