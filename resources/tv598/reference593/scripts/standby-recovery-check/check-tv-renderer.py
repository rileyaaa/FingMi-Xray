# SPDX-License-Identifier: GPL-3.0-only
"""Project actual Leanback permission/lifecycle paths and renderer commands.
The Context records started-service ownership only. It does not model a real
MediaSession, binder connection, foreground notification, Android grants or DLNA.
"""
import re
import subprocess
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[2]
tv = root / "app/src/leanback/java/com"
src = tv / "fongmi/android/tv"
base = (src / "ui/base/BaseActivity.java").read_text(encoding="utf-8")
home = (src / "ui/activity/HomeActivity.java").read_text(encoding="utf-8")
dlna = (src / "service/DLNARendererService.java").read_text(encoding="utf-8")
cast = (src / "ui/activity/CastActivity.java").read_text(encoding="utf-8")
renderer = tv / "fingmi593/tv/TvRendererLifecycle.java"
if ("Context.BIND_AUTO_CREATE" not in cast or
        "if (bound) retireRendererBinding();" not in cast or
        "try { unbindService(mRendererConnection); }" not in cast):
    raise ValueError("check CastActivity bound lifetime before changing the renderer test")


def method(source, signature):
    found = re.findall(r"(?ms)^    (?:private|public|protected) [^\n]*? " + re.escape(signature) + r" \{.*?^    \}", source)
    if len(found) != 1:
        raise ValueError(signature)
    return found[0]


hooks = "\n".join(method(base, sig) for sig in ("onStart()", "onResume()", "onPause()", "onStop()", "onDestroy()")
                  if "protected void " + sig in base)
adapter = ""
if renderer.is_file():
    source = renderer.read_text(encoding="utf-8")
    adapter = "static " + source[source.index("public final class TvRendererLifecycle"):]
    if any(s in adapter for s in ("unbindService(", "stopForeground(", "startForegroundService(")):
        raise ValueError("renderer cannot own a cast binding or force a foreground session")

