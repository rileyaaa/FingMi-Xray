# SPDX-License-Identifier: GPL-3.0-only
"""Leanback catalogue, Back and exit cases. Real adapter and host queues, no Android or sockets."""
from pathlib import Path
import re
import subprocess
import tempfile

here = Path(__file__).resolve().parent
root = here.parents[1]
tv = root / "app/src/leanback/java"
home = (tv / "com/fongmi/android/tv/ui/activity/HomeActivity.java").read_text(encoding="utf-8")
live = (tv / "com/fongmi/android/tv/ui/activity/LiveActivity.java").read_text(encoding="utf-8")
common = root / "app/src/main/java/com/fongmi/android/tv"
base = (common / "api/config/BaseConfig.java").read_text(encoding="utf-8")
server = (common / "server/Server.java").read_text(encoding="utf-8")
node = (common / "api/node/NodeRuntime.java").read_text(encoding="utf-8")
config = (common / "bean/Config.java").read_text(encoding="utf-8")
site_vm = (common / "model/SiteViewModel.java").read_text(encoding="utf-8")
vod = (common / "api/config/VodConfig.java").read_text(encoding="utf-8")
parent = (tv / "com/fongmi/android/tv/ui/base/BaseActivity.java").read_text(encoding="utf-8")


def method(src, signature):
    found = re.findall(r"(?ms)^    (?:private|public|protected) [^\n]*? " + re.escape(signature) + r" \{.*?^    \}", src)
    if len(found) != 1:
        raise ValueError((signature, len(found)))
    return found[0]


