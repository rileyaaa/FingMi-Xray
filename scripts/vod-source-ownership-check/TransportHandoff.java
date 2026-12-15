// SPDX-License-Identifier: GPL-3.0-only
package com.fingmi593.tv;

import com.fingmi593.policy.*;
import java.io.IOException;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.Proxy;
import java.security.SecureRandom;
import java.util.*;
import java.util.concurrent.atomic.*;
import java.util.function.*;
import okhttp3.*;

/** Host-only projection: all framework messages queued, no listeners or real accounts. */
public final class TransportHandoff {
    private static int count;
    private static void check(boolean pass,String label) {
        if (!pass) throw new AssertionError(label);
        count++;
    }

    static class C {static final long TIME_UNSET=-9223372036854775807L;}
    static class Constant {static final long TIMEOUT_PLAY=1000;}
    static class App {static void removeCallbacks(Object ignored){} static void post(Object ignored,int wait){}}
    static class PlayerSetting {static boolean off; static boolean isBackgroundOff(){return off;}}
    static class Lifecycle {
        enum State {CREATED,STARTED; boolean isAtLeast(State level){return ordinal()>=level.ordinal();}}
        State getCurrentState(){return State.CREATED;}
    }
    static class MediaItem {String mediaId="fixture"; Object localConfiguration=new Object();}
    static class Player {
        static final int STATE_IDLE=1, STATE_READY=3, STATE_BUFFERING=2, STATE_ENDED=4;
        boolean playing,live;
        int state=STATE_READY;
        MediaItem item=new MediaItem();
        MediaItem getCurrentMediaItem(){return item;}
        boolean getPlayWhenReady(){return playing;}
        int getPlaybackState(){return state;}
        long getCurrentPosition(){return 45678;}
        boolean isCurrentMediaItemLive(){return live;}
        boolean isCurrentMediaItemDynamic(){return live;}
        void stop(){state=STATE_IDLE;}
    }
    static class PlaySpec {
        Call.Factory calls;
        Call.Factory getScopedCalls(){return calls;}
        PlaySpec scopedCalls(Call.Factory next){calls=next;return this;}
        String getUrl(){return "fixture";}
    }
    static class FakeShift {
        final FakeShift handler=this;
        class Window {void onSourceRestart(){resets++;}}
        final Window timeline=new Window();
        final Object update=new Object();
        int parks,restores,resets;
        boolean active,replaying;
        Call call;
        java.util.concurrent.Future<?> pending;
        boolean isActive(){return active;}
        boolean isReplaying(){return replaying;}
        void removeCallbacks(Object task){if(task!=update)throw new AssertionError();parks++;}
        void updateWindow(){restores++;}
    }
    static class FakeManager {
        final Player player=new Player(),engine=player;
        final Shift timeshift=new Shift();
        PlaySpec spec=new PlaySpec();
        long playbackAttempt=1,position;
        int restarts;
        Object runnable=new Object();
        Call.Factory getScopedPlaybackCalls(){return spec.getScopedCalls();}
        void pause(){player.playing=false;}
        void play(){player.playing=true;}
        void cancelSubtitleTranslation(){} void endSpeedPress(){}
        Player getPlayer(){return player;}
        void setMediaItem(long timeout,long pos,boolean fresh){
            check(!fresh&&!player.playing&&spec.calls!=null,"resumed with a fresh auto-play request or direct");
            restarts++;position=pos;playbackAttempt++;player.state=Player.STATE_READY;
        }
    }
    class FakeScreen {
        final Manager manager=new Manager();
        final TvPlaybackPipe fingmiPipe=pipe;
        final FakeScreen mClock=this,mBinding=this,progress=this,mInput=this,mViewModel=this,liveSources=this;
        Call.Factory mGuideCalls;
        int guides,cancelled;
        boolean pip,config,binding=true;
        Object mR2,mR3,mService=this;
        Manager player(){return manager;}
        boolean isOwner(){return binding;} boolean isBindingOwner(){return binding;}
        final Set<String> discMenuHeldKeys=new HashSet<>();
        boolean playbackReplaced;
        boolean isRedirect(){return false;}
        FakeScreen getPlayerView(){return this;}
        void setDiscMenuController(Object controller){} void detachPlayerView(){} void onStop(){}
        Lifecycle getLifecycle(){return new Lifecycle();}
        boolean isChangingConfigurations(){return config;}
        boolean isInPictureInPictureMode(){return pip;}
        boolean isFinishing(){return host.finishing;} boolean isDestroyed(){return host.destroyed;}
        boolean isWebPlaybackActive(){return false;} boolean isIsoPlaybackOngoing(){return false;}
        void pauseWebPlaybackForResume(){throw new AssertionError();}
        boolean canResumeScopedPlayback(Call.Factory calls){return false;}
        FakeScreen stop(){return this;} void start(){} void onStart(){}
        void cancelSeek(){} void saveHistory(boolean b){} void cancelLiveInput(){}
        Object getRoot(){return this;} boolean isVisible(Object v){return false;}
        Object current(){return this;} void cancelPlaybackGuide(Object t){cancelled++;}
        void openGuide(Object t,Call.Factory calls){mGuideCalls=calls;guides++;}
    }

