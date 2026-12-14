package androidx.media3.exoplayer.trackselection;

import java.util.Objects;
import java.util.function.BiPredicate;
import java.util.function.Function;

/**
 * A speculative source may be retired, replaced or edited during the caller's
 * lookup. Publishing the same function a second time is still a new request.
 */
final class AudioPreloadSlot<K, I, T> {
    private final BiPredicate<K, K> equivalent;
    private K key;
    private Function<I, T> select;
    private long epoch;

    AudioPreloadSlot(BiPredicate<K, K> equivalent) {
        this.equivalent = Objects.requireNonNull(equivalent);
    }

    synchronized void set(K owner, Function<I, T> value) {
        key = Objects.requireNonNull(owner);
        select = value;
        epoch++;
    }

    synchronized boolean update(K owner, Function<I, T> value) {
        if (!owns(owner)) return false;
        set(owner, value);
        return true;
    }

    synchronized boolean clearIfCurrent(K owner) {
        if (!owns(owner)) return false;
        clear();
        return true;
    }

    synchronized void clear() {
        key = null;
        select = null;
        epoch++;
    }

    private boolean owns(K owner) {
        return key != null && owner != null && (owner == key || equivalent.test(key, owner));
    }

    T resolve(K owner, I input) {
        Function<I, T> read;
        long version;
        synchronized (this) {
            if (!owns(owner) || select == null) return null;
            read = select;
            version = epoch;
        }
        T result = read.apply(input);
        synchronized (this) {
            return epoch == version && owns(owner) ? result : null;
        }
    }
}
