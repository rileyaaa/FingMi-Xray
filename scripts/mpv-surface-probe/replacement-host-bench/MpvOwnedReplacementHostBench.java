package com.fingmi593.tv;

// Opt-in host acceptance only. This compilation unit is not part of any App or Android source set.
import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import android.os.Message;
import androidx.media3.common.C;
import androidx.media3.common.MediaItem;
import androidx.media3.common.PlaybackException;
import androidx.media3.common.Player;
import androidx.media3.common.SimpleBasePlayer;
import androidx.media3.common.util.Clock;
import androidx.media3.common.util.HandlerWrapper;
import androidx.media3.datasource.DataSpec;
import androidx.media3.datasource.DefaultHttpDataSource;
import com.fongmi.android.tv.player.media.OpticalPlaybackAdmission;
import com.fongmi.android.tv.player.media.PlaybackNetworkScope;
import com.github.catvod.utils.Auth;
import com.google.common.util.concurrent.Futures;
import com.google.common.util.concurrent.ListenableFuture;
import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.io.InterruptedIOException;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.Proxy;
import java.net.Socket;
import java.net.SocketAddress;
import java.net.UnknownHostException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import java.util.concurrent.ConcurrentLinkedDeque;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;
import java.util.function.BiFunction;
import java.util.function.BooleanSupplier;
import java.util.regex.Pattern;
import javax.net.SocketFactory;
import okhttp3.Call;
import okhttp3.OkHttpClient;

