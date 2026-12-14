package com.fingmi593.policy;

import java.util.Locale;
import java.util.Set;
import static com.fingmi593.policy.PlaybackOwnership.Route.*;
import static com.fingmi593.policy.WarmResume.Surface.*;

public class PolicyContract {
    private static int count;
    private static void check(boolean result, String label) {
        count++;
        if (!result) throw new AssertionError(label);
    }
    public static void main(String... ignored) throws Exception {
        Locale previous = Locale.getDefault();
        try {
            Locale.setDefault(Locale.forLanguageTag("tr-TR"));
            check(!new ChannelRules("", "", false).decide("", "TVBS", "", false).selected(), "OFF empty");
            check(new ChannelRules("", "", true).decide("", "TVBS", "", false).builtIn(), "ON only catalog");
            var marked = new ChannelRules("News", "TVBS,TVBS", true);
            var first = marked.decide("\uFEFFNews", "\uFEFFTVBS", "", false);
            check(first.customGroup() && first.customChannel() && first.builtIn(), "TXT signature, all three reasons");
            check(!marked.decide("News", "\uFEFFTVBS", "", true).selected(), "catch-up still excluded");
            check(!marked.decide("", "TV\uFEFFBS", "", false).selected(), "embedded marker is literal");
            check(!marked.decide("", "TVBS\uFEFF", "", false).selected(), "trailing marker is literal");
            check(!marked.decide("", "\uFEFFTVBS Asia", "", false).selected(), "no substring expansion");
            check(!marked.decide("", "\uFEFFCCTV-1", "", false).selected(), "no mainland addition");
            check(new ChannelRules("\uFEFFNews", "", false).decide("news", "", "", false).customGroup(), "pasted group list");
            check(new ChannelRules("", "\uFEFFTVBS", false).decide("", "", "tvbs", false).customChannel(), "pasted channel list");
            check(!new ChannelRules("", "", false).decide("", "\uFEFFTVBS", "", false).selected(), "OFF remains empty");
            var custom = new ChannelRules("Preferred", "user*,TvBs;literal", false);
            check(custom.decide("", "user station", "", false).customChannel(), "OFF custom");
            check(!custom.decide("", "TVBS", "", false).selected(), "OFF no built-in");
            var combined = new ChannelRules("Preferred,preferred", "tvbs,TVBS,user*,foo[1]，a?b", true);
            check(combined.decide("", "TVBS", "", false).customChannel() && combined.decide("", "TVBS", "", false).builtIn(), "union exact duplicate");
            check(combined.decide("preferred", "other", "", false).customGroup(), "union retains groups");
            check(combined.decide("", "user 7", "", false).selected(), "union retains wildcards");
            check(combined.decide("", "foo[1]", "", false).customChannel() && !combined.decide("", "foo1", "", false).selected(), "literal brackets");
            check(combined.decide("", "a?b", "", false).selected() && !combined.decide("", "axb", "", false).selected(), "literal question");
            check(!combined.decide("preferred", "TVBS", "TVBS", true).selected(), "no catch-up automation");
            for (String name : new String[]{"翡翠台", "港台电视31", "澳视澳门", "澳門體育台", "Viu TV 6", "　TVBS", "爱尔达体育4", "民視台灣台"}) {
                check(combined.decide("mixed", "other", name, false).builtIn(), "match public station alias");
            }
            for (String name : new String[]{"CCTV-1", "央卫代理", "TVBS Asia", "TVB Jade", "HBO", "翡翠台備用", "其他", "愛爾達體育10台"}) {
                check(!combined.decide("港澳台", name, name, false).selected(), "exclude mainland/foreign/bare region");
            }
            check(new ChannelRules("", "a".repeat(4096), true).decide("", "TVBS", "", false).builtIn(), "user capacity separate");
            try { new ChannelRules("", "a".repeat(4097), false); throw new AssertionError("oversize accepted"); }
            catch (IllegalArgumentException expected) { check(true, "oversize rejected"); }
        } finally { Locale.setDefault(previous); }

        var resume = new WarmResume(120_000);
        resume.networkChanged(1);
        check(resume.enter(HOME, 0, false) == null, "real cold start not forced recovery");
        resume.leave(HOME, 100);
        var home = resume.enter(HOME, 120_101, false);
        check(home.trigger() == WarmResume.Trigger.LONG_BACKGROUND && resume.accepts(home), "long background");
        resume.leave(HOME, 120_109);
        check(!resume.finish(home, true), "background cannot finish");
        resume.networkChanged(2);
        var live = resume.enter(LIVE, 120_190, false);
        check(live.trigger() == WarmResume.Trigger.NETWORK_REPLACED, "network switch");
        resume.leave(HOME, 120_200);
        check(resume.accepts(live), "late old Home stop ignored");
        resume.networkChanged(3);
        check(!resume.accepts(live), "replacement invalidates in-flight");
        var video = resume.enter(VIDEO, 120_210, false);
        check(video != null && resume.finish(video, true), "new playback owns recovery");
        check(resume.enter(VIDEO, 120_220, false) == null, "same epoch no duplicate");
        resume.leave(VIDEO, 120_230);
        video = resume.enter(VIDEO, 120_240, true);
        check(video.trigger() == WarmResume.Trigger.WARM_REENTRY, "back-exit re-entry can revalidate");
        check(resume.finish(video, false) && resume.enter(VIDEO, 120_300, false) != null, "retry not consumed");

        var firstInteractive = new WarmResume(90_000);
        firstInteractive.networkChanged(1, true); // offline -> Wi-Fi before display is interactive
        firstInteractive.networkChanged(2, true); // followed by Ethernet, not two refreshes
        var firstVideo = firstInteractive.enter(VIDEO, 200, false);
        check(firstVideo != null && firstVideo.trigger() == WarmResume.Trigger.NETWORK_REPLACED &&
                firstVideo.networkEpoch() == 2 && firstInteractive.finish(firstVideo, true), "real pre-display replacement");
        check(firstInteractive.enter(VIDEO, 201, false) == null, "no duplicate cold renewal");
        var firstCatalogue = firstInteractive.enter(HOME, 202, false);
        check(firstCatalogue != null && firstInteractive.finish(firstCatalogue, true), "independent Home recovery");

        var independent = new WarmResume(120_000);
        independent.networkChanged(1);
        independent.enter(LIVE, 0, false);
        independent.networkChanged(2);
        var playerRenewal = independent.enter(LIVE, 100, false);
        check(independent.finish(playerRenewal, true), "Live recovers without taking Home's identity");
        var firstHome = independent.enter(HOME, 200, false);
        check(firstHome != null && firstHome.trigger()==WarmResume.Trigger.NETWORK_REPLACED, "Home reset remains owed after Live");
        check(independent.finish(firstHome,false) && independent.enter(HOME,300,false)!=null, "Home readiness denial does not consume epoch");
        var sleeping = new WarmResume(90_000);
        sleeping.networkChanged(7);
        sleeping.enter(HOME, 100, false);
        sleeping.leave(HOME, 110);
        sleeping.enter(LIVE, 120, false);
        sleeping.leave(LIVE, 125);
        sleeping.displayWoke();
        var resumedPlayer = sleeping.enter(LIVE, 130, false);
        check(resumedPlayer != null && sleeping.finish(resumedPlayer, true), "same-network player wake");
        check(sleeping.enter(VIDEO, 135, false) == null, "Home debt does not interrupt a second player");
        var owed = sleeping.enter(HOME, 140, false);
        check(owed != null && owed.trigger() == WarmResume.Trigger.WARM_REENTRY && owed.networkEpoch() == 7,
                "Home wake does not synthesize a network replacement");
        check(sleeping.finish(owed, false), "Home not yet ready");
        check(sleeping.enter(LIVE, 145, false) == null, "Home deferral stays on Home");
        var retried = sleeping.enter(HOME, 150, false);
        check(retried != null && sleeping.finish(retried, true) && sleeping.enter(HOME, 160, false) == null,
                "only a successful Home callback discharges this wake");
        var screen = new ScreenWake();
        screen.attach(7,true);
        check(screen.isInteractive() && screen.observe(7,true)==ScreenWake.Change.NONE, "cold resumed display doesn't synthesize a wake");
        check(screen.observe(7,false)==ScreenWake.Change.SUSPENDED && !screen.isInteractive(), "owned screen-off freezes delivery");
        check(screen.observe(7,false)==ScreenWake.Change.NONE, "duplicate screen-off ignored");
        check(screen.observe(6,true)==ScreenWake.Change.NONE, "callback from abandoned registration ignored");
        check(screen.observe(7,true)==ScreenWake.Change.WOKE && screen.observe(7,true)==ScreenWake.Change.NONE, "one wake for a real display cycle");
        screen.detach();
        check(!screen.active(7) && screen.observe(7,true)==ScreenWake.Change.NONE, "paused activity cannot wake via late broadcast");
        screen.attach(8,false);
        check(screen.observe(7,true)==ScreenWake.Change.NONE && screen.observe(8,true)==ScreenWake.Change.WOKE, "currently resumed owner alone is eligible");

        var links=new NetworkObservation<String>();
        var shapeA=new NetworkObservation.Shape(Set.of("dns-a","dns-b"),Set.of("route-a"),"wlan0");
        var reordered=new NetworkObservation.Shape(Set.of("dns-b","dns-a"),Set.of("route-a"),"wlan0");
        var shapeB=new NetworkObservation.Shape(Set.of("dns-b","dns-c"),Set.of("route-a"),"wlan0");
        var shapeC=new NetworkObservation.Shape(Set.of("dns-b","dns-c"),Set.of("route-b"),"wlan0");
        check(links.submit("network-one",shapeA), "initial link observed");
        check(!links.submit("network-one",reordered), "cosmetic DNS reorder ignored");
        check(!links.submit("network-one",null), "transient missing LinkProperties defers");
        check(links.submit("network-one",shapeB), "DNS A to unknown to B keeps last-known baseline");
        check(links.submit("network-one",shapeC), "meaningful default route change on same network");
        check(links.submit("network-two",shapeC), "replaced default network recognized with same DNS");
        check(!NetworkObservation.isMeaningfulDefaultRoute(false,false) && !NetworkObservation.isMeaningfulDefaultRoute(true,true)
            && NetworkObservation.isMeaningfulDefaultRoute(true,false), "only relevant default routes enter identity");

        var media = new PlaybackOwnership();
        var direct = media.begin(DIRECT, false);
        check(media.canDeliver(direct, DIRECT), "original direct playback");
        var needingProxy = media.begin(XRAY, false);
        check(!media.canDeliver(direct, DIRECT) && !media.canDeliver(needingProxy, DIRECT), "retire old; no implicit direct");
        check(!media.canDeliver(needingProxy, XRAY), "wait for acknowledged proxy");
        check(media.acknowledgeProxy(needingProxy, true) && media.canDeliver(needingProxy, XRAY), "current generation ready");
        media.retire();
        check(!media.canDeliver(needingProxy, XRAY) && !media.acknowledgeProxy(needingProxy, true), "no stale start");
        var transport = new TransportEpoch();
        check(!transport.claim(0) && transport.claim(17) && transport.markActive(17), "current Binder ownership");
        check(transport.claim(19) && !transport.claim(18) && transport.retire()==17, "new activity supersedes stale START");
        check(!transport.markActive(18) && transport.markActive(19) && !transport.owns(17), "old STOP cannot retire replacement");
        check(transport.retire()==19 && !transport.claim(19), "duplicate START not reactivated after STOP");
        check(transport.claim(25) && !transport.claim(24) && !transport.owns(25), "failed newer START does not restore older ownership");
        for (String literal : new String[]{"localhost","media.local.","tv.home.arpa","127.0.0.1","192.168.0.1","100.64.0.1",
                "169.254.1.5","198.51.100.3","127.001","::ffff:127.0.0.1","::1","fd00::1","fe80::1","2001:db8:0::1","ff00::1"}) {
            check(!RemoteMediaAddress.isPublicTarget(literal), "do not proxy LAN/reserved address: "+literal);
        }
        for (String literal : new String[]{"Media.CDN-example.org.","17.17.17.17","260e:0:0:1::1"}) {
            check(RemoteMediaAddress.isPublicTarget(literal), "syntactic global-only check (no network)");
        }
        String base="vless://00000000-0000-4000-8000-000000000001@media.invalid:443?security=tls";
        String other="vless://00000000-0000-4000-8000-000000000002@other.invalid:443?security=tls";
        String testPin="AB".repeat(32);
        check(DraftInput.singleShare("  \r\n"+base+"#標題 有空白\r\n").equals(base+"#標題 有空白"), "copy-only surrounding whitespace");
        check(DraftInput.singleShare("VMESS://e30=").equals("vmess://e30="), "scheme case lets the native legacy entry validate");
        check(DraftInput.singleShare("ss://c3ludGhldGlj").equals("ss://c3ludGhldGlj"), "admit legacy SS shape without claiming config pass");
        check(DraftInput.singleShare("HY2://synthetic@media.invalid:443,2000-2005").startsWith("hy2://"),"legacy Hysteria port hop stays intact");
        check(DraftInput.fingerprint("  "+testPin+" ").equals(testPin.toLowerCase(Locale.ROOT)), "explicit 32-byte fingerprint format");
        check(DraftInput.sameShare(base+"#old",base+"#new"), "display label edits do not unlock a pin");
        check(!DraftInput.sameShare(base,other), "different share doesn't inherit draft pin");
        check(DraftInput.needsPinReset(base+"#old",testPin,base+"#new",""), "cannot silently drop saved pin on the same share");
        check(DraftInput.needsPinReset(base,testPin,base,"cd".repeat(32)), "different fingerprint requires reset");
        check(!DraftInput.needsPinReset(base,testPin,base,testPin.toLowerCase(Locale.ROOT)), "identical fingerprint case stable");
        check(!DraftInput.needsPinReset(base,"",base,testPin), "first deliberately supplied fingerprint permitted");
        check(!DraftInput.needsPinReset(base,testPin,other,""), "different explicitly chosen share is separate configuration");
        for(String bad : new String[]{"", "https://media.invalid/synthetic-subscription", "content://files/draft",
                "{\"outbounds\":[]}", "unknown://value", base+"\n"+other, base+"\u2028"+other, base+"\u200B",
                "\u0000"+base, base+"#\uD800", base+"?a=with space", base+"#"+"台".repeat(6000)}) {
            try { DraftInput.singleShare(bad); throw new AssertionError("invalid clipboard draft accepted"); }
            catch(IllegalArgumentException rejected) { check(true,"reject invalid, batch, malformed or oversized draft"); }
        }
        try { DraftInput.fingerprint("zz".repeat(32)); throw new AssertionError("invalid fingerprint accepted"); }
        catch(IllegalArgumentException rejected) { check(true,"invalid fingerprint is not trusted"); }
        String[] transientPreference={"old"};
        int[] restoring={0};
        var outcome=SettingWrites.attempt(() -> {transientPreference[0]="new"; return true;},
                () -> {restoring[0]++;return false;});
        check(outcome==SettingWrites.Outcome.CONFIRMED && restoring[0]==0,"confirmed preference write not rolled back");
        outcome=SettingWrites.attempt(() -> {transientPreference[0]=null;return false;},
                () -> {transientPreference[0]="old";restoring[0]++;return true;});
        check(outcome==SettingWrites.Outcome.RESTORED && "old".equals(transientPreference[0]),"failed clear restores old in-process profile");
        outcome=SettingWrites.attempt(() -> {transientPreference[0]="possibly only in memory";return false;},() -> false);
        check(outcome==SettingWrites.Outcome.UNCONFIRMED,"failed rollback cannot authorize a configuration");
        outcome=SettingWrites.attempt(() -> {throw new IllegalStateException("synthetic");},() -> true);
        check(outcome==SettingWrites.Outcome.RESTORED,"exception also attempts safe rollback");
        var epochs = new SettingsEpoch();
        var oldEditor = epochs.openEditor();
        var discarded = epochs.begin(oldEditor);
        var currentEditor = epochs.openEditor();
        var attempt = epochs.begin(currentEditor);
        final int[] writes = {0};
        check(!epochs.commit(discarded, () -> writes[0]++) && writes[0]==0, "old editor cannot save, even equal values");
        var retry = epochs.begin(currentEditor);
        check(retry.sequence() > attempt.sequence() && !epochs.commit(attempt, () -> writes[0]++), "late ack after retry rejected");
        check(epochs.commit(retry, () -> writes[0]++) && !epochs.commit(retry, () -> writes[0]++), "exact once matching ack");
        var removed = epochs.begin(currentEditor);
        epochs.close(currentEditor);
        check(!epochs.current(removed) && !epochs.commit(removed, () -> writes[0]++) && writes[0]==1, "dismiss invalidates pending operations");
        System.out.println("PASS_593_POLICY_CONTRACT " + count + " JVM_ONLY");
    }
}
