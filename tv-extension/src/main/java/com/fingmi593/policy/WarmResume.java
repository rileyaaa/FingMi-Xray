package com.fingmi593.policy;

/** Tracks eligibility only. The host controls UI refresh and cancellable network recovery. */
public final class WarmResume {
    public enum Surface { HOME, LIVE, VIDEO }
    public enum Trigger { NETWORK_REPLACED, WARM_REENTRY, LONG_BACKGROUND, OWNER_RETRY }
    public record Ticket(long serial, long networkEpoch, Surface surface, Trigger trigger) {}
    private final long longIdleMs;
    private boolean initialized, foreground, needsRecovery, homeWakePending;
    private long networkEpoch, recoveredEpoch, recoveredHomeEpoch, leftAt, serial;
    private Surface visible;
    private Ticket active;

    public WarmResume(long longIdleMs) {
        if (longIdleMs <= 0) throw new IllegalArgumentException("IDLE_LIMIT");
        this.longIdleMs = longIdleMs;
    }

    /** A replacement event invalidates outstanding actions, even if its preceding loss was missed. */
    public void networkChanged(long observedEpoch) {
        networkChanged(observedEpoch, false);
    }

    /** A known offline or different network is already a baseline, even if
     * the first interactive display sample is still pending. */
    public synchronized void networkChanged(long observedEpoch, boolean replacesSample) {
        if (observedEpoch <= networkEpoch) return;
        if (!initialized && !replacesSample) {
            networkEpoch = recoveredEpoch = recoveredHomeEpoch = observedEpoch; // initial connectivity is not a resume.
            return;
        }
        networkEpoch = observedEpoch;
        needsRecovery = true;
        active = null;
    }

    /** A screen wake on unchanged Wi-Fi can stale both player and Home resources. */
    public synchronized void displayWoke() {
        if (!initialized) return;
        needsRecovery = true;
        homeWakePending = true;
    }

    public synchronized void leave(Surface surface, long monotonicMs) {
        if (visible != surface || !foreground) return; // late onStop from an old activity
        foreground = false;
        leftAt = monotonicMs;
        active = null;
    }

    /** Only a short, debt-free return may reuse work done by a brand new Home. */
    public synchronized boolean quickHomeReturn(long now) {
        return initialized && !foreground && visible == Surface.HOME && now >= leftAt && now - leftAt < longIdleMs
                && !needsRecovery && !homeWakePending && networkEpoch == recoveredHomeEpoch;
    }

    public synchronized Ticket enter(Surface surface, long monotonicMs, boolean ordinaryBackReentry) {
        return enter(surface, monotonicMs, ordinaryBackReentry, false);
    }

    /** An owner-specific retry is not a network change or a global recovery debt. */
    public synchronized Ticket enter(Surface surface, long monotonicMs, boolean ordinaryBackReentry, boolean ownerRetry) {
        if (!initialized) {
            initialized = foreground = true;
            visible = surface;
            if (!needsRecovery) return null; // ordinary cold start, no observed link change
        }
        boolean returning = !foreground;
        boolean longIdle = returning && monotonicMs >= leftAt && monotonicMs - leftAt >= longIdleMs;
        foreground = true;
        if (visible != surface) active = null;
        visible = surface;
        if (longIdle) homeWakePending = true;
        if (longIdle || ordinaryBackReentry) needsRecovery = true;
        // A Live/VOD player may complete its own pool recovery while Home's API/Spider is still waiting.
        boolean homeNetworkChanged = surface == Surface.HOME && networkEpoch != recoveredHomeEpoch;
        boolean homePending = homeNetworkChanged || (surface == Surface.HOME && homeWakePending);
        if (active != null) return null;
        if (!needsRecovery && !homePending) {
            if (!ownerRetry) return null;
            return active = new Ticket(++serial, networkEpoch, surface, Trigger.OWNER_RETRY);
        }
        Trigger trigger = homeNetworkChanged || networkEpoch != recoveredEpoch ? Trigger.NETWORK_REPLACED
                : longIdle ? Trigger.LONG_BACKGROUND : Trigger.WARM_REENTRY;
        return active = new Ticket(++serial, networkEpoch, surface, trigger);
    }

    /** A current foreground owner observed an actual network loss, even before the network callback. */
    public synchronized boolean requestForegroundRecovery(Surface surface) {
        if (!foreground || visible != surface) return false;
        needsRecovery = true;
        return true;
    }

    public synchronized boolean accepts(Ticket ticket) {
        return ticket != null && active == ticket && foreground && visible == ticket.surface()
                && networkEpoch == ticket.networkEpoch();
    }

    public synchronized boolean finish(Ticket ticket, boolean refreshed) {
        if (!accepts(ticket)) return false;
        active = null;
        if (refreshed) {
            recoveredEpoch = networkEpoch;
            if (ticket.surface() == Surface.HOME) {
                recoveredHomeEpoch = networkEpoch;
                homeWakePending = false;
            }
            needsRecovery = false;
        }
        return true;
    }
}