final class MpvOwnedReplacementHostBench {
    private static final String HOST="snapshot.example.org";
    private static final String AUTH_A=Auth.basic("local-replace:a"),AUTH_B=Auth.basic("local-replace:b");
    private static final Pattern RANGE=Pattern.compile("bytes=([0-9]+)-([0-9]+)");
    private static void ok(boolean condition,String reason){if(!condition)throw new AssertionError(reason);}
    private static void reached(CountDownLatch latch,String reason)throws Exception{ok(latch.await(5,TimeUnit.SECONDS),reason);}
    private static void until(HostClock clock,BooleanSupplier condition,String reason)throws Exception{
        long end=System.nanoTime()+6_000_000_000L;
        while(System.nanoTime()<end){clock.drain();if(condition.getAsBoolean())return;Thread.sleep(10);}
        throw new AssertionError(reason);
    }
    @FunctionalInterface interface Test{void run()throws Exception;}
    private static void denied(Test job,OwnedHttpProfiles.Reason reason)throws Exception {
        try{job.run();throw new AssertionError("unexpectedly admitted "+reason);}
        catch(OwnedHttpProfiles.Denied e){ok(e.reason==reason,"wrong rejection: "+e.reason);}
    }
    static final class Fixture implements AutoCloseable {
        final HttpServer server;
        final ExecutorService workers=Executors.newCachedThreadPool();
        final InetAddress loop=InetAddress.getByAddress(new byte[]{127,0,0,1});
        final List<String> requests=new CopyOnWriteArrayList<>();
        final AtomicInteger unexpected=new AtomicInteger(),connections=new AtomicInteger();
        final CountDownLatch unblockBody=new CountDownLatch(1),openA=new CountDownLatch(1),openE=new CountDownLatch(1);
        final byte[] red, green;
        Fixture(byte[] red,byte[] green)throws IOException {
            this.red=red;this.green=green;
            server=HttpServer.create(new InetSocketAddress(loop,0),0);
            server.createContext("/",this::handle);server.setExecutor(workers);server.start();
        }
        String url(String path){return "http://"+HOST+":"+server.getAddress().getPort()+path;}
        SocketFactory onlyFixture(){
            var allowed=new InetSocketAddress(loop,server.getAddress().getPort());
            return new SocketFactory(){
                @Override public Socket createSocket(){
                    return new Socket(){
                        @Override public void connect(SocketAddress endpoint,int timeout)throws IOException{
                            if(!allowed.equals(endpoint)){unexpected.incrementAndGet();throw new IOException("outside authored fixture");}
                            connections.incrementAndGet();super.connect(endpoint,timeout);
                        }
                    };
                }
                @Override public Socket createSocket(String h,int p)throws IOException{throw new IOException("unresolved socket disallowed");}
                @Override public Socket createSocket(String h,int p,InetAddress a,int n)throws IOException{throw new IOException("unresolved socket disallowed");}
                @Override public Socket createSocket(InetAddress h,int p)throws IOException{throw new IOException("unscoped socket disallowed");}
                @Override public Socket createSocket(InetAddress h,int p,InetAddress a,int n)throws IOException{throw new IOException("unscoped socket disallowed");}
            };
        }
        private void handle(HttpExchange x)throws IOException{
            try(x){
                final String path=x.getRequestURI().getRawPath();
                final String display=x.getRequestHeaders().getFirst("X-Playback-Profile");
                final String auth=x.getRequestHeaders().getFirst("Authorization");
                requests.add(path);
                boolean isA=Set.of("/a.mkv","/c.mkv","/e.mkv").contains(path);
                boolean isB=Set.of("/b.mkv","/d.mkv").contains(path);
                if(!x.getRequestMethod().equals("GET")||(!isA&&!isB) ||
                   !(isA?"A".equals(display)&&AUTH_A.equals(auth):"B".equals(display)&&AUTH_B.equals(auth))){
                    unexpected.incrementAndGet();x.sendResponseHeaders(400,-1);return;
                }
                if(path.equals("/d.mkv")){x.sendResponseHeaders(403,-1);return;}
                boolean block=path.equals("/a.mkv")||path.equals("/e.mkv");
                byte[] wave=isA?red:green;
                var raw=x.getRequestHeaders().getFirst("Range");
                var range=RANGE.matcher(raw==null?"":raw);
                if(!range.matches()){unexpected.incrementAndGet();x.sendResponseHeaders(416,-1);return;}
                int first=Integer.parseInt(range.group(1)),last=Integer.parseInt(range.group(2));
                if(first<0||last<first||last>=wave.length){unexpected.incrementAndGet();x.sendResponseHeaders(416,-1);return;}
                x.getResponseHeaders().add("Content-Type","video/x-matroska");
                x.getResponseHeaders().add("Content-Range","bytes "+first+"-"+last+"/"+wave.length);
                x.sendResponseHeaders(206,last-first+1);
                if(block){
                    if(first!=0){unexpected.incrementAndGet();return;}
                    x.getResponseBody().write(wave,0,8);x.getResponseBody().flush();
                    (path.equals("/a.mkv")?openA:openE).countDown();
                    try{unblockBody.await(25,TimeUnit.SECONDS);}catch(InterruptedException e){Thread.currentThread().interrupt();}
                }else x.getResponseBody().write(wave,first,last-first+1);
            }
        }
        @Override public void close(){unblockBody.countDown();server.stop(0);workers.shutdownNow();}
    }

    static final class Owner implements AutoCloseable{
        final OkHttpClient client;
        final List<Call> allocated=new CopyOnWriteArrayList<>();
        final PlaybackNetworkScope associated;
        Owner(Fixture f,String auth){
            client=new OkHttpClient.Builder().proxy(Proxy.NO_PROXY).socketFactory(f.onlyFixture()).dns(h->{
                if(!h.equals(HOST)){f.unexpected.incrementAndGet();throw new UnknownHostException("outside fixture");}
                return List.of(f.loop);
            }).followRedirects(false).followSslRedirects(false).retryOnConnectionFailure(false)
                .readTimeout(9,TimeUnit.SECONDS).build();
            Auth.Context context=Auth.capture(f.url("/"),Map.of("Authorization",auth),f.url("/"),auth);
            ok(context!=null,"cannot capture synthetic App auth context");
            associated=new PlaybackNetworkScope(context, request->{
                var call=client.newCall(request);allocated.add(call);return call;
            });
        }
        OwnedHttpProfiles.Profile profile(String exact,String name,long extent){
            return new OwnedHttpProfiles.Profile(Uri.parse(exact),associated,associated.calls(),Map.of("X-Playback-Profile",name),extent,(installed,auth)->{
                ok(installed==associated.calls()&&auth==associated.auth(),"auth was not scoped to the selected App owner");
                return request -> {
                    var b=request.newBuilder();
                    auth.getHeaders(request.url().toString(),Map.of()).forEach(b::header);
                    return installed.newCall(b.build());
                };
            });
        }
        MediaItem item(String name,String exact){return new MediaItem.Builder().setMediaId(name).setUri(exact).setTag(associated).build();}
        @Override public void close(){client.dispatcher().cancelAll();client.connectionPool().evictAll();client.dispatcher().executorService().shutdownNow();}
    }

