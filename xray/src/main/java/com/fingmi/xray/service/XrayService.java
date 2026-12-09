package com.fingmi.xray.service;

import android.app.Service;
import android.content.Intent;
import android.os.IBinder;
import android.os.Process;
import android.os.RemoteException;

import com.fingmi.xray.config.XrayConfigFactory;
import com.fingmi.xray.core.LibXrayBridge;
import com.fingmi.xray.security.XrayCertificatePins;
import com.fingmi.xray.security.XraySecureClient;
import com.fingmi.xray.security.XrayShareLinkSecurity;
import com.fingmi.xray.util.XrayErrorSanitizer;

import org.json.JSONObject;

import java.net.InetSocketAddress;
import java.net.Socket;
import java.util.Locale;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.ThreadFactory;
import java.util.concurrent.TimeUnit;

public final class XrayService extends Service {

    private static final long NO_SESSION = Long.MIN_VALUE;

    private final ScheduledExecutorService executor =
            Executors.newSingleThreadScheduledExecutor(new XrayThreadFactory());
    private final XrayGenerationGate sessionGate = new XrayGenerationGate();
    private final XrayGenerationGate operationGate = new XrayGenerationGate();

    private volatile long activeSessionId = NO_SESSION;
    // Only the serial Core executor reads or updates the retained callback.
    private IXrayCallback activeSessionCallback;
    private int activeSocksPort;
    // Serial Core executor owns this state, including ownerless partial startup.
    private boolean cleanupPending;
    private int cleanupFailures;

    private LibXrayBridge bridge;
    private XrayConfigFactory configFactory;
    private XrayCertificatePins certificatePins;

    private final IXrayService.Stub binder = new IXrayService.Stub() {
        @Override
        public void validate(long operationId, String shareLink, boolean udp, boolean tlsFragment, IXrayCallback callback) {
            operationGate.begin(operationId);
            executor.execute(() -> validateInternal(operationId, shareLink, udp, tlsFragment, callback));
        }

        @Override
        public void checkSave(long operationId, String shareLink, boolean udp, boolean tlsFragment, IXrayCallback callback) {
            operationGate.begin(operationId);
            executor.execute(() -> checkSaveInternal(operationId, shareLink, udp, tlsFragment, callback));
        }

        @Override
        public void test(long operationId, String shareLink, boolean udp, boolean tlsFragment, IXrayCallback callback) {
            operationGate.begin(operationId);
            executor.execute(() -> testInternal(operationId, shareLink, udp, tlsFragment, callback));
        }

        @Override
        public void start(long operationId, String shareLink, boolean udp, boolean tlsFragment, IXrayCallback callback) {
            synchronized (sessionGate) {
                if (sessionGate.begin(operationId)) {
                    operationGate.begin(operationId);
                    executor.execute(() -> startInternal(operationId, shareLink, udp, tlsFragment, callback));
                    return;
                }
            }
            send(callback, operationId, XrayOperation.START, false, 0, -1L, "Xray startup superseded by newer request");
        }

        @Override
        public void stop(long operationId, long ownerId, IXrayCallback callback) {
            synchronized (sessionGate) {
                if (sessionGate.beginStop(ownerId, operationId, activeSessionId)) {
                    operationGate.begin(operationId);
                    executor.execute(() -> stopInternal(operationId, ownerId, callback));
                    return;
                }
            }
            // A stale START owner cannot advance a newer Core generation.
            send(callback, operationId, XrayOperation.STOP, true, 0, -1L, "");
        }

        @Override
        public void resetSecurity(long operationId, String deletionToken, IXrayCallback callback) {
            executor.execute(() -> resetSecurityInternal(operationId, deletionToken, callback));
        }

        @Override
        public void cancel(int operation, long operationId) {
            cancelInternal(operation, operationId);
        }
    };

    @Override
    public void onCreate() {
        super.onCreate();
        bridge = new LibXrayBridge();
        certificatePins = XrayCertificatePins.remote(this);
        XrayShareLinkSecurity shareLinkSecurity =
                new XrayShareLinkSecurity(bridge, certificatePins);
        configFactory = new XrayConfigFactory(bridge, shareLinkSecurity);
        executor.scheduleWithFixedDelay(this::checkCoreHealth, 2L, 2L, TimeUnit.SECONDS);
    }

