// SPDX-License-Identifier: GPL-3.0-only
import android.app.Activity;
import android.net.ConnectivityManager;
import android.net.LinkProperties;
import android.net.Network;
import android.os.Build;
import android.os.Looper;
import android.os.PowerManager;

import com.fingmi593.tv.TvNetworkRecovery;

import java.util.List;

public final class ForegroundLossContract {
    private static final Network WIFI = new Network(42), OTHER_WIFI = new Network(53);
    private int assertions, ownerRecoveries;
    private final ConnectivityManager net = new ConnectivityManager();
    private final Activity tv = new Activity(net, new PowerManager());
    private final Object player = new Object();
    private final TvNetworkRecovery.MediaAttempt a = item("episode-a", 1);
    private final TvNetworkRecovery.MediaAttempt b = item("episode-b", 2);
    private TvNetworkRecovery.MediaAttempt current = a;

    public static void main(String[] args) {
        var test = new ForegroundLossContract();
        test.run(args[0], args[1].equals("baseline"));
        System.out.printf("FOREGROUND_LOSS PASS api_fixture=%d scenario=%s variant=%s checks=%d%n",
                Build.VERSION.SDK_INT, args[0], args[1], test.assertions);
    }

    private void require(boolean value, String message) {
        if (!value) throw new AssertionError(message);
        assertions++;
    }

    private TvNetworkRecovery.MediaAttempt item(String name, long attempt) {
        return new TvNetworkRecovery.MediaAttempt(player, new Object(), name, attempt);
    }

    private void after(long ms) { Looper.to(Looper.now() + ms); }

    private void lose(Network old) {
        net.active = null;
        net.dispatchLost(old, null);
        after(0);
    }

    private void available(Network network) {
        net.active = network;
        net.callback.onAvailable(network);
        after(120);
    }

    private TvNetworkRecovery.ForegroundPermit claim() {
        return TvNetworkRecovery.deferForegroundNetworkError(tv);
    }

