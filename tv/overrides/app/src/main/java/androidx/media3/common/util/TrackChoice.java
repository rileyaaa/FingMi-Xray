package androidx.media3.common.util;

import java.util.Locale;

/**
 * Resolve one saved track from an ordered set of the same track type. Exact
 * signatures outrank a later item with the same UI label. An ordinal is a
 * tie-breaker, never permission to replace a missing language or named track.
 */
final class TrackChoice<T> {
    private final int ordinal;
    private final String label, language, mime;
    private T winner;
    private int best = -1;
    private boolean ambiguous;

    TrackChoice(int ordinal, String label, String language, String mime) {
        this.ordinal = ordinal;
        this.label = key(label);
        this.language = language(language);
        this.mime = key(mime);
    }

    private static String key(String value) {
        return value == null ? "" : value.trim().toLowerCase(Locale.ROOT);
    }

    private static String language(String value) {
        String tag = key(value).replace('_', '-');
        return tag.equals("und") ? "" : tag;
    }

    void offer(int position, String title, String lang, String contentType, boolean exact, T candidate) {
        int rank;
        if (exact) rank = 8;
        else {
            if (!language.isEmpty() && !language.equals(language(lang))) return;
            if (!label.isEmpty() && !label.equals(key(title))) return;
            boolean format = !mime.isEmpty() && mime.equals(key(contentType));
            if (label.isEmpty() && language.isEmpty()) {
                // A saved unknown-language entry with no label must at least keep
                // its slot and, if present, its codec. Don't adopt a new track.
                if (ordinal < 0 || ordinal != position || !mime.isEmpty() && !format) return;
                rank = 0;
            } else rank = format ? 4 : 2;
        }
        if (position == ordinal) rank++;
        if (rank < best) return;
        if (rank == best) { ambiguous = true; return; }
        best = rank;
        winner = candidate;
        ambiguous = false;
    }

    T result() { return ambiguous ? null : winner; }
}