def project():
    # Real load submission, cancellation, UI completion filtering and Leanback lifecycle.
    # The blocked exits use a real worker parked on Server.start; the Nano listener records only.
    load = base[base.index("    private final AtomicInteger taskId"):base.index("    protected abstract String getTag")]
    load += base[base.index("    @FunctionalInterface"):base.index("    public synchronized void ensureLoaded")]
    load += base[base.index("    public void load(Callback"):base.index("    protected JsonArray fetchArray")]
    if "BooleanSupplier currentLoad(" in base and "BooleanSupplier currentLoad(" not in load:
        load += method(base, "currentLoad(Config selected)")
    if "BooleanSupplier loadOwner(" in base and "BooleanSupplier loadOwner(" not in load:
        load += method(base, "loadOwner()")
    owned = "".join(x + "\n" for x in home.splitlines() if any(
        name in x for name in ("private boolean backgroundedByBack", "private BooleanSupplier retryHomeConfig", "private BooleanSupplier returnedHomeLoad",
                               "private static boolean homeReleased")))
    for sig in ("isRunning()", "onBackInvoked()", "onDestroy()", "releaseResources()",
                "initConfig()", "getVideo()", "onResult(Result result)", "onConfigEvent(ConfigEvent event)",
                "onRefreshEvent(RefreshEvent event)", "onHomeContent(RefreshEvent.HomeContent event)",
                "onServerEvent(ServerEvent event)", "onCastEvent(CastEvent event)", "getCallback(CastEvent event)",
                "castIfSelected(CastEvent event)", "getHome()", "getCallback()", "onConfigReady()", "onResume()", "onPause()", "canRecoverHome()", "recoverHome()"):
        if sig in home:
            owned += method(home, sig) + "\n"
    if "ConfigEvent.vod();" not in method(vod, "postEvent()"):
        raise ValueError("review the VOD publication path")
    live_owned = "".join(x + "\n" for x in live.splitlines() if "private BooleanSupplier retryLiveConfig" in x)
    for sig in ("checkLive()", "getCallback()", "onResume()", "onPause()", "loadInitialConfig(LiveConfig source)",
                "retryInitialConfig()", "canRecoverLive()", "initialConfigDelivered()"):
        if sig in live:
            live_owned += method(live, sig).replace("com.github.catvod.net.OkHttp.", "OkHttp.") + "\n"
    return """
import android.app.Activity;
import android.content.Intent;
import android.net.*;
import android.os.*;
import com.fingmi593.policy.WarmResume;
import com.fingmi593.tv.TvNetworkRecovery;
import java.io.*;
import java.net.SocketTimeoutException;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.BooleanSupplier;

class BaseActivity extends Activity {
    BaseActivity(ConnectivityManager cm,PowerManager power){super(cm,power);}
    void finish(){finishing=true;}
    protected void onDestroy(){destroyed=true;}
""" + method(parent, "onBackInvoked()") + """
}
class HomeActivity extends BaseActivity {
    static final ConnectivityManager cm = new ConnectivityManager();
    static final PowerManager power = new PowerManager();
    HomeActivity(){super(cm,power);}
    static class Callback {
        public void start() {}
        public void error(String msg) {}
        public void success() {}
    }
    static class TextUtils { static boolean isEmpty(String s) { return s==null || s.isEmpty(); } }
    static class Notify {
        static String getError(int id, Throwable t){return "offline";}
        static void show(String s){if(s!=null)notices++;}
        static void show(int id){notices++;}
    }
    static class R { static class string { static int error_config_get; } }
    static int starts,stops,background,exits,nodeClears,backup,teardown,apiClears;
    static int instanceCount=1;
    static class PlaybackService {static boolean active;static boolean isRunning(){return active;}}
    static class Source {static Source get(){return new Source();}void exit(){exits++;}}
    static class TvRendererLifecycle {static void release(){teardown++;}}
    static class BackupManager {static void backup(){backup++;}}
    static class Util {static boolean isLeanback(){return true;} static void moveToBackground(Activity a){background++;}}
    static class Proxy {static void set(int port){}}
    static class LogSession {static LogSession get(){return new LogSession();}void stop(){}}
    static class Nano {
        Nano(int port, Server owner){}
        void start(int timeout){starts++;}
        void stop(){stops++;}
    }
    static class Server {
        static final Server server=new Server();
        static Server get(){return server;}
        volatile Nano nano;
        PlaybackService service;
""" + method(server,"start()") + method(server,"start(int port)") + method(server,"stop()") + """
    }
    static class NodeRuntime {
        static NodeRuntime get(){return new NodeRuntime();}
        void clear(){nodeClears++;}
""" + method(node,"releaseIfUnused()") + method(node,"clearIfUnused()") + """
    }
    final HomeActivity mBinding=this,progressLayout=this,mPresenter=this,recycler=this;
    boolean changing,progress,deleting;
    int position;
    boolean isChangingConfigurations(){return changing;}
    boolean isProgress(){return progress;}
    boolean isDelete(){return deleting;}
    void setHistoryDelete(boolean on){deleting=on;}
    int getSelectedPosition(){return position;}
    void scrollToPosition(int value){position=value;}
    static class App {
        static final Handler h = new Handler(Looper.getMainLooper());
        static void post(Runnable r){ h.post(r); }
    }
    static class Task {
        static final ArrayDeque<FutureTask<Void>> work = new ArrayDeque<>();
        static final ArrayDeque<Runnable> cleanup = new ArrayDeque<>();
        static void execute(Runnable r){cleanup.add(r);}
        static void drain(){while(!cleanup.isEmpty())cleanup.remove().run();}
        static Future<?> submit(Runnable r){var f = new FutureTask<Void>(r,null); work.add(f); return f;}
        static void finish(){work.remove().run(); Looper.to(Looper.now());}
    }
    static int api, refresh, shows, attempts;
    static boolean liveTest;
    static class ImgUtil { static void resetNetworkFailures(){} }
    static class OkHttp {
        static OkHttp get(){return new OkHttp();}
        void clear(){apiClears++;}
        static void cancel(String tag){}
        static boolean failFirst;
        static void refreshForegroundNetwork(boolean home){
            if(home==liveTest)throw new AssertionError();
            if(failFirst){failFirst=false;throw new IllegalStateException("inert transport failure");}
            api++;
        }
    }
    @interface Nullable {}
    record Depot(Config item){}
    record ParsedNotice(){}
    static class Config {
        int id;
        Depot depot;
        int getId(){return id;}
        static Config find(Depot d,int type){return d.item();}
        static void delete(String url){}
        @Override public int hashCode(){return id;}
""" + method(config,"equals(@Nullable Object obj)") + """
        String url="https://example.invalid/vod";
        String getUrl(){return url;}
        boolean isEmpty(){return TextUtils.isEmpty(url);}
        void update(){}
        String getNotice(){return null;}
    }
    record Site(boolean isEmpty){String getKey(){return "same";}}
    record Result(int getCode,List<String> getList) {
        static Result empty(){return new Result(0,List.of());}
    }
    static int liveOpens,searches,pushes,casts,notices;
    static class LiveActivity {
        static boolean expected;
        static void start(HomeActivity a){
            require(expected,"unexpected Live launch");
            liveOpens++;
        }
    }
    static class SearchActivity {static void start(HomeActivity a,String text){searches++;}}
    static class VideoActivity {
        static void cast(HomeActivity a,String history){casts++;}
        static void push(HomeActivity a,String text){pushes++;}
    }
    record ServerEvent(Type type,String text){enum Type{SEARCH,PUSH}}
    record CastEvent(Config config,String history){}
    static HomeActivity subscribed;
    record ConfigEvent(Type type) {
        enum Type {VOD,COMMON,BOOT}
        static void vod(){
            if(subscribed!=null)App.post(()->subscribed.onConfigEvent(new ConfigEvent(Type.VOD)));
        }
    }
    record RefreshEvent(Type getType) {
        enum Type {HOME,HISTORY,SIZE}
        record HomeContent(String key){boolean matchesSite(String selected){return key.equals(selected);}}
        static void home(){subscribed.onRefreshEvent(new RefreshEvent(Type.HOME));}
        static void history(){subscribed.onRefreshEvent(new RefreshEvent(Type.HISTORY));}
        static void homeContentLoaded(Config profile,Site site,Result result){}
    }
    static int initial,firstPool=-1;
    Result mResult=Result.empty();
    List<String> mAdapter=new ArrayList<>();
    void setTitle(){} void setFunc(){} void setLogo(){} void getHistory(){} void getHistory(boolean b){}
    void clearRecommendations(){mAdapter.clear();}
    void addVideo(Result r){mAdapter.addAll(r.getList());}
    static class VodConfig {
        static final VodConfig one=new VodConfig();
        static VodConfig get(){return one;}
        void destroy(){home=new Site(true);}
        Site home = new Site(true);
        Site getHome(){return home;}
        Config getSelectedConfig(){return config;}
        String getTag(){return "VOD";}
        VodConfig init(){return this;}
        Config getConfig(){return config;}
        static void load(Config c,Callback callback){
            one.home=new Site(true);
            one.config=c;
            one.load(callback);
        }
        final Object noticeLock=new Object();
        static final int VOD=0;
        ParsedNotice readConfig(Config child){return new ParsedNotice();}
""" + method(vod, "parseDepot(Config config, List<Depot> items) throws Throwable") + """
        void postEvent(){ConfigEvent.vod();}
        boolean fail=true;
        void load(Config c) throws Throwable {
            attempts++;
            if(c.depot!=null)parseDepot(c,List.of(c.depot));
            if(subscribed!=null && this==one){
                if(firstPool<0)firstPool=api;
                if(!fail)home=new Site(false);
            }
            if (fail) throw new IOException("inert offline fixture") {
                private static final long serialVersionUID=1L;
                @Override public void printStackTrace(){}
            };
        }
""" + load + """
    }
    // Before the per-channel catalogue exists a TV may still be loading the
    // outer live configuration. Keep real BaseConfig submission and delivery.
    static class LiveConfig extends VodConfig {
        static final LiveConfig instance=new LiveConfig();
        static LiveConfig get(){return instance;}
        void clear(){available=false;}
        static boolean isEmpty(){return !instance.available;}
        LiveConfig init(){return this;}
        void load(){} // synchronized Live configuration follows VOD in this fixture
        Config getConfig(){return config;}
        boolean available;
        Throwable failure;
        @Override void load(Config c) throws Throwable {
            attempts++;
            if(failure!=null)throw failure;
            available=true;
        }
    }
    static class WallConfig extends VodConfig {
        static final WallConfig instance=new WallConfig();
        static WallConfig get(){return instance;}
    }
    static void exit(String name) throws InterruptedException {
        HomeActivity a=new HomeActivity();
        cm.active=new Network(1);a.onResume();
        // Intermediate Back actions must not exit or request a fresh start.
        a.progress=true;a.onBackInvoked();a.progress=false;
        a.deleting=true;a.onBackInvoked();
        a.position=2;a.onBackInvoked();
        require(shows==1&&!a.deleting&&a.position==0&&!a.finishing&&background==0,"not yet exiting");
        boolean blocked=name.startsWith("blocked-");
        boolean playing=name.equals("playing");
        boolean dispose=blocked||name.startsWith("queued-");
        PlaybackService.active=playing;
        if(name.equals("changing"))a.changing=true;
        if(name.equals("other"))instanceCount++;
        Server server=Server.get();
        server.start();
        VodConfig selected=name.endsWith("-wall")?WallConfig.get():
                name.endsWith("-live")?LiveConfig.get():VodConfig.get();
        selected.config=new Config();selected.fail=false;
        Thread worker=null;
        synchronized(server){
            selected.load(new Callback());
            if(blocked){
                worker=new Thread(Task.work.remove());
                worker.setDaemon(true);
                worker.start();
                long start=System.nanoTime();
                while(worker.getState()!=Thread.State.BLOCKED && System.nanoTime()-start<5_000_000_000L)
                    Thread.sleep(1);
                require(worker.getState()==Thread.State.BLOCKED,"worker never reached the server lock");
            }
            if(!a.changing)a.onBackInvoked();
            a.onPause();
            if(!playing)a.onDestroy();
            require(background==(playing?1:0) && a.finishing==(!playing&&!a.changing),"wrong Back route");
        }
        if(blocked){worker.join(5000);require(!worker.isAlive(),"worker stuck on exit");}
        else Task.finish();
        Task.drain();
        require(starts==1 && stops==(dispose?1:0) && (server.nano==null)==dispose,
                "listener after Back: starts="+starts+" stops="+stops);
        require(attempts==(dispose?0:1),"wrong load owner: "+attempts);
        int n=dispose?1:0;
        require(exits==n&&nodeClears==n&&teardown==n&&apiClears==n&&backup==n,"cleanup lost or premature");
    }
    static class LiveScreen extends Activity {
        LiveScreen(){super(HomeActivity.cm,HomeActivity.power);}
        LiveScreen mLive=this, mViewModel=this;
        Object mChannel;
        boolean selected,active,bound=true;
        int parsed, inputCancellations;
        void cancelLiveInput(){inputCancellations++;}
        boolean isEmpty(){return true;}
        void getLive(){parsed++;}
        boolean isBindingOwner(){return bound;}
        boolean idleWithoutErrorFallback(){return false;}
        boolean retrySamePlaybackAfterWake(){return false;}
        boolean hasActivePlaybackSession(){return active;}
        boolean hasPlaybackSelection(){return selected;}
        void refresh(){}
        boolean takeCatalogRetry(Object x){return false;}
        Object getHome(){return null;}
""" + live_owned + """
    }
    static void runLateLive(String name) {
        liveTest=true;
        var a=new LiveScreen();
        var live=LiveConfig.get();
        var source=live.config=new Config();
        live.failure=switch(name){
            case "ssl" -> new javax.net.ssl.SSLHandshakeException("fixture");
            case "ok" -> null;
            default -> new java.net.UnknownHostException();
        };
        cm.active=new Network(1);
        a.checkLive();a.onResume();
        if(!name.equals("cold"))network(2);
        if(name.equals("second"))network(3);
        if(name.equals("pause"))a.onPause();
        if(name.equals("active"))a.active=true;
        if(name.equals("selected"))a.selected=true;
        if(name.equals("channel"))a.mChannel=source;
        if(name.equals("cancel"))live.cancel();
        if(name.equals("edit"))source.url="https://example.invalid/new";
        if(name.equals("manual"))live.load(new Callback());
        if(name.equals("finish"))a.finishing=true;
        boolean late=name.equals("late")||name.equals("second");
        Looper.to(late?7000:400);
        require(Task.work.size()==(name.equals("manual")?2:1),"original request retired prematurely");
        Task.finish();
        if(name.equals("manual")){
            require(!Task.work.getFirst().isCancelled(),"manual replacement cancelled");Task.finish();
        }
        Looper.to(Looper.now()+6000);
        boolean retry=late||name.equals("during")||name.equals("repeat");
        require(Task.work.size()==(retry?1:0),name+" retries="+Task.work.size());
        if(retry){
            live.failure=name.equals("repeat")?new java.net.UnknownHostException():null;
            Task.finish();
            require(attempts==2&&api==1&&a.parsed==(live.failure==null?1:0),"wrong retry result");
        }
        if(name.equals("ok"))require(a.parsed==1,"newly loaded feed missing");
        if(name.equals("pause")||name.equals("finish"))require(api==0,"refresh while inactive");
        Looper.to(60000);
        require(Task.work.isEmpty()&&Looper.queued()==0,"continued retries after a single recovery");
    }
    static void runLive(String name){
        liveTest=true;
        var a=new LiveScreen();
        var live=LiveConfig.get();
        var source=live.config=new Config();
        live.failure=switch(name) {
            case "ssl" -> new javax.net.ssl.SSLHandshakeException("fixture");
            case "parser" -> new IllegalArgumentException("fixture");
            case "io" -> new IOException("fixture");
            case "timeout" -> new SocketTimeoutException();
            case "route" -> new java.net.NoRouteToHostException();
            case "ok" -> null;
            default -> new java.net.UnknownHostException();
        };
        switch(name){
            case "file" -> source.url="file:///example";
            case "empty" -> source.url="";
            case "upper" -> source.url="HTTP://example.invalid/live";
            case "null" -> source.url=null;
        }
        initialNetwork(name);
        a.onResume();a.checkLive();Task.finish();
        require(a.parsed==(name.equals("ok")?1:0),"delivery");
        switch(name){
            case "replacement" -> live.config=new Config();
            case "edit" -> source.url="https://example.invalid/changed";
            case "cancel" -> live.cancel();
            case "manual" -> live.load(new Callback());
            case "available" -> live.available=true;
            case "channel" -> a.mChannel=source;
            case "selected" -> a.selected=true;
            case "active" -> a.active=true;
            case "unbound" -> a.bound=false;
        }
        switch(name){
            case "cold" -> {}
            case "early-return","early-change","early-same" -> earlyNetwork(name);
            case "sleep" -> {
                power.interactive=false; a.screen(Intent.ACTION_SCREEN_OFF);
                power.interactive=true; a.screen(Intent.ACTION_SCREEN_ON);
            }
            case "long","short" -> {
                a.onPause();Looper.to(name.equals("long")?90000:89999);a.onResume();
            }
            default -> network(2);
        }
        if(name.equals("pause"))a.onPause();
        require(a.inputCancellations==(Set.of("pause","long","short").contains(name)?1:0),"live input not retired on pause");
        if(name.equals("destroy"))a.destroyed=true;
        if(name.equals("finish"))a.finishing=true;
        Looper.to(Looper.now()+349);
        require(api==0 && attempts==1,"early");
        Looper.to(Looper.now()+6500);
        if(name.equals("manual")){
            require(Task.work.size()==1 && !Task.work.getFirst().isCancelled(),"lost manual load");
            Task.finish();
        }
        boolean expected=Set.of("return","early-return","early-change","change","sleep","long","upper","repeat","timeout","route").contains(name);
        require(Task.work.size()==(expected?1:0),name+" retries="+Task.work.size());
        if(expected){
            if(!name.equals("repeat"))live.failure=null;
            Task.finish();
            require(a.parsed==(live.failure==null?1:0) && attempts==2,"wrong loaded feed");
        }
        Looper.to(Looper.now()+30000);
        require(Task.work.isEmpty(),"unbounded retry");
        if(name.equals("repeat")){
            network(3);Looper.to(Looper.now()+350);
            require(Task.work.size()==1,"no retry on later network");
        }
    }
    boolean actionReady;
    void showContent(){shows++;}
    void consumeAction(){}
    static class Clock {void start(){} void stop(){}}
    Clock mClock = new Clock();
    class SiteViewModel {
        Site publishedHome,pending;
        Config publishedHomeProfile;
        boolean loadingHome;
        class Output {void setValue(Result r){HomeActivity.this.onResult(r);}}
        final Output result=new Output();
        void loadHomeContent(Site site,boolean renew){
            if(renew)refresh++;
            else initial++;
            pending=site;
        }
""" + "\n".join(method(site_vm, sig) for sig in (
        "homeContent()", "refreshHomeContent(Site site)", "currentHome(Site site)",
        "hasCurrentHomeResult()", "ownsHome(Config profile, Site site)",
        "onHomeContent(Config profile, Site site, Result value, boolean notifyCategories)")) + """
    }
    SiteViewModel mViewModel = new SiteViewModel();
""" + owned + """
    static LinkProperties links(int last){
        try{
            var resolver=java.net.InetAddress.getByAddress(new byte[]{(byte)192,0,2,(byte)last});
            return new LinkProperties(List.of(resolver),List.of(),"wifi");
        }catch(java.net.UnknownHostException e){throw new AssertionError(e);}
    }
    static void returning(String name){
        boolean cold=name.equals("cold"),playing=name.equals("playing"),overlap=name.equals("overlap");
        var old=new HomeActivity();
        var vod=VodConfig.get();
        vod.config=new Config();
        cm.active=new Network(1);
        cm.links=links(3);
        HomeActivity a;
        if(cold)a=old;
        else {
            old.onResume();
            Server.get().start();
            if(name.equals("debt"))network(2);
            if(name.equals("prior-wake")){
                power.interactive=false;old.screen(Intent.ACTION_SCREEN_OFF);
                power.interactive=true;old.screen(Intent.ACTION_SCREEN_ON);
            }
            PlaybackService.active=playing;
            if(overlap)instanceCount++;
            if(!name.equals("normal"))old.onBackInvoked();
            old.onPause();
            if(!playing)old.onDestroy();
            Task.drain();
            boolean disposed=!playing&&!overlap;
            require((Server.get().nano==null)==disposed && stops==(disposed?1:0)
                     && teardown==stops&&nodeClears==stops&&apiClears==stops,"owner release");
            if(playing){
                require(background==1 && !old.finishing,"active service Back");
                vod.home=new Site(false);old.onResume();Looper.to(350);
                require(refresh==1&&initial==0&&stops==0,"existing Home still recovers");return;
            }
            if(!overlap)instanceCount++;
            a=new HomeActivity();
            Looper.to(name.equals("long")?90000:name.equals("short")?89999:20);
            if(name.equals("switch"))cm.active=new Network(2);
            if(name.equals("dark"))power.interactive=false;
        }
        long base=Looper.now();
        subscribed=a;
        vod.fail=name.equals("failed");
        boolean late=name.equals("late-grant");
        if(late)a.onResume();
        OkHttp.failFirst=name.equals("pool-failure");
        if(name.equals("first-sample"))cm.activeFailures=1;
        a.initConfig();
        if(!late)a.onResume();
        if(name.equals("dark"))power.interactive=true;
        if(name.equals("slow-config"))Looper.to(base+800);
        if(name.equals("expired"))Looper.to(base+5400);
        Task.finish();
        require(initial==1&&attempts==1&&a.actionReady,"initial load missing");
        Site first=a.mViewModel.pending;
        if(!name.equals("busy")&&!vod.fail){
            Result result=new Result(name.equals("error")?1:0,name.equals("empty")?List.of():List.of("visible"));
            a.mViewModel.onHomeContent(vod.getSelectedConfig(),first,result,false);
            require(a.mResult==result,"current result lost");
        }
        switch(name){
            case "source" -> vod.config=new Config();
            case "site" -> vod.home=new Site(false);
            case "edit" -> vod.config.url="https://example.invalid/updated";
            case "cancel" -> vod.cancel();
            case "again" -> vod.load(new Callback());
            case "playing-late" -> PlaybackService.active=true;
            case "second-home" -> instanceCount++;
            case "changed" -> network(2);
            case "links-gone" -> cm.links=null;
            case "dns" -> cm.links=links(7);
            case "link-error" -> cm.linkFailures=1;
            case "power-error" -> power.failures=1;
            case "silent" -> cm.active=new Network(2);
            case "flap" -> {cm.active=null;cm.callback.onLost(new Network(1));Looper.to(base+25);network(1);}
            case "screen" -> {
                power.interactive=false;a.screen(Intent.ACTION_SCREEN_OFF);
                power.interactive=true;a.screen(Intent.ACTION_SCREEN_ON);
            }
            case "pause" -> {a.onPause();a.onResume();}
        }
        boolean skip=Set.of("fast","short","slow-config","later-outage").contains(name);
        boolean noTicket=cold||name.equals("normal");
        Looper.to(base+7000);
        int expected=skip||noTicket||vod.fail?0:1;
        require(refresh==expected && com.fongmi.android.tv.api.loader.BaseLoader.resets==(vod.fail?1:expected),
                "initial="+initial+" recovery="+refresh+" pool at load="+firstPool);
        if(skip)require(api==1 && firstPool==1 && a.mAdapter.contains("visible"),"not fresh at first load");
        if(name.equals("pool-failure"))require(firstPool==0 && api==1,"refresh did not fall back");
        if(Set.of("long","late-grant","overlap","debt","prior-wake").contains(name))require(firstPool==0,"early rotation");
        if(noTicket)require(api==0,"cold/ordinary creation");
        if(vod.fail)require(Task.work.size()==1,"HTTP retry lost");
        if(name.equals("later-outage")){
            network(3);Looper.to(base+8000);
            require(refresh==1&&api==2,"next genuine loss swallowed");
        }
        require(starts==(cold||overlap?1:2)&&Server.get().nano!=null,"listener not restored");
    }
    // Finish and onDestroy are separate. EventBus may still have a live registration
    // in between; the success/failure of an existing cast load may also be queued.
    static void events(String name){
        var a=subscribed=new HomeActivity();
        cm.active=new Network(1);a.onResume();
        var vod=VodConfig.get();
        var original=vod.config=new Config();original.id=1;vod.home=new Site(false);
        var target=new Config();target.id=2;target.url="https://example.invalid/target";
        var other=new Config();other.id=3;other.url="https://example.invalid/other";
        if(name.startsWith("cast-")){
            vod.fail=name.endsWith("-fail");
            if(name.equals("cast-depot"))target.depot=new Depot(other);
            a.onCastEvent(new CastEvent(target,"history"));
            require(Task.work.size()==1&&casts==0,"missing load");
            Task.work.remove().run(); // UI completion is still queued.
            if(name.startsWith("cast-exit"))a.onBackInvoked();
            if(name.equals("cast-changed"))vod.config=other;
            Looper.to(Looper.now());
            require(Task.work.isEmpty()&&attempts==1,"recursive cast load");
            boolean retired=name.startsWith("cast-exit");
            boolean selected=name.equals("cast-ok");
            require(casts==(selected?1:0)&&notices==(selected||retired?0:1),"cast after replacement/exit");
            require(initial==(retired?0:1),"late VOD event");
            if(name.equals("cast-depot")||name.equals("cast-changed"))require(vod.config==other,"lost selection");
            return;
        }
        int allowed=1;
        switch(name){
            case "playing-back","playing-return" -> {
                PlaybackService.active=true;a.onBackInvoked();a.onPause();
                require(background==1&&!a.finishing,"playback owner retired");
                if(name.equals("playing-return"))a.onResume();
            }
            case "leaving" -> {a.onBackInvoked();allowed=0;}
            case "paused" -> a.onPause();
            case "leaving-paused" -> {a.onBackInvoked();a.onPause();allowed=0;}
            case "destroyed" -> {a.onPause();a.onDestroy();allowed=0;}
            case "scroll" -> {a.position=3;a.onBackInvoked();}
        }
        LiveActivity.expected=allowed==1&&!name.equals("playing-back");
        a.onConfigEvent(new ConfigEvent(ConfigEvent.Type.BOOT)); // chosen Live entry, not Android boot
        LiveActivity.expected=false;
        a.onServerEvent(new ServerEvent(ServerEvent.Type.SEARCH,"sample"));
        a.onServerEvent(new ServerEvent(ServerEvent.Type.PUSH,"sample"));
        a.onCastEvent(new CastEvent(original,"history"));
        a.onConfigEvent(new ConfigEvent(ConfigEvent.Type.VOD));
        a.onRefreshEvent(new RefreshEvent(RefreshEvent.Type.SIZE));
        a.onHomeContent(new RefreshEvent.HomeContent("other"));
        a.onHomeContent(new RefreshEvent.HomeContent("same"));
        a.mViewModel.publishedHome=vod.home;
        a.mViewModel.publishedHomeProfile=vod.config;
        Result refreshed=new Result(0,List.of("visible"));
        a.onResult(refreshed);
        require(liveOpens==(name.equals("playing-back")?0:allowed)&&searches==allowed&&pushes==allowed&&casts==allowed,
                "late activity starts="+(liveOpens+searches+pushes+casts));
        require(initial==2*allowed&&refresh==allowed&&(a.mResult==refreshed)==(allowed==1),"retired homepage rendered a late refresh");
        a.onCastEvent(new CastEvent(target,"history"));
        require(Task.work.size()==allowed,"new configuration started on exit");
    }
    static void initialNetwork(String name) {
        if(!name.equals("return")&&!name.equals("early-return"))cm.active=new Network(1);
        if(name.startsWith("early-"))power.interactive=false;
    }
    static void earlyNetwork(String name){
        // The transport error has already reached the owner. A fresh link (or a
        // duplicate callback on the same one) arrives before the first power check.
        Looper.to(100);
        network(name.equals("early-same")?1:2);
        require(api==0&&attempts==1&&Task.work.isEmpty(),"refresh before power");
        power.interactive=true;
        Looper.to(200);
    }
    static void network(int id) {
        cm.active=new Network(id); cm.callback.onAvailable(cm.active); Looper.to(Looper.now());
    }
    static void require(boolean b,String msg){if(!b) throw new AssertionError(msg);}
    public static void main(String[] args) throws InterruptedException {
        if(args[0].startsWith("late:")){runLateLive(args[0].substring(5));return;}
        if(args[0].startsWith("event:")){events(args[0].substring(6));return;}
        if(args[0].startsWith("back:")){returning(args[0].substring(5));return;}
        if(args[0].startsWith("exit:")){exit(args[0].substring(5));return;}
        if(args[0].startsWith("live:")){runLive(args[0].substring(5));return;}
        var a=new HomeActivity();
        var vod=VodConfig.get();
        var source=vod.config=new Config();
        var name=args[0];
        switch(name){
            case "local" -> source.url="file:///test";
            case "empty" -> source.url="";
            case "missing-url" -> source.url=null;
            case "upper" -> source.url="HTTP://example.invalid/vod";
            case "ok-empty" -> vod.fail=false;
            case "ready" -> {vod.fail=false; vod.home=new Site(false);}
        }
        initialNetwork(name);
        a.onResume();
        vod.load(a.getCallback());
        if(!name.equals("late")) Task.finish();
        switch(name){
            case "replaced" -> vod.config=new Config(); // same URL, different source
            case "edited" -> source.url="https://example.invalid/new";
            case "cancel" -> vod.cancel();
            case "manual" -> {vod.load(new Callback()); Task.finish();}
            case "pending" -> vod.load(new Callback());
            case "available" -> vod.home=new Site(false);
        }
        int submitted=attempts;
        switch(name){
            case "cold" -> {}
            case "early-return","early-change","early-same" -> earlyNetwork(name);
            case "sleep" -> {
                power.interactive=false; a.screen(Intent.ACTION_SCREEN_OFF);
                power.interactive=true; a.screen(Intent.ACTION_SCREEN_ON);
            }
            case "long", "short" -> {
                a.onPause(); Looper.to(name.equals("long") ? 90000 : 89999); a.onResume();
            }
            default -> network(2);
        }
        if(name.equals("pause") || name.equals("pause-resume")) a.onPause();
        if(name.equals("destroy")) a.destroyed=true;
        if(name.equals("finish")) a.finishing=true;
        Looper.to(Looper.now()+349);
        require(api==0 && com.fongmi.android.tv.api.loader.BaseLoader.resets==0,"early refresh");
        if(name.equals("swap-late")) vod.config=new Config();
        Looper.to(Looper.now()+6500);
        if(name.equals("pending")){
            require(Task.work.size()==1 && !Task.work.getFirst().isCancelled(),"manual request was preempted");
            Task.finish(); submitted++;
        }
        if(name.equals("pause-resume")){
            require(Task.work.isEmpty() && api==0,"background retry");
            a.onResume(); Looper.to(Looper.now()+350);
        }
        if(name.equals("late")){Task.finish(); submitted++; Looper.to(Looper.now()+6500);}
        boolean retry=Set.of("return","early-return","early-change","replace","sleep","long","late","repeat","upper","pause-resume").contains(name);
        boolean site=name.equals("available") || name.equals("ready");
        require(Task.work.size()==(retry?1:0),name+" retries="+Task.work.size());
        if(retry) {
            vod.fail=name.equals("repeat");
            if(!vod.fail) vod.home=new Site(false);
            Task.finish();
        }
        Looper.to(Looper.now()+30000);
        require(api==(retry||site?1:0) && com.fongmi.android.tv.api.loader.BaseLoader.resets==api && refresh==(site?1:0),"wrong refresh");
        require(Task.work.isEmpty() && attempts==submitted+(retry?1:0),"unbounded retry");
        require(shows==1,"retry stole focus or repeated external action");
        if(name.equals("repeat")){
            network(3); Looper.to(Looper.now()+350);
            require(Task.work.size()==1,"no recovery on a distinct later outage");
        }
    }
}
"""


