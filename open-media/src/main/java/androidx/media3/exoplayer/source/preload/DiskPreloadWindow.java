package androidx.media3.exoplayer.source.preload;

/** No timers here: the owning player polls this policy only while attached. */
final class DiskPreloadWindow {
    private final long durationMs;
    private long startMs = -1;
    private long endMs = -1;
    private long backoffUntil;
    private boolean inFlight;

    DiskPreloadWindow(long durationMs) {
        if (durationMs < 1) throw new IllegalArgumentException("Invalid preload duration");
        this.durationMs = durationMs;
    }

    long reserve(long now, long position, long total, boolean eligible, boolean priority) {
        if (!eligible || !priority || now < backoffUntil || position < 0 || position >= total) return 0;
        if (position >= startMs && position < endMs &&
                (inFlight || endMs >= total || position - startMs < durationMs / 2)) return 0;
        long length = Math.min(durationMs, total - position);
        startMs = position;
        endMs = startMs + length;
        inFlight = true;
        return length;
    }

    void complete() { inFlight = false; }

    void reset() {
        startMs = endMs = -1;
        inFlight = false;
        backoffUntil = 0;
    }

    void fail(long now) {
        reset();
        backoffUntil = now + 30_000;
    }
}