    // Insert production methods here.

    static final class TvNetworkRecovery {
        static Object visit;
        static Object liveVisit(Activity host){return visit;}
    }
    static class Activity {
        int binds,unbinds;
        boolean finishing,destroyed; boolean isFinishing(){return finishing;}
        boolean isDestroyed(){return destroyed;}
        boolean bindService(Intent i,ServiceConnection c,int flags) {
            binds++;
            now.add(() -> c.onServiceConnected(null,process.onBind(i)));
            return true;
        }
        void unbindService(ServiceConnection c){unbinds++;}
    }
    record Intent(Activity owner,Class<?> what) {}
    static class Context {static final int BIND_AUTO_CREATE=1;}
    static class ComponentName {}
    static class Service {
        public void onCreate(){}
        public void onDestroy(){}
        public IBinder onBind(Intent i){throw new AssertionError();}
    }
    interface ServiceConnection {
        void onServiceConnected(ComponentName name, IBinder b);
        void onServiceDisconnected(ComponentName name);
        void onBindingDied(ComponentName name);
        void onNullBinding(ComponentName name);
    }
    static class SystemClock {static long elapsedRealtimeNanos(){return 1;}}
    static class RemoteException extends Exception {}
    static class Looper {static Looper getMainLooper(){return new Looper();}}
    static class HandlerThread {
        HandlerThread(String name){}
        Looper getLooper(){return new Looper();}
        boolean quit;
        void start(){} void quitSafely(){quit=true;}
    }
    static final Queue<Runnable> now=new ArrayDeque<>();
    static final Map<Runnable,Long> later=new LinkedHashMap<>();
    static void drain(){while(!now.isEmpty())now.remove().run();}
    static final class Handler {
        private Predicate<Message> receive;
        Handler(Looper l){}
        Handler(Looper l, Predicate<Message> f){receive=f;}
        void post(Runnable r){now.add(r);}
        void postDelayed(Runnable r,long ms){later.put(r,ms);}
        void removeCallbacks(Runnable r){later.remove(r);}
    }
    record IBinder(Handler target){}
    static final class Messenger {
        Handler handler;
        Messenger(Handler h){handler=h;}
        Messenger(IBinder binder){handler=binder.target;}
        IBinder getBinder(){return new IBinder(handler);}
        void send(Message m) throws RemoteException {now.add(() -> handler.receive.test(m));}
    }
    static final class Bundle {
        final Map<String,Object> data=new HashMap<>();
        void putLong(String k,long v){data.put(k,v);}
        void putInt(String k,int v){data.put(k,v);}
        void putBoolean(String k,boolean v){data.put(k,v);}
        void putString(String k,String v){data.put(k,v);}
        long getLong(String k){return (Long)data.getOrDefault(k,0L);}
        int getInt(String k){return (Integer)data.getOrDefault(k,0);}
        boolean getBoolean(String k){return (Boolean)data.getOrDefault(k,false);}
        String getString(String k){return getString(k,null);}
        String getString(String k,String d){return (String)data.getOrDefault(k,d);}
    }
    static final class Message {
        final int what;
        private Bundle body;
        Messenger replyTo;
        Message(int what){this.what=what;}
        static Message obtain(Object ignored,int what){return new Message(what);}
        Bundle getData(){return body;}
        void setData(Bundle v){body=v;}
    }