def main():
    policy = root / "tv-extension/src/main/java/com/fingmi593/policy"
    sources = [policy / (name + ".java") for name in ("WarmResume", "NetworkObservation", "ScreenWake")]
    sources.append(tv / "com/fingmi593/tv/TvNetworkRecovery.java")
    cases = ("early-return early-change early-same return replace sleep long late repeat cold short local empty ok-empty ready available "
             "pause destroy finish replaced edited cancel manual pending missing-url upper swap-late pause-resume").split()
    live_cases = ("early-return early-change early-same return change sleep long upper repeat timeout route ssl io parser ok cold short file empty null "
                  "replacement edit cancel manual available channel selected active unbound pause destroy finish").split()
    late = "during late second repeat cold ssl ok active selected channel cancel edit manual pause finish".split()
    events = ("foreground scroll paused playing-back playing-return leaving leaving-paused destroyed cast-ok cast-fail cast-depot "
              "cast-changed cast-exit-ok cast-exit-fail").split()
    returns = ("cold normal playing overlap fast short long slow-config late-grant failed empty error busy source site "
               "edit cancel again playing-late second-home switch changed silent flap dark screen prior-wake "
               "pause debt later-outage pool-failure expired first-sample link-error power-error links-gone dns").split()
    exits = ("queued-live queued-wall queued-vod blocked-live blocked-wall blocked-vod playing changing other").split()
    suites = [("", "HOME", cases), ("live:", "LIVE_CONFIG", live_cases), ("late:", "LIVE_LATE", late),
              ("exit:", "HOME_EXIT", exits),
              ("back:", "HOME_BACK", returns), ("event:", "HOME_EVENT", events)]
    failures = []
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp)
        # Permit only the projected screens to subclass the normally final test double.
        for src in sorted((here / "framework-fixture").rglob("*.java")):
            if src.name == "Activity.java":
                body = src.read_text().replace("public final class Activity", "public class Activity")
                body = body.replace("extends Context {", "extends Context { protected void onResume(){} protected void onPause(){}")
                src = out / src.name
                src.write_text(body)
            sources.append(src)
        (out / "BaseLoader.java").write_text("""
package com.fongmi.android.tv.api.loader;
public class BaseLoader {
    public static int resets;
    public static BaseLoader get(){return new BaseLoader();}
    public void clear(){resets++;}
}
""")
        sources.append(out / "BaseLoader.java")
        (out / "HomeActivity.java").write_text(project())
        sources.append(out / "HomeActivity.java")
        subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-source", "17", "-target", "17",
                        "-Xlint:all,-classfile,-options", "-Werror", "-proc:none", "-d", out, *sources], check=True)
        for sdk in (24, 37):
            for case in (prefix + item for prefix, _, scenarios in suites for item in scenarios):
                result = subprocess.run(["java", "-Dfixture.sdk=" + str(sdk), "-cp", out, "HomeActivity", case],
                                        capture_output=True, text=True, timeout=20)
                if result.returncode:
                    failures.append((sdk, case, [x for x in result.stderr.splitlines() if "AssertionError" in x][:1] or result.stderr.splitlines()[:1]))
    for prefix, name, scenarios in suites:
        total = len(scenarios)*2
        count = sum((case.startswith(prefix) if prefix else ":" not in case)
                    for _,case,_ in failures)
        print(f"TV_{name}_RELOAD {total-count}/{total} JVM fixture SDK24+37; Android/HTTP NOT_RUN")
    if failures:
        raise SystemExit(str(failures))


if __name__ == "__main__":
    main()
