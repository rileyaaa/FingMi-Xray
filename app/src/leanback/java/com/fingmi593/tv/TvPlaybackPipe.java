package com.fingmi593.tv;

import android.app.Activity;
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
import android.os.RemoteException;
import android.os.SystemClock;

import androidx.media3.common.MediaItem;
import androidx.media3.datasource.DataSpec;

import com.fingmi593.policy.DraftInput;
import com.fingmi593.policy.PlaybackOwnership;
import com.fongmi.android.tv.player.media.OpticalPlaybackAdmission;
import com.fongmi.android.tv.player.media.PlaybackNetworkScope;
import com.github.catvod.utils.Auth;
import com.github.catvod.net.OkHttp;

import java.io.IOException;
import java.net.InetSocketAddress;
import java.net.Proxy;
import java.util.Map;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicLong;
import java.util.function.BooleanSupplier;
import java.util.function.Consumer;

import okhttp3.Call;
import okhttp3.ConnectionPool;
import okhttp3.Credentials;
import okhttp3.Dispatcher;
import okhttp3.OkHttpClient;

/** Lifetime owner of the local Core and media-only HTTP clients. Main-thread interface. */
public final class TvPlaybackPipe {
    private static final AtomicLong SERIAL = new AtomicLong();
    private final Activity host;
    private final PlaybackOwnership policy = new PlaybackOwnership();
    private final Handler main = new Handler(Looper.getMainLooper());
    private Start active;
    private Call pendingPointer;
    private long pointerGeneration;
    private Object overrideOwner;
    private Boolean overrideEnabled;

    public TvPlaybackPipe(Activity host) { this.host=host; }

    public void clearManualSelection() {
        overrideOwner=null;
        overrideEnabled=null;
    }

    public boolean prefers(Object identity, boolean automatic) {
        if (!java.util.Objects.equals(overrideOwner,identity)) clearManualSelection();
        return overrideEnabled == null ? automatic : overrideEnabled;
    }

    public void toggle(Object identity, boolean automatic) {
        if(identity==null)return;
        boolean prior=prefers(identity,automatic);
        overrideOwner=identity;
        overrideEnabled=!prior;
        stop();
    }

    public boolean automaticLive(String group, String station, String display, boolean catchup) {
        if(catchup)return false;
        TvXrayStore.Read stored=new TvXrayStore(host).read();
        if(stored.state()==TvXrayStore.State.DAMAGED)return true; // blocked rather than quiet direct playback.
        var v=stored.value();
        try{return new com.fingmi593.policy.ChannelRules(v.groups(),v.channels(),v.builtin())
                .decide(group,station,display,false).selected();}
        catch(IllegalArgumentException invalid){return true;}
    }

    public void open(Consumer<Call.Factory> ready, Runnable failed, Runnable onReset) {
        var epoch=TvXrayStore.mediaEpoch();
        TvXrayStore.Read stored=new TvXrayStore(host).read();
        if(!epoch.current()) {stop();onReset.run();}
        else if(stored.state()==TvXrayStore.State.READY) start(epoch,stored.value(),ready,failed,onReset);
        else {stop();failed.run();}
    }

    private void start(TvXrayStore.MediaEpoch epoch,TvXrayStore.Value config,
                       Consumer<Call.Factory> ready,Runnable failed,Runnable onReset) {
        stop();
        long token=SERIAL.updateAndGet(previous -> Math.max(previous+1,SystemClock.elapsedRealtimeNanos()));
        var ticket=policy.begin(PlaybackOwnership.Route.XRAY,false);
        Start start=new Start(epoch,ticket,token,config,ready,failed,onReset);
        active=start;
        if (!epoch.register(start.retired)) { stop(); onReset.run(); return; }
        try {
            if (!host.bindService(new Intent(host,TvXrayService.class),start,Context.BIND_AUTO_CREATE)) {
                start.fail();
            } else {
                start.bound=true;
                main.postDelayed(start.timeout, 18_000);
            }
        } catch (RuntimeException ignored) { start.fail(); }
    }

