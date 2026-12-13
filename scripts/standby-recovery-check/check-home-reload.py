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
    owned = "".join(x + "\n" for x in home.splitlines() if "private BooleanSupplier retryHomeConfig" in x)
    for sig in ("isRunning()", "onBackInvoked()", "onDestroy()", "releaseResources()",
                "getHome()", "getCallback()", "onConfigReady()", "onResume()", "onPause()", "canRecoverHome()", "recoverHome()"):
        if sig in home:
            owned += method(home, sig) + "\n"
    live_owned = "".join(x + "\n" for x in live.splitlines() if "private BooleanSupplier retryLiveConfig" in x)
    for sig in ("checkLive()", "getCallback()", "onResume()", "onPause()", "loadInitialConfig(LiveConfig source)",
                "retryInitialConfig()"):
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
        static void show(String s){}
    }
    static class R { static class string { static int error_config_get; } }
    static int starts,stops,background,exits,nodeClears,backup,teardown,apiClears;
    static int instanceCount=1;
    static class PlaybackService {static boolean active;static boolean isRunning(){return active;}}
    static class Source {static Source get(){return new Source();}void exit(){exits++;}}
    static class TvRendererLifecycle {static void release(){teardown++;}}
    static class BackupManager {static void backup(){backup++;}}
    static class Util {static void moveToBackground(Activity a){background++;}}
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
        static void refreshForegroundNetwork(boolean home){if(home==liveTest) throw new AssertionError(); api++;}
    }
    static class Config {
        String url="https://example.invalid/vod";
        String getUrl(){return url;}
        boolean isEmpty(){return TextUtils.isEmpty(url);}
        void update(){}
        String getNotice(){return null;}
    }
    record Site(boolean isEmpty){}
    static class VodConfig {
        static final VodConfig one=new VodConfig();
        static VodConfig get(){return one;}
        void destroy(){home=new Site(true);}
        Site home = new Site(true);
        Site getHome(){return home;}
        Config getSelectedConfig(){return config;}
        String getTag(){return "VOD";}
        void postEvent(){}
        boolean fail=true;
        void load(Config c) throws Throwable {
            attempts++;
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
        if(!name.equals("return"))cm.active=new Network(1);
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
        boolean expected=Set.of("return","change","sleep","long","upper","repeat","timeout","route").contains(name);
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
    static class SiteViewModel {
        void refreshHomeContent(Site site){if(site.isEmpty()) throw new AssertionError(); refresh++;}
    }
    SiteViewModel mViewModel = new SiteViewModel();
""" + owned + """
    static void network(int id) {
        cm.active=new Network(id); cm.callback.onAvailable(cm.active); Looper.to(Looper.now());
    }
    static void require(boolean b,String msg){if(!b) throw new AssertionError(msg);}
    public static void main(String[] args) throws InterruptedException {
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
        if(!name.equals("return")) cm.active=new Network(1);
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
        boolean retry=Set.of("return","replace","sleep","long","late","repeat","upper","pause-resume").contains(name);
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
    cases = ("return replace sleep long late repeat cold short local empty ok-empty ready available "
             "pause destroy finish replaced edited cancel manual pending missing-url upper swap-late pause-resume").split()
    live_cases = ("return change sleep long upper repeat timeout route ssl io parser ok cold short file empty null "
                  "replacement edit cancel manual available channel selected active unbound pause destroy finish").split()
    exits = ("queued-live queued-wall queued-vod blocked-live blocked-wall blocked-vod playing changing other").split()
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
            for case in cases + ["live:" + x for x in live_cases] + ["exit:" + x for x in exits]:
                result = subprocess.run(["java", "-Dfixture.sdk=" + str(sdk), "-cp", out, "HomeActivity", case],
                                        capture_output=True, text=True, timeout=20)
                if result.returncode:
                    failures.append((sdk, case, [x for x in result.stderr.splitlines() if "AssertionError" in x][:1] or result.stderr.splitlines()[:1]))
    for prefix, name, total in [("", "HOME", len(cases)*2), ("live:", "LIVE_CONFIG", len(live_cases)*2),
                                ("exit:", "HOME_EXIT", len(exits)*2)]:
        count = sum((case.startswith(prefix) if prefix else ":" not in case)
                    for _,case,_ in failures)
        print(f"TV_{name}_RELOAD {total-count}/{total} JVM fixture SDK24+37; Android/HTTP NOT_RUN")
    if failures:
        raise SystemExit(str(failures))


if __name__ == "__main__":
    main()
