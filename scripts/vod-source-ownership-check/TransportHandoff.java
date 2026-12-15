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

    // Insert production methods here.

    static final class TvNetworkRecovery {
        static Object visit;
        static Object liveVisit(Activity host){return visit;}
    }
    static class Activity {
        int binds,unbinds;
        boolean isFinishing(){return false;}
        boolean isDestroyed(){return false;}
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
        void start(){} void quitSafely(){}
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
        static void start(long key,String link,String pin,int a,int b,String name,String secret,boolean udp,boolean frag)
                throws IOException {
            if (owner!=0 || a==b || !link.equals("inert"))throw new AssertionError("duplicate start");
            starts++;
            if(broken)throw new IOException();
            owner=key;socks=a;http=b;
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
    }
}
