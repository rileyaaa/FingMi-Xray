/*
 * SPDX-License-Identifier: GPL-3.0-only
 * FingMi-Xray compatibility implementation of the fixed TV value contract.
 */
package androidx.media3.common.text;

/** Independent primary and secondary subtitle offsets, in milliseconds. */
public final class SubtitleOffsets {
    public static final SubtitleOffsets ZERO = new SubtitleOffsets(0, 0);
    public final long primaryMs;
    public final long secondaryMs;

    public SubtitleOffsets(long primaryMs, long secondaryMs) {
        this.primaryMs = primaryMs;
        this.secondaryMs = secondaryMs;
    }

    @Override
    public boolean equals(Object other) {
        if (this == other) return true;
        if (!(other instanceof SubtitleOffsets)) return false;
        SubtitleOffsets offsets = (SubtitleOffsets) other;
        return primaryMs == offsets.primaryMs && secondaryMs == offsets.secondaryMs;
    }

    @Override
    public int hashCode() {
        return 31 * (int) (primaryMs ^ (primaryMs >>> 32))
                + (int) (secondaryMs ^ (secondaryMs >>> 32));
    }
}