    private static void noDrain(BooleanSupplier signal,String reason)throws Exception{
        long deadline=System.nanoTime()+6_000_000_000L;
        while(!signal.getAsBoolean()&&System.nanoTime()<deadline)Thread.sleep(8);
        ok(signal.getAsBoolean(),reason);
    }
    private static void receipt(ReplacePlayer.First first,long Id,int rate,boolean green,long min,long max){
        var scope=first!=null&&first.request()==Id&&first.entry()>0&&first.videoFrame()>0;
        var color=first!=null&&(green?first.green()>=5450&&first.red()==0:first.red()>=5450&&first.green()==0);
        if(!scope||!color||first.sampleRate()!=rate||first.startTimeMs()<min||first.startTimeMs()>max)
            throw new AssertionError("wrong initial native pixel/clock receipt: "+first+" expected="+min+".."+max);
    }
    public static void main(String[] args)throws Exception {
        if(args.length!=5||!"linux-host-only".equals(args[0]))
            throw new IllegalArgumentException("Linux host-only invocation required");
        System.out.println("HOST ONLY: Linux JVM and EGL pbuffer; NOT the Android App, an APK, or a TV.");
        System.load(args[1]);System.load(args[2]);
        androidx.media3.common.util.Log.setLogLevel(androidx.media3.common.util.Log.LOG_LEVEL_OFF);
        try(var f=new Fixture(Files.readAllBytes(Path.of(args[3])),Files.readAllBytes(Path.of(args[4])));
            var a=new Owner(f,AUTH_A);var b=new Owner(f,AUTH_B)){
            var clock=new HostClock();
            var profiles=new OwnedHttpProfiles();
            var adapter=new ReplacePlayer(clock,profiles);
            Player player=adapter;
            var ready=new CopyOnWriteArrayList<String>();
            var errors=new CopyOnWriteArrayList<String>();
            player.addListener(new Player.Listener(){
                @Override public void onPlaybackStateChanged(int state){
                    if(state==Player.STATE_READY)ready.add(player.getCurrentMediaItem().mediaId);
                }
                @Override public void onPlayerError(androidx.media3.common.PlaybackException error){
                    errors.add(player.getCurrentMediaItem().mediaId);
                }
            });

            var au=f.url("/a.mkv");profiles.configure(a.profile(au,"A",f.red.length));
            player.setMediaItem(a.item("A",au),780);var old=adapter.currentRevision();
            player.prepare();player.play();
            reached(f.openA,"A did not reach actual HTTP body gate on its initial accepted native load");
            clock.drain();
            ok(old.workerFirst==null&&ready.isEmpty()&&errors.isEmpty()&&!a.allocated.get(0).isCanceled(),
                "gated A emitted playback/presentation before media arrived");
            denied(()->profiles.configure(new DefaultHttpDataSource.Factory()),OwnedHttpProfiles.Reason.TYPED_OWNER_REQUIRED);

            var bu=f.url("/b.mkv");profiles.configure(b.profile(bu,"B",f.green.length));
            player.setMediaItem(b.item("B",bu),1640);var second=adapter.currentRevision();
            // A's server still cannot deliver a full Matroska packet. Preparing B twice cannot enqueue two native loads.
            player.prepare();player.prepare();player.play();
            until(clock,()->ready.contains("B")&&player.isPlaying()&&player.getCurrentPosition()>=1800,
                  "same stock Player failed to present/start B after retiring A");
            var firstB=adapter.appFrame();
            receipt(firstB,second.id(),32000,true,1590,1690);
            ok(ready.equals(List.of("B"))&&errors.isEmpty()&&old.workerFirst==null&&a.allocated.get(0).isCanceled()&&
               f.unblockBody.getCount()==1&&f.requests.stream().filter(r->r.equals("/a.mkv")).count()==1&&
               adapter.acceptedLoads.equals(List.of(old.id(),second.id()))&&adapter.handles()==1,
               "stale A escaped, duplicated or held blocking B on the same Player");
            System.out.println("PASS [Linux host only] same stock Player + one MPV/EGL owner: blocked A cancelled before second open/READY/pixel, B preserved independent source and first green frame at requested 1640 ms; actual clock advanced.");

            // Deliberately hold the real application queue, not the real renderer. Only C's authentic worker receipt can get here.
            var cu=f.url("/c.mkv");profiles.configure(a.profile(cu,"A",f.red.length));
            player.setMediaItem(a.item("C",cu),0);var third=adapter.currentRevision();
            noDrain(()->third.workerFirst!=null,"C did not produce a real queued worker first-frame receipt");
            receipt(third.workerFirst,third.id(),48000,false,0,50);
            ok(third.workerFirst.entry()!=firstB.entry()&&adapter.appFrame()==null,
               "C did not produce independent, as-yet-unpublished first red frame");
            var du=f.url("/d.mkv");profiles.configure(b.profile(du,"B",f.green.length));
            player.setMediaItem(b.item("D",du),350);var fourth=adapter.currentRevision();
            clock.drain();
            ok(ready.equals(List.of("B"))&&adapter.appFrame()==null&&player.getPlaybackState()==Player.STATE_BUFFERING,
                "stale queued actual C frame/READY published after D replaced it");
            until(clock,()->errors.equals(List.of("D")),"current D's real authored HTTP refusal did not enter stock Player error");
            ok(player.getPlayerError()!=null&&player.getPlayerError().getCause()==null&&fourth.workerFirst==null&&
               ready.equals(List.of("B"))&&f.requests.stream().filter(r->r.equals("/d.mkv")).count()==1,
                "current HTTP refusal leaked details, fabricated a frame or retried transport");
            System.out.println("PASS [Linux host only] genuine queued zero-start red C receipt rejected after D replacement; real D HTTP refusal emitted one scoped stock Player error, no READY or frame.");

            var eu=f.url("/e.mkv");profiles.configure(a.profile(eu,"A",f.red.length));
            player.setMediaItem(a.item("E",eu));var fifth=adapter.currentRevision();
            player.prepare();reached(f.openE,"E did not enter actual blocked default-start media");
            player.release();
            ok(adapter.awaitDisposed(),"native event owner/renderer did not close after release");
            clock.drain();
            ok(fifth.workerFirst==null&&adapter.appFrame()==null&&ready.equals(List.of("B"))&&errors.equals(List.of("D"))&&
               a.allocated.get(a.allocated.size()-1).isCanceled()&&!player.isCommandAvailable(Player.COMMAND_PREPARE)&&
               adapter.acceptedLoads.equals(List.of(old.id(),second.id(),third.id(),fourth.id(),fifth.id()))&&
               adapter.handles()==1&&f.connections.get()>=2&&f.unexpected.get()==0,
               "release resurrected callbacks, did not cancel owned transport or restarted the native Player");
            System.out.println("PASS [Linux host only] same Player recovered from error for a new selection; release cancelled blocked E, drained without stale callbacks; exactly one accepted load per revision and one native handle.");
        }
    }
}

