package androidx.media3.ui;

/** One gesture belongs to one playback binding. Web progress has a different owner. */
final class TvSeekWindow {
    private Object owner;
    private Object start;
    private long duration;
    private boolean canSeek;

    void bind(Object next) {
        if (owner == next) return;
        owner = next;
        start = null;
        duration = 0;
        canSeek = false;
    }

    void update(long totalMs, boolean seekable) {
        duration = Math.max(0L, totalMs);
        canSeek = owner != null && seekable && duration > 0;
        if (!canSeek) start = null;
    }

    boolean enabled() { return canSeek; }
    boolean scrubbing() { return start != null; }
    long duration() { return duration; }

    long progress(long ms) {
        return Math.max(0L, duration > 0 ? Math.min(ms, duration) : ms);
    }

    long buffer(long ms, long positionMs) {
        return progress(Math.max(ms, positionMs));
    }

    void begin() {
        start = canSeek ? owner : null;
    }

    void interrupt() {
        start = null;
    }

    long end(long ms, boolean cancelled) {
        boolean valid = !cancelled && start != null && start == owner && canSeek;
        start = null;
        return valid ? progress(ms) : -1;
    }
}