    @Override
    public IBinder onBind(Intent intent) {
        return binder;
    }

    private void checkSaveInternal(long operationId, String shareLink, boolean udp,
                                   boolean tlsFragment, IXrayCallback callback) {
        try {
            ensureOperationCurrent(operationId);
            XraySecureClient.requireReady(this);
            // Conversion and configuration checking never start/stop a Core,
            // open a listener, query a certificate, or change stored trust.
            configFactory.checkForSave(shareLink, udp, tlsFragment);
            ensureOperationCurrent(operationId);
            send(callback, operationId, XrayOperation.CHECK_SAVE, true, 0, -1L, "");
        } catch (Exception | LinkageError error) {
            // Native converter diagnostics may include credential-bearing fields.
            send(callback, operationId, XrayOperation.CHECK_SAVE, false, 0, -1L,
                    "Xray configuration could not be validated");
        }
    }

    private void validateInternal(
            long operationId,
            String shareLink,
            boolean udp,
            boolean tlsFragment,
            IXrayCallback callback) {
        try {
            ensureOperationCurrent(operationId);
            XraySecureClient.requireReady(this);
            ensureNoLiveSession();

            Exception bindError = null;
            for (int attempt = 0; attempt < 3; attempt++) {
                try {
                    int port = bridge.getFreePort();
                    XrayConfigFactory.PreparedConfig prepared =
                            configFactory.prepare(port, shareLink, udp, tlsFragment);
                    JSONObject config = prepared.config();
                    ensureOperationCurrent(operationId);
                    bridge.validateConfig(config);
                    ensureOperationCurrent(operationId);
                    commitOperationTrust(operationId, prepared);
                    ensureOperationCurrent(operationId);
                    send(callback, operationId, XrayOperation.VALIDATE, true, 0, -1L, "");
                    return;
                } catch (Exception error) {
                    bindError = error;
                    if (!isBindError(error) || attempt == 2) throw error;
                }
            }
            if (bindError != null) throw bindError;
            throw new IllegalStateException("Unable to allocate Xray port");
        } catch (Exception error) {
            send(callback, operationId, XrayOperation.VALIDATE, false, 0, -1L, errorMessage(error));
        } catch (LinkageError error) {
            send(
                    callback,
                    operationId,
                    XrayOperation.VALIDATE,
                    false,
                    0,
                    -1L,
                    XrayErrorSanitizer.sanitize(error));
        }
    }

    private void testInternal(
            long operationId,
            String shareLink,
            boolean udp,
            boolean tlsFragment,
            IXrayCallback callback) {
        try {
            ensureOperationCurrent(operationId);
            XraySecureClient.requireReady(this);
            ensureNoLiveSession();

            Exception bindError = null;
            for (int attempt = 0; attempt < 3; attempt++) {
                try {
                    int port = bridge.getFreePort();
                    XrayConfigFactory.PreparedConfig prepared =
                            configFactory.prepare(port, shareLink, udp, tlsFragment);
                    JSONObject config = prepared.config();
                    ensureOperationCurrent(operationId);
                    bridge.validateConfig(config);
                    ensureOperationCurrent(operationId);
                    long latency = bridge.testLatency(config, XrayConfigFactory.PROXY_TAG);
                    ensureOperationCurrent(operationId);
                    commitOperationTrust(operationId, prepared);
                    ensureOperationCurrent(operationId);
                    send(callback, operationId, XrayOperation.TEST, true, 0, latency, "");
                    return;
                } catch (Exception error) {
                    bindError = error;
                    if (!isBindError(error) || attempt == 2) throw error;
                }
            }
            if (bindError != null) throw bindError;
            throw new IllegalStateException("Unable to allocate Xray port");
        } catch (Exception error) {
            send(callback, operationId, XrayOperation.TEST, false, 0, -1L, errorMessage(error));
        } catch (LinkageError error) {
            send(
                    callback,
                    operationId,
                    XrayOperation.TEST,
                    false,
                    0,
                    -1L,
                    XrayErrorSanitizer.sanitize(error));
        }
    }

