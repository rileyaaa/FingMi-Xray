package androidx.media3.exoplayer.source;

import androidx.media3.common.C;

/** Immutable window, period and default position of one prepared VOD item. */
final class PlaybackBounds {
    final long originalUs;
    final long windowUs;
    final long periodEndUs;
    final long defaultUs;

    PlaybackBounds(long durationUs, long offsetUs, long trimMs, long startMs) {
        originalUs = durationUs;
        boolean known = durationUs > 0 && offsetUs >= 0 && offsetUs <= Long.MAX_VALUE - durationUs;
        boolean trim = known && trimMs > 0 && trimMs <= (durationUs - 1) / 1000;
        windowUs = trim ? durationUs - trimMs * 1000 : durationUs;
        periodEndUs = trim ? offsetUs + windowUs : C.TIME_END_OF_SOURCE;
        defaultUs = !known || startMs < 0 ? C.TIME_UNSET :
                startMs > (windowUs - 1) / 1000 ? 0 : startMs * 1000;
    }

    boolean active() { return periodEndUs != C.TIME_END_OF_SOURCE; }

    long position(long original) {
        if (defaultUs != C.TIME_UNSET) return defaultUs;
        return active() && original >= windowUs ? 0 : original;
    }
}
