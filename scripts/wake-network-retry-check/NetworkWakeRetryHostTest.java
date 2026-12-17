// SPDX-License-Identifier: GPL-3.0-only
package com.fongmi.android.tv.player;

import android.app.Activity;
import android.content.Intent;
import android.net.ConnectivityManager;
import android.net.Network;
import android.os.Build;
import android.os.Looper;
import android.os.PowerManager;

import androidx.media3.common.MediaItem;
import androidx.media3.common.PlaybackException;
import androidx.media3.common.Player;

import com.fingmi593.policy.WarmResume;
import com.fingmi593.tv.TvNetworkRecovery;

import javax.net.ssl.SSLHandshakeException;

import java.net.SocketTimeoutException;
import java.util.List;

public final class NetworkWakeRetryHostTest {
    private static final int NETWORK = PlaybackException.ERROR_CODE_IO_NETWORK_CONNECTION_FAILED;
    private static final Network WIFI = new Network(31), OTHER=new Network(32);
    private static int checks;

    public static void main(String[] args) throws Exception {
        System.load(args[0]);
        if (args[1].startsWith("foreground-")) foreground(args[1].substring("foreground-".length()));
        else switch (args[1]) {
            case "resume-live" -> recover(WarmResume.Surface.LIVE, true);
            case "resume-vod" -> recover(WarmResume.Surface.VIDEO, false);
            case "expiry" -> expires();
            case "negative" -> negatives();
            default -> throw new AssertionError("unknown fixture");
        }
        System.out.println("WAKE_RETRY_STOCK_MEDIA3_PASS " + args[1] + " checks=" + checks);
    }

    private static void recover(WarmResume.Surface surface, boolean screenCycle) {
        var h = new Bound(surface, true);
        h.startPlaying();
        if (screenCycle) {
            h.power.interactive = false;
            h.activity.screen(Intent.ACTION_SCREEN_OFF);
        }
        if (!screenCycle) h.backAndReturn();
        Looper.to(100);
        h.network.active = null; // Real decision observes current default, not the retained last network.
        h.player.backendError(NETWORK, new java.net.SocketException("synthetic offline"));
        Looper.to(101);
        equal(List.of(), h.player.commands, "no preparation or forced play while offline");
        check(h.pending != null && h.retained.alreadyDeferred(h.current(), h.player.getPlayerError()), "accept exact terminal typed error once");
        long heldPosition = h.player.getCurrentPosition();
        check(!h.retained.retry(h.current(), new Object()), "reject duplicate/fake binding even before network returns");
        var same = h.current();
        check(!h.retained.retry(new NetworkWakeRetry.Scope(new Object(),same.player(),same.item(),same.source(),
                same.route(),same.occurrence(),same.attempt()), h.owner), "cannot reuse another Activity's prior playing receipt");
        check(!h.retained.retry(h.scope(h.route, h.sequence + 1, h.player.getCurrentMediaItem()), h.owner), "stale attempt");
        check(!h.retained.retry(h.scope(new Object(), h.sequence, h.player.getCurrentMediaItem()), h.owner), "same item but changed route");
        check(!h.retained.retry(h.scope(h.route, h.sequence, h.player.getCurrentMediaItem().buildUpon().build()), h.owner),
                "same value new item after transition is not the same installed source");
        Looper.to(500);
        h.network.active = WIFI;
        h.network.callback.onAvailable(WIFI);
        if (screenCycle) {
            h.power.interactive = true;
            h.activity.screen(Intent.ACTION_SCREEN_ON);
        }
        Looper.to(2000);
        equal(List.of("prepare"), h.player.commands, "same owner requested exactly one real prepare");
        check(h.player.getCurrentMediaItem() == h.original && h.player.getCurrentPosition() == heldPosition &&
                h.player.getPlayWhenReady() && h.player.getPlaybackState() == Player.STATE_BUFFERING &&
                h.player.getPlayerError() == null, "unchanged item/position/play intent; stock prepare cleared error: " + h.player.getCurrentPosition() +
                        "/" + heldPosition + " state=" + h.player.getPlaybackState() + " wanted=" + h.player.getPlayWhenReady() +
                        " error=" + (h.player.getPlayerError() != null) + " item=" + (h.player.getCurrentMediaItem() == h.original));
        h.player.backendReady();
        Looper.to(4000);
        check(h.player.isPlaying(), "actual stock playing callbacks after a controlled backend acceptance");
        h.network.active = null;
        h.player.backendError(NETWORK, null);
        Looper.to(5000);
        check(h.normalErrors == 1, "second same-attempt error goes to normal handling, not another retry");
        equal(List.of("prepare"), h.player.commands, "no second retry");
        Looper.to(15000);
        check(h.normalErrors == 1, "spent ticket does not report an expiry error");
    }

