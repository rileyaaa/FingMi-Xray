package androidx.media3.common.util;

import java.util.ArrayList;
import java.util.List;

/** Stable media IDs, or a one-based row number for sources with no such ID. */
final class TrackRing<T> {
    private final ArrayList<T> entries = new ArrayList<>();
    private final ArrayList<String> ids = new ArrayList<>();
    private T selected;

    void add(String id, T value, boolean active) {
        entries.add(value);
        ids.add(id);
        if (active && value != null && selected == null) selected = value;
    }

    T select(String id) {
        if (id == null || id.isBlank()) return null;
        int row = ids.indexOf(id);
        if (row >= 0) return ids.lastIndexOf(id) == row ? entries.get(row) : null;
        try {
            int ordinal = Integer.parseInt(id);
            if (ordinal > 0 && ordinal <= entries.size() && Integer.toString(ordinal).equals(id))
                return entries.get(ordinal - 1);
        } catch (NumberFormatException ignored) {
            // An unrecognized literal ID is not a request for another track.
        }
        return null;
    }

    /** Empty list: no eligible operation. Singleton null: explicit disabled state. */
    List<T> cycle(List<String> order, boolean forward, boolean includeDisabled) {
        ArrayList<T> choices = new ArrayList<>();
        if (order == null) {
            for (T entry : entries) if (entry != null) choices.add(entry);
        } else {
            for (String key : order) {
                T found = select(key);
                if (found != null && !choices.contains(found)) choices.add(found);
            }
        }
        if (choices.isEmpty()) return List.of();
        if (includeDisabled) choices.add(null);
        int pos = choices.indexOf(selected);
        if (pos == -1) pos = forward ? choices.size() - 1 : 0;
        int next = (pos + choices.size() + (forward ? 1 : -1)) % choices.size();
        return java.util.Collections.singletonList(choices.get(next));
    }
}