/** Scratch only: app-owned source generations over one Player, native state and one event/render worker. */
final class ReplacePlayer extends SimpleBasePlayer {
    record First(long request,long entry,long videoFrame,long red,long green,long startTimeMs,int sampleRate){}
    static final class Revision {
        final OwnedHttpProfiles.Selected scope;
        final long start;
        volatile long position;
        volatile First workerFirst;
        Revision(OwnedHttpProfiles.Selected scope,long start){
            this.scope=scope;this.start=start;position=start==C.TIME_UNSET?0:start;
        }
        long id(){return scope.id();}
    }
    static final Commands EMPTY=new Commands.Builder().add(COMMAND_SET_MEDIA_ITEM).add(COMMAND_RELEASE).build();
    static final Commands ACTIVE=EMPTY.buildUpon().add(COMMAND_GET_CURRENT_MEDIA_ITEM).add(COMMAND_GET_TIMELINE)
      .add(COMMAND_PREPARE).add(COMMAND_PLAY_PAUSE).build();
    static final long DRAWABLE=10;
    private final HostClock dispatch;
    private final OwnedHttpProfiles profiles;
    private final AtomicBoolean closed=new AtomicBoolean(),playIntent=new AtomicBoolean();
    private final AtomicReference<Revision> current=new AtomicReference<>();
    private final CountDownLatch disposed=new CountDownLatch(1);
    private final AtomicInteger handles=new AtomicInteger();
    final List<Long> acceptedLoads=new CopyOnWriteArrayList<>();
    private boolean started;
    private int phase=STATE_IDLE;
    private PlaybackException error;
    private First appFirst;

