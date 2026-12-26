// SPDX-License-Identifier: GPL-3.0-only
package com.fingmi593.tv;

import android.app.Service;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.ServiceConnection;
import android.os.Bundle;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.IBinder;
import android.os.Looper;
import android.os.Message;
import android.os.Messenger;
import android.os.Process;
import android.os.RemoteException;

import com.fingmi593.bridge.Bridge;

import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;

/** Offline only. A native signal cannot be caught by the editor's Java exception handler. */
public final class TvDraftVerifier extends Service {
    private static final int CHECK = 1, TRUST = 2;
    private static final int VALID = 10, PENDING = 11, INVALID = 12, LOST = 13;
    private HandlerThread worker;
    private Messenger endpoint;

    @Override public void onCreate() {
        super.onCreate();
        worker = new HandlerThread("tv-offline-draft");
        worker.start();
        endpoint = new Messenger(new Handler(worker.getLooper(), TvDraftVerifier::handle));
    }

    @Override public IBinder onBind(Intent intent) { return endpoint.getBinder(); }

    @Override public void onDestroy() {
        worker.quit();
        super.onDestroy();
    }

    private static boolean handle(Message request) {
        if (request.sendingUid != Process.myUid() || request.replyTo == null) return true;
        if (request.what != CHECK && request.what != TRUST) return true;
        int outcome;
        try {
            Bundle data = request.getData();
            String link = data.getString("link"), pin = data.getString("pin");
            if (link == null || pin == null || link.isEmpty()) throw new IllegalArgumentException();
            if (request.what == CHECK)
                Bridge.checkOptions(link, pin, data.getBoolean("udp"), data.getBoolean("fragment"));
            outcome = Bridge.needsCertificateTrust(link, pin) ? PENDING : VALID;
        } catch (LinkageError unavailable) {
            outcome = LOST;
        } catch (Exception rejected) {
            outcome = INVALID;
        }
        try {
            request.replyTo.send(Message.obtain(null, outcome));
        } catch (RemoteException gone) {
            // No storage or playback side effects, even if the editor has disappeared.
        }
        return true;
    }

    static final class Unavailable extends RuntimeException {
        private static final long serialVersionUID = 1L;
    }

    static boolean check(Context context, String link, String pin, boolean udp, boolean fragment) {
        return query(context, CHECK, link, pin, udp, fragment);
    }

    static boolean needsTrust(Context context, String link, String pin) {
        return query(context, TRUST, link, pin, false, false);
    }

    // Called only by the editor's serialized worker. Never retain an Activity or
    // share a reply endpoint across requests, including after service restart.
    private static boolean query(Context context, int action, String link, String pin, boolean udp, boolean fragment) {
        if (Looper.myLooper() == Looper.getMainLooper()) throw new Unavailable();
        Context app = context.getApplicationContext();
        var result = new CompletableFuture<Integer>();
        ServiceConnection connection = new ServiceConnection() {
            private boolean sent;
            @Override public void onServiceConnected(ComponentName name, IBinder binder) {
                if (sent || result.isDone()) return;
                sent = true;
                Message request = Message.obtain(null, action);
                Bundle data = request.getData();
                data.putString("link", link);
                data.putString("pin", pin);
                data.putBoolean("udp", udp);
                data.putBoolean("fragment", fragment);
                request.replyTo = new Messenger(new Handler(Looper.getMainLooper(), reply -> {
                    if (reply.sendingUid == Process.myUid()) result.complete(reply.what);
                    return true;
                }));
                try {
                    new Messenger(binder).send(request);
                } catch (RemoteException | RuntimeException gone) {
                    result.complete(LOST);
                }
            }
            @Override public void onServiceDisconnected(ComponentName name) { result.complete(LOST); }
            @Override public void onBindingDied(ComponentName name) { result.complete(LOST); }
            @Override public void onNullBinding(ComponentName name) { result.complete(LOST); }
        };
        int answer;
        try {
            if (!app.bindService(new Intent(app, TvDraftVerifier.class), connection, Context.BIND_AUTO_CREATE))
                throw new Unavailable();
            answer = result.get(10, TimeUnit.SECONDS);
        } catch (InterruptedException cancelled) {
            Thread.currentThread().interrupt();
            throw new Unavailable();
        } catch (SecurityException | ExecutionException | TimeoutException unavailable) {
            throw new Unavailable();
        } finally {
            result.complete(LOST);
            try { app.unbindService(connection); } catch (IllegalArgumentException unbound) { /* bind refused */ }
        }
        return switch (answer) {
            case VALID -> false;
            case PENDING -> true;
            case INVALID -> throw new IllegalArgumentException();
            default -> throw new Unavailable();
        };
    }
}
