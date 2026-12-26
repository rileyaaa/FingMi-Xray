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
    private Runnable parked;
    private boolean backgroundOff;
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

    public boolean automaticLive(String group, String station, String display, boolean catchup, boolean localMedia) {
        if(catchup)return false;
        TvXrayStore.Read stored=new TvXrayStore(host).read();
        if(stored.state()==TvXrayStore.State.DAMAGED)return true; // blocked rather than quiet direct playback.
        var v=stored.value();
        try{return new com.fingmi593.policy.ChannelRules(v.groups(),v.channels(),v.builtin())
                .decide(group,station,display,false).selected() && !localMedia;}
        catch(IllegalArgumentException invalid){return true;}
    }

    public void open(Consumer<Call.Factory> ready, Runnable failed, Runnable onReset) {
        openLive(null, () -> true, ready, failed, onReset);
    }

    public void openLive(Object catalog, BooleanSupplier current, Consumer<Call.Factory> ready,
                         Runnable failed, Runnable onReset) {
        var epoch=TvXrayStore.mediaEpoch();
        TvXrayStore.Read stored=new TvXrayStore(host).read();
        if(!epoch.current()) {stop();onReset.run();}
        else if(stored.state()==TvXrayStore.State.READY) {
            if (!current.getAsBoolean()) return;
            Object visit=catalog==null?null:TvNetworkRecovery.liveVisit(host);
            if (backgroundOff) {
                deferStart(epoch, stored.value(), catalog, current, ready, failed, onReset);
            } else if (active!=null && active.matches(epoch,stored.value(),catalog,visit)) {
                active.handoff(current,ready,failed,onReset);
            } else start(epoch,stored.value(),catalog,visit,current,ready,failed,onReset);
        }
        else {stop();failed.run();}
    }

    private void deferStart(TvXrayStore.MediaEpoch epoch, TvXrayStore.Value config, Object catalog,
                            BooleanSupplier current, Consumer<Call.Factory> install, Runnable failed, Runnable reset) {
        stop();
        if (install == null) return;
        parked = () -> {
            if (host.isDestroyed() || host.isFinishing() || !current.getAsBoolean()) return;
            var saved = new TvXrayStore(host).read();
            if (!epoch.current() || saved.state() != TvXrayStore.State.READY || !config.equals(saved.value())) {
                reset.run();
                return;
            }
            Object visit = catalog == null ? null : TvNetworkRecovery.liveVisit(host);
            start(epoch, config, catalog, visit, current, install, failed, reset);
        };
    }

    private void start(TvXrayStore.MediaEpoch epoch,TvXrayStore.Value config,
                       Object catalog,Object visit,BooleanSupplier current,Consumer<Call.Factory> ready,Runnable failed,Runnable onReset) {
        stop();
        long token=SERIAL.updateAndGet(previous -> Math.max(previous+1,SystemClock.elapsedRealtimeNanos()));
        var ticket=policy.begin(PlaybackOwnership.Route.XRAY,false);
        Start start=new Start(epoch,ticket,token,config,catalog,visit,current,ready,failed,onReset);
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
        var gate=bound.open;
        BooleanSupplier live=() -> gate.get() && hasSourceLease.getAsBoolean();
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

    public void park(java.util.function.Function<Call.Factory, Consumer<Call.Factory>> snapshot) {
        backgroundOff = true;
        Start route = active;
        if (route == null) return;
        if (!route.owns() || !route.current.getAsBoolean()) {
            stop();
            return;
        }
        // An unfinished bind, service check or pointer still needs its original
        // install callback. An installed player instead owns its current position.
        boolean installed = route.open.get() && !route.checking && pendingPointer == null;
        Consumer<Call.Factory> install = installed ? snapshot.apply(route.media) : route.ready;
        if (active != route) return;
        deferStart(route.epoch, route.config, route.catalog, route.current, install, route.failed, route.onReset);
    }

    public void restoreParked(boolean ownsBinding) {
        backgroundOff = false;
        Runnable resume = parked;
        parked = null;
        if (ownsBinding && resume != null) resume.run();
    }

    // Main-thread production seam only; existing engine selection never calls it yet.
    MpvProgressiveInput prepareScopedProgressiveMpv(PlaybackNetworkScope owner,DataSpec request,
                                                   BooleanSupplier hasSourceLease,boolean seekable) throws IOException {
        final Start bound=active;
        if (bound==null || !bound.owns()) throw new IOException("Media input unavailable");
        var gate=bound.open;
        return MpvOwnerHttpInput.prepare(owner,bound.media,request,
                () -> gate.get() && hasSourceLease.getAsBoolean(),
                seekable,OkHttp::withPlaybackAuth);
    }

    // Dormant image-only permit. No current engine invokes this while preparing playback.
    TvOpticalInput prepareScopedOptical(MediaItem item, Auth.Context auth, DataSpec image,
                                        BooleanSupplier hasSourceLease, boolean nativeIso) throws IOException {
        final Start bound=active;
        if (bound==null || !bound.owns() || hasSourceLease==null) throw new IOException("Media input unavailable");
        var gate=bound.open;
        var authorized = OpticalPlaybackAdmission.bindImage(item, bound.media, auth, image,
                () -> gate.get() && hasSourceLease.getAsBoolean(), nativeIso);
        return new TvOpticalInput(authorized, bound.media, OkHttp::withPlaybackAuth);
    }

    public void stop() {
        parked=null;
        cancelHeldPointer();
        var old=active;
        active=null;
        policy.retire();
        if(old!=null) old.close();
    }

    public boolean canResume(Call.Factory calls) {
        Start route = active;
        return calls != null && route != null && route.media == calls && route.owns()
                && route.open.get() && !route.checking && route.current.getAsBoolean();
    }

    final class Start implements ServiceConnection {
        private final TvXrayStore.MediaEpoch epoch;
        private final Runnable retired=this::profileRetired;
        private Runnable onReset;
        private PlaybackOwnership.Ticket ticket;
        private final Object catalog, visit;
        private BooleanSupplier current;
        private boolean checking;
        private final Runnable checkTimeout=this::retry;
        private final long token;
        private final TvXrayStore.Value config;
        private Consumer<Call.Factory> ready;
        private Runnable failed;
        private final Runnable timeout=this::fail;
        private volatile AtomicBoolean open=new AtomicBoolean();
        private boolean bound;
        private Messenger service;
        private OkHttpClient media;
        private TvPlaybackProxy playbackProxy;

        Start(TvXrayStore.MediaEpoch epoch,PlaybackOwnership.Ticket ticket,long token,TvXrayStore.Value config,
              Object catalog,Object visit,BooleanSupplier current,Consumer<Call.Factory> ready,Runnable failed,Runnable onReset) {
            this.epoch=epoch;this.onReset=onReset;
            this.catalog=catalog;this.visit=visit;this.current=current;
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
            if(!owns() || service!=null)return;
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
            if (!owns() || data.getLong(TvXrayService.OWNER)!=token) return true;
            if (message.what==TvXrayService.LOST) {
                if (checking && data.getBoolean(TvXrayService.RESTART)) retry(); else fail();
                return true;
            }
            if (media!=null || message.what!=TvXrayService.START) return true;
            main.removeCallbacks(timeout);
            int port=data.getInt(TvXrayService.HTTP);
            String username=data.getString(TvXrayService.USER);
            String pwd=data.getString(TvXrayService.PASSWORD);
            if (!data.getBoolean(TvXrayService.OK) || port<1024 || port>65535 || username==null || pwd==null) {
                fail();return true;
            }
            String auth=Credentials.basic(username,pwd);
            playbackProxy=new TvPlaybackProxy(port,auth,open::get);
            media=client(new Proxy(Proxy.Type.HTTP,new InetSocketAddress("127.0.0.1",port)),playbackProxy);
            deliver();
            return true;
        }

        private OkHttpClient client(Proxy proxy, okhttp3.Authenticator local) {
            ScopedHttpRequests scoped=new ScopedHttpRequests(open::get);
            return new OkHttpClient.Builder().connectionPool(new ConnectionPool()).dispatcher(new Dispatcher())
                    .followRedirects(false).followSslRedirects(false)
                    .proxy(proxy).proxyAuthenticator(local)
                    .addInterceptor(scoped)
                    .addNetworkInterceptor(scoped::checkNetwork)
                    .build();
        }

        private boolean matches(TvXrayStore.MediaEpoch expected,TvXrayStore.Value next,Object feed,Object window) {
            return feed!=null && window!=null && catalog==feed && visit==window && epoch==expected
                    && config.equals(next) && bound && service!=null && media!=null && open.get() && owns();
        }

        private void handoff(BooleanSupplier lease,Consumer<Call.Factory> next,Runnable error,Runnable reset) {
            // Only the bound local core survives. Do not share the previous
            // request gate, pending pointer, pool, dispatcher or callback.
            cancelHeldPointer();
            releaseMedia();
            ticket=policy.begin(PlaybackOwnership.Route.XRAY,false);
            current=lease;
            ready=next;
            failed=error;
            onReset=reset;
            open=new AtomicBoolean();
            playbackProxy=playbackProxy.next(open::get);
            media=client(media.proxy(),playbackProxy);
            checking=true;
            var attempt=ticket;
            Message check=Message.obtain(null,TvXrayService.CHECK);
            Bundle data=new Bundle();
            data.putLong(TvXrayService.OWNER,token);
            check.setData(data);
            check.replyTo=new Messenger(new Handler(Looper.getMainLooper(),reply -> {
                if (!checking || attempt!=ticket || !owns()) return true;
                Bundle result=reply.getData();
                if (reply.what!=TvXrayService.CHECK || result.getLong(TvXrayService.OWNER)!=token) return true;
                if (!result.getBoolean(TvXrayService.OK)) {
                    if (result.getBoolean(TvXrayService.RESTART)) retry(); else fail();
                } else {
                    checking=false;
                    main.removeCallbacks(checkTimeout);
                    if (visit!=TvNetworkRecovery.liveVisit(host)) fail();
                    else deliver();
                }
                return true;
            }));
            main.postDelayed(checkTimeout,2_000);
            try {service.send(check);} catch (RemoteException gone) {retry();}
        }

        private void retry() {
            if (!owns() || !checking) return;
            checking=false;
            TvPlaybackPipe.this.stop();
            if (!current.getAsBoolean()) return;
            if (!epoch.current()) {onReset.run();return;}
            if (visit!=TvNetworkRecovery.liveVisit(host)) {failed.run();return;}
            // One fresh bind, never a direct fallback or another reuse attempt.
            start(epoch,config,catalog,visit,current,ready,failed,onReset);
        }

        private void deliver() {
            if (!current.getAsBoolean()) {TvPlaybackPipe.this.stop();return;}
            if(!epoch.activate(open))return;
            if(policy.acknowledgeProxy(ticket,true))ready.accept(media);
            else close();
        }

        @Override public void onServiceDisconnected(ComponentName n) { if (checking) retry(); else fail(); }
        @Override public void onBindingDied(ComponentName n) { if (checking) retry(); else fail(); }
        @Override public void onNullBinding(ComponentName n) { fail(); }

        private void fail() {
            if(!owns())return;
            TvPlaybackPipe.this.stop();
            failed.run();
        }

        private void releaseMedia() {
            open.set(false);
            if (playbackProxy!=null) playbackProxy.retire();
            if (media==null) return;
            // client() creates a private dispatcher per route. Retire its workers
            // without waiting on the TV thread or closing the next route's core.
            var dispatcher=media.dispatcher();
            dispatcher.cancelAll();
            dispatcher.executorService().shutdown();
            media.connectionPool().evictAll();
        }

        private void close() {
            releaseMedia();
            epoch.unregister(retired);
            main.removeCallbacks(timeout);
            main.removeCallbacks(checkTimeout);
            if (service!=null) {
                Message m=Message.obtain(null,TvXrayService.STOP);
                Bundle data=new Bundle();data.putLong(TvXrayService.OWNER,token);m.setData(data);
                try {service.send(m);}catch(RemoteException ignored){}
            }
            if(bound){ bound=false;try {host.unbindService(this);}catch(IllegalArgumentException ignored){}}
        }
    }
}
