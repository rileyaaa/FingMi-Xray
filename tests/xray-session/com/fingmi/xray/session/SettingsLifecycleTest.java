package com.fingmi.xray.session;

import android.content.Context;
import android.os.Handler;

import com.fingmi.xray.service.XrayOperation;
import com.fingmi.xray.config.XrayPreferences;
import com.fingmi.xray.test.Trace;

/** Released settings-side Binder generation and callback ordering contract. */
public final class SettingsLifecycleTest {

    private static void check(boolean value, String message) {
        if (!value) throw new AssertionError(message);
    }

    private static void before(String earlier, String later) {
        int a = Trace.indexOf(earlier);
        int b = Trace.indexOf(later);
        check(a >= 0, "missing trace: " + earlier + " in " + Trace.events());
        check(b >= 0, "missing trace: " + later + " in " + Trace.events());
        check(a < b, earlier + " did not happen before " + later + ": " + Trace.events());
    }

    private static XraySettingsController fresh(XraySettingsController.Listener listener) {
        Handler.reset();
        XrayPreferences.udpEnabled = false;
        XrayPreferences.liveBuiltin = false; XrayPreferences.liveGroups = ""; XrayPreferences.liveChannels = "";
        XrayPreferences.tlsFragmentEnabled = false;
        Trace.reset();
        com.fingmi.xray.config.XrayPreferences.configured = true;
        com.fingmi.xray.config.XrayPreferences.throwClearAfterRemoval = false;
        com.fingmi.xray.config.XrayPreferences.throwShareLinkLinkage = false;
        XraySettingsController controller =
                new XraySettingsController(new Context(), listener);
        Trace.reset();
        return controller;
    }

    private static void receipt(XraySettingsController controller, long id, int operation, boolean success) {
        controller.onResult(new XrayResult(id, operation, success, 0, -1L, ""));
    }

    private static void deleteWaitsForMatchingReset() throws Exception {
        XraySettingsController controller = fresh((id, op, ok, latency, message) -> Trace.add("listener:" + ok));
        XrayServiceClient page = XrayServiceClient.last;
        long id = controller.delete(() -> Trace.add("ui:clear"));
        check(controller.hasPendingDeletion(), "delete intent not durable before dispatch");
        Handler.advance(0);
        XrayServiceClient.Request request = XrayServiceClient.last.latest();
        check(request.operationId == id && request.operation == XrayOperation.RESET_SECURITY, "RESET identity");
        check(page.disconnects == 0 && page.cancellations == 0, "page transport owns durable deletion");
        before("client:create", "client:execute:" + XrayOperation.RESET_SECURITY);
        check(controller.isConfigured() && !Trace.events().contains("preferences:clear")
                && !Trace.events().contains("ui:clear"), "local deletion preceded remote receipt");
        try { controller.save("trojan://replacement@example.invalid:443", false); throw new AssertionError("Save accepted during RESET"); }
        catch (IllegalStateException expected) { }
        check(!Trace.events().contains("preferences:save"), "Save during RESET");
        XrayServiceClient reset = XrayServiceClient.last;
        reset.emit(id + 1, XrayOperation.RESET_SECURITY, true);
        reset.emit(id, XrayOperation.TEST, true);
        check(controller.isConfigured() && controller.hasActiveOperation(), "wrong receipt cleared storage");
        // The service owns durable completion before emitting its receipt.
        reset.finishDelete();
        before("client:execute:" + XrayOperation.RESET_SECURITY, "preferences:clear");
        before("preferences:clear", "ui:clear");
        before("ui:clear", "listener:true");
        check(!controller.isConfigured() && !controller.hasActiveOperation(), "matching success did not clear");
        Trace.reset();
        reset.emit(id, XrayOperation.RESET_SECURITY, true);
        check(!Trace.events().contains("preferences:clear") && !Trace.events().contains("ui:clear"), "duplicate receipt repeated delete");
    }

