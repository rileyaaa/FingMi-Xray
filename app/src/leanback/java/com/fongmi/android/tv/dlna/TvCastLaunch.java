package com.fongmi.android.tv.dlna;

import java.util.UUID;

/** One ordinary renderer launch; accessed under the AV transport monitor. */
final class TvCastLaunch {
    // No automatic retries. Only a new explicit Play may replace a launch
    // that Android has not delivered to its two local bindings for 30 seconds.
    private static final long EXPLICIT_RETRY_MS = 30_000L;
    private String request;
    private boolean claimed;
    private long dispatchedAt = -1;

    String replace() {
        request = UUID.randomUUID().toString();
        claimed = false;
        dispatchedAt = -1;
        return request;
    }

    boolean mayClaim(String expected) {
        return !claimed && expected != null && expected.equals(request);
    }

    boolean markDispatched(String expected, long now) {
        if (!mayClaim(expected) || dispatchedAt >= 0 || now < 0) return false;
        dispatchedAt = now;
        return true;
    }

    boolean canRetryUnclaimed(long now) {
        return request != null && !claimed && dispatchedAt >= 0
                && now >= dispatchedAt && now - dispatchedAt >= EXPLICIT_RETRY_MS;
    }

    boolean claim(String expected) {
        if (!mayClaim(expected)) return false;
        claimed = true;
        return true;
    }

    boolean owns(String expected) {
        return claimed && expected != null && expected.equals(request);
    }

    boolean cancelBeforeClaim() {
        if (request == null || claimed) return false;
        clear();
        return true;
    }

    void clear() {
        request = null;
        claimed = false;
        dispatchedAt = -1;
    }
}
