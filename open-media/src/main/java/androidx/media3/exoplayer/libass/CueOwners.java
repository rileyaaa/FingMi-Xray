package androidx.media3.exoplayer.libass;

import java.util.ArrayList;
import java.util.Objects;
import java.util.function.Consumer;

/** Media, primary selection and secondary selection can change independently.
 * Never label the last frame of the previous track as a new OCR/translation input. */
final class CueOwners<K, C> {
    private record Tap<K, C>(K key, Consumer<C> listener) {}
    private final ArrayList<Tap<K, C>> listeners = new ArrayList<>();
    private final C empty;
    private K primary, secondary;
    private C first, second;

    CueOwners(C empty) { this.empty = first = second = empty; }

    void change(K a, K b) {
        if (!Objects.equals(primary, a)) first = empty;
        if (!Objects.equals(secondary, b)) second = empty;
        primary = a;
        secondary = b;
        for (var tap : new ArrayList<>(listeners))
            if (listeners.contains(tap)) tap.listener.accept(current(tap.key));
    }

    C second() { return second; }

    private C current(K key) {
        return key.equals(primary) ? first : key.equals(secondary) ? second : empty;
    }

    void update(boolean other, C value) {
        K key = other ? secondary : primary;
        if (key == null) return;
        if (other) second = value; else first = value;
        for (var tap : new ArrayList<>(listeners))
            if (tap.key.equals(key) && listeners.contains(tap)) tap.listener.accept(value);
    }

    Runnable subscribe(K key, Consumer<C> output) {
        var tap = new Tap<>(Objects.requireNonNull(key), output);
        listeners.add(tap);
        try { output.accept(current(key)); }
        catch (RuntimeException e) { listeners.remove(tap); throw e; }
        return () -> listeners.remove(tap);
    }

    void clear() {
        first = second = empty;
        change(null, null);
        listeners.clear();
    }
}
