// SPDX-License-Identifier: GPL-3.0-only
package com.fingmi593.tv;

import java.util.Map;
import static com.fingmi593.tv.EditorProjection.*;
import static com.fingmi593.tv.TrustWitness.*;

public final class PinConsentWitness {
    public static void main(String[] args) throws Exception {
        System.load(args[0]);
        var prefs = new FixturePreferences();
        var store = new TvXrayStore(prefs.context());

        var before = submit(store,value(NORMAL,""),true);
        check(before.dialog.enabled && prefs.writes == 1,"the prior valid profile exists");
        var oldBytes = Map.copyOf(prefs.disk);
        int beforeChecks = Bridge.checks;

        var cancel = new EditorProjection(value(OLD,PIN));
        cancel.pressSave(store); flush();
        check(cancel.approve != null && cancel.decline != null,"first manual pin requires a separate decision");
        check(Bridge.checks == beforeChecks && prefs.disk.equals(oldBytes),"no native check or write before user review");
        check(cancel.shownFingerprint.equals(PIN) &&
                cancel.shownMessage().replace("\n","").endsWith(PIN) &&
                !cancel.shownMessage().contains(OLD) && cancel.shownMessage().contains("未驗證伺服器"),
                "review displays the exact fingerprint, not the share or a trust promise");
        check(cancel.review[0] != null && cancel.review[0].negative.requestedFocus &&
                !cancel.review[0].positive.requestedFocus,"remote focus defaults to cancellation");
        var dismissed = cancel.review[0];
        dismissed.positive.focused=false;
        dismissed.positive.press(); flush();
        check(prefs.disk.equals(oldBytes) && dismissed.isShowing(),"an unfocused review cannot accept a stale click");
        dismissed.negative.press(); cancel.approve.run(); flush();
        check(prefs.disk.equals(oldBytes) && cancel.dialog.enabled && Bridge.checks == beforeChecks,
                "decline does not write and late affirmative is inert");

        for (String mode : new String[]{"edit-pin","edit-link","edit-rule","background","blurred-before-review","retired"}) {
            var stale = new EditorProjection(value(OLD,PIN));
            stale.pressSave(store); work().run();
            if (mode.equals("blurred-before-review")) stale.link.focused = false;
            if (mode.equals("retired")) new EditorProjection(value(NORMAL,""));
            ui();
            if (mode.equals("blurred-before-review") || mode.equals("retired")) {
                check(stale.approve == null,"do not show a prompt behind another owner or window");
            } else {
                check(stale.approve != null,"only an owned draft enters the actual prompt");
                switch (mode) {
                    case "edit-pin" -> stale.pin.setText(PIN2);
                    case "edit-link" -> stale.link.setText(OTHER);
                    case "edit-rule" -> stale.groups.setText("another synthetic rule");
                    case "background" -> stale.pause();
                    default -> throw new AssertionError();
                }
                stale.approve.run();
            }
            flush();
            check(prefs.disk.equals(oldBytes) && Bridge.checks == beforeChecks,
                    "a changed draft or screen cannot write: "+mode);
        }

        var suspended = new EditorProjection(value(OLD,PIN));
        suspended.pressSave(store);
        Runnable pending = work();
        suspended.pause();
        suspended.resume();
        pending.run(); flush();
        check(suspended.review[0]==null && suspended.approve==null && suspended.dialog.enabled &&
                prefs.disk.equals(oldBytes) && Bridge.checks==beforeChecks,
                "do not reopen a retired confirmation when the queued preflight reaches a resumed editor");

        var windowLost = new EditorProjection(value(OLD,PIN));
        windowLost.activity.badWindowToken=true;
        windowLost.pressSave(store); flush();
        check(windowLost.review[0]==null && windowLost.dialog.enabled && prefs.disk.equals(oldBytes),
                "losing the window before showing does not crash or save");
        windowLost.approve.run(); flush();
        check(Bridge.checks==beforeChecks && prefs.disk.equals(oldBytes),"a lost dialog cannot later accept");

        var reviewed = new EditorProjection(value(OLD,PIN));
        reviewed.pressSave(store); flush();
        check(reviewed.approve!=null && prefs.writes == 1,"a subsequent genuine review is still required");
        reviewed.link.focused=false; // the child dialog, not its parent, is now focused
        var affirmative = reviewed.review[0];
        affirmative.positive.press(); affirmative.positive.press();
        reviewed.approve.run(); reviewed.decline.run(); flush();
        check(read(store).equals(value(OLD,PIN)) && prefs.writes == 2 && Bridge.checks == beforeChecks + 1,
                "same reviewed draft submits once through the existing store");
        var reviewedBytes = Map.copyOf(prefs.disk);

        var wrong = new EditorProjection(value(OLD_LABEL,PIN2));
        wrong.pressSave(store); flush();
        check(wrong.approve == null && wrong.status.text.contains("清除舊指紋") && prefs.disk.equals(reviewedBytes),
                "ordinary Save cannot replace another fingerprint for the same share");
        var label = new EditorProjection(value(OLD_LABEL,PIN));
        label.pressSave(store); flush();
        check(label.approve == null && read(store).equals(value(OLD_LABEL,PIN)) && prefs.writes == 3,
                "no second prompt for the same stored pin after a display-label edit");
        label.confirmPinReset(store); flush();
        check(read(store).pin().isEmpty() && prefs.writes == 4,"explicit reset still clears only the existing manual pin");
        label.pin.setText(PIN2);
        label.pressSave(store); flush();
        check(label.approve != null && prefs.writes == 4,"a replacement needs its own review after Reset");
        label.approve.run(); flush();
        check(read(store).equals(value(OLD_LABEL,PIN2)) && prefs.writes == 5,"explicitly reviewed replacement saved normally");

        System.out.println("TV_LOCAL_PIN_CONFIRMATION "+checked+" JVM assertions; no certificate retrieval, no network and no native validation");
    }

    private static void flush() {
        for (int n=0;n<8;n++) {
            ui();
            if (!hasWork()) return;
            work().run();
        }
        throw new AssertionError("fixture did not settle");
    }
}
