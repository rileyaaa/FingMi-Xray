package com.fingmi.xray.session;

import android.content.Context;
import android.os.Handler;
import android.os.Looper;

import com.fingmi.xray.config.XrayLiveAutoRules;
import com.fingmi.xray.config.XrayPreferences;
import com.fingmi.xray.config.XraySecureState;
import com.fingmi.xray.config.XrayShareLinkNormalizer;
import com.fingmi.xray.service.XrayOperation;
import com.fingmi.xray.util.XrayErrorSanitizer;

/**
 * Settings-side Xray operation owner. This deliberately mirrors the released
 * APK's one-operation-per-Binder-generation lifecycle.
 */
public final class XraySettingsController implements XrayServiceClient.Listener, AutoCloseable {

    public interface Listener {
        void onXraySettingsResult(
                long operationId,
                int operation,
                boolean success,
                long latencyMs,
                String message);
    }

    private static final long NO_OPERATION = Long.MIN_VALUE;
    private static final long OPERATION_TIMEOUT_MS = 45_000L;

    private final Context context;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final XrayPreferences preferences;
    private final Listener listener;

    private XrayServiceClient serviceClient;
    private long activeOperationId = NO_OPERATION;
    private int activeOperation = -1;
    private long timeoutOperationId = NO_OPERATION;
    private Runnable pendingLocalClear;
    private SaveCandidate pendingSave;
    private record SaveCandidate(String link, boolean udp, boolean tlsFragment,
                                 String groups, String channels, boolean liveBuiltin, String securityEpoch) { }
    private boolean closed;
    private final XrayDeletionCoordinator.Observer deletionObserver = this::onDeletionFinished;

    private final Runnable timeout = this::onTimeout;

    public XraySettingsController(Context context, Listener listener) {
        this.context = context.getApplicationContext();
        this.preferences = new XrayPreferences(context);
        this.listener = listener;
        this.serviceClient = new XrayServiceClient(context, this);
    }

    public XrayPreferences.Snapshot snapshot() { return preferences.snapshot(); }

    public boolean isConfigured() {
        return preferences.isConfigured();
    }

    public String getShareLink() throws Exception {
        return preferences.getShareLink();
    }

    public boolean isUdpEnabled() {
        return preferences.isUdpEnabled();
    }

    public boolean isTlsFragmentEnabled() {
        return preferences.isTlsFragmentEnabled();
    }

    public String getLiveAutoGroups() { return preferences.getLiveAutoGroups(); }

    public String getLiveAutoChannels() { return preferences.getLiveAutoChannels(); }

    public long save(String shareLink, boolean udp, boolean tlsFragment,
                     String groups, String channels) {
        assertMainThread();
        ensureIdle();
        XrayPreferences.Snapshot current = preferences.snapshot();
        return save(shareLink, udp, tlsFragment, groups, channels,
                current.state() == XrayPreferences.State.VALID && current.isLiveAutoBuiltinEnabled());
    }

    public long save(String shareLink, boolean udp, boolean tlsFragment,
                     String groups, String channels, boolean liveBuiltin) {
        assertMainThread();
        ensureIdle();
        String normalized = XrayShareLinkNormalizer.normalize(shareLink);
        XrayLiveAutoRules rules = new XrayLiveAutoRules(groups, channels);
        String epoch = new XraySecureState(context).readyEpoch();
        pendingSave = new SaveCandidate(normalized, udp, tlsFragment, rules.groups(), rules.channels(), liveBuiltin, epoch);
        try {
            return begin(XrayOperation.CHECK_SAVE, normalized, udp, tlsFragment);
        } catch (RuntimeException | LinkageError error) {
            clearActive();
            throw error;
        }
    }

    public long save(String shareLink, boolean udp) {
        return save(shareLink, udp, false);
    }

    public long save(String shareLink, boolean udp, boolean tlsFragment) {
        ensureIdle();
        XrayPreferences.Snapshot current = preferences.snapshot();
        boolean usable = current.state() == XrayPreferences.State.VALID;
        return save(shareLink, udp, tlsFragment, usable ? current.groups() : "", usable ? current.channels() : "",
                usable && current.isLiveAutoBuiltinEnabled());
    }

