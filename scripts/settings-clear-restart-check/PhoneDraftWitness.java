// SPDX-License-Identifier: GPL-3.0-only
package com.fingmi593.tv;

import com.fingmi593.policy.PhoneDraft;
import com.fingmi593.policy.SettingsEpoch;

import java.util.concurrent.atomic.AtomicBoolean;

/** Host test. A received draft must not edit or persist until the respective TV actions. */
final class PhoneDraftWitness {
    private static final long OPEN = 73L;
    private static final String OLD = "vless://00000000-0000-4000-8000-000000000037@profile.invalid:443";
    private static final String NEXT = OLD.replace("profile.invalid", "phone-draft.invalid") + "#新草稿";
    private static final String GROUP = "PhoneGroup，測試一";
    private static final String CHANNEL = "PhoneChannel，測試二";
    private static final TvXrayStore.Value INITIAL = new TvXrayStore.Value(OLD, "12".repeat(32),
            "LocalGroup", "LocalChannel", true, false, true);

    private static void expect(boolean ok, String reason) {
        if (!ok) throw new AssertionError(reason);
    }

    private static void noEcho(String message) {
        for (String marker : new String[]{"invalid", "PhoneGroup", "PhoneChannel", "LocalGroup",
                "LocalChannel", "vless://", "新草稿", INITIAL.pin()})
            expect(!message.contains(marker), "UI echoed input");
    }

    private static TvXrayStore.Value expected(String mode) {
        String link = switch (mode) {
            case "share" -> NEXT;
            case "label" -> OLD + "#新草稿";
            default -> OLD;
        };
        String group = switch (mode) {
            case "rules", "group", "clear-channels" -> GROUP;
            case "clear-groups", "clear-both" -> "";
            default -> INITIAL.groups();
        };
        String channel = switch (mode) {
            case "rules", "channel", "clear-groups" -> CHANNEL;
            case "clear-channels", "clear-both" -> "";
            default -> INITIAL.channels();
        };
        return new TvXrayStore.Value(link, mode.equals("share") ? "" : INITIAL.pin(), group, channel,
                INITIAL.builtin(), INITIAL.udp(), INITIAL.fragment());
    }

    private static void checkFields(EditorProjection form, TvXrayStore.Value value) {
        expect(form.link.text.equals(value.link()) && form.pin.text.equals(value.pin())
                && form.groups.text.equals(value.groups()) && form.channels.text.equals(value.channels())
                && form.builtin.isChecked() == value.builtin() && form.udp.isChecked() == value.udp()
                && form.fragment.isChecked() == value.fragment(), "editor field mismatch");
        noEcho(form.status.text);
    }

    private static boolean offer(PhoneDraft draft, boolean share, TvXrayStore.Value target, long now) {
        return share ? draft.offerShare(now, "  " + target.link() + "\r\n")
                : draft.offerRules(now, target.groups(), target.channels());
    }

