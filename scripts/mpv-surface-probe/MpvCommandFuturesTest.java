package com.fongmi.android.tv.probe;

import com.google.common.util.concurrent.ListenableFuture;
import java.util.ArrayDeque;
import java.util.concurrent.ExecutionException;

public final class MpvCommandFuturesTest {
    private static int checks;
    private static long sequence;

    private static void check(boolean expected) {
        if (!expected) throw new AssertionError("command check " + (checks + 1));
        checks++;
    }

    private static MpvSurfaceProbe.PlaybackStatus state(long media, int phase, long seek, long rejectedSeek,
                                                         long pause, long rejectedPause) {
        return new MpvSurfaceProbe.PlaybackStatus(media, ++sequence, phase, true, false,
                2100, 5000, seek, rejectedSeek, 0, pause, rejectedPause);
    }

    private static void failure(ListenableFuture<?> value) throws Exception {
        check(value.isDone() && !value.isCancelled());
        try {
            value.get();
            throw new AssertionError("expected exceptional completion");
        } catch (ExecutionException e) {
            check(e.getCause() instanceof IllegalStateException);
        }
    }

    public static void main(String[] args) throws Exception {
        ArrayDeque<Runnable> queued = new ArrayDeque<>();
        MpvCommandFutures ops = new MpvCommandFutures(queued::addLast);
        int ready = MpvSurfaceProbe.PlaybackStatus.READY;
        ops.select(7);
        failure(ops.seek(0));
        ListenableFuture<?> a = ops.seek(10);
        ListenableFuture<?> b = ops.seek(11);
        check(!a.isDone() && !b.isDone());
        ops.accept(state(6, ready, 11, 0, 0, 0));
        ops.accept(state(7, ready, 10, 0, 0, 0));
        check(!a.isDone() && !b.isDone());
        queued.removeFirst().run();
        check(a.isCancelled() && !b.isDone());
        ops.accept(state(7, ready, 11, 0, 0, 0));
        check(b.isDone() && !b.isCancelled() && b.get() == null);
        ListenableFuture<?> p = ops.pause(30);
        ListenableFuture<?> next = ops.pause(31);
        ops.accept(state(7, ready, 0, 0, 30, 0));
        check(!p.isDone() && !next.isDone());
        queued.removeFirst().run();
        check(p.isCancelled());
        ops.accept(state(7, ready, 0, 0, 0, 31));
        failure(next);
        ListenableFuture<?> o = ops.seek(12);
        ListenableFuture<?> x = ops.pause(32);
        ops.select(8);
        check(!o.isDone() && !x.isDone());
        ops.accept(state(7, ready, 12, 0, 32, 0));
        check(!o.isDone() && !x.isDone());
        while (!queued.isEmpty()) queued.removeFirst().run();
        check(o.isCancelled() && x.isCancelled());
        MpvSurfaceProbe.PlaybackStatus outdated = state(8, MpvSurfaceProbe.PlaybackStatus.ERROR, 0, 0, 0, 0);
        ops.accept(state(8, ready, 0, 0, 0, 0));
        ListenableFuture<?> m = ops.seek(13);
        ListenableFuture<?> n = ops.pause(33);
        ops.accept(outdated); // Older failure from the same media is not current.
        check(!m.isDone() && !n.isDone());
        ops.accept(state(8, MpvSurfaceProbe.PlaybackStatus.ERROR, 0, 0, 0, 0));
        failure(m);
        failure(n);
        ListenableFuture<?> last = ops.seek(14);
        ops.close();
        ops.accept(state(8, ready, 14, 0, 0, 0));
        check(!last.isDone());
        while (!queued.isEmpty()) queued.removeFirst().run();
        check(last.isCancelled());
        failure(ops.pause(34));
        check(queued.isEmpty());
        System.out.println("PASS: " + checks + " stock Guava command-future assertions (stale, replacement, close, reject)");
    }
}