    private void run(String scenario, boolean baseline) {
        net.links = new LinkProperties(List.of(), List.of(), "test-only-wifi");
        net.active = WIFI;
        TvNetworkRecovery.resumedVideo(tv, () -> true, () -> ownerRecoveries++, () -> current);
        require(net.callbackHandler != null && net.registered == 1, "one TV activity callback on main");
        after(100);
        lose(WIFI);
        var first = claim();
        require(first != null && first.matches(a) && !first.matches(b), "initial real outage belongs to episode A");
        require(!TvNetworkRecovery.canRetryForegroundNetwork(tv, first), "never retries while offline");
        require(claim() == null, "initial loss consumed once");
        switch (scenario) {
            case "silent-loss-late-error", "silent-loss-focus", "silent-loss-handover", "silent-loss-no-gap" -> {
                available(OTHER_WIFI);
                after(15000); // let all recovery checks from the first episode finish
                current = b;
                net.dispatchLost(OTHER_WIFI, null);
                after(0); // stale platform query, then no callbacks until the return
                after(100);
                if (scenario.equals("silent-loss-focus")) {
                    TvNetworkRecovery.lostVideoFocus(tv);
                }
                if (!scenario.equals("silent-loss-no-gap"))
                    net.active = scenario.equals("silent-loss-handover") ? WIFI : null;
                after(500);
                available(WIFI);
                var late = claim();
                if (scenario.equals("silent-loss-late-error")) {
                    require(late != null && late.matches(b), "silent no-default gap before late terminal error");
                    require(TvNetworkRecovery.canRetryForegroundNetwork(tv,late), "same owner after actual return");
                    require(claim() == null, "only one permit for the gap");
                } else require(late == null, "no grant for lost focus, handover or continuously active default");
            }
            case "stale-then-absent", "stale-then-handover", "stale-then-confirmed-return",
                    "stale-occurrence-replaced", "stale-expired", "stale-owner-paused" -> {
                available(OTHER_WIFI);
                current = b;
                net.dispatchLost(OTHER_WIFI, null);
                after(0); // The queued sampler still sees the very default just reported lost.
                require(claim() == null, "stale active is still not proof of an outage");
                after(280);
                if (scenario.equals("stale-then-handover")) {
                    net.active = WIFI;
                    net.callback.onLinkPropertiesChanged(WIFI,net.links);
                    after(0);
                }
                if (scenario.equals("stale-then-confirmed-return")) {
                    net.callback.onAvailable(OTHER_WIFI);
                    after(0);
                }
                if (scenario.equals("stale-occurrence-replaced")) current = item("episode-c", 3);
                if (scenario.equals("stale-expired")) after(1000);
                if (scenario.equals("stale-owner-paused")) {
                    TvNetworkRecovery.paused(tv);
                    TvNetworkRecovery.resumedVideo(tv, () -> true, () -> ownerRecoveries++, () -> current);
                }
                net.active = null; // Independent Activity error-side sample, not another onLost.
                var second = claim();
                if (scenario.equals("stale-then-absent")) {
                    require(second != null && second.matches(b) && !second.matches(a),
                            "actual no-default after stale read still belongs to the exact media");
                    require(!TvNetworkRecovery.canRetryForegroundNetwork(tv, second), "before actual return never prepare");
                    require(claim() == null, "outage can issue one permit only");
                    available(OTHER_WIFI);
                    require(TvNetworkRecovery.canRetryForegroundNetwork(tv, second), "after that exact item default returns");
                } else {
                    require(second == null, "handover/reconfirmation/changed item/expired/paused hint cannot authorize");
                }
            }
            case "callback-races-default-publication", "fast-player-error", "item-changed-before-sample",
                    "handover-is-not-offline", "loss-confirmation-expired" -> {
                available(OTHER_WIFI);
                current = b;
                final TvNetworkRecovery.ForegroundPermit[] immediate = {null};
                net.dispatchLost(OTHER_WIFI, () -> {
                    if (scenario.equals("handover-is-not-offline")) {
                        net.active = WIFI;
                        return;
                    }
                    net.active = null;
                    if (scenario.equals("item-changed-before-sample")) current = item("episode-c",3);
                    if (scenario.equals("fast-player-error")) immediate[0] = claim();
                    if (scenario.equals("loss-confirmation-expired")) {
                        net.activeFailures=50; // all independent samples fail until the simulated service returns
                    }
                });
                after(0);
                if (scenario.equals("loss-confirmation-expired")) {
                    after(900);
                    net.activeFailures=0;
                    net.callback.onCapabilitiesChanged(OTHER_WIFI,null);
                    after(0);
                }
                if (scenario.equals("callback-races-default-publication") || scenario.equals("fast-player-error")) {
                    var second=scenario.equals("fast-player-error") ? immediate[0]:claim();
                    require(baseline ? second == null : second != null && second.matches(b),
                            "loss receipt requires independent offline evidence even when callback sample was stale");
                    require(claim() == null, "callback/error race still issues at most one permit");
                } else {
                    require(claim() == null, "missing current outage, owner mismatch or expired hint denies");
                }
            }
            case "same-default-new-episode" -> {
                available(WIFI);
                require(TvNetworkRecovery.canRetryForegroundNetwork(tv, first), "old item gets normal recovery");
                after(1_300);
                require(ownerRecoveries > 0, "Wi-Fi restoration actually observed");
                current = b;
                require(!TvNetworkRecovery.canRetryForegroundNetwork(tv, first), "old permit cannot follow new episode");
                lose(WIFI);
                var second = claim();
                require(baseline ? second == null : second != null && second.matches(b) && !second.matches(a),
                        "new episode real second loss should be admitted on the same restored default");
                if (!baseline) {
                    require(!TvNetworkRecovery.canRetryForegroundNetwork(tv, second), "second item never retries offline");
                    require(claim() == null, "second loss consumed once");
                    available(WIFI);
                    require(TvNetworkRecovery.canRetryForegroundNetwork(tv, second), "new item gets recovery on real return");
                    require(!TvNetworkRecovery.canRetryForegroundNetwork(tv, first), "old permit stays stale after second recovery");
                }
            }
            case "same-default-same-episode" -> {
                available(WIFI);
                lose(WIFI);
                require(claim() == null, "same episode cannot spend a second retry");
            }
            case "same-attempt-new-outage-duplicate" -> {
                available(WIFI);
                lose(WIFI); // real second outage, but episode A cannot spend twice
                require(claim() == null, "same attempt still spent");
                current = b;
                lose(WIFI);
                require(claim() == null, "new item cannot reuse denied outage after duplicate callback");
            }
            case "same-attempt-item-replaced" -> {
                available(WIFI);
                current = item(a.playback(), a.attempt()); // title-only replacement, not a different play occurrence
                require(!a.equals(current), "metadata can replace the MediaItem object");
                lose(WIFI);
                require(claim() == null, "media item identity alone cannot reset the attempt budget");
            }
            case "same-outage-duplicate" -> {
                current = b;
                lose(WIFI);
                require(claim() == null, "duplicate old Wi-Fi onLost in continuous outage cannot enroll new item");
                after(900);
                lose(WIFI);
                require(claim() == null, "offline grace expiry itself never counts as restoration");
            }
            case "new-default" -> {
                available(OTHER_WIFI);
                current = b;
                lose(OTHER_WIFI);
                var second = claim();
                require(second != null && second.matches(b), "new network real second outage remains supported");
            }
            case "available-is-not-lost" -> {
                available(WIFI);
                current = b;
                net.dispatchLost(WIFI, null);
                after(0);
                require(claim() == null, "stale onLost while default is active cannot authorize recovery");
            }
            case "return-sample-unstable" -> {
                net.active = WIFI;
                net.secondary = WIFI;
                net.afterNextRead = OTHER_WIFI; // one transient synchronous sample, not a confirmed default
                net.callback.onAvailable(WIFI);
                after(0);
                current = b;
                lose(WIFI);
                require(claim() == null, "transient first active sample on a replaced default does not re-arm");
            }
            case "focus-loss" -> {
                available(WIFI);
                current = b;
                lose(WIFI);
                tv.windowFocus = false;
                TvNetworkRecovery.lostVideoFocus(tv);
                require(claim() == null && !TvNetworkRecovery.canRetryForegroundNetwork(tv, first),
                        "losing window focus retires old and new foreground permits");
            }
            default -> throw new AssertionError("invalid scenario");
        }
        TvNetworkRecovery.paused(tv);
        require(net.registered == net.unregistered && tv.receiversRegistered == tv.receiversUnregistered,
                "no standby callback or receiver leaked");
    }
}
