package com.fingmi.xray.session;

import android.content.Context;
import android.os.Handler;
import android.os.Looper;

import com.fingmi.xray.config.XrayPreferences;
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
    private boolean closed;

    private final Runnable timeout = this::onTimeout;

    public XraySettingsController(Context context, Listener listener) {
        this.context = context.getApplicationContext();
        this.preferences = new XrayPreferences(context);
        this.listener = listener;
        this.serviceClient = new XrayServiceClient(context, this);
    }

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

    public void save(String shareLink, boolean udp, boolean tlsFragment,
                     String groups, String channels) throws Exception {
        assertMainThread();
        ensureOpen();
        if (activeOperation == XrayOperation.RESET_SECURITY) return;
        preferences.save(shareLink, udp, tlsFragment, groups, channels);
    }

    public void save(String shareLink, boolean udp) throws Exception {
        save(shareLink, udp, false);
    }

    public void save(String shareLink, boolean udp, boolean tlsFragment) throws Exception {
        assertMainThread();
        ensureOpen();
        // Released UI blocks Save only while RESET_SECURITY owns the settings process.
        if (activeOperation == XrayOperation.RESET_SECURITY) return;
        preferences.save(shareLink, udp, tlsFragment);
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

        // Claim the operation before dispatch. Local configuration remains
        // intact until the matching successful remote reset receipt.
        long operationId = XrayOperationIds.next();
        activeOperationId = operationId;
        activeOperation = XrayOperation.RESET_SECURITY;
        pendingLocalClear = onLocalCleared;
        replaceClient();
        XrayServiceClient ownerClient = serviceClient;
        try {
            ownerClient.execute(new XrayServiceClient.Request(
                    operationId,
                    XrayOperation.RESET_SECURITY,
                    "",
                    false,
                    () -> scheduleTimeout(operationId)));
            return operationId;
        } catch (Exception | LinkageError error) {
            if (!closed
                    && activeOperationId == operationId
                    && activeOperation == XrayOperation.RESET_SECURITY
                    && serviceClient == ownerClient) {
                clearActive();
                replaceClient();
            }
            throw error;
        }
    }

    public void cancel() {
        assertMainThread();
        if (closed || activeOperationId == NO_OPERATION) return;

        long operationId = activeOperationId;
        int operation = activeOperation;
        clearActive();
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
        XrayServiceClient ownerClient = serviceClient;
        Runnable localClear = pendingLocalClear;
        clearActive();
        boolean success = result.success;
        String message = XrayErrorSanitizer.sanitize(result.message);
        if (operation == XrayOperation.RESET_SECURITY && success) {
            try {
                preferences.clear();
                notifyLocalCleared(localClear);
            } catch (Exception | LinkageError error) {
                success = false;
                message = XrayErrorSanitizer.sanitize(error);
                // A successful remote reset authorized this local deletion.
                // If local key deletion failed after preference removal,
                // reflect the committed state, but surface the failure.
                try {
                    if (!preferences.isConfigured()) notifyLocalCleared(localClear);
                } catch (RuntimeException | LinkageError ignored) {
                    // An unreadable store must not suppress the failure receipt.
                }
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
        clearTimeout();
        activeOperationId = NO_OPERATION;
        activeOperation = -1;
        pendingLocalClear = null;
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