    private void startInternal(
            long operationId,
            String shareLink,
            boolean udp,
            boolean tlsFragment,
            IXrayCallback callback) {
        if (!ensureSessionCurrent(operationId, callback)) return;

        try {
            XraySecureClient.requireReady(this);
            stopCoreAndRetireOwner("Xray session replaced");
            if (!ensureSessionCurrent(operationId, callback)) return;

            Exception bindError = null;
            for (int attempt = 0; attempt < 3; attempt++) {
                if (!ensureSessionCurrent(operationId, callback)) return;

                int port = bridge.getFreePort();
                XrayConfigFactory.PreparedConfig prepared =
                        configFactory.prepare(port, shareLink, udp, tlsFragment);
                JSONObject config = prepared.config();

                try {
                    if (!ensureSessionCurrent(operationId, callback)) return;
                    bridge.validateConfig(config);
                    if (!ensureSessionCurrent(operationId, callback)) return;

                    // Reserve the physical owner before native startup: run may
                    // allocate resources and then throw.
                    activeSessionId = operationId;
                    activeSocksPort = port;
                    bridge.run(config);

                    if (!bridge.isRunning()) {
                        throw new IllegalStateException("Xray core did not enter running state");
                    }

                    if (!sessionGate.isCurrent(operationId)) {
                        stopCoreQuietly();
                        ensureSessionCurrent(operationId, callback);
                        return;
                    }

                    if (!sessionGate.runIfCurrent(operationId, prepared::commitTrust)) {
                        stopCoreQuietly();
                        ensureSessionCurrent(operationId, callback);
                        return;
                    }
                    if (!sessionGate.isCurrent(operationId)) {
                        stopCoreQuietly();
                        ensureSessionCurrent(operationId, callback);
                        return;
                    }

                    if (send(callback, operationId, XrayOperation.START, true, port, -1L, "")) {
                        activeSessionCallback = callback;
                        return;
                    }

                    if (!stopCoreQuietly()) cancelInternal(XrayOperation.START, operationId);
                    return;
                } catch (Exception error) {
                    bindError = error;
                    boolean cleaned = stopCoreQuietly();
                    if (!ensureSessionCurrent(operationId, callback)) return;
                    if (!cleaned) throw error;
                    if (!isBindError(error) || attempt == 2) throw error;
                }
            }

            if (bindError != null) throw bindError;
        } catch (Exception error) {
            boolean cleaned = stopCoreQuietly();
            if (!ensureSessionCurrent(operationId, callback)) return;

            String message = errorMessage(error);
            if (!cleaned) message = "Xray cleanup required process reset: " + message;

            boolean delivered = send(
                    callback,
                    operationId,
                    XrayOperation.START,
                    false,
                    0,
                    -1L,
                    message);
            if (!cleaned || !delivered) cancelInternal(XrayOperation.START, operationId);
        } catch (LinkageError error) {
            boolean cleaned = stopCoreQuietly();
            if (!ensureSessionCurrent(operationId, callback)) return;

            String message = XrayErrorSanitizer.sanitize(error);
            if (!cleaned) message = "Xray cleanup required process reset: " + message;

            boolean delivered = send(
                    callback,
                    operationId,
                    XrayOperation.START,
                    false,
                    0,
                    -1L,
                    message);
            if (!cleaned || !delivered) cancelInternal(XrayOperation.START, operationId);
        }
    }

    private void stopInternal(long operationId, long expectedOwnerId, IXrayCallback callback) {
        // The serial point is authoritative. A queued START may have been
        // cancelled before it ever owned the native Core. Never stop A for B.
        if (activeSessionId != expectedOwnerId) {
            send(callback, operationId, XrayOperation.STOP, true, 0, -1L, "");
            return;
        }

        try {
            stopCoreAndRetireOwner("Xray session stopped");
            send(callback, operationId, XrayOperation.STOP, true, 0, -1L, "");
        } catch (Exception error) {
            // Supersession does not prove the physical stop succeeded.
            boolean delivered = send(
                    callback,
                    operationId,
                    XrayOperation.STOP,
                    false,
                    0,
                    -1L,
                    "Xray cleanup required process reset: " + errorMessage(error));
            if (!delivered) cancelInternal(XrayOperation.STOP, operationId);
        } catch (LinkageError error) {
            boolean delivered = send(
                    callback,
                    operationId,
                    XrayOperation.STOP,
                    false,
                    0,
                    -1L,
                    "Xray cleanup required process reset: " + XrayErrorSanitizer.sanitize(error));
            if (!delivered) cancelInternal(XrayOperation.STOP, operationId);
        }
    }

