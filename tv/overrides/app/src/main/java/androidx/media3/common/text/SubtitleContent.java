package androidx.media3.common.text;

import androidx.media3.common.C;
import java.util.List;
import java.util.function.IntPredicate;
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

    /** Compatibility bridge to the existing loader; both engines keep the same request owner. */
    @FunctionalInterface
    public interface Loader extends androidx.media3.mpvplayer.MpvSubtitleContentLoader { }

    public int getCurrentTextIndex(long positionUs, String text) {
        if (positionUs < 0 || text == null || text.isBlank()) return C.INDEX_UNSET;
        int result = C.INDEX_UNSET;
        long latest = Long.MIN_VALUE;
        for (int index = 0; index < entries.size(); index++) {
            Entry entry = entries.get(index);
            if (entry.image || !text.equals(entry.text) || entry.startTimeUs < 0 || entry.startTimeUs > positionUs) continue;
            // An open-ended partial cue is current only until the next known cue starts.
            long end = entry.endTimeUs;
            if (end == C.TIME_UNSET)
                for (Entry next : entries) if (next.startTimeUs > entry.startTimeUs && (end == C.TIME_UNSET || next.startTimeUs < end))
                    end = next.startTimeUs;
            if ((end == C.TIME_UNSET || positionUs < end) && entry.startTimeUs >= latest) {
                result = index;
                latest = entry.startTimeUs;
            }
        }
        return result;
    }

    public void visitUpcomingTextIndices(long positionUs, long deadlineUs, IntPredicate visitor) {
        Objects.requireNonNull(visitor);
        if (positionUs < 0 || deadlineUs < positionUs) return;
        // Input order is deliberately retained: callers use original indices for dialogue context.
        for (int index = 0; index < entries.size(); index++) {
            Entry entry = entries.get(index);
            if (!entry.image && !entry.text.isBlank() && entry.startTimeUs > positionUs &&
                    entry.startTimeUs <= deadlineUs && !visitor.test(index)) return;
        }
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