    private static void expires() {
        var h = new Bound(WarmResume.Surface.VIDEO, true);
        h.startPlaying();
        h.backAndReturn();
        Looper.to(100);
        h.network.active = null;
        h.player.backendError(PlaybackException.ERROR_CODE_IO_NETWORK_CONNECTION_TIMEOUT, new SocketTimeoutException());
        Looper.to(12099);
        check(h.pending != null && h.normalErrors == 0, "no normal error before bounded timeout");
        Looper.to(12100);
        check(h.normalErrors == 1 && h.player.commands.isEmpty(), "timeout reports the same original terminal error once");
        Looper.to(12200);
        h.network.active = WIFI;
        h.network.callback.onAvailable(WIFI);
        Looper.to(14000);
        check(h.player.commands.isEmpty() && h.normalErrors == 1, "late Wi-Fi does not reopen an expired attempt");
    }

    private static void negatives() {
        var h = new Bound(WarmResume.Surface.LIVE, false);
        h.startPlaying();
        Looper.to(100);
        h.player.backendBuffering();
        Looper.to(200);
        check(h.pending == null && h.player.commands.isEmpty(), "healthy buffering is not a terminal retry");
        h.player.backendReady();
        h.player.backendError(NETWORK, null); // active default still exists
        check(h.pending == null && h.normalErrors == 1, "no independent default loss");
        h.network.active = null;
        h.player.backendReady();
        h.player.backendError(NETWORK, null);
        check(h.pending == null && h.normalErrors == 2, "existing fallback retains decision even if real network absent");

        h.fallbackFree = true;
        h.player.backendReady();
        h.player.backendError(NETWORK, null);
        check(h.pending == null && h.normalErrors == 3, "unrelated foreground outage is not a wake retry");
        h.network.active = WIFI;
        h.backAndReturn();
        h.network.active = null;
        for (var failure : List.of(
                new PlaybackException("ssl", new SSLHandshakeException("synthetic"), NETWORK),
                new PlaybackException("http", null, PlaybackException.ERROR_CODE_IO_BAD_HTTP_STATUS),
                new PlaybackException("drm", null, PlaybackException.ERROR_CODE_DRM_LICENSE_ACQUISITION_FAILED),
                new PlaybackException("media", null, PlaybackException.ERROR_CODE_PARSING_CONTAINER_MALFORMED),
                new PlaybackException("cancel", new java.io.InterruptedIOException(), NETWORK))) {
            h.player.backendReady();
            h.player.backendError(failure.errorCode, failure.getCause());
            check(h.pending == null, "not a permitted terminal network loss: " + failure.errorCode);
        }
        h.protectedOptical = true;
        h.player.backendReady();
        h.player.backendError(NETWORK, null);
        check(h.pending == null, "protected/unapproved route cannot arm");
        h.protectedOptical = false;
        h.startPlaying();
        h.player.setPlayWhenReady(false);
        h.player.backendError(NETWORK, null);
        check(h.pending == null, "manual pause must not be overridden");
        h.player.setPlayWhenReady(true);
        h.startPlaying();
        h.player.backendError(NETWORK, null);
        check(h.pending != null, "new previously playing fault arms");
        h.retained.invalidate(); // Production PlayerManager.stop() cancels before calling the exact engine.
        h.player.stop();
        h.network.active = WIFI;
        h.network.callback.onAvailable(WIFI);
        Looper.to(16000);
        equal(List.of("pause", "play", "stop"), h.player.commands, "stop does not retry or force user intent");
        check(!h.retained.expire(h.pending, h.current()), "manually stopped ticket emits no late error");
    }

