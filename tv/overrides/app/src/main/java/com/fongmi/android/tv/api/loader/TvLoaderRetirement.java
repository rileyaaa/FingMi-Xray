package com.fongmi.android.tv.api.loader;

import java.util.List;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.TimeUnit;

/** Bounded generation-cleanup lane, separate from the ordinary request pool. */
final class TvLoaderRetirement {
    private static final int FOREGROUND_LIMIT = 32;
    private static final int EXIT_LIMIT = 36;
    private final ThreadPoolExecutor workers;
    private int outstanding;

    TvLoaderRetirement() {
        workers = new ThreadPoolExecutor(2, 2, 30, TimeUnit.SECONDS,
                new ArrayBlockingQueue<>(EXIT_LIMIT), task -> {
                    Thread thread = new Thread(task, "tv-source-retirement");
                    thread.setDaemon(true);
                    return thread;
                });
        workers.allowCoreThreadTimeOut(true);
    }

    /** Reserve the whole generation before detaching. Refusal leaves the current loaders intact. */
    synchronized boolean submit(List<Runnable> jobs, boolean exiting, Runnable detach) {
        jobs = List.copyOf(jobs);
        int limit = exiting ? EXIT_LIMIT : FOREGROUND_LIMIT;
        if (jobs.size() > limit - outstanding) return false;
        detach.run();
        outstanding += jobs.size();
        for (Runnable job : jobs) workers.execute(() -> {
            try { job.run(); }
            finally { synchronized (TvLoaderRetirement.this) { outstanding--; } }
        });
        return true;
    }
}
