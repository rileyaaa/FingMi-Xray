package com.fongmi.android.tv.probe;

import android.os.Handler;
import android.view.Surface;
import java.io.File;
import java.io.IOException;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.RejectedExecutionException;

/** Independent native probe. No Activity, setting or background service uses it. */
public final class MpvSurfaceProbe implements AutoCloseable {
    public static final int DETACHED = 0, PENDING = 1, BOUND = 2, ERROR = 3, CLOSED = 4;
    private static final ExecutorService RELEASES = Executors.newCachedThreadPool(task -> {
        Thread thread = new Thread(task, "fingmi593-mpv-probe-release");
        thread.setDaemon(true);
        return thread;
    });

    static { System.loadLibrary("fingmi593-mpv-probe"); }
    private long handle;
    private long generation;
    private long mediaGeneration;
    private Binding firstFrameListener;
    private CompletableFuture<Void> completion;

    public MpvSurfaceProbe() {
        handle = nCreate(this);
        if (handle == 0) throw new IllegalStateException("mpv probe cannot start");
    }

    /** Queue a borrowed Surface, or null to detach. A worker owns a separate native reference. */
    public synchronized long replace(Surface surface) {
        requireOpen();
        if (generation == (Long.MAX_VALUE >>> 4)) throw new IllegalStateException("surface generation exhausted");
        final long next = generation + 1;
        if (!nReplace(handle, surface, next)) throw new IllegalStateException("surface was not queued");
        generation = next;
        return next;
    }

    /** Local synthetic-media entry point; no URI, network fixture or session secret. */
    public void loadFixture(File file) throws IOException { loadFixtureSession(file); }

    public long loadFixtureSession(File file) throws IOException {
        final File path = file.getCanonicalFile();
        if (!path.isFile() || !path.canRead() || !path.getName().endsWith(".mkv"))
            throw new IllegalArgumentException("Readable local Matroska fixture required");
        synchronized (this) {
            requireOpen();
            if (mediaGeneration == Long.MAX_VALUE) throw new IllegalStateException("media generation exhausted");
            final long next = mediaGeneration + 1;
            if (!nLoad(handle, path.getPath(), next)) throw new IllegalStateException("fixture was not queued");
            mediaGeneration = next;
            return next;
        }
    }

    public interface FirstFrameListener {
        void onFirstFrame(long surfaceGeneration, long mediaGeneration);
    }

    /** App owner installs one listener; posting does not run it on a native render thread. */
    public synchronized void setFirstFrameListener(Handler handler, FirstFrameListener listener) {
        requireOpen();
        if ((handler == null) != (listener == null)) throw new IllegalArgumentException("handler and listener must match");
        firstFrameListener = listener == null ? null : new Binding(handler, listener);
    }

    private synchronized void onNativeFirstFrame(long surface, long media) {
        final Binding target = firstFrameListener;
        if (target == null || !isFirstFrameCurrent(surface, media)) return;
        target.handler.post(() -> deliver(target, surface, media));
    }

    private void deliver(Binding target, long surface, long media) {
        synchronized (this) {
            if (firstFrameListener != target || !isFirstFrameCurrent(surface, media)) return;
        }
        // The app validates the same tokens a final time on its application looper.
        // Do not run arbitrary client code while holding the native lifetime lock.
        target.listener.onFirstFrame(surface, media);
    }

    private boolean isFirstFrameCurrent(long surface, long media) {
        return handle != 0 && generation == surface && mediaGeneration == media;
    }

    private static final class Binding {
        final Handler handler;
        final FirstFrameListener listener;
        Binding(Handler handler, FirstFrameListener listener) {
            this.handler = handler;
            this.listener = listener;
        }
    }

    public synchronized Status snapshot() {
        final long value = handle == 0 ? (generation << 4) | CLOSED : nSnapshot(handle);
        return new Status(value >>> 4, (int) (value & 15));
    }

    @Override public void close() { closeAsync(); }

    /** Logical closure is immediate; the future completes only after native teardown. */
    public synchronized CompletableFuture<Void> closeAsync() {
        if (completion != null) return completion.thenApply(unused -> null);
        final long retired = handle;
        handle = 0;
        firstFrameListener = null;
        nRequestClose(retired);
        final CompletableFuture<Void> released = new CompletableFuture<>();
        completion = released;
        final Runnable dispose = () -> {
            try {
                nDispose(retired);
                released.complete(null);
            } catch (Throwable error) {
                released.completeExceptionally(error);
            }
        };
        try {
            RELEASES.execute(dispose);
        } catch (RejectedExecutionException executorUnavailable) {
            // Do not lose the native handle if an executor rejects its finalizer.
            dispose.run();
        }
        return released.thenApply(unused -> null);
    }

    private void requireOpen() {
        if (handle == 0) throw new IllegalStateException("mpv probe is closed");
    }

    public static final class Status {
        public final long generation;
        public final int state;
        private Status(long generation, int state) {
            this.generation = generation;
            this.state = state;
        }
    }

    private static native long nCreate(MpvSurfaceProbe target);
    private static native boolean nReplace(long handle, Surface surface, long generation);
    private static native boolean nLoad(long handle, String path, long mediaGeneration);
    private static native long nSnapshot(long handle);
    private static native void nRequestClose(long handle);
    private static native void nDispose(long handle);
}