    // No real ports are allocated. Only the two ports issued to this owner may be observed.
    static class ServerSocket implements AutoCloseable {
        static int next=30000;
        final int id=++next;
        ServerSocket(int port,int backlog,InetAddress ip){if(!ip.isLoopbackAddress()||port!=0)throw new AssertionError();}
        int getLocalPort(){return id;}
        public void close(){}
    }
    static class Socket implements AutoCloseable {
        static int unavailable,probes;
        Socket(Proxy proxy){if(proxy!=Proxy.NO_PROXY)throw new AssertionError();}
        void connect(InetSocketAddress target,int max) throws IOException {
            int port=target.getPort();
            if(!target.getAddress().isLoopbackAddress() || (port!=Bridge.http && port!=Bridge.socks)
                    || max<=0 || max>200 || Bridge.owner==0)throw new AssertionError("outside owned listeners");
            probes++;
            if(port==unavailable)throw new IOException();
        }
        public void close(){}
    }
    static class DraftInput {static String bridgeShare(String ignored){return "inert";}}
    static class Bridge {
        static long owner;
        static int http,socks,starts;
        static boolean broken;
        static Runnable duringStart;
        static void start(long key,String link,String pin,int a,int b,String name,String secret,boolean udp,boolean frag)
                throws IOException {
            if (owner!=0 || a==b || !link.equals("inert"))throw new AssertionError("duplicate start");
            starts++;
            if(broken)throw new IOException();
            owner=key;socks=a;http=b;
            if(duringStart!=null){
                Runnable action=duringStart;duringStart=null;
                action.run();
            }
        }
        static void stop(long key){if(key!=owner)throw new AssertionError("foreign stop"); owner=0;}
    }
    private static TvXrayService process;
    private final Activity host=new Activity();
    private final TvPlaybackPipe pipe=new TvPlaybackPipe(host);
    private int delivered,failed,reset;
    private boolean current=true;
    private OkHttpClient media;
    private final Object feed=new String("source");
    private TransportHandoff() {
        if(!later.isEmpty() || !now.isEmpty() || Bridge.owner!=0)throw new AssertionError("leaked owner");
        Bridge.starts=Socket.probes=0;
        Bridge.broken=false;
        Socket.unavailable=0;
        TvNetworkRecovery.visit=new Object();
        process=new TvXrayService();
        process.onCreate();
    }
    void open(Object catalog) {
        pipe.openLive(catalog,()->current,x->{media=(OkHttpClient)x;delivered++;},()->failed++,()->reset++);
    }
    static void runTimer(Runnable timer){
        if(!Long.valueOf(2_000).equals(later.remove(timer)))throw new AssertionError("cadence");
        timer.run();
    }
    static void tick(){runTimer(process.watch);drain();}
    void finish(){
        pipe.stop();drain();
        process.onDestroy();drain();
        check(host.binds==host.unbinds && Bridge.owner==0 && later.isEmpty(),"owner leaked");
    }
    static boolean allowed(OkHttpClient client) throws Exception {
        // Invoke the actual application interceptor against an inert chain; no call is executed.
        Request req=new Request.Builder().url("https://media.example.com/test").build();
        var chain=(Interceptor.Chain)java.lang.reflect.Proxy.newProxyInstance(
                Interceptor.class.getClassLoader(),new Class<?>[]{Interceptor.Chain.class},(o,m,a)->switch(m.getName()) {
                    case "request" -> req;
                    case "proceed" -> new Response.Builder().code(200).message("").request(req).protocol(Protocol.HTTP_1_1).build();
                    default -> throw new AssertionError(m);
                });
        try {return client.interceptors().get(0).intercept(chain).code()==200;}
        catch(IOException e){if(!"PLAYBACK_SCOPE_EXPIRED".equals(e.getMessage()))throw e;return false;}
    }

