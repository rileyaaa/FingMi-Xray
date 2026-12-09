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

import java.io.IOException;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.security.SecureRandom;


/** Authenticated local transports owned by exactly one application Binder generation. */
public final class TvXrayService extends Service {
    static final int START=1, STOP=2;
    static final String OWNER="owner", OK="ok", SOCKS="socks", HTTP="http",
            USER="user", PASSWORD="pwd", LINK="link", PIN="pin", UDP="udp", FRAGMENT="fragment";
    private final SecureRandom random = new SecureRandom();
    private HandlerThread nativeThread;
    private Messenger messenger;
    private final TransportEpoch epoch = new TransportEpoch();

    @Override public void onCreate() {
        super.onCreate();
        nativeThread = new HandlerThread("fingmi-owned-core");
        nativeThread.start();
        messenger = new Messenger(new Handler(nativeThread.getLooper(), this::handle));
    }

    @Override public IBinder onBind(Intent intent) { return messenger.getBinder(); }

    private boolean handle(Message message) {
        Bundle body=message.getData();
        long token=body.getLong(OWNER);
        Bundle result=new Bundle();
        result.putLong(OWNER,token);
        boolean ready=false;
        try {
            if (message.what==START && message.replyTo!=null && epoch.claim(token)) {
                retire();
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
                result.putInt(SOCKS,socks);
                result.putInt(HTTP,http);
                result.putString(USER,username);
                result.putString(PASSWORD,password);
                ready=true;
            } else if (message.what==STOP && epoch.owns(token)) {
                retire();
                ready=true;
            }
        } catch (Exception | LinkageError ignored) {
            // Never serialize a Core or library exception to the host or logcat.
        }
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

    private void retire() {
        long old=epoch.retire();
        if (old!=0) try {Bridge.stop(old);} catch (Exception | LinkageError ignored) {}
    }

    @Override public void onDestroy() {
        if (nativeThread!=null) {
            Handler handler=new Handler(nativeThread.getLooper());
            handler.post(() -> {retire();nativeThread.quitSafely();});
        }
        super.onDestroy();
    }
}
