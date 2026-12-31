package androidx.media3.exoplayer.trackselection;

import java.util.List;
import java.util.Objects;
import java.util.function.Predicate;

/** Primary and secondary must never show the same track. A sole manual choice is promoted. */
final class CaptionChoice<T> {
    final T primary, secondary;

    CaptionChoice(T current, T requested, List<T> allowed, Predicate<T> automatic) {
        T main = current;
        T other = null;
        if (requested != null) {
            if (allowed.contains(requested)) {
                if (main == null) main = requested;
                else if (!main.equals(requested)) other = requested;
            }
        } else if (main != null && automatic != null) {
            for (T candidate : allowed) {
                if (!Objects.equals(main, candidate) && automatic.test(candidate)) {
                    other = candidate;
                    break;
                }
            }
        }
        primary = main;
        secondary = other;
    }
}
