package com.fingmi.tvrecovery;

/** Rebuilds the ordinary app/catvod network once per foreground generation. */
public final class NetworkRecoveryCoordinator implements AutoCloseable {
    public interface Hooks {
        long generation();
        boolean canRecoverHome();
        void cancelRequests();
        void resetApiAndDns();
        void clearSpiders(Runnable after);
        default void clearSpiders(Runnable after, Runnable failed, boolean retry) { clearSpiders(after); }
        // Deferred means old loaders are detached and unfinished retirement is
        // independently owned, not that every old Spider has already closed.
        default void clearSpiders(Runnable after, Runnable failed, Runnable deferred, boolean retry) {
            clearSpiders(after, failed, retry);
        }
        boolean networkReady();
        void schedule(Runnable action, long delayMillis);
        void unschedule(Runnable action);
        void showProgress();
        void refreshHome();
        // Existing hosts may keep their synchronous contract. TV opts into
        // receipt-based recovery; dispatch alone must never consume a wake.
        default boolean requiresRefreshReceipt() { return false; }
        default void refreshHome(Runnable succeeded, Runnable failed) { throw new UnsupportedOperationException(); }
        default void onRecovered(long generation) {}
    }

    private final Hooks hooks;
    private final Runnable poll = this::checkStability;
    private long appliedGeneration;
    private long pendingGeneration;
    private int checks;
    private int stableChecks;
    private boolean recovering;
    private boolean awaitingSpiderCompletion;
    private boolean retrySpider;
    private long spiderAttempt;
    private int spiderFailures;
    private Runnable spiderWatchdog;
    private boolean waitingForHome;
    private boolean awaitingRefresh;
    private long refreshAttempt;
    private Runnable refreshWatchdog;
    private int refreshFailures;
    private boolean closed;

    public NetworkRecoveryCoordinator(long initialGeneration, Hooks hooks) {
        this.appliedGeneration = initialGeneration;
        this.hooks = hooks;
    }

    public void check() {
        if (closed) return;
        long next = hooks.generation();
        if (closed) return;
        // Released HomeActivity serializes recovery. A newer generation is
        // picked up only after the in-flight spider clear / stability poll
        // observes it; never run two loader clears concurrently.
        if (recovering && awaitingRefresh && next != pendingGeneration) {
            // Invalidate the old request before any re-entrant owner callback.
            awaitingRefresh = false;
            cancelRefreshWatchdog();
            recovering = false;
        }
        if (recovering) {
            // A completed clear may be waiting for Home to resume. Recheck
            // the current generation in the poll, without replaying a clear
            // for the same generation or consuming a hidden wake.
            if (!waitingForHome || !hooks.canRecoverHome() || closed) return;
            waitingForHome = false;
            checks = 0;
            stableChecks = 0;
            hooks.schedule(poll, 0);
            if (closed) hooks.unschedule(poll);
            return;
        }
        if (next == appliedGeneration) return;
        if (!hooks.canRecoverHome() || closed) return;
        pendingGeneration = next;
        recovering = true;
        checks = 0;
        stableChecks = 0;
        hooks.unschedule(poll);
        if (closed) return;
        hooks.showProgress();
        if (closed) return;
        hooks.cancelRequests();
        if (closed) return;
        hooks.resetApiAndDns();
        if (closed) return;
        retrySpider = false;
        spiderFailures = 0;
        refreshFailures = 0;
        startSpiderClear(next, false);
    }

    private void startSpiderClear(long next, boolean retry) {
        awaitingSpiderCompletion = true;
        long attempt = ++spiderAttempt;
        Runnable completed = () -> {
            if (closed || !recovering || pendingGeneration != next || attempt != spiderAttempt || !awaitingSpiderCompletion) return;
            awaitingSpiderCompletion = false;
            cancelSpiderWatchdog();
            if (closed) return;
            spiderFailures = 0;
            // Released HomeActivity always posts the stability check after
            // spider cleanup. A changed generation is handled by that poll,
            // not inline inside the clear completion callback.
            hooks.schedule(poll, 0);
            // schedule() may synchronously retire Home before posting.
            if (closed) hooks.unschedule(poll);
        };
        Runnable failed = () -> {
            if (closed || !recovering || pendingGeneration != next || attempt != spiderAttempt
                    || !awaitingSpiderCompletion) return;
            awaitingSpiderCompletion = false;
            cancelSpiderWatchdog();
            if (closed) return;
            retrySpider = true;
            long delay = 2_000L << Math.min(spiderFailures, 2);
            spiderFailures = Math.min(spiderFailures + 1, 2);
            hooks.schedule(poll, delay);
            if (closed) hooks.unschedule(poll);
        };
        // No callback (including a queued old clear) may keep this attempt
        // awaiting forever. A watchdog never asserts that detachment succeeded.
        Runnable watchdog = failed;
        spiderWatchdog = watchdog;
        hooks.schedule(watchdog, 6_000L);
        if (closed) {
            hooks.unschedule(watchdog);
            return;
        }
        try {
            hooks.clearSpiders(completed, failed, completed, retry);
        } catch (RuntimeException failure) {
            failed.run();
        }
    }

