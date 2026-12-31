package androidx.media3.exoplayer.source.preload;

import androidx.media3.common.C;
import java.util.Objects;
import java.util.function.BiPredicate;

/** A null source while preparing is distinct from an absent reservation. */
final class PreloadSlot<I, S> {
    private final BiPredicate<I, I> same;
    private I item;
    private S source;
    private long startMs;
    private boolean edited;

    PreloadSlot(BiPredicate<I, I> same) { this.same = same; }

    void expect(I item) {
        if (this.item != null) throw new IllegalStateException("Previous reservation still active");
        this.item = Objects.requireNonNull(item);
        startMs = C.TIME_UNSET;
        edited = false;
    }

    boolean expected(I candidate) {
        return item != null && candidate != null && same.test(item, candidate);
    }

    boolean setStart(long value) {
        if (item == null || (value < 0 && value != C.TIME_UNSET)) return false;
        edited = true;
        startMs = value;
        return true;
    }

    long start() { return startMs; }
    S source() { return source; }

    boolean queue(I candidate, S owner, long positionMs) {
        if (!expected(candidate) || source != null) return false;
        source = Objects.requireNonNull(owner);
        if (!edited) startMs = positionMs < 0 ? C.TIME_UNSET : positionMs;
        return true;
    }

    S consume(I candidate) {
        if (source == null || !expected(candidate)) return null;
        S result = source;
        reset();
        return result;
    }

    void reset() {
        item = null;
        source = null;
        startMs = C.TIME_UNSET;
        edited = false;
    }
}
