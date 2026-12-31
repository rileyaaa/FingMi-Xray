// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.common;

/** Stable title identity within one physical disc image. */
public final class MediaEdition {
    public final int index;
    public final String label;
    public final boolean selected;
    public final long durationUs;

    public MediaEdition(int index, String label, boolean selected, long durationUs) {
        this.index = index;
        this.label = label;
        this.selected = selected;
        this.durationUs = durationUs;
    }
}