    private void resetSecurityInternal(long operationId, String deletionToken, IXrayCallback callback) {
        try {
            // The durable transaction, not the page or its Binder generation,
            // authorizes the reset. A late request cannot retire a new owner.
            if (!XraySecureClient.ownsDelete(this, deletionToken)) {
                throw new IllegalStateException("Xray deletion no longer owns the store");
            }
            if (cleanupPending || activeSessionId != NO_SESSION || bridge.isRunning()) {
                stopCoreAndRetireOwner("Xray configuration deleted");
            }
            XraySecureClient.completeDelete(this, deletionToken);
            send(callback, operationId, XrayOperation.RESET_SECURITY, true, 0, -1L, "");
        } catch (Exception | LinkageError error) {
            send(callback, operationId, XrayOperation.RESET_SECURITY, false, 0, -1L,
                    "Xray deletion remains pending; retry in settings");
        }
    }

    // Accessed only by the serial Core executor; keyed by the physical START owner.
    private long socksProbeOwnerId = NO_SESSION;
    private int consecutiveSocksProbeFailures;

    private void checkCoreHealth() {
        // Never probe or advertise a Core whose stop is unconfirmed.
        // Continue bounded reclamation on the same serial executor.
        if (cleanupPending) {
            long pendingOwner = activeSessionId;
            if (stopCoreQuietly()) return;
            if (++cleanupFailures >= 3) {
                synchronized (sessionGate) {
                    if (sessionGate.canResetAfterLoss(pendingOwner)) {
                        sessionGate.invalidateAll();
                        operationGate.invalidateAll();
                        killPrivateProcess();
                    }
                }
            }
            return;
        }
        long ownerId = activeSessionId;
        IXrayCallback ownerCallback = activeSessionCallback;
        if (socksProbeOwnerId != ownerId) {
            socksProbeOwnerId = ownerId;
            consecutiveSocksProbeFailures = 0;
        }
        if (ownerId == NO_SESSION) return;
        String message;
        try {
            if (!bridge.isRunning()) {
                message = "Xray core stopped";
            } else if (!ownedSocksReady(activeSocksPort)) {
                if (++consecutiveSocksProbeFailures < 3) return;
                message = "Xray local SOCKS listener unavailable";
            } else {
                consecutiveSocksProbeFailures = 0;
                return;
            }
        } catch (Exception | LinkageError error) {
            message = "Xray core state unavailable: " + XrayErrorSanitizer.sanitize(error);
        }
        if (activeSessionId != ownerId) return;
        socksProbeOwnerId = NO_SESSION;
        consecutiveSocksProbeFailures = 0;
        // Only the serial executor mutates the physical owner. A queued
        // replacement does not disable health monitoring of the retained Core.
        activeSessionCallback = null;
        stopCoreQuietly();
        send(ownerCallback, ownerId, XrayOperation.CORE_LOST, false, 0, -1L, message);
    }

    private static boolean ownedSocksReady(int port) {
        if (port <= 0 || port > 65535) return false;
        // Only the recorded loopback inbound; bounded SOCKS5 no-auth greeting.
        // No CONNECT request, DNS lookup, remote traffic or TLS modification.
        try (Socket socket = new Socket()) {
            socket.connect(new InetSocketAddress("127.0.0.1", port), 250);
            socket.setSoTimeout(250);
            socket.getOutputStream().write(new byte[] {5, 1, 0});
            return socket.getInputStream().read() == 5
                    && socket.getInputStream().read() == 0;
        } catch (Exception error) {
            return false;
        }
    }

    private void cancelInternal(int operation, long operationId) {
        if (operation == XrayOperation.CHECK_SAVE
                || operation == XrayOperation.VALIDATE
                || operation == XrayOperation.TEST
                || operation == XrayOperation.RESET_SECURITY) {
            // Invalidate only the settings operation/trust commit. A Binder
            // settings timeout must never kill the separate playback owner.
            operationGate.cancel(operationId);
            return;
        }
        if (operation != XrayOperation.START && operation != XrayOperation.STOP) return;
        synchronized (sessionGate) {
            long expectedOwner = operation == XrayOperation.START
                    ? operationId : sessionGate.stopOwner(operationId);
            if (!sessionGate.cancel(operationId)) return;
            // Cancelling a queued START/STOP cannot kill an unrelated live
            // Core. New admission is excluded while authorizing process reset.
            if (activeSessionId != NO_SESSION && activeSessionId != expectedOwner) return;
            // Settings never enter this path.
            sessionGate.invalidateAll();
            operationGate.invalidateAll();
            killPrivateProcess();
        }
    }