    public long test(String shareLink, boolean udp) {
        return test(shareLink, udp, false);
    }

    public long test(String shareLink, boolean udp, boolean tlsFragment) {
        assertMainThread();
        ensureIdle();
        return begin(
                XrayOperation.TEST,
                XrayShareLinkNormalizer.normalize(shareLink),
                udp,
                tlsFragment);
    }

    public long validate(String shareLink, boolean udp) {
        return validate(shareLink, udp, false);
    }

    public long validate(String shareLink, boolean udp, boolean tlsFragment) {
        assertMainThread();
        ensureIdle();
        return begin(
                XrayOperation.VALIDATE,
                XrayShareLinkNormalizer.normalize(shareLink),
                udp,
                tlsFragment);
    }

    public long delete() throws Exception {
        return delete(null);
    }

    public long delete(Runnable onLocalCleared) throws Exception {
        assertMainThread();
        ensureIdle();
        long id = XrayDeletionCoordinator.request(context, deletionObserver);
        activeOperationId = id;
        activeOperation = XrayOperation.RESET_SECURITY;
        pendingLocalClear = onLocalCleared;
        return id;
    }

    public boolean hasPendingDeletion() { return requiresSecurityClear(); }

    public boolean requiresSecurityClear() {
        try {
            new XraySecureState(context).readyEpoch();
            return false;
        } catch (RuntimeException | LinkageError error) {
            return true;
        }
    }

    private void onDeletionFinished(long id, boolean success, String message) {
        if (closed || activeOperationId != id || activeOperation != XrayOperation.RESET_SECURITY) return;
        Runnable localClear = pendingLocalClear;
        clearActive();
        if (success) notifyLocalCleared(localClear);
        notifyResult(id, XrayOperation.RESET_SECURITY, success, -1L, XrayErrorSanitizer.sanitize(message));
    }

    public void cancel() {
        assertMainThread();
        if (closed || activeOperationId == NO_OPERATION) return;

        long operationId = activeOperationId;
        int operation = activeOperation;
        clearActive();
        if (operation == XrayOperation.RESET_SECURITY) return;
        serviceClient.cancel(operation, operationId);
        replaceClient();
    }

    /**
     * Phone import invalidates the local generation and abandons the old Binder
     * without issuing a native remote cancel, matching the released APK.
     */
    public void abandon() {
        assertMainThread();
        if (closed) return;
        clearActive();
        XrayOperationIds.next();
        replaceClient();
    }

    public boolean hasActiveOperation() {
        return activeOperationId != NO_OPERATION;
    }

    public int activeOperation() {
        return activeOperation;
    }

    private long begin(int operation, String shareLink, boolean udp, boolean tlsFragment) {
        ensureOpen();
        new XraySecureState(context).readyEpoch();

        long operationId = XrayOperationIds.next();
        activeOperationId = operationId;
        activeOperation = operation;

        serviceClient.execute(new XrayServiceClient.Request(
                operationId,
                operation,
                shareLink,
                udp,
                tlsFragment,
                () -> scheduleTimeout(operationId)));
        return operationId;
    }

    private void scheduleTimeout(long operationId) {
        if (activeOperationId != operationId) return;
        timeoutOperationId = operationId;
        main.removeCallbacks(timeout);
        main.postDelayed(timeout, OPERATION_TIMEOUT_MS);
    }

    private void clearTimeout() {
        timeoutOperationId = NO_OPERATION;
        main.removeCallbacks(timeout);
    }

    private void onTimeout() {
        long operationId = timeoutOperationId;
        if (operationId == NO_OPERATION || operationId != activeOperationId) return;

        int operation = activeOperation;
        XrayServiceClient ownerClient = serviceClient;
        // Invalidate local state and its pending clear before synchronous
        // Binder cancellation. A late reset receipt cannot clear storage.
        XrayOperationIds.next();
        clearActive();

        notifyResult(
                operationId,
                operation,
                false,
                -1L,
                "Xray operation timed out");

        // Listener callbacks are re-entrant. A new operation may already own
        // this client, or abandon/delete/close may have replaced it entirely.
        // Only the unchanged old owner may be cancelled/disconnected here.
        if (!closed
                && activeOperationId == NO_OPERATION
                && serviceClient == ownerClient) {
            ownerClient.cancel(operation, operationId);
            replaceClient();
        }
    }