    private void continuous() throws Exception {
        open(feed);drain();
        check(allowed(media),"first client did not open");
        check(!pipe.canResume(null) && pipe.canResume(media),"active route must be resumable");
        long token=Bridge.owner;
        for(int index=1;index<=16;index++){
            OkHttpClient old=media;
            var previous=pipe.active.ticket;
            open(feed);
            check(!allowed(old) && !pipe.policy.owns(previous) && delivered==index,"stale during check");
            check(!allowed(pipe.active.media),"early client");
            check(!pipe.canResume(old) && !pipe.canResume(pipe.active.media),"checking handoff is not ready");
            drain();
            check(delivered==index+1 && media!=old && allowed(media) && !allowed(old),"client gates");
            check(Bridge.starts==1 && Bridge.owner==token && host.binds==1,"physical churn");
            check(!pipe.canResume(old) && pipe.canResume(media),"only the current route can resume");
            check(media.dispatcher()!=old.dispatcher() && media.connectionPool()!=old.connectionPool(),"pool inherited");
            pipe.discardIfInstalledFactory(old);
            check(pipe.active!=null && !media.followRedirects() && !media.followSslRedirects(),"late discard");
        }
        check(Socket.probes==32 && failed==0 && reset==0,"acknowledgements");
        current=false;
        check(!pipe.canResume(media),"source selection retired");
        current=true;
        TvXrayStore.retireMedia();
        check(!pipe.canResume(media),"late profile acknowledgement");
        drain();
        finish();
        check(!pipe.canResume(media),"closed route");
    }

    private void changed(String condition) throws Exception {
        open(feed);drain();
        OkHttpClient first=media;
        Object next=feed;
        switch(condition){
            case "visit" -> TvNetworkRecovery.visit=new Object();
            case "paused" -> TvNetworkRecovery.visit=null;
            case "catalog" -> next=new String("source");
            case "manual" -> next=null;
            case "other" -> pipe.stop();
            case "profile" -> {
                var v=TvXrayStore.value;
                TvXrayStore.value=new TvXrayStore.Value(v.link(),v.pin(),v.groups(),v.channels(),v.builtin(),!v.udp(),v.fragment());
            }
            case "reset" -> TvXrayStore.retireMedia();
            default -> throw new AssertionError();
        }
        open(next);drain();
        check(delivered==2 && failed==0 && host.binds==2 && Bridge.starts==2 && Socket.probes==0,condition);
        check(!allowed(first) && allowed(media) && reset==0,"different client");
        finish();
    }

    private void interrupted(String condition) throws Exception {
        open(feed);drain();
        OkHttpClient first=media;
        Socket.unavailable=switch(condition){
            case "http","restartFailure" -> Bridge.http;
            case "socks" -> Bridge.socks;
            default -> 0;
        };
        open(feed);
        var attempt=pipe.active;
        switch(condition){
            case "reset" -> TvXrayStore.retireMedia();
            case "closed" -> pipe.stop();
            case "late" -> current=false;
            case "paused" -> TvNetworkRecovery.visit=null;
            case "timeout" -> runTimer(attempt.checkTimeout);
            case "dead" -> attempt.onBindingDied(null);
            case "replaced" -> open(feed);
            case "restartFailure" -> Bridge.broken=true;
            case "http","socks" -> {}
            default -> throw new AssertionError();
        }
        drain();
        check(!allowed(first),condition+" old gate");
        switch(condition) {
            case "reset","closed","late","paused" -> check(delivered==1 && pipe.active==null && Bridge.owner==0
                    && reset==(condition.equals("reset")?1:0) && failed==(condition.equals("paused")?1:0),condition);
            case "restartFailure" -> check(delivered==1 && failed==1 && Bridge.starts==2 && pipe.active==null,condition);
            default -> check(delivered==2 && failed==0 && Bridge.starts==2 && pipe.active!=attempt
                    && Bridge.owner==pipe.active.token && allowed(media),condition);
        }
        finish();
    }

