package androidx.media3.common;

/** Absolute channel time is distinct from the relative position of one catch-up stream. */
final class CatchUpWindow {
    private long start, end, origin = -1, lastPosition;
    private boolean restarting;

    void update(long first, long last) {
        start = Math.max(0, first);
        end = Math.max(start, last);
    }

    long start() { return start; }
    long duration() { return end - start; }
    boolean replaying() { return origin >= 0; }

    long target(long relative) {
        return relative == C.TIME_UNSET || relative == C.TIME_END_OF_SOURCE ? end
                : start + Math.min(duration(), Math.max(0, relative));
    }

    void resolved(long timestamp) {
        // Do not clamp a slow reply to a newer window: the playable stream
        // started at the original absolute timestamp, not at the new edge.
        origin = Math.max(0, timestamp);
        lastPosition = 0;
        restarting = true;
    }

    void restart() { restarting = replaying(); }

    long position(long streamPosition, long liveOffset, boolean ready) {
        if (!replaying()) return duration() - Math.min(duration(), Math.max(0, liveOffset));
        if (ready) restarting = false;
        if (!restarting && streamPosition >= 0) lastPosition = streamPosition;
        long absolute = origin + Math.min(lastPosition, Long.MAX_VALUE - origin);
        return absolute < start ? 0 : Math.min(duration(), absolute - start);
    }

    long buffered(long position, long amount) {
        return position + Math.min(duration() - position, Math.max(0, amount));
    }

    void clear() {
        start = end = lastPosition = 0;
        origin = -1;
        restarting = false;
    }
}
