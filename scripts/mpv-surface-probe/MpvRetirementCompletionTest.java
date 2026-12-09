package com.fongmi.android.tv.probe;

import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.RejectedExecutionException;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;
import java.util.concurrent.atomic.AtomicInteger;

public final class MpvRetirementCompletionTest {
    private static void waitFor(CountDownLatch latch) {
        try {
            if (!latch.await(2, TimeUnit.SECONDS)) throw new AssertionError("retirement stalled");
        } catch (InterruptedException e) {
            throw new AssertionError(e);
        }
    }

    public static void main(String[] args) throws Exception {
        final ExecutorService executor = Executors.newFixedThreadPool(3);
        try {
            for (int i = 0; i < 100; i++) {
                final CountDownLatch started = new CountDownLatch(1);
                final CountDownLatch physical = new CountDownLatch(1);
                final CountDownLatch textureReleased = new CountDownLatch(1);
                final CountDownLatch holderWaiting = new CountDownLatch(1);
                final AtomicInteger nativeWaits = new AtomicInteger();
                final MpvRetirementCompletion p = new MpvRetirementCompletion(() -> {
                    nativeWaits.incrementAndGet();
                    started.countDown();
                    waitFor(physical);
                });
                p.afterRetired(executor, textureReleased::countDown);
                waitFor(started);
                Future<?> holder = executor.submit(() -> { holderWaiting.countDown(); p.await(); });
                waitFor(holderWaiting);
                try {
                    holder.get(20, TimeUnit.MILLISECONDS);
                    throw new AssertionError("holder waiter returned before physical retirement");
                } catch (TimeoutException expected) {}
                assert textureReleased.getCount() == 1 && nativeWaits.get() == 1;
                physical.countDown();
                waitFor(textureReleased);
                holder.get(2, TimeUnit.SECONDS);
                p.await(); // A callback arriving after close sees the same physical receipt.
                assert nativeWaits.get() == 1;
            }
        } finally {
            executor.shutdownNow();
        }
        AtomicInteger fallback = new AtomicInteger();
        MpvRetirementCompletion rejected = new MpvRetirementCompletion(fallback::incrementAndGet);
        rejected.afterRetired(r -> { throw new RejectedExecutionException("test"); },
                () -> { assert fallback.get() == 1; fallback.incrementAndGet(); });
        rejected.await();
        assert fallback.get() == 2;
        System.out.println("PASS: 100 shared retirement waits; waiter races, holder blocking, texture release and executor rejection");
    }
}