    ReplacePlayer(HostClock clock,OwnedHttpProfiles profiles) {
        super(clock.looper,clock);
        if(Thread.currentThread()!=clock.looper.getThread())throw new IllegalStateException("wrong application thread");
        this.dispatch=clock;this.profiles=profiles;
    }
    @Override protected State getState() {
        final Revision wanted=current.get();
        var b=new State.Builder().setAvailableCommands(closed.get()||wanted==null?EMPTY:ACTIVE)
            .setPlaybackState(phase).setPlayWhenReady(playIntent.get(),PLAY_WHEN_READY_CHANGE_REASON_USER_REQUEST)
            .setIsLoading(phase==STATE_BUFFERING).setPlayerError(error);
        if(wanted!=null&&!closed.get()){
            b.setPlaylist(List.of(new MediaItemData.Builder(wanted.id()).setMediaItem(wanted.scope.item()).build()))
                .setCurrentMediaItemIndex(0).setContentPositionMs(()->wanted.position);
        }
        return b.build();
    }
    @Override protected ListenableFuture<?> handleSetMediaItems(List<MediaItem> items,int index,long start) {
        if(closed.get()||items.size()!=1||index>0)throw new IllegalArgumentException("one scoped request required");
        final var next=new Revision(profiles.select(items.get(0),()->!closed.get()),start);
        // Captured at public Player.setMediaItem, not at prepare or a worker's eventual start.
        Revision previous=current.get();
        if(previous!=null)previous.scope.retire();
        current.set(next);
        appFirst=null;error=null;phase=started?STATE_BUFFERING:STATE_IDLE;
        return Futures.immediateVoidFuture();
    }
    @Override protected ListenableFuture<?> handlePrepare() {
        if(!started&&!closed.get()&&current.get()!=null){
            started=true;phase=STATE_BUFFERING;
            Thread t=new Thread(this::ownEngine,"one-MPV-request-worker");t.setDaemon(true);t.start();
        }
        return Futures.immediateVoidFuture();
    }
    @Override protected ListenableFuture<?> handleSetPlayWhenReady(boolean playing) {
        playIntent.set(playing);
        return Futures.immediateVoidFuture();
    }
    @Override protected ListenableFuture<?> handleRelease() {
        if(closed.compareAndSet(false,true)){
            Revision previous=current.getAndSet(null);
            if(previous!=null)previous.scope.retire();
            playIntent.set(false);phase=STATE_IDLE;error=null;appFirst=null;
            if(!started)disposed.countDown();
        }
        return Futures.immediateVoidFuture();
    }
    private boolean live(Revision candidate){return !closed.get()&&candidate==current.get();}
    private void appReady(Revision candidate,First receipt) {
        dispatch.post(()->{
            if(!live(candidate))return; // independently check after crossing the app queue
            appFirst=receipt;phase=STATE_READY;invalidateState();
        });
    }
    private void appFailed(Revision candidate){
        dispatch.post(()->{
            if(!live(candidate))return;
            appFirst=null;phase=STATE_IDLE;
            error=new PlaybackException("Scoped playback unavailable",null,PlaybackException.ERROR_CODE_IO_UNSPECIFIED);
            invalidateState();
        });
    }
    private void ownEngine(){
        try{
            if(closed.get())return;
            long n=create();
            if(n==0)throw new IOException("native constructor");
            handles.incrementAndGet();
            var offered=new MpvOwnedBridge.Initialization(n);
            try (var bridge=MpvOwnedBridge.adopt(offered)) {
                long egl=ReplacementRenderHost.newSurfaceOwner(n);
                if(egl==0)throw new IOException("authored EGL runtime");
                try{
                    if(!ReplacementRenderHost.surface(egl,DRAWABLE,96,64))throw new IOException("authored drawable");
                    execute(n,egl,bridge);
                }finally{ReplacementRenderHost.closeSurfaceOwner(egl);}
            }finally{var unadopted=offered.takeUnadopted();if(unadopted!=0)destroy(unadopted);}
        }catch(IOException|RuntimeException|LinkageError failure){
            var target=current.get();
            if(target!=null)appFailed(target);
        }finally{disposed.countDown();}
    }
    private void execute(long n,long egl,MpvOwnedBridge bridge)throws IOException {
        Revision selected=null;
        boolean playing=false,terminal=false,hasFirst=false;
        long deadline=0;
        while(!closed.get()){
            Revision desired=current.get();
            if(desired!=selected){
                if(desired==null)return;
                selected=desired;playing=false;terminal=false;hasFirst=false;
                try{
                    if(!holdPaused(n)||!ReplacementRenderHost.beginMedia(egl,selected.id()))throw new IOException("owned selection");
                    final var input=selected.scope.claim();
                    int result;
                    try{result=bridge.loadAt(input,selected.id(),selected.start);}
                    catch(RuntimeException|LinkageError ex){input.close();throw ex;}
                    if(result<0){input.close();throw new IOException("owned load declined");}
                    acceptedLoads.add(selected.id());
                    deadline=System.nanoTime()+3_500_000_000L;
                }catch(IOException|RuntimeException failure){terminal=true;if(live(selected))appFailed(selected);}
            }
            bridge.pollOwnedEvent(12);
            if(selected==null||terminal||!live(selected))continue;
            var frameSource=bridge.renderTicket(selected.id());
            var measure=frameSource==null?null:readClock(n,frameSource.entry,!playing);
            if(measure!=null&&live(selected)){
                selected.position=measure[1]/1000;
                if(!hasFirst){
                    var frame=ReplacementRenderHost.present(egl,DRAWABLE,frameSource,selected.id(),frameSource.entry,true,false);
                    if(frame!=null&&frame[4]==1&&frame[0]==frameSource.entry&&frame[1]>0){
                        hasFirst=true;
                        var first=new First(selected.id(),frame[0],frame[1],frame[2],frame[3],
                                selected.position,(int)measure[0]);
                        appReady(selected,first);
                        selected.workerFirst=first; // workers cannot claim the app has drained its queue
                    }
                }
                if(hasFirst&&live(selected)&&playIntent.get()!=playing){
                    var wanted=playIntent.get();
                    if(!setPause(n,frameSource.entry,!wanted)){terminal=true;appFailed(selected);}
                    else playing=wanted;
                }
            }
            if(!hasFirst&&System.nanoTime()>=deadline&&live(selected)){terminal=true;appFailed(selected);}
        }
    }
    Revision currentRevision(){return current.get();}
    First appFrame(){return appFirst;}
    int handles(){return handles.get();}
    boolean awaitDisposed()throws InterruptedException{return disposed.await(4,TimeUnit.SECONDS);}
    private static native long create();
    private static native void destroy(long n);
    private static native boolean holdPaused(long n);
    private static native long[] readClock(long n,long entry,boolean paused);
    private static native boolean setPause(long n,long entry,boolean paused);
}

