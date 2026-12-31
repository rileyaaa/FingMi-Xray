package androidx.media3.common.util;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;

/** Retain only unresolved preferences of one player/item. Identity matters, even for equal URIs. */
final class TrackRestoreQueue<T> {
    private final LinkedHashMap<Long,T> waiting = new LinkedHashMap<>();
    private final Object player, item;

    TrackRestoreQueue(Object player, Object item) {
        this.player = player;
        this.item = item;
    }

    boolean owns(Object source, Object current) {
        return player != null && item != null && player == source && item == current;
    }

    private static long key(int type, boolean secondary) { return ((long) type << 1) | (secondary ? 1 : 0); }
    void put(int type, boolean secondary, T selection) { waiting.put(key(type, secondary), selection); }
    void cancel(int type, boolean secondary) { waiting.remove(key(type, secondary)); }
    List<T> snapshot() { return new ArrayList<>(waiting.values()); }
    boolean isEmpty() { return waiting.isEmpty(); }
}