    private static void foreground(String phase) {
        var h=new Bound(phase.equals("wrong-surface")?WarmResume.Surface.LIVE:WarmResume.Surface.VIDEO,
                        !phase.equals("fallback"),!phase.equals("wrong-surface"));
        if (!phase.equals("never-played")) h.startPlaying();
        else h.player.backendBuffering();
        Looper.to(100);
        var watcher=h.network.callback;
        check((h.network.callbackHandler!=null)==(h.foregroundVideo&&Build.VERSION.SDK_INT>=26),
                "only supported foreground VOD observes on main");
        if(phase.equals("legacy-api-no-foreground")) check(Build.VERSION.SDK_INT<26,"old SDK fixture required");
        if(phase.equals("capture-unfocused")) h.activity.windowFocus=false;
        if(phase.equals("capture-noninteractive")) h.power.interactive=false;
        if(phase.equals("wrong-default-still-active")) h.network.active=OTHER;
        else h.network.active=null;
        if(phase.equals("sample-denied")) h.network.denied=true;
        if(phase.equals("no-lost")) watcher.onCapabilitiesChanged(WIFI,null);
        else h.network.dispatchLost(phase.equals("wrong-loss")?OTHER:WIFI,
                phase.equals("switch-after-lost-delivery")?h::replaceWithEqualValuedItem:null);
        if(phase.equals("late-callback")) {
            TvNetworkRecovery.paused(h.activity);
            h.resume(); // old onLost remains queued, new monitor is not a witness
        }
        Looper.to(100);
        if(phase.equals("capture-unfocused")) h.activity.windowFocus=true;
        if(phase.equals("capture-noninteractive")) h.power.interactive=true;
        if(phase.equals("sample-denied")) h.network.denied=false;
        if(phase.equals("episode-changed")) h.replaceWithEqualValuedItem();
        if(phase.equals("attempt-changed")) {
            h.sequence++;
            h.startPlaying(); // same item and play intent do not imply same attempt
        }
        if(phase.equals("occurrence-changed")) {
            h.occurrence="new-occurrence";
            h.startPlaying();
        }
        if(phase.equals("player-changed")) {
            // Only the bound foreground witness changes here; the typed terminal
            // event still belongs to the stock player captured on the old route.
            h.bindingPlayer=new Object();
        }
        if(phase.equals("claim-unfocused")) h.activity.windowFocus=false;
        if(phase.equals("claim-noninteractive")) h.power.interactive=false;
        if(phase.equals("screen-epoch")) {
            Looper.to(150);
            h.power.interactive=false;
            h.activity.screen(Intent.ACTION_SCREEN_OFF);
            Looper.to(200);
            h.power.interactive=true;
            h.activity.screen(Intent.ACTION_SCREEN_ON);
        }
        boolean returned=phase.equals("error-after-return")||phase.equals("screen-epoch")||phase.equals("repeat-loss");
        if(returned){
            Looper.to(400);
            h.network.active=WIFI;
            h.network.callback.onAvailable(WIFI);
            Looper.to(800); // no error has happened yet; exact source is still live
            equal(List.of(),h.player.commands,"availability cannot by itself prepare a player");
        }
        if(phase.equals("repeat-loss")) {
            Looper.to(12050);
            h.network.active=null;
            h.network.dispatchLost(WIFI,null);
            Looper.to(12050);
        }
        if(!phase.equals("repeat-loss")) Looper.to(returned?900:300);
        else Looper.to(12101); // expire the original witness; duplicate must not extend it
        if(phase.equals("plain-expiry")) Looper.to(12101);
        int errorCode=phase.equals("bad-http")?PlaybackException.ERROR_CODE_IO_BAD_HTTP_STATUS:NETWORK;
        Throwable cause=switch(phase){
            case "tls" -> new java.io.IOException(new SSLHandshakeException("synthetic TLS"));
            case "certificate" -> new java.io.IOException(new java.security.cert.CertificateException("synthetic cert"));
            case "protocol" -> new java.net.ProtocolException("synthetic protocol");
            case "cancelled" -> new java.io.InterruptedIOException("synthetic user cancel");
            default -> new java.net.SocketException("synthetic network");
        };
        h.player.backendError(errorCode,cause);
        boolean accepted=phase.equals("error-before-return")||phase.equals("error-after-return")||
                         phase.equals("dispatch-unfocused")||phase.equals("dispatch-noninteractive")||phase.equals("focus-epoch");
        check((h.pending!=null)==accepted,"typed terminal claim "+phase);
        if(accepted) {
            check(h.foregroundPermit!=null,"exact foreground-specific permit, not the legacy wake grant");
            check(h.retained.alreadyDeferred(h.current(),h.player.getPlayerError()),"retained original error");
        }
        else check(h.normalErrors==1,"unqualified error takes ordinary handling");
        long held=h.player.getCurrentPosition();
        equal(List.of(),h.player.commands,"no synthetic play/seek/prepare before stable recovery");
        if(phase.equals("dispatch-unfocused")) h.activity.windowFocus=false;
        if(phase.equals("focus-epoch")){
            h.activity.windowFocus=false;
            TvNetworkRecovery.lostVideoFocus(h.activity);
            h.activity.windowFocus=true;
        }
        if(phase.equals("dispatch-noninteractive")) h.power.interactive=false;
        long at=Looper.now();
        h.network.active=WIFI;
        h.network.callback.onAvailable(WIFI);
        h.network.callback.onCapabilitiesChanged(WIFI,null);
        Looper.to(at+7000);
        boolean prepares=phase.equals("error-before-return")||phase.equals("error-after-return");
        if(prepares) {
            equal(List.of("prepare"),h.player.commands,"one stock prepare, even with duplicate callback");
            check(h.player.getCurrentMediaItem()==h.original&&h.player.getCurrentPosition()==held&&
                    h.player.getPlayWhenReady(),"unchanged stock item, position and play intent");
            h.player.backendReady();
            check(h.player.isPlaying(),"stock player reaches playing after acceptance");
            h.network.active=null;
            h.network.dispatchLost(WIFI,null);
            Looper.to(at+7050);
            h.player.backendError(NETWORK,new java.net.SocketException("second failure"));
            equal(List.of("prepare"),h.player.commands,"spent attempt cannot prepare again");
            check(h.normalErrors==1,"second exact-attempt error falls through");
        } else {
            equal(List.of(),h.player.commands,"no prepare when callback/attempt/focus/power/error is unqualified");
        }
    }

