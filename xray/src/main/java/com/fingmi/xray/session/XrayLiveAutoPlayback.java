package com.fingmi.xray.session;

import java.util.Objects;

/** Main-thread TV Live policy; Core and HTTP ownership remain in XrayPlaybackSession. */
public final class XrayLiveAutoPlayback {
    private String group;
    private String channel;
    private boolean manuallyOff;
    private boolean automatic;
    private boolean manual;
    private boolean installed;
    private boolean routeResolved;
    private boolean failed;
    private boolean suspended;
    private Runnable pending;
    private Runnable pendingResolver;
    private String resolverSource;

    public boolean wants(String group, String channel, boolean matched) {
        return matched && !(manuallyOff && sameStation(group, channel));
    }

    /** Only consecutive automatic requests may retain the proxy transport. */
    public boolean prepare(String group, String channel, boolean matched) {
        boolean same = sameStation(group, channel);
        boolean previousRequired = requiresProxy();
        boolean previousAuto = automatic;
        manual = same && manual;
        boolean next = !manual && ((same && previousAuto && !manuallyOff) || wants(group, channel, matched));
        boolean retain = previousRequired && (manual || next);
        if (!same) manuallyOff = false;
        this.group = group;
        this.channel = channel;
        automatic = next;
        if (!retain) installed = false;
        routeResolved = false;
        failed = false;
        pending = null;
        pendingResolver = null;
        resolverSource = null;
        return retain;
    }

    private boolean sameStation(String group, String channel) {
        return Objects.equals(this.group, group) && Objects.equals(this.channel, channel);
    }

    public boolean isAutomatic() { return automatic; }
    public boolean isManual() { return manual; }
    public boolean requiresProxy() { return automatic || manual; }
    public boolean hasHeldStart() { return pending != null; }
    public boolean hasHeldResolver() { return pendingResolver != null; }

    public void deferResolution(XrayPlaybackSession session, String source, Runnable resolve) {
        if (!requiresProxy() || !XrayPlaybackAddress.isRemoteStrm(source) || !XrayPlaybackAddress.supports(source)) {
            throw new IllegalStateException("Xray resolver route is unavailable");
        }
        resolverSource = source;
        pendingResolver = Objects.requireNonNull(resolve);
        startIfNeeded(session);
    }
    public boolean isProxyInstalled() { return installed; }

    /** Only the owned player, not the Core START result, confirms installation. */
    public void proxyInstalled(boolean installed) { this.installed = installed; }

    /** Each playback identity must validate its own URL, even with a retained Core. */
    public boolean hasResolvedRoute() { return routeResolved; }

    /** A resolver result or an already-held media start still belongs to this owner. */
    public boolean isAwaitingPlayback() {
        return requiresProxy() && (!routeResolved || pending != null || pendingResolver != null || !installed);
    }

    /** True means media must not start directly. A matched but unverified route is blocked. */
    public boolean deferResolved(XrayPlaybackSession session, String url, Runnable start) {
        if (!requiresProxy()) return false;
        if (!XrayPlaybackSession.supportsDirectLiveSource(url)) {
            // Keep the automatic policy and do not release an unverified result.
            // The caller may report the rejected route and request a fresh resolution.
            routeResolved = false;
            failed = true;
            installed = false;
            pending = null;
            session.stop(false);
            return true;
        }
        routeResolved = true;
        if (!suspended && !failed && installed && session.isActive() && session.resources() != null) return false;
        pending = Objects.requireNonNull(start);
        startIfNeeded(session);
        return true;
    }

    private void startIfNeeded(XrayPlaybackSession session) {
        if (!requiresProxy() || suspended || failed || (pending == null && pendingResolver == null)) return;
        if (session.isActive() && session.resources() != null) {
            if (installed) proxyReady();
        } else if (session.state() != XraySessionListener.STARTING
                && !(pendingResolver != null ? session.enableForResolution(resolverSource) : session.enableForResolvedLive())) {
            failed = true;
        }
    }

    /** Consume the held result once, after the player receives the proxy. */
    public void proxyReady() {
        if (!requiresProxy() || !installed || suspended || failed) return;
        if (pendingResolver != null) {
            Runnable resolve = pendingResolver;
            pendingResolver = null;
            resolverSource = null;
            resolve.run();
            return;
        }
        if (pending == null) return;
        Runnable start = pending;
        pending = null;
        start.run();
    }

    public void proxyFailed() {
        installed = false;
        if (requiresProxy()) failed = true;
    }

    public boolean retry(XrayPlaybackSession session) {
        if (!requiresProxy() || !failed || (pending == null && pendingResolver == null) || suspended) return false;
        failed = false;
        startIfNeeded(session);
        return true;
    }

    /** An explicit OFF applies to this station, including its refresh/line changes. */
    public Runnable disableManually(String group, String channel) {
        Runnable start = pending;
        this.group = group;
        this.channel = channel;
        manuallyOff = true;
        cancelRequest();
        return start;
    }

    public void enableManually() {
        enableManually(group, channel, false);
    }

    public void enableManually(String group, String channel, boolean resolved) {
        boolean retry = manual && sameStation(group, channel);
        if (!retry) cancelRequest();
        this.group = group;
        this.channel = channel;
        manuallyOff = false;
        manual = true;
        automatic = false;
        routeResolved |= resolved;
        failed = false;
    }

    public void cancelRequest() {
        automatic = false;
        manual = false;
        installed = false;
        routeResolved = false;
        failed = false;
        pending = null;
        pendingResolver = null;
        resolverSource = null;
    }

    /** Keep an unfinished request across foreground return, never the Core. */
    public void suspend(boolean keepPending) {
        suspended = true;
        if (!keepPending) cancelRequest();
    }

    public void resume(XrayPlaybackSession session) {
        suspended = false;
        startIfNeeded(session);
    }

    public void reset() {
        cancelRequest();
        group = null;
        channel = null;
        manuallyOff = false;
    }
}
