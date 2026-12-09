package com.fongmi.android.tv.probe;

import java.util.concurrent.CompletableFuture;
import java.util.concurrent.Executor;
import java.util.concurrent.RejectedExecutionException;
import java.util.concurrent.atomic.AtomicReference;

/** Single native fence owner, with one physical result shared by all waiters. */
final class MpvRetirementCompletion {
    private final CompletableFuture<Void> completed = new CompletableFuture<>();
    private final AtomicReference<Runnable> nativeWait;

    MpvRetirementCompletion(Runnable nativeWait) {
        this.nativeWait = new AtomicReference<>(nativeWait);
    }

    void await() {
        Runnable task = begin();
        if (task != null) task.run();
        completed.join();
    }

    void afterRetired(Executor executor, Runnable released) {
        Runnable task = begin();
        completed.thenRun(released);
        if (task == null) return;
        try {
            executor.execute(task);
        } catch (RejectedExecutionException unavailable) {
            // If the executor rejects its only owner, do not orphan the
            // transfer. The waiting thread still cannot release early.
            task.run();
        }
    }

    private Runnable begin() {
        Runnable wait = nativeWait.getAndSet(null);
        if (wait == null) return null;
        return () -> {
            try {
                wait.run();
                completed.complete(null);
            } catch (Throwable failure) {
                completed.completeExceptionally(failure);
            }
        };
    }
}
