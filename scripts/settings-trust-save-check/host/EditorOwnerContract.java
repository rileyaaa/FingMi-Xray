// SPDX-License-Identifier: GPL-3.0-only
package com.fingmi593.tv;

import static com.fingmi593.tv.EditorProjection.*;
import com.fingmi593.policy.ChannelRules;

/** Host-only companion to extract-methods.py. No device, JNI, preferences or network. */
public final class EditorOwnerContract {
    public static void main(String[] args) {
        int passed = 0, total = 0;
        for (boolean builtin : new boolean[]{false, true})
            for (String mode : new String[]{"save", "inspect", "clear", "reset"})
                for (String owner : new String[]{"active", "hidden", "finishing", "destroyed", "replaced"}) {
                    total++;
                    var store = new TvXrayStore();
                    var input = new TvXrayStore.Value(TrustWitness.NORMAL, "", " Test , test ",
                            "Station，Station\n民視", builtin, false, false);
                    var editor = new EditorProjection(input);
                    if (owner.equals("hidden")) editor.dialog.showing = false; // dismissal notice still queued
                    if (owner.equals("finishing")) editor.activity.finishing = true;
                    if (owner.equals("destroyed")) editor.activity.destroyed = true;
                    if (owner.equals("replaced")) new EditorProjection(input);
                    switch (mode) {
                        case "save" -> editor.draft(true, store);
                        case "inspect" -> editor.draft(false, store);
                        case "clear" -> editor.confirmClear(store);
                        case "reset" -> editor.confirmPinReset(store);
                    }
                    boolean queued = hasWork();
                    while (hasWork()) work().run();
                    ui();
                    boolean active = owner.equals("active");
                    boolean saved = active && mode.equals("save");
                    boolean expected = queued == active && store.writes == (active && !mode.equals("inspect") ? 1 : 0)
                            && input.equals(store.value) == saved && editor.dialog.enabled
                            && editor.status.text.isEmpty() != active;
                    if (saved && store.value != null) {
                        var draft = store.value;
                        var rules = new ChannelRules(draft.groups(), draft.channels(), draft.builtin());
                        expected &= rules.decide("TEST", "", "", false).customGroup()
                                && rules.decide("", "station", "", false).customChannel()
                                && rules.decide("", "民視", "", false).customChannel()
                                && rules.decide("", "民視", "", false).builtIn() == builtin
                                && rules.decide("", "翡翠台", "", false).selected() == builtin
                                && !rules.decide("TEST", "民視", "", true).selected();
                    }
                    if (expected) passed++;
                    else System.out.println("FAIL editor owner=" + owner + " action=" + mode);
                    editor.close();
                }
        for (boolean clear : new boolean[]{false, true}) {
            total++;
            var editor = new EditorProjection(new TvXrayStore.Value(
                    TrustWitness.NORMAL, "", "Sports", "News", true, false, false));
            var store = new TvXrayStore();
            if (clear) editor.confirmClear(store);
            else editor.draft(true, store);
            work().run();
            String pending = editor.status.text;
            editor.activity.finishing = true;
            ui();
            if (store.writes == 1 && editor.status.text.equals(pending) && !editor.dialog.enabled
                    && editor.channels.getText().equals("News")) passed++;
            editor.close();
        }
        for (String mode : new String[]{"queued", "checking", "clear", "reset", "inspect"}) {
            total++;
            var editor = new EditorProjection(new TvXrayStore.Value(
                    TrustWitness.NORMAL, "", "", "News", false, false, false));
            var store = new TvXrayStore();
            int checks = Bridge.checks;
            switch (mode) {
                case "clear" -> editor.confirmClear(store);
                case "reset" -> editor.confirmPinReset(store);
                case "inspect" -> editor.draft(false, store);
                default -> editor.draft(true, store);
            }
            boolean inCheck = mode.equals("checking");
            if (inCheck) Bridge.whileChecking = editor::detach;
            else editor.detach();
            work().run(); // complete before the asynchronous dismiss notice
            ui();
            if (store.writes == 0 && Bridge.checks == checks + (inCheck ? 1 : 0)) passed++;
            else System.out.println("FAIL detached editor " + mode);
            editor.close();
        }
        total++;
        var input = new TvXrayStore.Value(TrustWitness.NORMAL, "", "", "News", true, false, false);
        var oldEditor = new EditorProjection(input);
        var latest = new EditorProjection(input);
        var store = new TvXrayStore();
        latest.draft(true, store);
        oldEditor.detach();
        oldEditor.close();
        work().run();
        ui();
        if (store.writes == 1 && latest.dialog.enabled && input.equals(store.value)) passed++;
        latest.close();
        System.out.println("TV_EDITOR_OWNER " + passed + "/" + total + " JVM; in-memory store and synthetic bridge");
        if (passed != total) throw new AssertionError("inactive editor action");
    }

    // Nested host fixtures cannot replace the production store or the Android witness.
    static final class TrustWitness {
        static final String NORMAL = "ss://fixture.invalid", OTHER = "", OLD = "", OLD_LABEL = "", BAD_NATIVE = "";
    }

    static final class TvXrayStore {
        enum State { ABSENT, READY }
        record Value(String link, String pin, String groups, String channels, boolean builtin, boolean udp, boolean fragment) {}
        record Read(State state, Value value) {}
        static class ClearPending extends RuntimeException { private static final long serialVersionUID = 1L; }
        static class PinResetRequired extends RuntimeException { private static final long serialVersionUID = 1L; }
        int writes;
        Value value;
        void saveValidated(Value input) { writes++; value = input; }
        Read read() { return new Read(value == null ? State.ABSENT : State.READY, value); }
        void clear() { writes++; value = null; }
        boolean resetVerifiedFingerprint() { writes++; return true; }
    }
}
