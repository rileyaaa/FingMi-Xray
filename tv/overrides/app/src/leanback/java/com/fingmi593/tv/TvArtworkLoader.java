package com.fingmi593.tv;

import android.graphics.Bitmap;
import android.net.Uri;
import androidx.annotation.NonNull;
import androidx.media3.common.util.BitmapLoader;
import com.google.common.util.concurrent.Futures;
import com.google.common.util.concurrent.ListenableFuture;
import com.google.common.util.concurrent.MoreExecutors;
import java.io.IOException;
import java.util.Collections;
import java.util.IdentityHashMap;
import java.util.Locale;
import java.util.Set;

/** Service-owned artwork requests. Never borrow a direct route for scoped media. */
public final class TvArtworkLoader implements BitmapLoader, AutoCloseable {
    private final BitmapLoader delegate;
    private final Set<ListenableFuture<Bitmap>> pending = Collections.newSetFromMap(new IdentityHashMap<>());
    private Object source, calls;
    private long revision;
    private boolean blocked, retired, closed;

    public TvArtworkLoader(BitmapLoader delegate) { this.delegate = delegate; }

    /** Called before publishing a new playback source or installing its media item. */
    public synchronized void route(Object source, Object calls) {
        if (closed || (!retired && this.source == source && this.calls == calls)) return;
        this.source = source;
        this.calls = calls;
        blocked = calls != null;
        retired = false;
        cancelPending();
    }

    /** No replacement route has been admitted yet. Keep local icons, never remote work. */
    public synchronized void retire() {
        if (closed) return;
        source = calls = null;
        blocked = retired = true;
        cancelPending();
    }

    private void cancelPending() {
        revision++;
        // Clear first: a cancellation listener can reenter or admit a newer request.
        var previous = pending.toArray(new ListenableFuture<?>[0]);
        pending.clear();
        for (var request : previous) request.cancel(true);
    }

    @Override public synchronized void close() {
        if (closed) return;
        closed = blocked = retired = true;
        source = calls = null;
        cancelPending();
    }

    @Override public boolean supportsMimeType(@NonNull String type) { return delegate.supportsMimeType(type); }
    @Override public ListenableFuture<Bitmap> decodeBitmap(@NonNull byte[] data) { return delegate.decodeBitmap(data); }

    @NonNull @Override public synchronized ListenableFuture<Bitmap> loadBitmap(@NonNull Uri uri) {
        if (closed) return refused();
        if (local(uri)) return delegate.loadBitmap(uri);
        if (blocked) return refused();
        long owner = revision;
        var result = delegate.loadBitmap(uri);
        // A synchronous delegate callback can replace this route before registration.
        if (owner != revision || closed || blocked) { result.cancel(true); return result; }
        pending.add(result);
        result.addListener(() -> { synchronized (this) { pending.remove(result); } }, MoreExecutors.directExecutor());
        return result;
    }

    private static ListenableFuture<Bitmap> refused() {
        return Futures.immediateFailedFuture(new IOException("Remote artwork unavailable for this playback route"));
    }

    private static boolean local(Uri uri) {
        String scheme = uri.getScheme();
        if (scheme == null || scheme.isEmpty()) return true;
        return switch (scheme.toLowerCase(Locale.ROOT)) {
            case "file", "asset", "content", "data", "rawresource", "android.resource" -> true;
            default -> false;
        };
    }
}
