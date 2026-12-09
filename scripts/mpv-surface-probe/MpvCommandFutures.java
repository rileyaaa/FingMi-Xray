package com.fongmi.android.tv.probe;

import com.google.common.util.concurrent.Futures;
import com.google.common.util.concurrent.ListenableFuture;
import com.google.common.util.concurrent.SettableFuture;
import java.util.concurrent.Executor;

/** Commands owned by a single Media3 application looper. */
final class MpvCommandFutures {
    // This is a Handler.post-like executor, not directExecutor: handleSeek is
    // called before SimpleBasePlayer registers its new pending operation.
    private final Executor deferred;
    private Pending seek, pause;
    private long media, sequence;
    private boolean closed;

    MpvCommandFutures(Executor deferred) { this.deferred = deferred; }

    void select(long generation) {
        if (closed || generation == media) return;
        cancelOutstanding();
        media = generation;
        sequence = -1;
    }

    ListenableFuture<?> seek(long nativeReceipt) {
        if (closed || media == 0 || nativeReceipt == 0)
            return Futures.immediateFailedFuture(new IllegalStateException("seek was not queued"));
        if (seek != null) cancelLater(seek);
        seek = new Pending(nativeReceipt);
        return seek.future;
    }

    ListenableFuture<?> pause(long nativeReceipt) {
        if (closed || media == 0 || nativeReceipt == 0)
            return Futures.immediateFailedFuture(new IllegalStateException("play state was not queued"));
        if (pause != null) cancelLater(pause);
        pause = new Pending(nativeReceipt);
        return pause.future;
    }

    void accept(MpvSurfaceProbe.PlaybackStatus state) {
        if (closed || state == null || state.media != media || state.sequence <= sequence) return;
        sequence = state.sequence;
        final Pending seeking = seek;
        if (seeking != null) {
            if (seeking.id == state.completedSeek) {
                seek = null;
                seeking.future.set(null);
            } else if (seeking.id == state.rejectedSeek || terminal(state.phase)) {
                seek = null;
                seeking.future.setException(new IllegalStateException("native seek did not complete"));
            }
        }
        // A listener may reopen, release or consume a newer state synchronously.
        if (closed || state.media != media || sequence != state.sequence) return;
        final Pending pausing = pause;
        if (pausing != null) {
            if (pausing.id == state.completedPause) {
                pause = null;
                pausing.future.set(null);
            } else if (pausing.id == state.rejectedPause || terminal(state.phase)) {
                pause = null;
                pausing.future.setException(new IllegalStateException("native play state did not complete"));
            }
        }
    }

    private static boolean terminal(int state) {
        return state == MpvSurfaceProbe.PlaybackStatus.ERROR || state == MpvSurfaceProbe.PlaybackStatus.IDLE ||
                state == MpvSurfaceProbe.PlaybackStatus.ENDED;
    }

    void close() {
        if (closed) return;
        closed = true;
        cancelOutstanding();
    }

    private void cancelOutstanding() {
        final Pending oldSeek = seek;
        final Pending oldPause = pause;
        seek = null;
        pause = null;
        if (oldSeek != null) cancelLater(oldSeek);
        if (oldPause != null) cancelLater(oldPause);
    }

    private void cancelLater(Pending old) { deferred.execute(() -> old.future.cancel(false)); }

    private static final class Pending {
        final long id;
        final SettableFuture<Void> future = SettableFuture.create();
        Pending(long id) { this.id = id; }
    }
}