    private static void resetFailureAndLateResultsPreserveSettings() throws Exception {
        for (String mode : new String[] {"failure", "timeout", "connection", "cancel", "abandon", "close"}) {
            int[] clears = {0};
            XraySettingsController controller = fresh((id, op, ok, latency, message) -> {});
            long id = controller.delete(() -> clears[0]++);
            Handler.advance(0);
            XrayServiceClient job = XrayServiceClient.last;
            switch (mode) {
                case "failure": job.emit(id, XrayOperation.RESET_SECURITY, false); break;
                case "timeout": Handler.advance(45_000L); break;
                case "connection": job.listener.onConnectionFailure(id, "synthetic Binder death"); break;
                case "cancel": controller.cancel(); break;
                case "abandon": controller.abandon(); break;
                case "close": controller.close(); break;
                default: throw new AssertionError(mode);
            }
            check(controller.isConfigured() && controller.hasPendingDeletion() && clears[0] == 0 && !controller.hasActiveOperation(),
                    mode + " lost pending deletion or cleared local settings");
            check(job.cancellations == 0, mode + " cancelled durable deletion");
            job.emit(id, XrayOperation.RESET_SECURITY, true);
            check(controller.isConfigured() && controller.hasPendingDeletion() && clears[0] == 0, mode + " late unconfirmed receipt cleared settings");
        }
        int[] oldClears = {0}, newClears = {0};
        XraySettingsController controller = fresh((id, op, ok, latency, message) -> {});
        long old = controller.delete(() -> oldClears[0]++);
        Handler.advance(0);
        XrayServiceClient oldJob = XrayServiceClient.last;
        oldJob.emit(old, XrayOperation.RESET_SECURITY, false);
        long newer = controller.delete(() -> newClears[0]++);
        Handler.advance(0);
        XrayServiceClient newJob = XrayServiceClient.last;
        check(newer != old, "retry did not acquire a fresh operation ID");
        oldJob.emit(old, XrayOperation.RESET_SECURITY, true);
        check(controller.isConfigured() && oldClears[0] == 0 && newClears[0] == 0
                && controller.hasActiveOperation(), "old receipt destroyed newer reset");
        newJob.finishDelete();
        check(!controller.isConfigured() && oldClears[0] == 0 && newClears[0] == 1, "new matching receipt not delivered once");
    }

    private static void partialLocalDeleteAfterRemoteSuccess() throws Exception {
        XraySettingsController controller = fresh((id, op, ok, latency, message) -> Trace.add("listener:" + ok));
        XrayPreferences.throwClearAfterRemoval = true;
        int[] clears = {0};
        long id = controller.delete(() -> clears[0]++);
        Handler.advance(0);
        check(controller.isConfigured() && clears[0] == 0, "partial deletion started before success");
        XrayServiceClient.last.finishDelete();
        check(!XrayPreferences.configured && controller.hasPendingDeletion() && clears[0] == 0 && !controller.hasActiveOperation()
                && Trace.events().contains("listener:false"), "partial local deletion result not surfaced or draft cleared");
        try { controller.test("trojan://replacement@example.invalid:443", false); throw new AssertionError("TEST admitted during incomplete deletion"); }
        catch (IllegalStateException expected) { }
        XrayPreferences.throwClearAfterRemoval = false;
        controller.delete(() -> clears[0]++); Handler.advance(0); XrayServiceClient.last.finishDelete();
        check(!controller.isConfigured() && !controller.hasPendingDeletion() && clears[0] == 1, "partial deletion retry not completed");
    }

    private static void localClearCallbackFailureAndReentry() throws Exception {
        int[] calls = {0};
        XraySettingsController controller = fresh((id, op, ok, latency, message) -> Trace.add("listener:" + ok));
        long id = controller.delete(() -> { calls[0]++; throw new IllegalStateException("fixture UI error"); });
        Handler.advance(0); XrayServiceClient.last.finishDelete();
        check(calls[0] == 1 && !controller.isConfigured() && !controller.hasActiveOperation()
                && Trace.events().contains("listener:true"), "callback failure stranded reset");
        for (boolean partial : new boolean[] {false, true}) {
            XraySettingsController[] holder = new XraySettingsController[1];
            XrayServiceClient[] replacement = new XrayServiceClient[1];
            holder[0] = fresh((rid, op, ok, latency, message) -> {});
            XrayPreferences.throwClearAfterRemoval = partial;
            Runnable callback = () -> {
                holder[0].abandon();
                holder[0].test("trojan://replacement@example.invalid:443", false);
                replacement[0] = XrayServiceClient.last;
            };
            long owned = holder[0].delete(callback);
            Handler.advance(0); XrayServiceClient.last.finishDelete();
            if (partial) {
                check(replacement[0] == null && holder[0].hasPendingDeletion(), "partial deletion delivered a successful UI callback");
                XrayPreferences.throwClearAfterRemoval = false;
                holder[0].delete(callback); Handler.advance(0); XrayServiceClient.last.finishDelete();
            }
            check(replacement[0] != null && holder[0].hasActiveOperation()
                    && XrayServiceClient.last == replacement[0] && replacement[0].requests.size() == 1
                    && replacement[0].disconnects == 0, "local callback displaced newer owner");
        }
    }