    private void cancelSpiderWatchdog() {
        Runnable watchdog = spiderWatchdog;
        spiderWatchdog = null;
        if (watchdog != null) hooks.unschedule(watchdog);
    }

    private boolean deferForHome() {
        if (hooks.canRecoverHome() && !closed) return false;
        // Cleanup is complete, but Home is not available. Keep the generation
        // unapplied; resume/focus will re-read the latest lifecycle generation.
        if (!closed) waitingForHome = true;
        return true;
    }

    private void checkStability() {
        if (closed || !recovering || waitingForHome || awaitingSpiderCompletion || awaitingRefresh) return;
        long latest = hooks.generation();
        if (closed || !recovering) return;
        if (deferForHome()) return;
        if (latest != pendingGeneration) {
            recovering = false;
            check();
            return;
        }
        if (retrySpider) {
            retrySpider = false;
            startSpiderClear(pendingGeneration, true);
            return;
        }
        boolean ready = hooks.networkReady();
        if (closed || !recovering) return;
        stableChecks = ready ? stableChecks + 1 : 0;
        if (stableChecks < 2 && checks < 12) {
            checks++;
            hooks.schedule(poll, 500L);
            if (closed) hooks.unschedule(poll);
            return;
        }
        // Slow networks never consume a generation merely because the fast poll expired.
        if (stableChecks < 2) {
            hooks.schedule(poll, 2_000L);
            if (closed) hooks.unschedule(poll);
            return;
        }
        // Network readiness and generation callbacks may retire or pause the
        // owner. Do not consume the generation until it is still current and
        // Home can actually accept the refresh.
        long commitGeneration = hooks.generation();
        if (closed) return;
        if (commitGeneration != pendingGeneration) {
            recovering = false;
            check();
            return;
        }
        if (hooks.requiresRefreshReceipt()) {
            if (closed || deferForHome()) return;
            startConfirmedRefresh();
            return;
        }
        if (deferForHome()) return;
        appliedGeneration = pendingGeneration;
        recovering = false;
        hooks.refreshHome();
        check();
    }

    private void startConfirmedRefresh() {
        long generation = pendingGeneration;
        long attempt = ++refreshAttempt;
        awaitingRefresh = true;
        Runnable succeeded = () -> finishConfirmedRefresh(generation, attempt, true);
        Runnable failed = () -> finishConfirmedRefresh(generation, attempt, false);
        // The host's actual home request is bounded by TIMEOUT_VOD (30s).
        // A cancelled/replaced task may not deliver a result at all.
        refreshWatchdog = failed;
        hooks.schedule(failed, 35_000L);
        if (closed || !awaitingRefresh || refreshAttempt != attempt) {
            hooks.unschedule(failed);
            return;
        }
        try {
            hooks.refreshHome(succeeded, failed);
        } catch (RuntimeException failure) {
            failed.run();
        }
    }

    private void finishConfirmedRefresh(long generation, long attempt, boolean success) {
        if (closed || !recovering || !awaitingRefresh || refreshAttempt != attempt
                || pendingGeneration != generation) return;
        awaitingRefresh = false;
        cancelRefreshWatchdog();
        if (closed) return;
        long latest = hooks.generation();
        if (closed) return;
        if (latest != generation) {
            recovering = false;
            check();
            return;
        }
        if (deferForHome()) return;
        if (!success) {
            stableChecks = 0;
            long delay = 2_000L << Math.min(refreshFailures++, 2);
            refreshFailures = Math.min(refreshFailures, 3);
            hooks.schedule(poll, delay);
            if (closed) hooks.unschedule(poll);
            return;
        }
        appliedGeneration = generation;
        recovering = false;
        hooks.onRecovered(generation);
        check();
    }

    private void cancelRefreshWatchdog() {
        Runnable watchdog = refreshWatchdog;
        refreshWatchdog = null;
        if (watchdog != null) hooks.unschedule(watchdog);
    }

    public long appliedGeneration() { return appliedGeneration; }
    public boolean recovering() { return recovering; }

    @Override public void close() {
        if (closed) return;
        closed = true;
        recovering = false;
        awaitingSpiderCompletion = false;
        awaitingRefresh = false;
        waitingForHome = false;
        cancelSpiderWatchdog();
        cancelRefreshWatchdog();
        hooks.unschedule(poll);
    }
}