    @FunctionalInterface public interface PointerResult {
        void resolved(String address,Map<String,String> headers,boolean crossedOrigin);
    }

    public void cancelHeldPointer() {
        pointerGeneration++;
        if (pendingPointer!=null) pendingPointer.cancel();
        pendingPointer=null;
    }

    public void discardUncommittedPointer() {
        // A scope that still owns a pending pointer has not started media.
        if (pendingPointer!=null) stop();
        else cancelHeldPointer();
    }

    public void discardIfInstalledFactory(Call.Factory expected) {
        if (active!=null && active.media==expected) stop();
    }

    public void resolveHeldPointer(Call.Factory readyCalls,String source,Map<String,String> headers,
                                   BooleanSupplier hasSourceLease,PointerResult ready,Runnable failed) {
        final Start bound=active;
        cancelHeldPointer();
        final long generation=pointerGeneration;
        if (bound==null || bound.media!=readyCalls || !bound.owns() || !bound.open.get() || !hasSourceLease.getAsBoolean()) {
            if (hasSourceLease.getAsBoolean()) failed.run();
            return;
        }
        // Callback threads see only atomic/in-process state; Android owner and
        // Activity state are revalidated on the main thread before delivery.
        BooleanSupplier live=() -> bound.open.get() && hasSourceLease.getAsBoolean();
        pendingPointer=ProtectedStrmLoader.start(bound.media,source,headers,live,
                result -> main.post(() -> {
                    if (pointerGeneration!=generation || active!=bound || !bound.owns() || !live.getAsBoolean()) return;
                    pendingPointer=null;
                    ready.resolved(result.address(),result.headers(),result.crossedOrigin());
                }),() -> main.post(() -> {
                    if (pointerGeneration!=generation || active!=bound || !bound.owns() || !live.getAsBoolean()) return;
                    pendingPointer=null;
                    failed.run();
                }));
    }

    // Main-thread production seam only; existing engine selection never calls it yet.
    MpvProgressiveInput prepareScopedProgressiveMpv(PlaybackNetworkScope owner,DataSpec request,
                                                   BooleanSupplier hasSourceLease,boolean seekable) throws IOException {
        final Start bound=active;
        if (bound==null || !bound.owns()) throw new IOException("Media input unavailable");
        return MpvOwnerHttpInput.prepare(owner,bound.media,request,
                () -> bound.open.get() && hasSourceLease.getAsBoolean(),
                seekable,OkHttp::withPlaybackAuth);
    }

    // Dormant image-only permit. No current engine invokes this while preparing playback.
    TvOpticalInput prepareScopedOptical(MediaItem item, Auth.Context auth, DataSpec image,
                                        BooleanSupplier hasSourceLease, boolean nativeIso) throws IOException {
        final Start bound=active;
        if (bound==null || !bound.owns() || hasSourceLease==null) throw new IOException("Media input unavailable");
        var authorized = OpticalPlaybackAdmission.bindImage(item, bound.media, auth, image,
                () -> bound.open.get() && hasSourceLease.getAsBoolean(), nativeIso);
        return new TvOpticalInput(authorized, bound.media, OkHttp::withPlaybackAuth);
    }

    public void stop() {
        cancelHeldPointer();
        var old=active;
        active=null;
        policy.retire();
        if(old!=null) old.close();
    }

    final class Start implements ServiceConnection {
        private final TvXrayStore.MediaEpoch epoch;
        private final Runnable retired=this::profileRetired;
        private final Runnable onReset;
        private final PlaybackOwnership.Ticket ticket;
        private final long token;
        private final TvXrayStore.Value config;
        private final Consumer<Call.Factory> ready;
        private final Runnable failed;
        private final Runnable timeout=this::fail;
        private final AtomicBoolean open=new AtomicBoolean();
        private boolean bound;
        private Messenger service;
        private OkHttpClient media;