    private static void phoneAbandonDoesNotRemoteCancel() {
        XraySettingsController controller = fresh((id, op, ok, latency, message) -> {});
        controller.test("trojan://synthetic@example.invalid:443", false);
        Trace.reset();
        controller.abandon();
        check(!Trace.events().contains("client:cancel:" + XrayOperation.TEST),
                "phone import sent a remote TEST cancel");
        before("client:disconnect", "client:create");
    }

    private static void timeoutNotifiesBeforeCancel() {
        XraySettingsController controller = fresh((id, op, ok, latency, message) ->
                Trace.add("listener:timeout"));
        controller.test("trojan://synthetic@example.invalid:443", false);
        Trace.reset();
        Handler.advance(45_000L);
        before("listener:timeout", "client:cancel:" + XrayOperation.TEST);
        before("client:cancel:" + XrayOperation.TEST, "client:create");
    }

    private static void resultNotifiesBeforeClientReplacement() {
        XraySettingsController controller = fresh((id, op, ok, latency, message) ->
                Trace.add("listener:result"));
        controller.test("trojan://synthetic@example.invalid:443", false);
        XrayServiceClient.Request request = XrayServiceClient.last.latest();
        Trace.reset();
        controller.onResult(new XrayResult(
                request.operationId,
                request.operation,
                true,
                0,
                12L,
                ""));
        before("listener:result", "client:disconnect");
        before("client:disconnect", "client:create");
    }

    private static void throwingTimeoutListenerStillCleansOldOwner() {
        XraySettingsController controller = fresh((id, op, ok, latency, message) -> {
            throw new IllegalStateException("synthetic listener failure");
        });
        controller.test("trojan://synthetic@example.invalid:443", false);
        XrayServiceClient client = XrayServiceClient.last;
        Handler.advance(45_000L);
        check(!controller.hasActiveOperation(), "throwing timeout listener left operation active");
        check(client.cancellations == 1, "throwing timeout listener skipped remote cancel");
        check(client.disconnects >= 1, "throwing timeout listener skipped old client disconnect");
        check(XrayServiceClient.last != client, "throwing timeout listener skipped client replacement");
    }

    private static void throwingResultListenerStillReplacesOldClient() {
        XraySettingsController controller = fresh((id, op, ok, latency, message) -> {
            throw new IllegalStateException("synthetic listener failure");
        });
        controller.test("trojan://synthetic@example.invalid:443", false);
        XrayServiceClient client = XrayServiceClient.last;
        XrayServiceClient.Request request = client.latest();
        controller.onResult(new XrayResult(
                request.operationId,
                request.operation,
                true,
                0,
                12L,
                ""));
        check(!controller.hasActiveOperation(), "throwing result listener left operation active");
        check(client.disconnects == 1, "throwing result listener skipped old client disconnect");
        check(XrayServiceClient.last != client, "throwing result listener skipped client replacement");
    }

    private static void resultCallbackCanStartReplacement() {
        XraySettingsController[] holder = new XraySettingsController[1];
        boolean[] retry = {true};
        holder[0] = fresh((id, op, ok, latency, message) -> {
            if (retry[0]) {
                retry[0] = false;
                holder[0].test("trojan://replacement@example.invalid:443", false);
            }
        });
        XrayServiceClient client = XrayServiceClient.last;
        holder[0].test("trojan://synthetic@example.invalid:443", false);
        XrayServiceClient.Request first = client.latest();
        holder[0].onResult(new XrayResult(first.operationId, first.operation, true, 0, 12L, ""));
        check(holder[0].hasActiveOperation(), "result callback replacement lost active owner");
        check(XrayServiceClient.last == client, "result callback replacement client was discarded");
        check(client.requests.size() == 2, "result callback replacement request was not preserved");
        check(client.disconnects == 0, "old result disconnected replacement operation");
    }

    private static void timeoutCallbackCanStartReplacement() {
        XraySettingsController[] holder = new XraySettingsController[1];
        boolean[] retry = {true};
        holder[0] = fresh((id, op, ok, latency, message) -> {
            if (retry[0]) {
                retry[0] = false;
                holder[0].test("trojan://replacement@example.invalid:443", false);
            }
        });
        XrayServiceClient client = XrayServiceClient.last;
        holder[0].test("trojan://synthetic@example.invalid:443", false);
        Handler.advance(45_000L);
        check(holder[0].hasActiveOperation(), "timeout callback replacement lost active owner");
        check(XrayServiceClient.last == client, "timeout callback replacement client was discarded");
        check(client.requests.size() == 2, "timeout callback replacement request was not preserved");
        check(client.cancellations == 0, "old timeout cancelled replacement operation");
        check(client.disconnects == 0, "old timeout disconnected replacement operation");
    }

