# SPDX-License-Identifier: GPL-3.0-only
"""Leanback failed initial catalogue load + actual recovery adapter under JVM fixture clocks."""
from pathlib import Path
import re
import subprocess
import tempfile

here = Path(__file__).resolve().parent
root = here.parents[1]
tv = root / "app/src/leanback/java"
home = (tv / "com/fongmi/android/tv/ui/activity/HomeActivity.java").read_text(encoding="utf-8")
base = (root / "app/src/main/java/com/fongmi/android/tv/api/config/BaseConfig.java").read_text(encoding="utf-8")


def method(src, signature):
    found = re.findall(r"(?ms)^    (?:private|public|protected) [^\n]*? " + re.escape(signature) + r" \{.*?^    \}", src)
    if len(found) != 1:
        raise ValueError((signature, len(found)))
    return found[0]


def project():
    # Real load submission, cancellation, UI completion filtering and Leanback lifecycle.
    # No network, Android classes, external player, or synchronously running worker thread.
    load = base[base.index("    private final AtomicInteger taskId"):base.index("    protected abstract String getTag")]
    load += base[base.index("    @FunctionalInterface"):base.index("    public synchronized void ensureLoaded")]
    load += base[base.index("    public void load(Callback"):base.index("    protected JsonArray fetchArray")]
    if "BooleanSupplier currentLoad(" in base and "BooleanSupplier currentLoad(" not in load:
        load += method(base, "currentLoad(Config selected)")
    owned = "".join(x + "\n" for x in home.splitlines() if "private BooleanSupplier retryHomeConfig" in x)
    for sig in ("getHome()", "getCallback()", "onConfigReady()", "onResume()", "onPause()", "canRecoverHome()", "recoverHome()"):
        if sig in home:
            owned += method(home, sig) + "\n"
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

class HomeActivity extends Activity {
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
    static class Server { static Server get(){return new Server();} void start(){} }
    static class App {
        static final Handler h = new Handler(Looper.getMainLooper());
        static void post(Runnable r){ h.post(r); }
    }
    static class Task {
        static final ArrayDeque<FutureTask<Void>> work = new ArrayDeque<>();
        static Future<?> submit(Runnable r){var f = new FutureTask<Void>(r,null); work.add(f); return f;}
        static void finish(){work.remove().run(); Looper.to(Looper.now());}
    }
    static int api, refresh, shows, attempts;
    static class ImgUtil { static void resetNetworkFailures(){} }
    static class OkHttp {
        static void cancel(String tag){}
        static void refreshForegroundNetwork(boolean home){if(!home) throw new AssertionError(); api++;}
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
    public static void main(String[] args){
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
    failures = []
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp)
        # Permit only the projected Home to subclass the normally final test double.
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
            for case in cases:
                result = subprocess.run(["java", "-Dfixture.sdk=" + str(sdk), "-cp", out, "HomeActivity", case],
                                        capture_output=True, text=True)
                if result.returncode:
                    failures.append((sdk, case, result.stderr.splitlines()[:1]))
    total = len(cases) * 2
    print(f"TV_HOME_RELOAD {total-len(failures)}/{total} JVM fixture SDK24+37; Android/HTTP NOT_RUN")
    if failures:
        raise SystemExit(str(failures))


if __name__ == "__main__":
    main()