        Start(TvXrayStore.MediaEpoch epoch,PlaybackOwnership.Ticket ticket,long token,TvXrayStore.Value config,
              Consumer<Call.Factory> ready,Runnable failed,Runnable onReset) {
            this.epoch=epoch;this.onReset=onReset;
            this.ticket=ticket;this.token=token;this.config=config;this.ready=ready;this.failed=failed;
        }

        private boolean owns() { return epoch.current() && active==this && policy.owns(ticket) && !host.isDestroyed() && !host.isFinishing(); }

        private void profileRetired() {
            open.set(false);
            main.post(() -> {
                if(active!=this)return;
                boolean notify=!host.isDestroyed()&&!host.isFinishing();
                TvPlaybackPipe.this.stop();
                if(notify)onReset.run(); // never treat a deliberate reset as a retryable playback error
            });
        }

        @Override public void onServiceConnected(ComponentName n, IBinder binder) {
            if(!owns())return;
            service=new Messenger(binder);
            Bundle input=new Bundle();
            input.putLong(TvXrayService.OWNER,token);
            input.putString(TvXrayService.LINK,DraftInput.bridgeShare(config.link()));
            input.putString(TvXrayService.PIN,config.pin());
            input.putBoolean(TvXrayService.UDP,config.udp());
            input.putBoolean(TvXrayService.FRAGMENT,config.fragment());
            Message request=Message.obtain(null,TvXrayService.START);
            request.setData(input);
            request.replyTo=new Messenger(new Handler(Looper.getMainLooper(),this::result));
            try{service.send(request);}catch(RemoteException ignored){fail();}
        }

        private boolean result(Message message) {
            Bundle data=message.getData();
            if (!owns() || media!=null || message.what!=TvXrayService.START || data.getLong(TvXrayService.OWNER)!=token) return true;
            main.removeCallbacks(timeout);
            int port=data.getInt(TvXrayService.HTTP);
            String username=data.getString(TvXrayService.USER);
            String pwd=data.getString(TvXrayService.PASSWORD);
            if (!data.getBoolean(TvXrayService.OK) || port<1024 || port>65535 || username==null || pwd==null) {
                fail();return true;
            }
            String auth=Credentials.basic(username,pwd);
            ScopedHttpRequests scoped=new ScopedHttpRequests(open::get);
            media=new OkHttpClient.Builder().connectionPool(new ConnectionPool()).dispatcher(new Dispatcher())
                    .followRedirects(false).followSslRedirects(false)
                    .proxy(new Proxy(Proxy.Type.HTTP,new InetSocketAddress("127.0.0.1",port)))
                    .proxyAuthenticator((route,response) -> response.request().header("Proxy-Authorization")!=null ? null
                            :response.request().newBuilder().header("Proxy-Authorization",auth).build())
                    .addInterceptor(scoped)
                    .addNetworkInterceptor(scoped::checkNetwork)
                    .build();
            if(!epoch.activate(open))return true;
            if(policy.acknowledgeProxy(ticket,true))ready.accept(media);
            else close();
            return true;
        }

        @Override public void onServiceDisconnected(ComponentName n) { fail(); }
        @Override public void onBindingDied(ComponentName n) { fail(); }
        @Override public void onNullBinding(ComponentName n) { fail(); }

        private void fail() {
            if(!owns())return;
            TvPlaybackPipe.this.stop();
            failed.run();
        }

        private void close() {
            open.set(false);
            epoch.unregister(retired);
            main.removeCallbacks(timeout);
            if (media!=null) { media.dispatcher().cancelAll(); media.connectionPool().evictAll(); }
            if (service!=null) {
                Message m=Message.obtain(null,TvXrayService.STOP);
                Bundle data=new Bundle();data.putLong(TvXrayService.OWNER,token);m.setData(data);
                try {service.send(m);}catch(RemoteException ignored){}
            }
            if(bound){ bound=false;try {host.unbindService(this);}catch(IllegalArgumentException ignored){}}
        }
    }
}
