package com.fingmi593.tv;

import android.app.Service;
import android.content.Intent;
import android.os.Bundle;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.IBinder;
import android.os.Message;
import android.os.Messenger;
import android.os.RemoteException;

import com.fingmi593.bridge.Bridge;
import com.fingmi593.policy.TransportEpoch;
import com.fingmi593.policy.DraftInput;

import java.io.IOException;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.security.SecureRandom;


/** Authenticated local transports owned by exactly one application Binder generation. */
public final class TvXrayService extends Service {
    static final int START=1, STOP=2, CHECK=3, LOST=4;
    static final String OWNER="owner", OK="ok", RESTART="restart", SOCKS="socks", HTTP="http",
            USER="user", PASSWORD="pwd", LINK="link", PIN="pin", UDP="udp", FRAGMENT="fragment";
    private final SecureRandom random = new SecureRandom();
    private HandlerThread nativeThread;
    private Messenger messenger, observer;
    private Handler serial;
    private volatile boolean closing;
    private int localHttp, localSocks, misses;
    private long monitored;
    private final Runnable watch=this::inspect;
    private final TransportEpoch epoch = new TransportEpoch();

    @Override public void onCreate() {
        super.onCreate();
        nativeThread = new HandlerThread("fingmi-owned-core");
        nativeThread.start();
        serial = new Handler(nativeThread.getLooper(), this::handle);
        messenger = new Messenger(serial);
    }

    @Override public IBinder onBind(Intent intent) { return messenger.getBinder(); }

    private boolean handle(Message message) {
        Bundle body=message.getData();
        long token=body.getLong(OWNER);
        Bundle result=new Bundle();
        if (closing) return reply(message, token, result, false);
        boolean ready=false;
        try {
            // An older stored profile may have conflicting manual and embedded pins.
            if (message.what==START && !DraftInput.consistentPin(body.getString(LINK),body.getString(PIN)))
                return reply(message,token,result,false);
            if (message.what==START && message.replyTo!=null && epoch.claim(token)) {
                if (observer!=null) lost(false); else retire();
                String username=secret(12), password=secret(24);
                int socks, http;
                try (ServerSocket first=reserve(); ServerSocket second=reserve()) {
                    socks=first.getLocalPort();
                    http=second.getLocalPort();
                }
                Bridge.start(token,body.getString(LINK,""),body.getString(PIN,""),socks,http,
                        username,password,body.getBoolean(UDP),body.getBoolean(FRAGMENT));
                if (!epoch.markActive(token)) {
                    Bridge.stop(token);
                    throw new IllegalStateException("TRANSPORT_OWNER_CHANGED");
                }
                monitored=token;
                observer=message.replyTo;
                localHttp=http;
                localSocks=socks;
                serial.postDelayed(watch,2_000);
                result.putInt(SOCKS,socks);
                result.putInt(HTTP,http);
                result.putString(USER,username);
                result.putString(PASSWORD,password);
                ready=true;
            } else if (message.what==CHECK && message.replyTo!=null && epoch.owns(token)) {
                // A liveness receipt is not a fresh START. A different owner
                // cannot probe this lease or take the current service from it.
                if (!healthy()) {
                    retire();
                    result.putBoolean(RESTART,true);
                } else {
                    misses=0;
                    ready=true;
                }
            } else if (message.what==STOP && epoch.owns(token)) {
                retire();
                ready=true;
            }
        } catch (Exception | LinkageError ignored) {
            // Never serialize a Core or library exception to the host or logcat.
        }
        // A start may have returned while onDestroy queued retirement.
        // Reject the pending caller promptly, without any stale route data.
        if (closing) return reply(message, token, new Bundle(), false);
        return reply(message, token, result, ready);
    }

    private boolean reply(Message message, long token, Bundle result, boolean ready) {
        result.putLong(OWNER,token);
        result.putBoolean(OK,ready);
        if (message.replyTo!=null) {
            Message reply=Message.obtain(null,message.what);
            reply.setData(result);
            try {message.replyTo.send(reply);}
            catch (RemoteException ignored) {if (message.what==START && epoch.owns(token)) retire();}
        }
        return true;
    }

    private static ServerSocket reserve() throws IOException {
        return new ServerSocket(0,1,InetAddress.getByAddress(new byte[]{127,0,0,1}));
    }

    private String secret(int length) {
        byte[] value=new byte[length];
        random.nextBytes(value);
        StringBuilder out=new StringBuilder(length*2);
        final char[] alphabet="0123456789abcdef".toCharArray();
        for(byte b:value) {
            out.append(alphabet[(b>>>4)&15]).append(alphabet[b&15]);
        }
        return out.toString();
    }

    // Only the two loopback listeners allocated by this service are checked.
    // No endpoint comes from a message, no proxy request or account is sent.
    private static boolean listening(int port) {
        if (port<1024 || port>65535) return false;
        try (Socket socket=new Socket(java.net.Proxy.NO_PROXY)) {
            socket.connect(new InetSocketAddress(InetAddress.getByAddress(new byte[]{127,0,0,1}),port),200);
            return true;
        } catch (IOException | RuntimeException unavailable) { return false; }
    }

    private boolean healthy() {
        return epoch.owns(monitored) && listening(localHttp) && listening(localSocks);
    }

    private void inspect() {
        if (closing || !epoch.owns(monitored) || observer==null) return;
        if (healthy()) misses=0;
        else if (++misses==3) {
            lost(true);
            return;
        }
        serial.postDelayed(watch,2_000);
    }

    private void lost(boolean restart) {
        Message lost=Message.obtain(null,LOST);
        Bundle data=new Bundle();
        data.putLong(OWNER,monitored);
        data.putBoolean(RESTART,restart);
        lost.setData(data);
        Messenger owner=observer;
        retire();
        try { owner.send(lost); } catch (RemoteException ignored) {}
    }

    private void retire() {
        serial.removeCallbacks(watch);
        observer=null;
        monitored=0;
        misses=localHttp=localSocks=0;
        long old=epoch.retire();
        if (old!=0) try {Bridge.stop(old);} catch (Exception | LinkageError ignored) {}
    }

    @Override public void onDestroy() {
        // quitSafely drains already-due Binder messages. Close admission
        // before posting the final retire so none can start a new orphan.
        closing=true;
        if (nativeThread!=null) {
            Handler handler=new Handler(nativeThread.getLooper());
            handler.post(() -> {retire();nativeThread.quitSafely();});
        }
        super.onDestroy();
    }
}