    private static void throwingTimeoutListenerCanStillStartReplacement() {
        XraySettingsController[] holder = new XraySettingsController[1];
        boolean[] retry = {true};
        holder[0] = fresh((id, op, ok, latency, message) -> {
            if (retry[0]) {
                retry[0] = false;
                holder[0].test("trojan://replacement@example.invalid:443", false);
            }
            throw new IllegalStateException("synthetic listener failure after replacement");
        });
        XrayServiceClient client = XrayServiceClient.last;
        holder[0].test("trojan://synthetic@example.invalid:443", false);
        Handler.advance(45_000L);
        check(holder[0].hasActiveOperation(),
                "throwing timeout listener displaced its replacement owner");
        check(XrayServiceClient.last == client,
                "throwing timeout listener replaced the replacement client");
        check(client.requests.size() == 2,
                "throwing timeout listener lost replacement request");
        check(client.cancellations == 0,
                "old timeout cancelled replacement after listener threw");
        check(client.disconnects == 0,
                "old timeout disconnected replacement after listener threw");
    }

    private static void connectionFailureCallbackCanStartReplacement() {
        XraySettingsController[] holder = new XraySettingsController[1];
        boolean[] retry = {true};
        holder[0] = fresh((id, op, ok, latency, message) -> {
            if (retry[0]) {
                retry[0] = false;
                holder[0].test("trojan://replacement@example.invalid:443", false);
            }
        });
        XrayServiceClient client = XrayServiceClient.last;
        holder[0].test("trojan://synthetic@example.invalid:443", false);
        XrayServiceClient.Request first = client.latest();
        holder[0].onConnectionFailure(first.operationId, "synthetic Binder death");
        check(holder[0].hasActiveOperation(), "connection failure replacement lost active owner");
        check(XrayServiceClient.last == client, "connection failure replacement client was discarded");
        check(client.requests.size() == 2, "connection failure replacement request was not preserved");
        check(client.disconnects == 0, "old connection failure disconnected replacement operation");
    }

    private static void unsavedFragmentTestUsesExplicitSnapshot() throws Exception {
        XraySettingsController controller = fresh((id, op, ok, latency, message) -> {});
        controller.test("trojan://synthetic@example.invalid:443", true, true);
        XrayServiceClient.Request test = XrayServiceClient.last.latest();
        check(test.udp && test.tlsFragment, "unsaved TEST options were not captured");
        check(!controller.isUdpEnabled() && !controller.isTlsFragmentEnabled(),
                "TEST unexpectedly persisted unsaved options");
        try {
            controller.save("trojan://synthetic@example.invalid:443", false, false);
            throw new AssertionError("Save started over in-flight TEST");
        } catch (IllegalStateException expected) { }
        check(test.udp && test.tlsFragment, "save mutated an in-flight TEST snapshot");
        controller.abandon();
        long save = controller.save("trojan://synthetic@example.invalid:443", true, true);
        receipt(controller, save, XrayOperation.CHECK_SAVE, true);
        controller.validate("trojan://synthetic@example.invalid:443", false, false);
        XrayServiceClient.Request validate = XrayServiceClient.last.latest();
        check(!validate.udp && !validate.tlsFragment,
                "VALIDATE read saved options instead of explicit unsaved input");
        controller.abandon();
        controller.test("trojan://synthetic@example.invalid:443", false);
        check(!XrayServiceClient.last.latest().tlsFragment,
                "legacy TEST overload unexpectedly enabled fragmentation");
    }

    private static void savedFragmentStateClearsWithNode() throws Exception {
        XraySettingsController controller = fresh((id, op, ok, latency, message) -> {});
        long save = controller.save("trojan://synthetic@example.invalid:443", true, true);
        receipt(controller, save, XrayOperation.CHECK_SAVE, true);
        check(controller.isUdpEnabled() && controller.isTlsFragmentEnabled(),
                "saved node options were lost");
        long id = controller.delete(() -> {
            check(!controller.isUdpEnabled() && !controller.isTlsFragmentEnabled(),
                    "delete callback saw stale saved options");
        });
        check(XrayPreferences.udpEnabled && XrayPreferences.tlsFragmentEnabled, "options cleared before receipt");
        Handler.advance(0);
        check(!XrayServiceClient.last.latest().tlsFragment,
                "RESET_SECURITY carried a stale fragment option");
        XrayServiceClient.last.finishDelete();
        check(!controller.isUdpEnabled() && !controller.isTlsFragmentEnabled(), "matched receipt kept saved options");
    }

