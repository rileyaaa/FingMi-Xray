package com.fingmi593.policy;

import java.util.Locale;
import static com.fingmi593.policy.PlaybackOwnership.Route.*;
import static com.fingmi593.policy.WarmResume.Surface.*;

public class PolicyContract {
    private static int count;
    private static void check(boolean result, String label) {
        count++;
        if (!result) throw new AssertionError(label);
    }
    public static void main(String... ignored) {
        Locale previous = Locale.getDefault();
        try {
            Locale.setDefault(Locale.forLanguageTag("tr-TR"));
            check(!new ChannelRules("", "", false).decide("", "TVBS", "", false).selected(), "OFF empty");
            check(new ChannelRules("", "", true).decide("", "TVBS", "", false).builtIn(), "ON only catalog");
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

        var media = new PlaybackOwnership();
        var direct = media.begin(DIRECT, false);
        check(media.canDeliver(direct, DIRECT), "original direct playback");
        var needingProxy = media.begin(XRAY, false);
        check(!media.canDeliver(direct, DIRECT) && !media.canDeliver(needingProxy, DIRECT), "retire old; no implicit direct");
        check(!media.canDeliver(needingProxy, XRAY), "wait for acknowledged proxy");
        check(media.acknowledgeProxy(needingProxy, true) && media.canDeliver(needingProxy, XRAY), "current generation ready");
        media.retire();
        check(!media.canDeliver(needingProxy, XRAY) && !media.acknowledgeProxy(needingProxy, true), "no stale start");
        System.out.println("PASS_593_POLICY_CONTRACT " + count + " JVM_ONLY");
    }
}
