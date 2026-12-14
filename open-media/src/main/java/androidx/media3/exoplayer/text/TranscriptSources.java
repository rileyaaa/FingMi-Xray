package androidx.media3.exoplayer.text;

import java.lang.ref.WeakReference;
import java.util.ArrayList;

/** Bound by source/item identity, never just the title, ID, URI or format. */
final class TranscriptSources<M, T> {
    private final ArrayList<Binding<M, T>> bindings = new ArrayList<>();
    private record Binding<M, T>(WeakReference<Object> source, M declared, M key, T transcript) {}
    private Object preloadLease;
    private M preload;

    void add(Object source, M declared, M key, T transcript) {
        bindings.removeIf(x -> x.source().get() == null || x.source().get() == source);
        bindings.add(new Binding<>(new WeakReference<>(source), declared, key, transcript));
        if (preload != null && declared == preload) preloadLease = source;
    }

    void preload(M item) { preloadLease = null; preload = item; }

    T current(M media) {
        if (media == null) return null;
        T identity = null;
        bindings.removeIf(x -> x.source().get() == null);
        for (var x : bindings) {
            if (media == x.key() || media == x.declared()) {
                if (identity != null && identity != x.transcript()) return null;
                identity = x.transcript();
            }
        }
        return identity;
    }

    void clear() { bindings.clear(); preload(null); }
}