/** Independently authored TV-owner admission experiment. No app wiring or vendor emulation. */
final class OwnedHttpProfiles {
    enum Reason { DISC_RUNTIME_REQUIRED, SMB_RUNTIME_REQUIRED, TYPED_OWNER_REQUIRED, WRONG_REQUEST, UNSUPPORTED_MEDIA }
    static final class Denied extends IllegalArgumentException {
        final Reason reason;
        Denied(Reason reason){super(reason.name());this.reason=reason;}
    }

    record Profile(Uri exactUri, PlaybackNetworkScope owner, Call.Factory installed, Map<String,String> headers, long extent,
                  BiFunction<Call.Factory,Auth.Context,Call.Factory> auth) {
        Profile {
            Objects.requireNonNull(exactUri);
            Objects.requireNonNull(auth);
            if(owner==null||owner.calls()!=installed)throw new Denied(Reason.TYPED_OWNER_REQUIRED);
            if(extent<44||extent>4*1024*1024L)throw new Denied(Reason.UNSUPPORTED_MEDIA);
            headers=Map.copyOf(headers);
        }
    }

    private Profile future;
    private long generation;

    void configure(Object candidate) {
        if(!(candidate instanceof Profile profile))throw new Denied(Reason.TYPED_OWNER_REQUIRED);
        future=profile;
    }

