package com.fingmi593.tv;

import android.app.Activity;
import android.content.Context;
import android.net.ConnectivityManager;
import android.net.LinkProperties;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.RouteInfo;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;

import com.fingmi593.policy.WarmResume;
import com.fongmi.android.tv.api.loader.BaseLoader;
import com.github.catvod.net.OkHttp;

import java.net.InetAddress;
import java.util.Objects;
import java.util.Set;
import java.util.TreeSet;
import java.util.function.BooleanSupplier;

/** Attach only to the resumed Leanback activity. No boot listener, keepalive or process restart. */
public final class TvNetworkRecovery {
    private static final Handler MAIN = new Handler(Looper.getMainLooper());
    private static final WarmResume POLICY = new WarmResume(90_000);
    private static final long[] STABILITY = {350, 1200, 3500};
    private static Activity current;
    private static WarmResume.Surface currentSurface;
    private static WarmResume.Surface exitedByBack;
    private static ConnectivityManager manager;
    private static ConnectivityManager.NetworkCallback callback;
    private static Network observed;
    private static LinkIdentity observedLinks;
    private static Runnable recovery;
    private static BooleanSupplier ready;
    private static long epoch;
    private static int registration;
    private static Runnable pendingLoss;

    private TvNetworkRecovery() {}

    public static void resumed(Activity activity, WarmResume.Surface surface, BooleanSupplier isReady, Runnable refresh) {
        if (activity.isFinishing() || activity.isDestroyed()) return;
        if (current != null && current != activity) POLICY.leave(currentSurface, SystemClock.elapsedRealtime());
        unregister();
        current = activity;
        currentSurface = surface;
        recovery = refresh;
        ready = isReady;
        manager = (ConnectivityManager) activity.getSystemService(Context.CONNECTIVITY_SERVICE);
        observe(false);
        final int token = ++registration;
        if (manager != null) {
            callback = new ConnectivityManager.NetworkCallback() {
                @Override public void onAvailable(Network network) { changed(token); }
                @Override public void onLost(Network network) { changed(token); }
                @Override public void onLinkPropertiesChanged(Network network, LinkProperties properties) { changed(token); }
                @Override public void onCapabilitiesChanged(Network network, NetworkCapabilities capabilities) { changed(token); }
            };
            try { manager.registerDefaultNetworkCallback(callback); }
            catch (RuntimeException ignored) { callback = null; }
        }
        boolean back = exitedByBack == surface;
        if (back) exitedByBack = null;
        begin(back);
    }

    public static void paused(Activity activity) {
        if (current != activity) return;
        POLICY.leave(currentSurface, SystemClock.elapsedRealtime());
        unregister();
        recovery = null;
        ready = null;
        current = null;
        currentSurface = null;
    }

    public static void ordinaryBack(Activity activity) {
        if (current == activity) exitedByBack = currentSurface;
    }

    private static void unregister() {
        ++registration;
        cancelLoss();
        if (callback != null && manager != null) {
            try { manager.unregisterNetworkCallback(callback); }
            catch (RuntimeException ignored) { }
        }
        callback = null;
    }

    private static void changed(int token) {
        MAIN.post(() -> {
            if (registration != token || current == null) return;
            observe(true);
        });
    }

    private static void observe(boolean run) {
        if (manager == null) return;
        Network available = manager.getActiveNetwork();
        if (run && available == null && observed != null) {
            if (pendingLoss == null) {
                int token = registration;
                pendingLoss = () -> {
                    pendingLoss = null;
                    if (registration != token || current == null) return;
                    observe(false);
                    begin(false);
                };
                MAIN.postDelayed(pendingLoss, 850);
            }
            return;
        }
        if (available != null) cancelLoss();
        LinkIdentity links = available == null ? null : linkIdentity(manager.getLinkProperties(available));
        boolean newNetwork = !Objects.equals(available, observed);
        boolean changed = newNetwork || (observedLinks != null && links != null && !observedLinks.equals(links));
        observed = available;
        // A transient absent LinkProperties result on the same Network must
        // not erase the comparison baseline (A -> unknown -> B).
        if (newNetwork || links != null) observedLinks = links;
        if (changed) POLICY.networkChanged(++epoch);
        if (run && changed) begin(false);
    }

    private static void cancelLoss() {
        if (pendingLoss == null) return;
        MAIN.removeCallbacks(pendingLoss);
        pendingLoss = null;
    }

    private record LinkIdentity(Set<String> dns, Set<String> gateways, String iface) {}

    private static LinkIdentity linkIdentity(LinkProperties property) {
        if (property == null) return null;
        Set<String> dns = new TreeSet<>();
        Set<String> defaults = new TreeSet<>();
        for (InetAddress address : property.getDnsServers()) dns.add(address.getHostAddress());
        for (RouteInfo route : property.getRoutes()) {
            if (route.isDefaultRoute()) {
                InetAddress gateway = route.getGateway();
                if (gateway == null || !gateway.isLinkLocalAddress()) {
                    defaults.add(route.getDestination() + ":" + (gateway == null ? "" : gateway.getHostAddress()));
                }
            }
        }
        return new LinkIdentity(dns, defaults, property.getInterfaceName());
    }

    private static void begin(boolean back) {
        WarmResume.Ticket ticket = POLICY.enter(currentSurface, SystemClock.elapsedRealtime(), back);
        if (ticket != null) MAIN.postDelayed(() -> renew(ticket, 0), STABILITY[0]);
    }

    private static void renew(WarmResume.Ticket ticket, int attempt) {
        if (!POLICY.accepts(ticket) || current == null || current.isDestroyed() || current.isFinishing()) return;
        if (observed == null) { retry(ticket, attempt); return; }
        try {
            if (ready == null || !ready.getAsBoolean()) { retry(ticket, attempt); return; }
            boolean home = ticket.surface() == WarmResume.Surface.HOME;
            OkHttp.refreshForegroundNetwork(home);
            // Only Home owns ordinary source/Spider reset. Its loader detaches
            // stale instances on admission; existing cleanup stays asynchronous.
            if (home) BaseLoader.get().clear();
            if (POLICY.accepts(ticket) && recovery != null) recovery.run();
            POLICY.finish(ticket, true);
        } catch (RuntimeException | LinkageError ignored) {
            retry(ticket, attempt);
        }
    }

    private static void retry(WarmResume.Ticket ticket, int attempt) {
        if (attempt + 1 < STABILITY.length) {
            MAIN.postDelayed(() -> renew(ticket, attempt + 1), STABILITY[attempt + 1]);
        } else {
            POLICY.finish(ticket, false); // leave recovery pending for next bounded foreground opportunity
        }
    }
}