    @Override
    public void onResult(XrayResult result) {
        assertMainThread();
        if (closed || result.operationId != activeOperationId
                || result.operation != activeOperation) return;

        int operation = activeOperation;
        if (operation == XrayOperation.RESET_SECURITY) return; // dedicated durable owner
        XrayServiceClient ownerClient = serviceClient;
        SaveCandidate candidate = pendingSave;
        clearActive();
        boolean success = result.success;
        String message = XrayErrorSanitizer.sanitize(result.message);
        if (success && operation == XrayOperation.CHECK_SAVE) {
            try {
                synchronized (XraySecureState.LOCK) {
                    if (candidate == null || !candidate.securityEpoch().equals(new XraySecureState(context).readyEpoch())) {
                        throw new IllegalStateException("Xray security state changed; review and save again");
                    }
                    preferences.save(candidate.link(), candidate.udp(), candidate.tlsFragment(),
                            candidate.groups(), candidate.channels(), candidate.liveBuiltin());
                }
            } catch (Exception | LinkageError error) {
                success = false;
                message = "Xray configuration was not saved; review settings and retry";
            }
        }

        notifyResult(
                result.operationId,
                operation,
                success,
                result.latencyMs,
                message);

        if (!closed
                && activeOperationId == NO_OPERATION
                && serviceClient == ownerClient) {
            replaceClient();
        }
    }

    @Override
    public void onConnectionFailure(long operationId, String message) {
        assertMainThread();
        if (closed || operationId != activeOperationId) return;

        int operation = activeOperation;
        XrayServiceClient ownerClient = serviceClient;
        clearActive();

        notifyResult(
                operationId,
                operation,
                false,
                -1L,
                XrayErrorSanitizer.sanitize(message));

        if (!closed
                && activeOperationId == NO_OPERATION
                && serviceClient == ownerClient) {
            replaceClient();
        }
    }

    private static boolean notifyLocalCleared(Runnable action) {
        if (action == null) return false;
        try {
            action.run();
        } catch (RuntimeException | LinkageError ignored) {
            // UI cleanup failure must not duplicate the committed deletion
            // or prevent completion of the matching reset generation.
        }
        return true;
    }

    private void notifyResult(
            long operationId,
            int operation,
            boolean success,
            long latencyMs,
            String message) {
        if (listener == null) return;
        try {
            listener.onXraySettingsResult(
                    operationId,
                    operation,
                    success,
                    latencyMs,
                    message == null ? "" : message);
        } catch (RuntimeException | LinkageError ignored) {
            // A UI/listener failure must not strand the remote Binder operation
            // or prevent the old client generation from being cleaned up.
        }
    }

    private void replaceClient() {
        XrayServiceClient old = serviceClient;
        if (old != null) old.disconnect();
        if (!closed) serviceClient = new XrayServiceClient(context, this);
    }

    private void clearActive() {
        if (activeOperation == XrayOperation.RESET_SECURITY) XrayDeletionCoordinator.detach(deletionObserver);
        clearTimeout();
        activeOperationId = NO_OPERATION;
        activeOperation = -1;
        pendingLocalClear = null;
        pendingSave = null;
    }

    private void ensureIdle() {
        ensureOpen();
        if (hasActiveOperation()) {
            throw new IllegalStateException("Xray settings operation is already running");
        }
    }

    private void ensureOpen() {
        if (closed) throw new IllegalStateException("Xray settings controller is closed");
    }

    @Override
    public void close() {
        assertMainThread();
        if (closed) return;

        closed = true;
        clearActive();
        XrayOperationIds.next();

        if (serviceClient != null) serviceClient.disconnect();
        serviceClient = null;
    }

    private static void assertMainThread() {
        if (Looper.myLooper() != Looper.getMainLooper()) {
            throw new IllegalStateException("XraySettingsController must be used from the main thread");
        }
    }
}
