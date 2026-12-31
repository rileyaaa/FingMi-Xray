package androidx.media3.exoplayer.hls;

import java.util.Objects;

/** Identity of the audio that has actually been read, not a hash of the entire playlist. */
final class HlsClipWindow {
    interface Segments {
        int size();
        long start(int i);
        boolean equalAt(int i, Segments other);
    }

    final String origin;
    private final long sequence;
    private final int discontinuity;
    private final Segments segments;

    HlsClipWindow(String origin, long sequence, int discontinuity, Segments segments) {
        this.origin = origin;
        this.sequence = sequence;
        this.discontinuity = discontinuity;
        this.segments = segments;
    }

    boolean preserves(HlsClipWindow newer, long horizonUs) {
        if (horizonUs <= 0) return true;
        if (!Objects.equals(origin, newer.origin) || sequence != newer.sequence ||
                discontinuity != newer.discontinuity) return false;
        int n = Math.min(segments.size(), newer.segments.size());
        for (int i = 0; i < n; i++) {
            long start = segments.start(i);
            long next = newer.segments.start(i);
            if (start >= horizonUs && next >= horizonUs) return true;
            if (start != next || !segments.equalAt(i, newer.segments)) return false;
        }
        return (n == segments.size() || segments.start(n) >= horizonUs)
                && (n == newer.segments.size() || newer.segments.start(n) >= horizonUs);
    }
}
