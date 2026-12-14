// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.common;

/** Visible state for the source-backed TV title picker, not an authored disc VM. */
public final class DiscMenuState {
    public static final int AVAILABILITY_AVAILABLE = 1;
    public static final int PHASE_IDLE = 0, PHASE_OPENING = 1, PHASE_ACTIVE = 2;
    public static final DiscMenuState EMPTY = new DiscMenuState(false, PHASE_IDLE, -1);
    public final int availability;
    public final int phase;
    public final int cursor;
    public final boolean navigationPlaybackOngoing;

    DiscMenuState(boolean available, int phase, int cursor) {
        this.availability = available ? AVAILABILITY_AVAILABLE : 0;
        this.phase = phase;
        this.cursor = cursor;
        this.navigationPlaybackOngoing = phase != PHASE_IDLE;
    }
}
