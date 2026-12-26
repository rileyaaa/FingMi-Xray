// SPDX-License-Identifier: GPL-3.0-only
package com.fingmi593.tv;

import android.app.Service;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.ServiceConnection;
import android.os.Bundle;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.Message;
import android.os.Messenger;
import android.os.Process;
import android.os.RemoteException;

import java.io.IOException;
import java.io.InterruptedIOException;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;

/** Explicit editor measurement only. No playback or offline verification runs in this process. */
public final class TvLatencyService extends Service {
    private static final int START = 1, CANCEL = 2, OK = 3, FAILED = 4, TIMEOUT = 5;
    private static final Handler MAIN = new Handler(Looper.getMainLooper());
    // Keep native start/stop serialized even across bound service replacement.
    private static final ExecutorService WORK = Executors.newSingleThreadExecutor();
    private final Messenger endpoint = new Messenger(new Handler(Looper.getMainLooper(), this::handle));
    private Job current;
    private boolean bound;

    @Override public IBinder onBind(Intent intent) {
        bound = true;
        return endpoint.getBinder();
    }

    @Override public boolean onUnbind(Intent intent) {
        bound = false;
        if (current != null) current.cancel();
        return false;
    }

    @Override public void onDestroy() {
        bound = false;
        if (current != null) current.cancel();
        super.onDestroy();
    }

    private boolean handle(Message packet) {
        if (!bound || packet.sendingUid != Process.myUid() || packet.replyTo == null) return true;
        if (packet.what == CANCEL) {
            if (current != null && current.reply.equals(packet.replyTo)) current.cancel();
        } else if (packet.what == START) {
            if (current != null) {
                respond(packet.replyTo, FAILED, 0);
                return true;
            }
            Job job = new Job(packet.replyTo);
            try {
                job.reply.getBinder().linkToDeath(job, 0);
            } catch (RemoteException gone) {
                return true;
            }
            current = job;
            Bundle data = packet.getData();
            WORK.execute(() -> job.run(data));
        }
        return true;
    }

    private static void respond(Messenger reply, int status, int millis) {
        try { reply.send(Message.obtain(null, status, millis, 0)); }
        catch (RemoteException ignored) { /* Client already left. */ }
    }

    private final class Job implements IBinder.DeathRecipient {
        final Messenger reply;
        final TvLatencyCheck check = new TvLatencyCheck();

        Job(Messenger reply) { this.reply = reply; }

        @Override public void binderDied() { MAIN.post(this::cancel); }

        void cancel() {
            if (current != this) return;
            current = null;
            check.cancel();
            reply.getBinder().unlinkToDeath(this, 0);
        }

        void run(Bundle data) {
            int status = FAILED, millis = 0;
            try {
                String link = data.getString("link"), pin = data.getString("pin");
                if (link == null || link.isEmpty() || pin == null) throw new IOException();
                long elapsed = check.measure(link, pin, data.getBoolean("udp"), data.getBoolean("fragment"));
                if (elapsed >= 0 && elapsed < 10000) {
                    status = OK;
                    millis = (int) elapsed;
                }
            } catch (InterruptedIOException timeout) {
                status = TIMEOUT;
            } catch (Exception | LinkageError ignored) {
                // Never put the draft, credentials or exception text on the result channel.
            }
            int result = status, duration = millis;
            MAIN.post(() -> {
                if (current != this) return;
                current = null;
                reply.getBinder().unlinkToDeath(this, 0);
                respond(reply, result, duration);
            });
        }
    }

    /** One connection and reply binder per click. Blocking waits run only on the editor worker. */
    public static final class Request implements TvXraySettings.Measurement {
        private final Context app;
        private final CompletableFuture<Integer> result = new CompletableFuture<>();
        private volatile boolean cancelled;
        private final Messenger reply = new Messenger(new Handler(Looper.getMainLooper(), message -> {
            if (message.sendingUid != Process.myUid()) return true;
            if (message.what == OK && message.arg1 >= 0 && message.arg1 < 10000) result.complete(message.arg1);
            else result.complete(message.what == TIMEOUT ? -2 : -1);
            return true;
        }));
        private Messenger remote;

        public Request(Context context) { app = context.getApplicationContext(); }
        @Override public boolean cancelled() { return cancelled; }
        @Override public void cancel() {
            cancelled = true;
            result.complete(-1);
        }

        private void disconnect(ServiceConnection connection) {
            if (remote != null) {
                Message cancel = Message.obtain(null, CANCEL);
                cancel.replyTo = reply;
                try { remote.send(cancel); } catch (RemoteException | RuntimeException ignored) {}
                remote = null;
            }
            try { app.unbindService(connection); } catch (IllegalArgumentException ignored) {}
        }

        @Override public long measure(String link, String pin, boolean udp, boolean fragment) throws IOException {
            if (Looper.myLooper() == Looper.getMainLooper() || result.isDone()) throw new IOException();
            ServiceConnection connection = new ServiceConnection() {
                @Override public void onServiceConnected(ComponentName name, IBinder binder) {
                    if (remote != null || result.isDone()) return;
                    remote = new Messenger(binder);
                    Message packet = Message.obtain(null, START);
                    packet.replyTo = reply;
                    Bundle data = packet.getData();
                    data.putString("link", link);
                    data.putString("pin", pin);
                    data.putBoolean("udp", udp);
                    data.putBoolean("fragment", fragment);
                    try { remote.send(packet); }
                    catch (RemoteException | RuntimeException lost) { result.complete(-1); }
                }
                @Override public void onServiceDisconnected(ComponentName name) { result.complete(-1); }
                @Override public void onBindingDied(ComponentName name) { result.complete(-1); }
                @Override public void onNullBinding(ComponentName name) { result.complete(-1); }
            };
            try {
                if (!app.bindService(new Intent(app, TvLatencyService.class), connection, Context.BIND_AUTO_CREATE))
                    throw new IOException();
                // Includes process startup and native teardown. The HTTPS call itself stays capped at 10 s.
                int elapsed = result.get(15, TimeUnit.SECONDS);
                if (elapsed == -2) throw new InterruptedIOException();
                if (cancelled || elapsed < 0) throw new IOException();
                return elapsed;
            } catch (TimeoutException timeout) {
                throw new InterruptedIOException();
            } catch (InterruptedException interrupted) {
                Thread.currentThread().interrupt();
                throw new InterruptedIOException();
            } catch (java.util.concurrent.ExecutionException failure) {
                throw new IOException();
            } finally {
                result.complete(-1);
                MAIN.post(() -> disconnect(connection));
            }
        }
    }
}