    private static final class Bound {
        final WarmResume.Surface surface;
        final boolean foregroundVideo;
        Object bindingPlayer;
        String occurrence="same-attempt";
        final Object owner = new Object(), source = new Object(), route = new Object();
        final MediaItem original = new MediaItem.Builder().setUri("https://wake-fixture.invalid/video.mp4").setMediaId("wake").build();
        final HostPlayer player = new HostPlayer(original);
        final ConnectivityManager network = new ConnectivityManager();
        final PowerManager power = new PowerManager();
        final Activity activity = new Activity(network, power);
        final NetworkWakeRetry retained = new NetworkWakeRetry();
        boolean fallbackFree;
        boolean protectedOptical;
        int normalErrors;
        long sequence = 1;
        NetworkWakeRetry.Pending pending;
        TvNetworkRecovery.ForegroundPermit foregroundPermit;

        Bound(WarmResume.Surface surface, boolean noFallback) {
            this(surface,noFallback,false);
        }

        Bound(WarmResume.Surface surface, boolean noFallback, boolean foregroundVideo) {
            this.surface = surface;
            this.foregroundVideo=foregroundVideo;
            bindingPlayer=player;
            fallbackFree = noFallback;
            player.addListener(new Player.Listener() {
                @Override public void onIsPlayingChanged(boolean isPlaying) {
                    if (isPlaying) retained.observedPlaying(current());
                }
                @Override public void onPlayWhenReadyChanged(boolean playWhenReady, int reason) {
                    if (!playWhenReady) retained.invalidate();
                }
                @Override public void onPlayerError(PlaybackException error) {
                    var original = current();
                    if (retained.alreadyDeferred(original, error)) return;
                    if (retained.eligible(original,error) && admits()) {
                        var token = retained.claim(original, error, owner);
                        check(token != null, "genuine Player.Listener delivers same idle error instance");
                        pending = token;
                        new android.os.Handler(Looper.getMainLooper()).postDelayed(() -> {
                            if (retained.expire(token, current())) normalErrors++;
                        }, 12_000);
                    } else {
                        retained.invalidate();
                        normalErrors++;
                    }
                }
            });
            network.active = WIFI;
            resume();
        }

        boolean admits(){
            if(!fallbackFree)return false;
            if(foregroundVideo)foregroundPermit=TvNetworkRecovery.deferForegroundNetworkError(activity);
            return foregroundPermit!=null||TvNetworkRecovery.deferTerminalNetworkError(activity);
        }

        void resume() {
            Runnable prepare=()->{
                if(fallbackFree && (foregroundPermit==null||TvNetworkRecovery.canRetryForegroundNetwork(activity,foregroundPermit)))
                    retained.retry(current(),owner);
            };
            if(foregroundVideo)
                TvNetworkRecovery.resumedVideo(activity,()->true,prepare,()->fallbackFree?
                        new TvNetworkRecovery.MediaAttempt(bindingPlayer,player.getCurrentMediaItem(),occurrence,sequence):null);
            else TvNetworkRecovery.resumed(activity,surface,()->true,prepare);
        }

        void backAndReturn() {
            TvNetworkRecovery.ordinaryBack(activity);
            TvNetworkRecovery.paused(activity);
            resume();
        }

        void replaceWithEqualValuedItem(){
            var replacement=original.buildUpon().build();
            check(replacement!=original,"the replacement fixture must be a new item instance");
            player.backendReplacement(replacement);
            player.backendReady();
            check(player.isPlaying()&&player.getCurrentMediaItem()==replacement,"new episode has really played");
        }

        void startPlaying() {
            player.backendBuffering();
            player.backendReady();
            check(player.isPlaying(), "true prior playing state delivered by stock Media3");
        }

        NetworkWakeRetry.Scope current() {
            return protectedOptical ? null : scope(route, sequence, player.getCurrentMediaItem());
        }

        NetworkWakeRetry.Scope scope(Object approved, long generation, MediaItem item) {
            return new NetworkWakeRetry.Scope(owner, player, item, source, approved, occurrence, generation);
        }
    }

    private static void equal(Object expected, Object actual, String why) {
        check(expected.equals(actual), why + " expected=" + expected + " actual=" + actual);
    }

    private static void check(boolean ok, String why) {
        checks++;
        if (!ok) throw new AssertionError(why);
    }
}