    private void monitor(boolean http) throws Exception {
        open(feed);drain();
        Socket.unavailable=http?Bridge.http:Bridge.socks;
        tick();tick();
        check(allowed(media) && failed==0,"premature failure");
        int port=Socket.unavailable;
        Socket.unavailable=0;
        tick();
        Socket.unavailable=port;
        tick();tick();
        check(allowed(media) && failed==0,"counter not reset");
        tick();
        check(!allowed(media) && pipe.active==null && failed==1 && Bridge.owner==0 && later.isEmpty(),"loss");
        finish();
    }

    private void obsolete() throws Exception {
        open(feed);drain();
        var old=pipe.active;
        var oldWatch=process.observer;
        open(new Object());drain();
        Message lost=Message.obtain(null,TvXrayService.LOST);
        Bundle data=new Bundle(); data.putLong(TvXrayService.OWNER,old.token);lost.setData(data);
        oldWatch.send(lost);drain();
        check(delivered==2 && failed==0 && Bridge.owner==pipe.active.token && allowed(media),"obsolete notification");
        finish();
    }

    // quitSafely() drains already-due messages, including ones delivered
    // through a retained Binder after the final retirement was scheduled.
    private void closingQueue(boolean active,String order,int pending) throws Exception {
        if(active){open(feed);drain();}
        Messenger retained=new Messenger(process.onBind(null));
        int initial=Bridge.starts;
        long previous=Bridge.owner;
        AtomicInteger replies=new AtomicInteger();
        var observer=new Messenger(new Handler(Looper.getMainLooper(),reply->{
            Bundle result=reply.getData();
            check(!result.getBoolean(TvXrayService.OK)&&!result.getBoolean(TvXrayService.RESTART)
                    &&result.data.keySet().equals(Set.of(TvXrayService.OWNER,TvXrayService.OK)),"stale route data");
            if(reply.what==TvXrayService.START||reply.what==TvXrayService.CHECK)replies.incrementAndGet();
            return true;
        }));
        if(order.equals("after"))process.onDestroy();
        if(order.equals("inside"))Bridge.duringStart=process::onDestroy;
        for(int i=1;i<=pending;i++){
            Message start=Message.obtain(null,TvXrayService.START);
            Bundle profile=new Bundle();
            profile.putLong(TvXrayService.OWNER,previous+i);
            profile.putString(TvXrayService.LINK,"inert");
            start.setData(profile);
            start.replyTo=observer;
            retained.send(start);
        }
        for(int command:List.of(TvXrayService.CHECK,TvXrayService.STOP)){
            Message stale=Message.obtain(null,command);
            Bundle old=new Bundle();old.putLong(TvXrayService.OWNER,previous);
            stale.setData(old);stale.replyTo=observer;retained.send(stale);
        }
        if(order.equals("before"))process.onDestroy();
        drain();
        check(process.nativeThread.quit&&Bridge.owner==0,"destroyed worker left an active core");
        check(process.observer==null&&process.monitored==0&&!later.containsKey(process.watch),"destroyed monitor");
        check(Bridge.starts==initial+(order.equals("inside")?1:0),"start admitted after shutdown");
        check(replies.get()==pending+1&&Socket.probes==0&&Bridge.duringStart==null,"missing rejection");
        pipe.stop();drain();
        check(host.binds==host.unbinds&&later.isEmpty(),"retired handler retained tasks");
    }

    private void closingCaller(String phase,boolean cancelled) throws Exception {
        open(feed);
        if(phase.equals("check")){
            drain();
            open(feed);
        }else now.remove().run(); // onServiceConnected submitted START, not yet handled
        if(phase.equals("inside"))Bridge.duringStart=process::onDestroy;
        else process.onDestroy();
        if(cancelled)pipe.stop();
        drain();
        check(failed==(cancelled?0:1)&&reset==0,"active caller timed out or retired caller was notified");
        check(delivered==(phase.equals("check")?1:0)&&pipe.active==null,"closed service installed a route");
        check(process.nativeThread.quit&&Bridge.owner==0&&host.binds==1&&host.unbinds==1,"closed route rebound");
        check(later.isEmpty()&&now.isEmpty(),"timeout or callback retained");
    }

