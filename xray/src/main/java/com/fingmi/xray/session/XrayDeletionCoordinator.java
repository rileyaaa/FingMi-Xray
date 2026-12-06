package com.fingmi.xray.session;

import android.content.Context;
import android.os.Handler;
import android.os.Looper;

import com.fingmi.xray.config.XraySecureState;
import com.fingmi.xray.service.XrayOperation;

import java.util.ArrayList;
import java.util.List;

/** Application-scoped binding for a durable deletion, independent of any page. */
public final class XrayDeletionCoordinator implements XrayServiceClient.Listener {
    public interface Observer { void finished(long operationId, boolean success, String message); }
    private static final java.util.Map<String, XrayDeletionCoordinator> JOBS = new java.util.HashMap<>();
    private final Context context;
    private final XrayServiceClient client;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final long operationId = XrayOperationIds.next();
    private final String token;
    private final List<Observer> observers = new ArrayList<>();
    private boolean done;
    private final Runnable timeout = () -> finish(false, "Xray deletion remains pending; retry in settings");

    private XrayDeletionCoordinator(Context context, String token) {
        this.token = token;
        this.context = context.getApplicationContext();
        client = new XrayServiceClient(this.context, this);
    }

    public static long request(Context context, Observer observer) {
        assertMain();
        String token = new XraySecureState(context).beginDelete();
        XrayDeletionCoordinator existing = JOBS.get(token);
        if (existing != null && !existing.done) {
            if (observer != null) existing.observers.add(observer);
            return existing.operationId;
        }
        XrayDeletionCoordinator job = new XrayDeletionCoordinator(context, token);
        if (observer != null) job.observers.add(observer);
        JOBS.put(token, job);
        // Never synchronously notify the page before its operation ID is installed.
        job.main.post(job::dispatch);
        return job.operationId;
    }

    public static boolean resumeIfPending(Context context) {
        assertMain();
        if (new XraySecureState(context).pending().isEmpty()) return false;
        request(context, null);
        return true;
    }

    public static void detach(Observer observer) {
        assertMain();
        for (XrayDeletionCoordinator job : JOBS.values()) job.observers.remove(observer);
    }

    private void dispatch() {
        if (done || JOBS.get(token) != this) return;
        main.postDelayed(timeout, 45_000L);
        try {
            client.execute(new XrayServiceClient.Request(operationId, XrayOperation.RESET_SECURITY,
                    token, false, () -> { }));
        } catch (Exception | LinkageError error) { finish(false, "Xray deletion remains pending; retry in settings"); }
    }

    @Override public void onResult(XrayResult result) {
        if (result.operationId != operationId || result.operation != XrayOperation.RESET_SECURITY) return;
        finish(result.success, result.message);
    }
    @Override public void onConnectionFailure(long id, String message) {
        if (id == operationId) finish(false, message);
    }

    private void finish(boolean success, String message) {
        if (done) return;
        done = true;
        // A lost or duplicate receipt may follow a committed deletion. The
        // journal, not transport status, is the terminal authority.
        try { success = new XraySecureState(context).completed(token); }
        catch (RuntimeException | LinkageError error) { success = false; }
        message = success ? "" : "Xray deletion remains unconfirmed; retry in settings";
        main.removeCallbacks(timeout);
        client.disconnect();
        if (JOBS.get(token) == this) JOBS.remove(token);
        List<Observer> deliver = new ArrayList<>(observers);
        observers.clear();
        for (Observer observer : deliver) {
            try { observer.finished(operationId, success, message); }
            catch (RuntimeException | LinkageError ignored) { }
        }
    }
    private static void assertMain() {
        if (Looper.myLooper() != Looper.getMainLooper()) throw new IllegalStateException("Xray deletion requires main thread");
    }
}
