package androidx.media3.common.text;

import java.util.List;
import java.util.Objects;

/** An immutable cue snapshot, shared by the TV transcript, OCR and translation consumers. */
public final class SubtitleContent {
    public enum State { LOADING, PARTIAL, COMPLETE, TRUNCATED, UNSUPPORTED, ERROR }
    public static final SubtitleContent UNSUPPORTED = new SubtitleContent(List.of(), State.UNSUPPORTED);
    public static final SubtitleContent LOADING = new SubtitleContent(List.of(), State.LOADING);

    public final List<Entry> entries;
    public final State state;

    public SubtitleContent(List<Entry> entries, State state) {
        this.entries = List.copyOf(entries);
        this.state = Objects.requireNonNull(state);
    }

    /** Preserve microseconds (including an unset end for partial content) until export. */
    public static final class Entry {
        public final long startTimeUs;
        public final long endTimeUs;
        public final String text;
        public final boolean image;

        public Entry(long startTimeUs, long endTimeUs, String text, boolean image) {
            this.startTimeUs = startTimeUs;
            this.endTimeUs = endTimeUs;
            this.text = Objects.requireNonNull(text);
            this.image = image;
        }
    }
}