    private void incomingOwner() throws Exception {
        open(feed);drain();
        var second=new Activity();
        var other=new TvPlaybackPipe(second);
        List<Call.Factory> deliveries=new ArrayList<>();
        other.open(deliveries::add,()->{throw new AssertionError();},()->{throw new AssertionError();});
        drain();
        check(!allowed(media) && pipe.active==null && failed==1 && deliveries.size()==1,"replacement notification");
        check(Bridge.owner==other.active.token && allowed((OkHttpClient)deliveries.get(0)),"old stop ignored");
        other.stop();drain();
        check(second.binds==second.unbinds,"incoming binding");
        finish();
    }

    // Exercise each real, private OkHttp dispatcher without opening a network request.
    private void dispatcherRetirement() throws Exception {
        var owned = new java.util.ArrayList<java.util.concurrent.ExecutorService>();
        int retired = 0;
        try {
            open(feed); drain();
            for (int i = 0; i <= 16; i++) {
                var pool = media.dispatcher().executorService();
                owned.add(pool);
                check(!pool.isShutdown() && pool.submit(() -> 1).get(2, java.util.concurrent.TimeUnit.SECONDS) == 1,
                        "current route must accept work");
                if (i < 16) { open(feed); drain(); }
                else finish();
                if (pool.isShutdown() && pool.awaitTermination(2, java.util.concurrent.TimeUnit.SECONDS)) retired++;
            }
            System.out.println("TV_EXECUTOR_RETIRED " + retired + "/" + owned.size()
                    + " private dispatchers after 16 handoffs and exit; core starts=" + Bridge.starts);
            check(retired == owned.size() && Bridge.starts == 1, "retired route kept a private worker");
        } finally {
            for (var pool : owned) pool.shutdownNow();
        }
    }

    private void background(boolean live, String mode) throws Exception {
        Screen s=live?new Live():new Video();
        var m=s.manager;
        PlayerSetting.off=!mode.equals("enabled");
        s.pip=mode.equals("pip");s.config=mode.equals("config");
        m.player.playing=!mode.equals("paused");
        m.player.live=live;
        if(mode.equals("ended"))m.player.state=Player.STATE_ENDED;
        if(mode.equals("buffering"))m.player.state=Player.STATE_BUFFERING;
        open(live?feed:null);drain();
        OkHttpClient old=media;
        if(live)s.mGuideCalls=media;
        m.spec.calls=media;
        m.timeshift.active=live;
        m.timeshift.replaying=mode.equals("replay");
        Call queued=media.newCall(new Request.Builder().url("https://media.example.com/test").build());
        var pending=new java.util.concurrent.CompletableFuture<Void>();
        if(live){m.timeshift.call=queued;m.timeshift.pending=pending;}
        if(mode.equals("pointer"))pipe.pendingPointer=queued;
        if(mode.equals("finish"))host.finishing=true;
        if(mode.equals("checking"))open(feed);
        s.onStop();drain();
        if(!PlayerSetting.off||s.pip||s.config){
            check(Bridge.owner!=0&&allowed(old)&&host.unbinds==0,"unexpected background close "+mode);
            finish();return;
        }
        check(host.binds==host.unbinds&&Bridge.owner==0&&!allowed(old),"background service or route leaked "+mode);
        check(old.dispatcher().executorService().isShutdown()&&later.isEmpty(),"background workers or timers");
        if(mode.equals("late")){
            open(live?feed:null);drain();
            check(Bridge.owner==0&&host.binds==1&&delivered==1,"late source rebound in the background");
        }
        if(mode.equals("profile"))TvXrayStore.retireMedia();
        if(mode.equals("replaced"))pipe.stop();
        if(mode.equals("stale"))current=false;
        if(mode.equals("item"))m.spec=new PlaySpec();
        if(mode.equals("binding"))s.binding=false;
        if(mode.equals("attempt"))m.playbackAttempt++;
        if(mode.equals("destroy"))host.destroyed=true;
        if(mode.equals("broken"))Bridge.broken=true;
        if(mode.equals("credential"))TvXrayStore.value=new TvXrayStore.Value("inert","","","",false,false,false);
        s.onStart();s.onStart();
        if(mode.equals("rapid")){s.onStop();drain();s.onStart();}
        drain();
        if(mode.equals("credential"))TvXrayStore.value=new TvXrayStore.Value("inert","","","",true,false,false);
        if(List.of("normal","paused","rapid","buffering","replay").contains(mode)){
            check(m.timeshift.parks==1&&m.timeshift.restores==(live?1:0)&&m.timeshift.resets==(live?1:0),
                    "timeshift timeline not paused/restored exactly once");
            if(live)check(queued.isCanceled()&&pending.isCancelled()&&m.timeshift.pending==null&&m.timeshift.call==null,
                    "timeshift previous owner request not released");
            check(m.restarts==1&&m.spec.calls!=old&&pipe.canResume(m.spec.calls),"resume wrong route "+mode);
            check(m.position==(live&&!m.timeshift.replaying?C.TIME_UNSET:45678)&&m.player.playing!=mode.equals("paused"),"lost play state");
            check(Bridge.starts==2&&!allowed(old)&&allowed((OkHttpClient)m.spec.calls),"extra bind or retired client");
            if(live)check(s.cancelled==1&&s.guides==1&&s.mGuideCalls==m.spec.calls,"guide ownership");
        }else if(mode.equals("checking")||mode.equals("late")||mode.equals("pointer")){
            if(mode.equals("pointer"))check(queued.isCanceled(),"unfinished pointer not canceled");
            check(delivered==2&&media!=old&&pipe.canResume(media)&&m.restarts==0,"pending handoff resumed installed item");
        }else{
            check(Bridge.owner==0&&m.restarts==0&&!m.player.playing,"stale or failed restoration "+mode);
            if(List.of("binding","ended","replaced","destroy","finish","credential","profile","stale").contains(mode))
                check(host.binds==1,"restarted a retired service "+mode);
            check(reset==(List.of("profile","credential").contains(mode)?1:0)&&failed==(mode.equals("broken")?1:0),"wrong reset/failure "+mode);
        }
        finish();
    }