    private static void receive(EditorProjection form, String mode, boolean reviewOnly) {
        var target = expected(mode);
        var epoch = new SettingsEpoch();
        var owner = epoch.openEditor();
        boolean share = !OLD.equals(target.link());
        var kind = share ? PhoneDraft.Kind.SHARE : PhoneDraft.Kind.RULES;
        var scope = switch (mode) {
            case "share", "label" -> PhoneDraft.Review.SHARE;
            case "clear-groups" -> PhoneDraft.Review.CLEAR_GROUPS;
            case "clear-channels" -> PhoneDraft.Review.CLEAR_CHANNELS;
            case "clear-both" -> PhoneDraft.Review.CLEAR_BOTH;
            default -> PhoneDraft.Review.RULES;
        };
        var draft = new PhoneDraft(epoch, owner, kind, OPEN);
        int[] calls = {0};
        java.util.function.Consumer<String> put = value -> { calls[0]++; form.link.setText(value); };
        java.util.function.BiConsumer<String,String> both = (g,c) -> {
            calls[0]++;
            form.groups.setText(g);
            form.channels.setText(c);
        };
        expect(draft.active(OPEN) && !draft.pending(OPEN) && draft.review(OPEN) == PhoneDraft.Review.NONE,
                "new draft not empty");
        expect(!draft.confirmShare(OPEN, put) && !draft.confirmRules(OPEN, both), "nothing to confirm");
        if (share) {
            expect(!draft.offerRules(OPEN + 2, GROUP, CHANNEL), "wrong payload");
            for (String bad : new String[]{"", "https://phone-draft.invalid", OLD + "\n" + NEXT,
                    NEXT + "界".repeat(6000)})
                expect(!draft.offerShare(OPEN + 3, bad), "invalid share accepted");
        } else {
            expect(!draft.offerShare(OPEN + 2, NEXT), "wrong payload");
            expect(!draft.offerRules(OPEN + 3, null, CHANNEL)
                    && !draft.offerRules(OPEN + 3, GROUP, null), "partial rules accepted");
            expect(!draft.offerRules(OPEN + 4, GROUP, "X".repeat(4097)), "oversized channel");
            expect(!draft.offerRules(OPEN + 5, "X".repeat(4097), CHANNEL), "oversized group");
            expect(!draft.offerRules(OPEN + 6, GROUP, "x\u0001"), "invalid control accepted");
        }
        expect(calls[0] == 0 && !draft.pending(OPEN + 7)
                && draft.review(OPEN + 7) == PhoneDraft.Review.NONE, "bad input reached editor");
        checkFields(form, INITIAL);
        expect(offer(draft, share, target, OPEN + 8) && draft.pending(OPEN + 9)
                && draft.review(OPEN + 9) == scope, "offer did not reach pending review");
        noEcho(draft.toString());
        noEcho(scope.toString());
        expect(!draft.offerShare(OPEN + 10, OLD) && !draft.offerRules(OPEN + 10, "other", "other")
                && draft.review(OPEN + 11) == scope, "pending draft replaced");
        expect(share ? !draft.confirmRules(OPEN + 12, both) : !draft.confirmShare(OPEN + 12, put),
                "wrong confirmation");
        checkFields(form, INITIAL);
        expect(calls[0] == 0 && draft.pending(OPEN + 13), "received input must not edit until TV confirmation");
        if (reviewOnly) {
            draft.cancel();
            expect(!draft.pending(OPEN + 14) && draft.review(OPEN + 14) == PhoneDraft.Review.NONE
                    && !draft.confirmShare(OPEN + 14, put) && !draft.confirmRules(OPEN + 14, both)
                    && calls[0] == 0, "cancelled before TV confirmation");
            checkFields(form, INITIAL);
            return;
        }
        long now = OPEN + PhoneDraft.TTL_MS - 1;
        boolean accepted = share ? draft.confirmShare(now, put) : draft.confirmRules(now, both);
        expect(accepted && calls[0] == 1 && !draft.active(now) && !draft.pending(now)
                && draft.review(now) == PhoneDraft.Review.NONE, "one-shot confirm");
        expect(!draft.confirmShare(now, put) && !draft.confirmRules(now, both)
                && calls[0] == 1, "duplicate confirmation");
        checkFields(form, target);
        for (String loss : new String[]{"timeout", "cancel", "replace", "exit", "supersede", "clock"}) {
            owner = epoch.openEditor();
            var late = new PhoneDraft(epoch, owner, kind, OPEN);
            expect(offer(late, share, target, OPEN + 1), "no late offer");
            long when = OPEN + 2;
            switch (loss) {
                case "timeout" -> when = OPEN + PhoneDraft.TTL_MS;
                case "cancel" -> late.cancel();
                case "replace" -> epoch.openEditor();
                case "exit" -> epoch.close(owner);
                case "supersede" -> epoch.begin(owner);
                case "clock" -> when = OPEN - 1;
                default -> throw new AssertionError();
            }
            expect(!late.confirmShare(when, put) && !late.confirmRules(when, both)
                    && !late.pending(when) && late.review(when) == PhoneDraft.Review.NONE
                    && !offer(late, share, target, OPEN + 2)
                    && calls[0] == 1, "late input changed editor");
            checkFields(form, target);
        }
    }

    static void run(TvXrayStore store, String mode, String phase, Runnable rejectOnce) throws Exception {
        if (phase.equals("seed")) {
            expect(store.read().state() == TvXrayStore.State.ABSENT, "not blank");
            store.saveValidated(INITIAL);
            return;
        }
        boolean reopen = phase.equals("reopen");
        var before = store.read();
        expect(before.state() == TvXrayStore.State.READY
                && before.value().equals(reopen ? expected(mode) : INITIAL), "durable data mismatch");
        var form = new EditorProjection(before.value());
        checkFields(form, before.value());
        if (reopen) { form.close(); return; }

        var media = TvXrayStore.mediaEpoch();
        var playing = new AtomicBoolean();
        int[] invalidations = {0};
        Runnable stop = () -> { playing.set(false); invalidations[0]++; };
        expect(media.register(stop) && media.activate(playing), "media owner");
        boolean reviewOnly = phase.equals("review-only");
        receive(form, mode, reviewOnly);
        expect(!EditorProjection.hasWork() && store.read().equals(before) && media.current()
                && playing.get() && invalidations[0] == 0, "pre-confirm side effects");
        if (reviewOnly) {
            form.close();
            media.unregister(stop);
            return;
        }
        EditorProjection.Bridge.expectedWire = expected(mode).link();
        form.draft(false, store);
        EditorProjection.work().run();
        EditorProjection.ui();
        checkFields(form, expected(mode));
        expect(form.status.text.contains("沒有儲存") && store.read().equals(before)
                && media.current() && invalidations[0] == 0, "inspection mutated preferences");
        if (!phase.equals("cancel")) {
            if (phase.equals("rollback")) rejectOnce.run();
            if (phase.equals("close-during-save")) EditorProjection.Bridge.whileChecking = form::detach;
            form.draft(true, store);
            EditorProjection.work().run();
            EditorProjection.ui();
            checkFields(form, expected(mode));
            if (phase.equals("save")) expect(form.status.text.startsWith("已儲存"), "missing save receipt");
            else expect(!form.status.text.startsWith("已儲存"), "incorrect save receipt");
        }
        form.close();
        boolean saved = phase.equals("save");
        expect(store.read().value().equals(saved ? expected(mode) : INITIAL)
                && media.current() != saved && playing.get() != saved
                && invalidations[0] == (saved ? 1 : 0), "save/rollback/selection boundary");
        media.unregister(stop);
    }
}