    record Selected(long id, MediaItem item, Snapshot lease) {
        MpvProgressiveInput claim() throws IOException { return lease.claim(id,item); }
        void retire() { lease.retire(); }
    }

    Selected select(MediaItem item,BooleanSupplier playerAlive) {
        var lc=Objects.requireNonNull(item).localConfiguration;
        if(lc==null)throw new Denied(Reason.UNSUPPORTED_MEDIA);
        String scheme=lc.uri.getScheme();
        if(OpticalPlaybackAdmission.optical(item,false) || "dvd".equalsIgnoreCase(scheme) ||
                "bluray".equalsIgnoreCase(scheme) || "bd".equalsIgnoreCase(scheme))
            throw new Denied(Reason.DISC_RUNTIME_REQUIRED);
        if("smb".equalsIgnoreCase(scheme))throw new Denied(Reason.SMB_RUNTIME_REQUIRED);
        if(!"http".equalsIgnoreCase(scheme)&&!"https".equalsIgnoreCase(scheme))
            throw new Denied(Reason.UNSUPPORTED_MEDIA);
        if(lc.drmConfiguration!=null||lc.adsConfiguration!=null||!lc.subtitleConfigurations.isEmpty()||
                !lc.streamKeys.isEmpty()||!item.clippingConfiguration.equals(MediaItem.ClippingConfiguration.UNSET)||
                item.requestMetadata.extras!=null&&!item.requestMetadata.extras.isEmpty())
            throw new Denied(Reason.UNSUPPORTED_MEDIA);
        Profile bound=future;
        if(bound==null||lc.tag!=bound.owner())throw new Denied(Reason.TYPED_OWNER_REQUIRED);
        if(!bound.exactUri().equals(lc.uri)||(item.requestMetadata.mediaUri!=null&&!lc.uri.equals(item.requestMetadata.mediaUri)))
            throw new Denied(Reason.WRONG_REQUEST);
        var request=new DataSpec.Builder().setUri(lc.uri).setLength(bound.extent())
                .setHttpRequestHeaders(bound.headers()).build();
        long id=Math.incrementExact(generation);generation=id;
        try { return new Selected(id,item,new Snapshot(bound,id,item,request,playerAlive)); }
        catch(IOException invalid){ throw new Denied(Reason.TYPED_OWNER_REQUIRED); }
    }

    static final class Snapshot {
        private final MediaItem item;
        private final long id;
        private final BooleanSupplier playerAlive;
        private final AtomicBoolean retired=new AtomicBoolean(), handedOut=new AtomicBoolean();
        private final MpvProgressiveInput input;
        Snapshot(Profile profile,long id,MediaItem item,DataSpec request,BooleanSupplier playerAlive)throws IOException {
            this.id=id;this.item=item;this.playerAlive=Objects.requireNonNull(playerAlive);
            input=MpvOwnerHttpInput.prepare(profile.owner(),profile.installed(),request,this::stillCurrent,true,profile.auth());
        }
        private boolean stillCurrent(){return !retired.get()&&playerAlive.getAsBoolean();}
        MpvProgressiveInput claim(long presented,MediaItem exact)throws IOException{
            if(presented!=id||exact!=item)throw new Denied(Reason.WRONG_REQUEST);
            if(!stillCurrent()||!handedOut.compareAndSet(false,true))throw new InterruptedIOException("Media input retired");
            return input;
        }
        void retire() { if(retired.compareAndSet(false,true))input.cancel(); }
    }
}

