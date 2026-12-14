package com.fingmi593.tv;

import java.lang.ref.WeakReference;
import java.util.concurrent.atomic.AtomicReference;

/** Linux lifecycle checks with the real JNI, FFmpeg VM registry and libmpv. Not a display test. */
public final class OpenSessionHostCheck {
    private static void check(boolean ok) {
        if (!ok) throw new AssertionError();
    }
    private static void denied(Runnable action) {
        try {
            action.run();
            throw new AssertionError("Operation should have failed");
        } catch (IllegalStateException expected) { }
    }
    private static WeakReference<Object> cycle() throws Exception {
        Object output = new Object();
        var retained = new WeakReference<>(output);
        try (var session = MpvOpenSession.open(output)) {
            output = null;
            System.gc();
            check(retained.get() != null);
            var before = session.player();
            check(before.readyEntry(1) == 0 && before.pollOwnedEvent(0) >= 0);
            var failure = new AtomicReference<Throwable>();
            var wrong = new Thread(() -> {
                try {
                    denied(session::close);
                    denied(session::player);
                } catch (Throwable problem) { failure.set(problem); }
            });
            wrong.start();
            wrong.join();
            check(failure.get() == null && session.player() == before);
            try (var second = MpvOpenSession.open(new Object())) {
                check(second.player() != before);
                session.close();
                session.close();
                denied(session::player);
                check(before.pollOwnedEvent(0) < 0);
                check(second.player().pollOwnedEvent(0) >= 0);
            }
        }
        return retained;
    }

    public static void main(String[] args) throws Exception {
        for (int i = 0; i < 6; ++i) {
            var ref = cycle();
            for (int attempt = 0; attempt < 20 && ref.get() != null; ++attempt) {
                System.gc();
                Thread.sleep(10);
            }
            check(ref.get() == null);
        }
        System.out.println("OPEN_MPV_LIFETIME 12 real handles, 6/6 pairs, worker/close/global refs (Linux only)");
    }
}