    private void ensureOperationCurrent(long operationId) {
        if (!operationGate.isCurrent(operationId)) {
            throw new IllegalStateException("Xray operation superseded by newer request");
        }
    }

    private void commitOperationTrust(
            long operationId,
            XrayConfigFactory.PreparedConfig prepared) throws Exception {
        if (!operationGate.runIfCurrent(operationId, prepared::commitTrust)) {
            ensureOperationCurrent(operationId);
        }
    }

    private boolean ensureSessionCurrent(long operationId, IXrayCallback callback) {
        if (sessionGate.isCurrent(operationId)) return true;
        send(
                callback,
                operationId,
                XrayOperation.START,
                false,
                0,
                -1L,
                "Xray startup superseded by newer request");
        return false;
    }

    private void ensureNoLiveSession() throws Exception {
        if (cleanupPending || activeSessionId != NO_SESSION || bridge.isRunning()) {
            throw new IllegalStateException("Xray live session is running");
        }
    }

    /** Serial executor only. Notify the actual retired START, not the STOP issuer. */
    private void stopCoreAndRetireOwner(String message) throws Exception {
        long priorId = activeSessionId;
        IXrayCallback priorCallback = activeSessionCallback;
        // Logical owner notification is one-shot; physical owner is retained
        // separately until the native stop has actually been confirmed.
        activeSessionCallback = null;
        try {
            stopCore();
        } finally {
            if (priorId != NO_SESSION) {
                send(priorCallback, priorId, XrayOperation.CORE_LOST, false, 0, -1L, message);
            }
        }
    }

    private void stopCore() throws Exception {
        cleanupPending = true;
        Exception last = null;
        for (int attempt = 0; attempt < 2; attempt++) {
            try {
                bridge.stop();
                if (bridge.isRunning()) throw new IllegalStateException("Xray stop is unconfirmed");
                activeSocksPort = 0;
                activeSessionCallback = null;
                activeSessionId = NO_SESSION;
                cleanupPending = false;
                cleanupFailures = 0;
                return;
            } catch (Exception error) {
                last = error;
            }
        }
        throw last;
    }

    private boolean stopCoreQuietly() {
        try {
            stopCore();
            return true;
        } catch (Exception | LinkageError ignored) {
            return false;
        }
    }

    private static boolean isBindError(Exception error) {
        String message = error.getMessage();
        if (message == null) return false;
        String value = message.toLowerCase(Locale.ROOT);
        return value.contains("address already in use")
                || value.contains("bind:")
                || value.contains("failed to listen")
                || value.contains("cannot assign requested address");
    }

    private static boolean send(
            IXrayCallback callback,
            long operationId,
            int operation,
            boolean success,
            int socksPort,
            long latencyMs,
            String message) {
        if (callback == null) return false;
        try {
            callback.onResult(
                    operationId,
                    operation,
                    success,
                    socksPort,
                    latencyMs,
                    XrayErrorSanitizer.sanitize(message));
            return true;
        } catch (Exception | LinkageError ignored) {
            return false;
        }
    }

    private static String errorMessage(Exception error) {
        return XrayErrorSanitizer.fromException(error);
    }

    private static void killPrivateProcess() {
        Process.killProcess(Process.myPid());
    }

    @Override
    public void onDestroy() {
        sessionGate.invalidateAll();
        operationGate.invalidateAll();

        executor.execute(this::stopCoreQuietly);
        executor.shutdown();
        try {
            if (!executor.awaitTermination(3L, TimeUnit.SECONDS)) {
                executor.shutdownNow();
            }
        } catch (InterruptedException ignored) {
            Thread.currentThread().interrupt();
            executor.shutdownNow();
        } finally {
            super.onDestroy();
            killPrivateProcess();
        }
    }

    private static final class XrayThreadFactory implements ThreadFactory {
        @Override
        public Thread newThread(Runnable runnable) {
            Thread thread = new Thread(runnable, "fongmi-xray-core");
            thread.setDaemon(true);
            return thread;
        }
    }
}