    public static void main(String[] args) throws Exception {
        new TransportHandoff().dispatcherRetirement();
        new TransportHandoff().continuous();
        for(String condition:List.of("visit","paused","catalog","manual","other","profile","reset"))
            new TransportHandoff().changed(condition);
        for(String condition:List.of("http","socks","timeout","dead","restartFailure","reset","closed","late","paused","replaced"))
            new TransportHandoff().interrupted(condition);
        for(boolean listener:List.of(true,false)) new TransportHandoff().monitor(listener);
        new TransportHandoff().obsolete();
        new TransportHandoff().incomingOwner();
        System.out.println("TV_LOCAL_HANDOFF "+count+" checks, 16 consecutive retunes / 1 core, 23 cases; real HTTP client gates, inert framework, listeners and native service");
        int start=count;
        for(boolean active:List.of(false,true))
            for(String order:List.of("after","before","inside"))
                for(int pending:List.of(1,2,5))new TransportHandoff().closingQueue(active,order,pending);
        for(String phase:List.of("start","inside","check"))
            for(boolean cancelled:List.of(false,true))new TransportHandoff().closingCaller(phase,cancelled);
        System.out.println("TV_DESTROY_QUEUE "+(count-start)+" checks, 18 queued/in-flight and 6 caller cases");
        int initial=count,cases=0;
        for(boolean live:List.of(true,false)){
            for(String mode:List.of("normal","paused","rapid","enabled","pip","config","profile","credential",
                    "stale","item","attempt","binding","broken","replaced","destroy","finish","checking",
                    "late","ended","buffering","replay","pointer")){
                if(!live&&List.of("checking","replay","pointer").contains(mode))continue;
                new TransportHandoff().background(live,mode); cases++;
            }
        }
        System.out.println("TV_BACKGROUND "+(count-initial)+" checks, "+cases+" live/VOD cases; real HTTP gates, inert Android/engine/service");
    }
}