java = """
import java.util.*;
import java.util.function.*;

class RendererReplay {
""" + "".join("static " + (Path(__file__).parent / ("framework-fixture/android/os/" + cls + ".java")).read_text().split("package android.os;", 1)[1] for cls in ("Looper", "Handler")) + """
    static final class Build { static final class VERSION { static int SDK_INT; } }
    static final class Manifest { static final class permission { static String ACCESS_LOCAL_NETWORK="lan"; } }
    static class PackageManager { static final int PERMISSION_GRANTED=0; }
    static class PowerManager {
        boolean interactive=true;
        int failures;
        boolean denied;
        boolean isInteractive(){
            if(denied)throw new SecurityException("power unavailable");
            if(failures>0){failures--;throw new IllegalStateException("sample failed");}
            return interactive;
        }
    }
    static class Intent {
        static final String ACTION_SCREEN_OFF="off",ACTION_SCREEN_ON="on";
        String action;
        Intent(String s){action=s;}
        Intent(Context context, Class<?> service){if(service!=DLNARendererService.class)throw new AssertionError();}
        String getAction(){return action;}
    }
    static class IntentFilter {
        Set<String> actions=new HashSet<>();
        void addAction(String action){actions.add(action);}
    }
    abstract static class BroadcastReceiver {public abstract void onReceive(Context c,Intent intent);}
    static final PowerManager power = new PowerManager();
    static final Context app = new Context();
    static boolean allowed=true, reject, unavailable, grantUnavailable;
    static int starts, stops, attempts;
    static class Context {
        static final int RECEIVER_NOT_EXPORTED=4;
        BroadcastReceiver listener;
        Context getApplicationContext(){return app;}
        <T> T getSystemService(Class<T> type){return type.cast(power);}
        int checkSelfPermission(String p){
            if(!"lan".equals(p))throw new AssertionError();
            if(grantUnavailable)throw new IllegalStateException("permission lookup unavailable");
            return allowed?0:-1;
        }
        Object startService(Intent intent){
            attempts++;
            if(reject) throw new IllegalStateException("OS refused start");
            if(unavailable)return null;
            starts++;
            return new Object();
        }
        boolean stopService(Intent intent){stops++;return true;}
        Intent registerReceiver(BroadcastReceiver r,IntentFilter f){return registerReceiver(r,f,0);}
        Intent registerReceiver(BroadcastReceiver r,IntentFilter f,int flags){
            if(listener!=null || !f.actions.equals(Set.of("on","off")) ||
                    flags!=(Build.VERSION.SDK_INT>=33 ? RECEIVER_NOT_EXPORTED : 0)) throw new AssertionError("receiver");
            listener=r; return null;
        }
        void unregisterReceiver(BroadcastReceiver r){if(r!=listener) throw new AssertionError(); listener=null;}
    }
    static class Activity extends Context {
        boolean destroyed,finishing;
        boolean isDestroyed(){return destroyed;}
        boolean isFinishing(){return finishing;}
        protected void onStart(){} protected void onResume(){} protected void onPause(){} protected void onStop(){}
        protected void onDestroy(){destroyed=true;}
    }
    static class EventBus {static EventBus getDefault(){return new EventBus();} void unregister(Activity a){}}
    static class PermissionUtil {
        static void requestLocalNetwork(HomeActivity a, Consumer<Boolean> done){a.deliver=done;}
        static void requestNotify(Activity a){}
    }
    static class DLNARendererService {
""" + method(dlna, "start(Context context)") + method(dlna, "stop(Context context)") + """
    }
""" + adapter + """
    static class BaseActivity extends Activity {
""" + hooks + """
    }
    static class HomeActivity extends BaseActivity {
        Consumer<Boolean> deliver;
        void initConfig(){} void setTitle(){} void setLogo(){}
""" + method(home,"checkPermission()") + method(home,"onNetworkPermissionResult(boolean allGranted)") + """
    }
    static void screen(boolean on){
        power.interactive=on;
        if(app.listener!=null)app.listener.onReceive(app,new Intent(on?"on":"off"));
    }
    static int checked,failed;
    static void check(boolean ok,String label){
        checked++;
        if(!ok){failed++;System.err.println("TV_RENDERER_FAIL "+label);}
    }
    public static void main(String[] args){
        Build.VERSION.SDK_INT=Integer.parseInt(args[0]);
        var h=new HomeActivity();
        h.checkPermission(); h.deliver.accept(true);
        check(starts==0,"before-start");
        h.onStart(); check(starts==0,"before-resume");
        h.onResume(); check(starts==1,"on-resume");
        screen(false); screen(false); check(stops==1,"screen-off");
        screen(true); screen(true); check(starts==2,"same-owner-return");
        h.onPause(); screen(false); screen(true);
        check(starts==2 && stops==2,"never-resurrect-paused");
        h.onResume(); check(starts==3,"resumed-again");
        h.onPause();
        var player=new BaseActivity(); player.onStart(); player.onResume();
        h.onStop(); h.onStop();
        check(starts==3 && stops==2,"owner-handoff-no-churn");
        screen(false); player.onResume(); check(starts==3 && stops==3,"no-noninteractive-resume");
        screen(true); check(starts==4,"interactive-player-resume");
        var old=app.listener;
        player.onPause(); player.onStop();
        check(stops==4 && app.listener==null,"last-stopped");
        player.onDestroy();
        screen(true); check(starts==4,"no-started-activity");
        h.onStart(); h.onResume();
        if(old!=null)old.onReceive(app,new Intent("off"));
        check(starts==5 && stops==4,"stale-receiver-ignored");
        if(Build.VERSION.SDK_INT>=37){
            allowed=false; screen(false); screen(true);
            check(starts==5 && stops==5,"permission-revoked");
        }
        h.onPause(); h.onStop(); h.onDestroy();
        check(app.listener==null && starts==stops,"owner-retired");
        allowed=true;
        int before=starts;
        h=new HomeActivity(); h.checkPermission(); h.onStart(); h.onResume(); h.deliver.accept(false);
        check(starts==before,"denial");
        h.onPause(); h.onStop(); h.onDestroy();
        h=new HomeActivity(); h.checkPermission(); h.onStart(); h.onResume(); h.onPause();
        h.deliver.accept(true); check(starts==before,"late-permission-paused");
        h.onResume(); check(starts==before+1,"late-permission-reentry");
        h.onDestroy(); check(app.listener==null && starts==stops,"destroy-without-stop");
        h=new HomeActivity(); h.checkPermission(); h.onStart(); h.onResume(); h.onDestroy();
        before=starts; h.deliver.accept(true); check(starts==before && app.listener==null,"retired-permission");
        h=new HomeActivity(); h.checkPermission(); h.onStart(); h.onResume(); h.finishing=true;
        h.deliver.accept(true); check(starts==before,"finishing");
        h.onDestroy();
        h=new HomeActivity(); h.checkPermission(); h.onStart(); h.onResume();
        int attempted=attempts; reject=true;
        boolean escaped=false;
        try { h.deliver.accept(true); } catch(IllegalStateException ex){escaped=true;}
        check(!escaped,"uncaught-service-denial");
        reject=false; unavailable=true; h.onPause(); h.onResume();
        unavailable=false; h.onPause(); h.onResume();
        check(starts==before+1 && attempts==attempted+3,"service-retry-after-resume");
        h.onPause(); h.onStop(); h.onDestroy();
        check(app.listener==null && starts==stops,"final-retirement");
        h=new HomeActivity(); h.checkPermission(); h.onStart(); h.onResume(); h.deliver.accept(true);
        screen(false); before=starts;
        if(app.listener!=null)app.listener.onReceive(app,new Intent("on")); // power sample lags SCREEN_ON
        Looper.to(250); check(starts==before,"noninteractive-lag");
        power.interactive=true; Looper.to(1800);
        check(starts==before+1 && Looper.queued()==0,"late-power");
        screen(false); before=starts;
        if(app.listener!=null)app.listener.onReceive(app,new Intent("on"));
        h.onPause(); power.interactive=true; Looper.to(4000);
        check(starts==before && Looper.queued()==0,"cancel-on-pause");
        h.onResume(); screen(false); before=starts;
        if(app.listener!=null)app.listener.onReceive(app,new Intent("on"));
        Looper.to(10000); power.interactive=true; Looper.to(15000);
        check(starts==before && Looper.queued()==0,"bounded-recheck");
        h.onPause(); h.onStop(); h.onDestroy();
        check(app.listener==null && starts==stops,"late-retirement");
        // A television may report SCREEN_ON while the visible application's resume is pending.
        h=new HomeActivity(); h.checkPermission(); h.onStart(); h.onResume(); h.deliver.accept(true);
        screen(false); h.onPause(); before=starts;
        if(app.listener!=null)app.listener.onReceive(app,new Intent("on"));
        Looper.to(15250);
        check(starts==before && Looper.queued()==0,"wake-before-resume");
        h.onResume(); Looper.to(15500);
        check(starts==before,"resumed-still-dark");
        power.interactive=true; Looper.to(16800);
        check(starts==before+1 && Looper.queued()==0,"power-after-resume");
        h.onPause(); h.onStop(); h.onDestroy();
        check(app.listener==null && starts==stops,"reentry-retired");
        // No screen broadcast was observable until the permission callback.
        power.interactive=false; before=starts;
        h=new HomeActivity(); h.checkPermission(); h.onStart(); h.onResume(); h.deliver.accept(true);
        Looper.to(17200); check(starts==before,"grant-while-dark");
        power.interactive=true; Looper.to(18400);
        check(starts==before+1 && Looper.queued()==0,"power-after-grant");
        screen(false); h.onPause(); h.onResume(); before=starts;
        power.interactive=true; Looper.to(20000);
        check(starts==before && Looper.queued()==0,"explicit-screen-off-wins");
        h.onPause(); h.onStop(); h.onDestroy();
        check(app.listener==null && starts==stops,"grant-owner-retired");
        power.interactive=false; before=starts;
        h=new HomeActivity(); h.checkPermission(); h.onStart(); h.onResume(); h.deliver.accept(true);
        h.onPause(); h.onStop(); h.onDestroy(); power.interactive=true; Looper.to(21600);
        check(app.listener==null && starts==before && Looper.queued()==0,"no-delayed-start-after-owner-retires");
        before=starts; power.failures=2;
        h=new HomeActivity(); h.checkPermission(); h.onStart(); h.onResume(); h.deliver.accept(true);
        Looper.to(22199); check(starts==before,"grant-no-start-without-power");
        Looper.to(22200); check(starts==before+1 && Looper.queued()==0,"grant-sample-recovered");
        screen(false); power.failures=1; screen(true); h.onPause();
        Looper.to(22450); check(starts==before+1 && starts==stops && Looper.queued()==0,"power-failure-paused");
        power.failures=100;
        h.onResume(); Looper.to(25000);
        check(starts==before+1 && power.failures==96 && Looper.queued()==0,"bounded-power-outage");
        power.failures=0; power.denied=true;
        screen(false); screen(true);
        check(starts==before+1 && Looper.queued()==0,"no-poll-on-denied-power");
        power.denied=false; h.onPause(); h.onResume();
        check(starts==before+2,"fresh-foreground-after-power-outage");
        if(Build.VERSION.SDK_INT>=37){
            grantUnavailable=true; h.onResume();
            check(starts==stops && Looper.queued()==0,"retire-on-unknown-grant");
            screen(false); screen(true);
            check(starts==before+2 && Looper.queued()==0,"unknown-grant-never-starts");
            grantUnavailable=false; h.onPause(); h.onResume();
            check(starts==before+3,"granted-and-interactive-again");
        }
        h.onPause(); h.onStop(); h.onDestroy();
        check(starts==stops && app.listener==null && Looper.queued()==0,"power-owner-retired");
        if(Build.VERSION.SDK_INT>=37){
            h=new HomeActivity(); h.checkPermission(); h.onStart(); h.onResume(); h.deliver.accept(true);
            allowed=false; h.onResume();
            check(starts==stops,"duplicate-resume-rechecks-permission");
            h.onPause(); h.onStop(); h.onDestroy();
        }
        System.out.println("TV_RENDERER API="+args[0]+" "+(checked-failed)+"/"+checked+"; JVM only, DLNA NOT_RUN");
        if(failed!=0)System.exit(1);
    }
}
"""

with tempfile.TemporaryDirectory() as tmp:
    target = Path(tmp) / "RendererReplay.java"
    target.write_text(java, encoding="utf-8")
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-source", "17", "-target", "17",
                    "-Xlint:all,-classfile,-options", "-Werror", "-proc:none", "-d", tmp, target], check=True)
    tests = [subprocess.run(["java", "-cp", tmp, "RendererReplay", str(sdk)], capture_output=True, text=True)
             for sdk in (24, 33, 37)]
    for result in tests:
        print(result.stdout.strip())
    if any(t.returncode for t in tests):
        raise SystemExit(next(t.stderr for t in tests if t.returncode))
