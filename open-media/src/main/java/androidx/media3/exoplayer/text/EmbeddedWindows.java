package androidx.media3.exoplayer.text;

import java.io.IOException;

/** A bitmap display set with unspecified duration ends at the next set or container end. */
final class EmbeddedWindows<T> {
    interface Sink<T> { void emit(T data, long startUs, long endUs) throws IOException; }

    private final Sink<T> target;
    private long startUs = -1;
    private T pending;

    EmbeddedWindows(Sink<T> target) {
        this.target = target;
    }

    void accept(T data, long timeUs, long durationUs) throws IOException {
        if (timeUs < 0 || timeUs < startUs) throw new IOException("Invalid display time");
        finish(timeUs);
        startUs = timeUs;
        if (data == null) return;
        if (durationUs > 0) {
            if (durationUs > Long.MAX_VALUE - timeUs) throw new IOException("Display duration overflow");
            target.emit(data, timeUs, timeUs + durationUs);
        } else pending = data;
    }

    void finish(long endUs) throws IOException {
        if (pending != null && endUs <= startUs) throw new IOException("Missing display set end time");
        T row = pending;
        pending = null;
        if (row != null) target.emit(row, startUs, endUs);
    }
}
