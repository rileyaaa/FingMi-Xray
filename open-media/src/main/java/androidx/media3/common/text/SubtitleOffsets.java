package androidx.media3.common.text;

/**
 * 593 open build: independent subtitle timing values used by the TV controls.
 * The playback owner enforces its range; computing a preview never rounds to a slider tick.
 */
public final class SubtitleOffsets {
    public static final SubtitleOffsets ZERO = new SubtitleOffsets(0, 0);
    public final long primaryMs;
    public final long secondaryMs;

    public SubtitleOffsets(long primaryMs, long secondaryMs) {
        this.primaryMs = primaryMs;
        this.secondaryMs = secondaryMs;
    }

    @Override public boolean equals(Object other) {
        return other instanceof SubtitleOffsets value && primaryMs == value.primaryMs &&
                secondaryMs == value.secondaryMs;
    }

    @Override public int hashCode() {
        return 31 * Long.hashCode(primaryMs) + Long.hashCode(secondaryMs);
    }
}
