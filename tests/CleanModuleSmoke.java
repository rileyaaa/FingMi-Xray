import com.fingmi.tvrecovery.NetworkRecoveryCoordinator;
import com.fingmi.xray.config.XrayLiveAutoRules;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

public final class CleanModuleSmoke {
    static int checks;
    static void check(boolean ok, String label) {
        checks++;
        if (!ok) throw new AssertionError(label);
    }
    static final class Host implements NetworkRecoveryCoordinator.Hooks {
        long generation = 1;
        boolean visible = true;
        boolean ready = true;
        boolean pauseAtReady;
        boolean wakeAtReady;
        Runnable clear;
        Runnable poll;
        long delay;
        int resets, clears, refreshes;
        final NetworkRecoveryCoordinator core = new NetworkRecoveryCoordinator(0, this);
        public long generation() { return generation; }
        public boolean canRecoverHome() { return visible; }
        public void cancelRequests() {}
        public void resetApiAndDns() { resets++; }
        public void clearSpiders(Runnable after) { clears++; clear = after; }
        public boolean networkReady() {
            if (pauseAtReady) { visible = false; pauseAtReady = false; }
            if (wakeAtReady) { generation++; wakeAtReady = false; }
            return ready;
        }
        public void schedule(Runnable action, long millis) {
            poll = action; delay = millis;
        }
        public void unschedule(Runnable action) { if (poll == action) poll = null; }
        public void showProgress() {}
        public void refreshHome() {
            check(visible, "REFRESH_HIDDEN");
            check(core.appliedGeneration() == generation, "REFRESH_STALE_GENERATION");
            refreshes++;
        }
        void tick(long expected) {
            check(poll != null && delay == expected, "POLL_DELAY_" + expected);
            Runnable next = poll;
            poll = null;
            next.run();
        }
        void complete() { check(clear != null, "MISSING_CLEAR"); clear.run(); }
    }
    static void recovery() {
        Host h = new Host();
        h.visible = false;
        h.core.check();
        check(h.resets == 0 && h.clears == 0 && !h.core.recovering(), "HIDDEN_INITIAL");
        h.visible = true;
        h.core.check();
        check(h.resets == 1 && h.clears == 1 && h.core.recovering(), "VISIBLE_INITIAL");
        Runnable old = h.clear;
        h.complete();
        h.tick(0);
        check(h.poll != null && h.delay == 500, "FIRST_STABILITY");
        old.run();
        check(h.delay == 500, "DUPLICATE_CLEAR_SHORTENED_DELAY");
        h.pauseAtReady = true;
        h.tick(500);
        check(h.poll == null && h.refreshes == 0 && h.core.appliedGeneration() == 0, "PAUSED_COMMIT");
        h.core.check();
        check(h.poll == null && h.clears == 1, "HIDDEN_REENTRY");
        h.visible = true;
        h.core.check();
        h.core.check();
        h.tick(0);
        check(h.refreshes == 0 && h.delay == 500, "REUSE_OLD_STABILITY");
        h.wakeAtReady = true;
        h.tick(500);
        check(h.refreshes == 0 && h.core.appliedGeneration() == 0, "STALE_GENERATION_COMMIT");
        check(h.resets == 2 && h.clears == 2, "NEW_GENERATION_NOT_RECOVERED");
        // The new generation has its own real clear watchdog. A stale completion
        // must neither cancel that timer nor substitute an immediate playback poll.
        Runnable currentWatchdog = h.poll;
        check(currentWatchdog != null && h.delay == 6_000L, "MISSING_CURRENT_WATCHDOG");
        old.run();
        check(h.poll == currentWatchdog && h.delay == 6_000L, "STALE_COMPLETION_REOPENED");
        h.complete();
        h.tick(0);
        h.tick(500);
        check(h.refreshes == 1 && h.core.appliedGeneration() == 2 && !h.core.recovering(), "LATEST_GENERATION");
        h.core.check();
        check(h.clears == 2 && h.poll == null, "REPEAT_RECOVERY");
        h.generation++;
        h.core.check();
        Runnable retired = h.clear;
        h.core.close();
        retired.run();
        check(!h.core.recovering() && h.poll == null && h.refreshes == 1, "CLOSED_OWNER_REOPENED");
        h.core.check();
        check(h.clears == 3, "CLOSED_OWNER_STARTED");
        System.out.println("PASS_REAL_COORDINATOR_SMOKE checks=" + checks);
    }
    static void rules() {
        int start = checks;
        Locale original = Locale.getDefault();
        try {
            Locale.setDefault(Locale.forLanguageTag("tr-TR"));
            var r = new XrayLiveAutoRules("  \u5e7f\u4e1c\uff0cSPORTS\n\u5e7f\u4e1c\r\n", "\u4e1c\u68ee*,A?B, X[1],I*I");
            check(r.groups().equals("\u5e7f\u4e1c,SPORTS"), "GROUP_PARSE_DEDUP");
            check(r.channels().equals("\u4e1c\u68ee*,A?B,X[1],I*I"), "CHANNEL_PARSE");
            check(r.matches("sports", null, null), "GROUP_CASE");
            check(r.matches("unknown", "\u4e1c\u68ee\u5e7c\u5e7c", null), "CHANNEL_WILDCARD");
            check(r.matches(null, "\u4e1c\u68ee", null), "WILDCARD_EMPTY_SUFFIX");
            check(r.matches(null, null, "\u4e1c\u68ee\u65b0\u95fb"), "DISPLAY_NAME");
            check(!r.matches("sports extra", "other", "other"), "GROUP_NOT_SUBSTRING");
            check(r.matches(null, "a?b", null), "LITERAL_QUESTION");
            check(!r.matches(null, "axb", null), "QUESTION_NOT_REGEX");
            check(r.matches(null, "x[1]", null), "LITERAL_BRACKET");
            check(!r.matches(null, "x1", null), "BRACKET_NOT_REGEX");
            check(r.matches(null, "iMi", null), "ROOT_LOCALE");
            check(!r.matches(null, null, null), "NULL_NO_MATCH");
            var all = new XrayLiveAutoRules(null, "*");
            check(!all.matches(null, "  \u3000", null), "STAR_NOT_BLANK");
            check(all.matches(null, "a", null), "STAR_NONBLANK");
            var off = new XrayLiveAutoRules(" ,\r\n", null);
            check(!off.matches("sports", "any", "any"), "EMPTY_DISABLED");
            var emptyOff = XrayLiveAutoRules.forPlayback("", "", false);
            var emptyOn = XrayLiveAutoRules.forPlayback("", "", true);
            var onlyUser = XrayLiveAutoRules.forPlayback("Custom", "Station*", false);
            var union = XrayLiveAutoRules.forPlayback("Custom", "Station*", true);
            check(!emptyOff.matches(null, "TVBS", null) && !emptyOff.matches("Custom", "Station1", null), "OFF_EMPTY");
            check(emptyOn.matches(null, "TVBS", null) && !emptyOn.matches("Custom", "Station1", null), "ON_EMPTY");
            check(onlyUser.matches(null, "Station1", null) && !onlyUser.matches(null, "TVBS", null), "OFF_CUSTOM");
            check(union.matches("custom", null, null) && union.matches(null, "Station2", null)
                    && union.matches(null, null, "TVBS") && !union.matches("港澳台", "CCTV-1", null), "ON_CUSTOM_UNION");
            var both = XrayLiveAutoRules.forPlayback("TVBS,tvbs", "tvbs,TVBS,MiXeD,mixed,TVBS*", true);
            check(both.groups().equals("tvbs") && both.channels().equals("mixed,tvbs*"), "DEDUP_EFFECTIVE_ONLY");
            check(both.matches("TVBS", "other", null) && both.matches(null, "TVBS other", null), "KEEP_DISJOINT_SELECTORS");
            check(new XrayLiveAutoRules("", "tvbs,TVBS,MiXeD,mixed").channels().equals("tvbs,TVBS,MiXeD,mixed"), "KEEP_STORED_SPELLING");
            check(XrayLiveAutoRules.forPlayback("", "a".repeat(4096), true).matches(null, "TVBS", null), "FULL_CUSTOM_CAPACITY");
            new XrayLiveAutoRules(null, "a".repeat(4096));
            check(true, "LIMIT_INCLUSIVE");
            try {
                new XrayLiveAutoRules("a".repeat(4097), null);
                throw new AssertionError("OVERSIZE_ACCEPTED");
            } catch (IllegalArgumentException expected) { check(true, "OVERSIZE_REJECTED"); }
        } finally { Locale.setDefault(original); }
        System.out.println("PASS_REAL_LIVE_RULES_SMOKE checks=" + (checks - start));
    }
    public static void main(String[] args) {
        recovery();
        rules();
        System.out.println("PASS_CLEAN_MODULE_SMOKE checks=" + checks);
    }
}
