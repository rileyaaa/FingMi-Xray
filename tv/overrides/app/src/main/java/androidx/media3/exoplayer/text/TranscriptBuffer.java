package androidx.media3.exoplayer.text;

import androidx.media3.common.text.SubtitleContent;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashSet;

/** Partial parser history for the TV's playback-content dialog, never a whole-file receipt. */
final class TranscriptBuffer {
    private static final int MAX_ROWS = 20_000;
    private static final int MAX_CHARS = 2 * 1024 * 1024;
    private record Row(long start, long end, String text, boolean bitmap) {}
    private final ArrayList<SubtitleContent.Entry> entries = new ArrayList<>();
    private final HashSet<Row> seen = new HashSet<>();
    static final class Budget {
        private int rows;
        private int chars;

        synchronized boolean reserve(int size) {
            if (rows == MAX_ROWS || size > MAX_CHARS - chars) return false;
            rows++;
            chars += size;
            return true;
        }
    }

    private final Budget budget;
    TranscriptBuffer(Budget budget) { this.budget = budget; }
    private boolean truncated;
    private SubtitleContent cached;

    synchronized void add(long start, long end, CharSequence value, boolean image) {
        if (truncated || start < 0 || end <= start || (!image && value == null)) return;
        if (value != null && value.length() > MAX_CHARS) {
            truncated = true;
            cached = null;
            return;
        }
        String text = value == null ? "" : value.toString();
        if (!image && text.isBlank()) return;
        Row row = new Row(start, end, text, image);
        // A seek/reparse may replay exactly the same event. Preserve equal starts with
        // distinct layers, and repeated text at different positions.
        if (seen.contains(row)) return;
        if (!budget.reserve(text.length())) {
            truncated = true;
            cached = null;
            return;
        }
        seen.add(row);
        entries.add(new SubtitleContent.Entry(start, end, text, image));
        cached = null;
    }

    synchronized SubtitleContent snapshot() {
        if (cached != null) return cached;
        entries.sort(Comparator.comparingLong(entry -> entry.startTimeUs));
        cached = new SubtitleContent(entries,
                truncated ? SubtitleContent.State.TRUNCATED : SubtitleContent.State.PARTIAL);
        return cached;
    }
}
