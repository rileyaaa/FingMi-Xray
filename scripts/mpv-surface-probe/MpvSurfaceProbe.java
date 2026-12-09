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
    private long nextSeek = 1L << 48;
    private long nextPause = 1L << 62;
    private long nextTrack = 1L << 60;
    private Binding firstFrameListener;
    private ClockBinding stateListener;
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

    /** Attach a native-owned reference and return that particular window's physical retirement. */
    public synchronized SurfaceUse replaceTracked(Surface surface) {
        requireOpen();
        if (surface == null) throw new NullPointerException("tracked surface");
        if (generation == (Long.MAX_VALUE >>> 4)) throw new IllegalStateException("surface generation exhausted");
        final long next = generation + 1;
        final NativeRetirement ticket = new NativeRetirement();
        // Allocate Java ownership before telling native to borrow the Surface.
        final SurfaceUse use = new SurfaceUse(next, new MpvRetirementCompletion(ticket));
        ticket.token = nReplaceTracked(handle, surface, next);
        if (ticket.token == 0) throw new IllegalStateException("tracked surface was not queued");
        generation = next;
        return use;
    }

    private static final class NativeRetirement implements Runnable {
        volatile long token;
        @Override public void run() { nWaitAndDropRetirement(token); }
    }

    public static final class SurfaceUse {
        public final long generation;
        private final MpvRetirementCompletion retirement;

        private SurfaceUse(long generation, MpvRetirementCompletion retirement) {
            this.generation = generation;
            this.retirement = retirement;
        }

        /** Call only after replacing/detaching this surface. Never holds the probe lifetime lock. */
        public void awaitRetired() { retirement.await(); }

        /** Runs only after physical retirement, never merely because cancellation was requested. */
        public void whenRetired(Runnable action) { retirement.afterRetired(RELEASES, action); }
    }

    /** Local synthetic-media entry point; no URI, network fixture or session secret. */
    public void loadFixture(File file) throws IOException { loadFixtureSession(file); }

    public long loadFixtureSession(File file) throws IOException {
        final File path = file.getCanonicalFile();
        if (!path.isFile() || !path.canRead() || !path.getName().endsWith(".mkv"))
            throw new IllegalArgumentException("Readable local Matroska fixture required");
        synchronized (this) {
            requireOpen();
            if (mediaGeneration == (1L << 48) - 1) throw new IllegalStateException("media generation exhausted");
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

    public synchronized long setFixturePaused(boolean paused) {
        requireOpen();
        if (nextPause == Long.MAX_VALUE || mediaGeneration == 0) return 0;
        final long token = nextPause++;
        return nPausePlayback(handle, mediaGeneration, token, paused) ? token : 0;
    }

    /** Returns the exact local seek receipt ID, or zero if it could not be queued. */
    public synchronized long seekFixture(long positionMs) {
        requireOpen();
        if (nextSeek == (1L << 59) || mediaGeneration == 0 || positionMs < 0) return 0;
        final long token = nextSeek++;
        return nSeekPlayback(handle, mediaGeneration, token, positionMs) ? token : 0;
    }

    /** Only an already resolved, active experimental fixture can grant a reader. */
    public synchronized MpvPcmReader openFixturePcmReader() {
        return handle == 0 || mediaGeneration == 0 ? null :
                MpvPcmReader.open(nOpenPcmReader(handle, mediaGeneration));
    }

    synchronized MpvTrackSnapshot trackSnapshot() {
        if (handle == 0 || mediaGeneration == 0) return null;
        final MpvTrackSnapshot s = MpvTrackSnapshot.decode(nTrackSnapshot(handle));
        return s != null && s.media == mediaGeneration ? s : null;
    }

    synchronized boolean selectFixtureTrack(long media, int type, int id) {
        return handle != 0 && media != 0 && media == mediaGeneration && nextTrack < (1L << 61) &&
                nSelectTrack(handle, media, nextTrack++, type, id);
    }

    public interface PlaybackStateListener {
        void onPlaybackState(PlaybackStatus status);
    }

    public synchronized void setPlaybackStateListener(Handler handler, PlaybackStateListener listener) {
        requireOpen();
        if ((handler == null) != (listener == null)) throw new IllegalArgumentException("handler and listener must match");
        stateListener = listener == null ? null : new ClockBinding(handler, listener);
    }

    private synchronized void onNativeStateChanged(long media, long sequence) {
        final ClockBinding target = stateListener;
        if (target == null || handle == 0 || media == 0 || media != mediaGeneration) return;
        target.handler.post(() -> deliverClock(target, media, sequence));
    }

    private void deliverClock(ClockBinding target, long media, long sequence) {
        final PlaybackStatus latest;
        synchronized (this) {
            if (stateListener != target || media != mediaGeneration) return;
            latest = playbackSnapshot();
            if (latest == null || latest.sequence < sequence ||
                    (target.media == media && target.sequence >= latest.sequence)) return;
            target.media = media;
            target.sequence = latest.sequence;
        }
        target.listener.onPlaybackState(latest);
    }

    private static final class ClockBinding {
        final Handler handler;
        final PlaybackStateListener listener;
        long media, sequence;
        ClockBinding(Handler handler, PlaybackStateListener listener) {
            this.handler = handler;
            this.listener = listener;
        }
    }

    /** Native observed positions; no fabricated wall-clock progression or callbacks are installed. */
    public synchronized PlaybackStatus playbackSnapshot() {
        if (handle == 0 || mediaGeneration == 0) return null;
        long[] raw = nPlaybackSnapshot(handle);
        if (raw == null || raw.length != 12 || raw[0] != mediaGeneration) return null;
        return new PlaybackStatus(raw[0], raw[1], (int)raw[2], (raw[3] & 1) != 0,
                (raw[3] & 2) != 0, raw[4], raw[5], raw[6], raw[7], (int)raw[8], raw[9], raw[10], (int)raw[11]);
    }

    public static final class PlaybackStatus {
        public static final int IDLE = 0, BUFFERING = 1, READY = 2, ENDED = 3, ERROR = 4;
        public final long media, sequence, positionMs, durationMs, completedSeek, rejectedSeek;
        public final long completedPause, rejectedPause;
        public final int phase, error;
        final int pcmTail;
        public final boolean paused, pausedForCache;
        PlaybackStatus(long media, long sequence, int phase, boolean paused, boolean pausedForCache,
                       long positionMs, long durationMs, long completedSeek, long rejectedSeek, int error,
                       long completedPause, long rejectedPause) {
            this(media, sequence, phase, paused, pausedForCache, positionMs, durationMs,
                    completedSeek, rejectedSeek, error, completedPause, rejectedPause, 0);
        }
        PlaybackStatus(long media, long sequence, int phase, boolean paused, boolean pausedForCache,
                       long positionMs, long durationMs, long completedSeek, long rejectedSeek, int error,
                       long completedPause, long rejectedPause, int pcmTail) {
            this.media = media;
            this.sequence = sequence;
            this.phase = phase;
            this.paused = paused;
            this.pausedForCache = pausedForCache;
            this.positionMs = positionMs;
            this.durationMs = durationMs;
            this.completedSeek = completedSeek;
            this.rejectedSeek = rejectedSeek;
            this.error = error;
            this.completedPause = completedPause;
            this.rejectedPause = rejectedPause;
            this.pcmTail = pcmTail;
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
        stateListener = null;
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
    private static native long nReplaceTracked(long handle, Surface surface, long generation);
    private static native void nWaitAndDropRetirement(long token);
    private static native boolean nLoad(long handle, String path, long mediaGeneration);
    private static native boolean nPausePlayback(long handle, long media, long id, boolean pause);
    private static native boolean nSeekPlayback(long handle, long media, long id, long positionMs);
    private static native long[] nPlaybackSnapshot(long handle);
    private static native byte[] nTrackSnapshot(long handle);
    private static native long nOpenPcmReader(long handle, long media);
    private static native boolean nSelectTrack(long handle, long media, long receipt, int type, int id);
    private static native long nSnapshot(long handle);
    private static native void nRequestClose(long handle);
    private static native void nDispose(long handle);
}
