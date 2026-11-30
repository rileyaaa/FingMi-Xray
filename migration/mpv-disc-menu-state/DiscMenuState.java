// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.common;

/** Immutable menu state published with the owning player's regular state events. */
public final class DiscMenuState {
  public static final int AVAILABILITY_UNAVAILABLE = 0;
  public static final int AVAILABILITY_AVAILABLE = 1;
  public static final int PHASE_IDLE = 0;
  public static final int PHASE_OPENING = 1;
  public static final int PHASE_ACTIVE = 2;
  public static final DiscMenuState EMPTY =
      new DiscMenuState(AVAILABILITY_UNAVAILABLE, PHASE_IDLE, false);

  public final int availability;
  public final int phase;
  public final boolean navigationPlaybackOngoing;

  public DiscMenuState(int availability, int phase, boolean navigationPlaybackOngoing) {
    if (availability < AVAILABILITY_UNAVAILABLE || availability > AVAILABILITY_AVAILABLE
        || phase < PHASE_IDLE || phase > PHASE_ACTIVE) {
      throw new IllegalArgumentException("Invalid disc menu state");
    }
    this.availability = availability;
    this.phase = phase;
    this.navigationPlaybackOngoing = navigationPlaybackOngoing;
  }

  @Override public boolean equals(Object other) {
    if (!(other instanceof DiscMenuState)) return false;
    DiscMenuState state = (DiscMenuState) other;
    return availability == state.availability && phase == state.phase
        && navigationPlaybackOngoing == state.navigationPlaybackOngoing;
  }

  @Override public int hashCode() {
    return (availability * 31 + phase) * 31 + (navigationPlaybackOngoing ? 1 : 0);
  }
}