/** A bounded manually drained application queue only, not an MPV/Media3 API double. */
final class HostClock implements Clock {
    final Looper looper=Looper.bindForHost();
    final ConcurrentLinkedDeque<Task> q=new ConcurrentLinkedDeque<>();
    record Task(Port port,int what,Runnable call){}
    void post(Runnable r){q.addLast(new Task(null,-1,r));}
    void drain(){for(int i=0;i<1000;i++){Task t=q.pollFirst();if(t==null)return;t.call().run();}throw new AssertionError("unbounded app queue");}
    @Override public long currentTimeMillis(){return System.currentTimeMillis();}
    @Override public long elapsedRealtime(){return System.nanoTime()/1000000;}
    @Override public long uptimeMillis(){return elapsedRealtime();}
    @Override public long nanoTime(){return System.nanoTime();}
    @Override public void onThreadBlocked(){}
    @Override public HandlerWrapper createHandler(Looper l, Handler.Callback cb){if(l!=looper)throw new IllegalStateException();return new Port(cb);}
    private final class Port implements HandlerWrapper{
        final Handler.Callback callback;Port(Handler.Callback cb){callback=cb;}
        final class Cmd implements HandlerWrapper.Message{
            final int what;Cmd(int w){what=w;}
            Task asTask(){return new Task(Port.this,what,()->{android.os.Message m=android.os.Message.obtain();m.what=what;callback.handleMessage(m);});}
            @Override public void sendToTarget(){q.addLast(asTask());}
            @Override public HandlerWrapper getTarget(){return Port.this;}
        }
        @Override public Looper getLooper(){return looper;}
        @Override public boolean hasMessages(int n){return q.stream().anyMatch(t->t.port()==this&&t.what()==n);}
        @Override public HandlerWrapper.Message obtainMessage(int n){return new Cmd(n);}
        @Override public HandlerWrapper.Message obtainMessage(int n,Object o){throw new UnsupportedOperationException();}
        @Override public HandlerWrapper.Message obtainMessage(int n,int a,int b){throw new UnsupportedOperationException();}
        @Override public HandlerWrapper.Message obtainMessage(int n,int a,int b,Object o){throw new UnsupportedOperationException();}
        @Override public boolean sendMessageAtFrontOfQueue(HandlerWrapper.Message m){return q.offerFirst(((Cmd)m).asTask());}
        @Override public boolean sendEmptyMessage(int n){return q.offerLast(new Cmd(n).asTask());}
        @Override public boolean sendEmptyMessageDelayed(int n,int t){throw new UnsupportedOperationException();}
        @Override public boolean sendEmptyMessageAtTime(int n,long t){throw new UnsupportedOperationException();}
        @Override public void removeMessages(int n){q.removeIf(t->t.port()==this&&t.what()==n);}
        @Override public void removeCallbacks(Runnable r){q.removeIf(t->t.port()==this&&t.call()==r);}
        @Override public void removeCallbacksAndMessages(Object o){if(o!=null)throw new UnsupportedOperationException();q.removeIf(t->t.port()==this);}
        @Override public boolean post(Runnable r){return q.offerLast(new Task(this,-1,r));}
        @Override public boolean postDelayed(Runnable r,long n){if(n!=0)throw new UnsupportedOperationException();return post(r);}
        @Override public boolean postAtFrontOfQueue(Runnable r){return q.offerFirst(new Task(this,-1,r));}
    }
}

/** JNI signatures for exact 3ed8bc3 source-built, headless renderer used by this scratch host only. */
final class ReplacementRenderHost {
    static native long newSurfaceOwner(long initialized);
    static native void closeSurfaceOwner(long renderer);
    static native boolean surface(long renderer,long drawable,int width,int height);
    static native boolean beginMedia(long renderer,long request);
    static native long[] present(long renderer,long drawable,MpvOwnedBridge.RenderTicket ticket,long request,
                                 long entry,boolean force,boolean wrongFrame);
}