    private static void offlineSaveReceiptOwnsPersistence() {
        java.util.List<Boolean> results = new java.util.ArrayList<>();
        XraySettingsController controller = fresh((id, op, ok, latency, message) -> results.add(ok));
        String link = "trojan://synthetic@example.invalid:443";
        long failed = controller.save(link, true, true, "Group", "Channel");
        check(XrayServiceClient.last.latest().operation == XrayOperation.CHECK_SAVE, "Save used a network operation");
        check(!controller.isUdpEnabled() && !Trace.events().contains("preferences:save"), "Persisted before validation");
        receipt(controller, failed, XrayOperation.VALIDATE, true);
        check(controller.hasActiveOperation(), "Unrelated receipt accepted");
        receipt(controller, failed, XrayOperation.CHECK_SAVE, false);
        check(!controller.isUdpEnabled() && results.equals(java.util.List.of(false)), "Failed schema replaced value");
        long stale = controller.save(link, true, true, "", "");
        controller.cancel();
        receipt(controller, stale, XrayOperation.CHECK_SAVE, true);
        check(!controller.isUdpEnabled(), "Cancelled candidate was written");
        long retry = controller.save(link, true, true, "", "");
        XrayPreferences.rejectSave = true;
        receipt(controller, retry, XrayOperation.CHECK_SAVE, true);
        XrayPreferences.rejectSave = false;
        check(!controller.isUdpEnabled() && results.equals(java.util.List.of(false, false)), "Write failure reported success");
        XrayPreferences.damaged = true;
        long replacement = controller.save(link, true, true);
        receipt(controller, replacement, XrayOperation.CHECK_SAVE, true);
        check(controller.isUdpEnabled() && !XrayPreferences.damaged
                && results.equals(java.util.List.of(false, false, true)), "Verified replacement did not recover damaged storage");
    }

    private static void builtinToggleFollowsOwnedOfflineSave() throws Exception {
        XraySettingsController ctl = fresh((id, op, ok, latency, message) -> {});
        String node = "trojan://synthetic@example.invalid:443";
        long id = ctl.save(node, false, false, "Custom Group", "One,Two*", true);
        check(!ctl.snapshot().isLiveAutoBuiltinEnabled(), "Changed before validated save");
        receipt(ctl, id, XrayOperation.CHECK_SAVE, true);
        check(ctl.snapshot().isLiveAutoBuiltinEnabled() && ctl.snapshot().channels().equals("One,Two*"), "Union persisted into custom text");
        id = ctl.save(node, false, false, "Custom Group", "One,Two*", false);
        receipt(ctl, id, XrayOperation.CHECK_SAVE, false);
        check(ctl.snapshot().isLiveAutoBuiltinEnabled(), "Rejected save changed option");
        id = ctl.save(node, false, true);
        receipt(ctl, id, XrayOperation.CHECK_SAVE, true);
        check(ctl.snapshot().isLiveAutoBuiltinEnabled() && ctl.snapshot().channels().equals("One,Two*"), "Legacy save discarded live options");
        id = ctl.save(node, false, false, "Custom Group", "One,Two*", false);
        receipt(ctl, id, XrayOperation.CHECK_SAVE, true);
        check(!ctl.snapshot().isLiveAutoBuiltinEnabled() && ctl.snapshot().channels().equals("One,Two*"), "Disable changed custom rules");
        System.out.println("PASS_BUILTIN_OFFLINE_SAVE_OWNERSHIP");
    }

    public static void main(String[] args) throws Exception {
        builtinToggleFollowsOwnedOfflineSave();
        offlineSaveReceiptOwnsPersistence();
        unsavedFragmentTestUsesExplicitSnapshot();
        savedFragmentStateClearsWithNode();
        deleteWaitsForMatchingReset();
        resetFailureAndLateResultsPreserveSettings();
        partialLocalDeleteAfterRemoteSuccess();
        localClearCallbackFailureAndReentry();
        phoneAbandonDoesNotRemoteCancel();
        timeoutNotifiesBeforeCancel();
        resultNotifiesBeforeClientReplacement();
        throwingTimeoutListenerStillCleansOldOwner();
        throwingResultListenerStillReplacesOldClient();
        resultCallbackCanStartReplacement();
        timeoutCallbackCanStartReplacement();
        throwingTimeoutListenerCanStillStartReplacement();
        connectionFailureCallbackCanStartReplacement();
        System.out.println("PASS released settings lifecycle");
        System.out.println("PASS_XRAY_SETTINGS_DURABLE_RESET_BEFORE_UI_RECEIPT JVM_DOUBLES");
    }
}
