package androidx.media3.exoplayer.text;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.List;
import java.util.Objects;
import java.util.function.Consumer;
import java.util.function.Function;

/** App-looper serialisation. A superseded load is never attributed to its replacement. */
final class PublicationQueue<I, O> {
    record Request<I, O>(I input, boolean select, Consumer<O> callback) {}
    private final ArrayDeque<Request<I, O>> queue = new ArrayDeque<>();

    Request<I, O> current() { return queue.peekFirst(); }

    boolean add(I input, boolean select, Consumer<O> callback) {
        if (queue.size() >= 16) return false;
        queue.addLast(new Request<>(input, select, callback));
        return true;
    }

    boolean complete(Request<I, O> operation, O output) {
        if (operation == null || operation != current()) return false;
        queue.removeFirst();
        operation.callback.accept(output);
        return true;
    }

    void cancel(boolean selectingOnly) {
        var victims = new ArrayList<Request<I, O>>();
        for (var iterator = queue.iterator(); iterator.hasNext();) {
            var request = iterator.next();
            if (!selectingOnly || request.select) {
                victims.add(request);
                iterator.remove();
            }
        }
        // A manual selection was superseded, not an error to show the viewer.
        // Translations must release their queued file lease even on abandonment.
        for (var request : victims) if (!request.select) request.callback.accept(null);
    }

    /** Replace only an unambiguous manually reattached sidecar. Never swap the
     * generated document behind a previously published translation ID. */
    static <T> List<T> merge(List<T> before, T incoming, boolean manual,
            Function<T, String> key, Function<T, ?> location) {
        String id = key.apply(incoming);
        if (id == null || id.isBlank()) return null;
        var next = new ArrayList<>(before);
        int found = -1;
        for (int i = 0; i < before.size(); i++) {
            T old = before.get(i);
            if (!id.equals(key.apply(old))) continue;
            if (found >= 0 || !Objects.equals(location.apply(old), location.apply(incoming))) return null;
            if (!manual && !old.equals(incoming)) return null;
            found = i;
        }
        if (found < 0) next.add(incoming);
        else next.set(found, incoming);
        return List.copyOf(next);
    }
}
