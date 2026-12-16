# SPDX-License-Identifier: GPL-3.0-only
"""Deterministic catalog and Home publication vs next TV selection. No Android or network."""
from pathlib import Path
import re
import subprocess
import tempfile

src = Path(__file__).resolve().parents[2] / "app/src/main/java/com/fongmi/android/tv"
model = (src / "model/LiveViewModel.java").read_text(encoding="utf-8")
runner = (src / "model/ViewModelTaskRunner.java").read_text(encoding="utf-8")


tv = Path(__file__).resolve().parents[2] / "app/src/leanback/java/com/fongmi/android/tv/ui"
activity = (tv / "activity/LiveActivity.java").read_text(encoding="utf-8")
adapter = (tv / "adapter/GroupAdapter.java").read_text(encoding="utf-8")
controller = (src / "playback/live/LivePlaybackController.java").read_text(encoding="utf-8")


def method(text, signature):
    match = re.search(r"^    [^\n]* " + re.escape(signature) + r" \{.*?^    \}", text, re.M | re.S)
    if not match:
        raise ValueError(signature)
    return match.group()


def section(start, end, source=model):
    offset = source.index(start)
    return source[offset:source.index(end, offset)]


site_vm = (src / 'model/SiteViewModel.java').read_text(encoding='utf-8')
site = (src / 'bean/Site.java').read_text(encoding='utf-8')
home = (tv / 'activity/HomeActivity.java').read_text(encoding='utf-8')


base_activity = (tv / "base/BaseActivity.java").read_text(encoding="utf-8")
video = (tv / "activity/VideoActivity.java").read_text(encoding="utf-8")


def ticker(owner, code, timer):
    return f"""
    static class {owner} extends StatusScreen {{
        Runnable tick() {{ return {timer}; }}
        void runTick() {{ setTraffic(); }}
        void show() {{ showProgress(); }}
        void hide() {{ hideProgress(); }}
    """ + "\n".join(method(code, name+"()") for name in (
        "showProgress", "hideProgress", "setTraffic", "onStart")) + method(
        code[code.index("    protected void onStop()"):], "onStop()") + "\n    }"


# Keep the real task id checks, constructor, publication methods and onCleared.
# Futures, Handler/LiveData delivery, parse results and lifecycle are doubles.
java = """
import java.time.ZoneId;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.Consumer;

class Catalog {
    static final Queue<Runnable> ui = new ArrayDeque<>();
    static final Queue<Runnable> workers = new ArrayDeque<>();
    static class App {
        static void post(Runnable r) { ui.add(r); }
        static final Set<Runnable> timers=new HashSet<>();
        static void post(Runnable r,long delay){timers.add(r);}
        static void removeCallbacks(Runnable... items){for(Runnable r:items)timers.remove(r);}
    }
    static class Util {static boolean tv=true;static boolean isLeanback(){return tv;}}
    static class R {static class string {static final int live_refresh=1,error_empty=2,error_config_get=3;}}
    static class View {
        static final int VISIBLE=0,GONE=8;
        int visibility=GONE;String value="";
        View getRoot(){return this;}
        int getVisibility(){return visibility;}
        void setText(String s){value=s;}
        void setVisibility(int v){visibility=v;}
    }
    static class Traffic {static int updates;static void reset(){} static void setSpeed(Object view){updates++;}}
    static class PlaybackAction {static void hideSpeedHint(Object view){}}
    static class TextUtils {static boolean isEmpty(String s){return s==null||s.isEmpty();}}
    static class MutableLiveData<T> {
        final List<T> posted = new ArrayList<>();
        T pending, latest;
        boolean initialized;
        Consumer<T> observe;
        void setValue(T item) {
            initialized=true;
            latest=item;
            if (item != null) posted.add(item);
            if (observe != null) observe.accept(item);
        }
        void postValue(T item) {
            if (pending == null) App.post(() -> { setValue(pending); pending = null; });
            pending = item;
        }
    }
    static class MoreExecutors { static Executor directExecutor() { return Runnable::run; } }
    interface ListenableFuture<T> { boolean cancel(boolean interrupt); }
    record FutureDone<T>(Consumer<T> success, Consumer<Throwable> failure) {}
    static class FluentFuture<T> implements ListenableFuture<T> {
        final Callable<T> job;
        boolean done;
        FluentFuture(Callable<T> job) { this.job = job; }
        static <R> FluentFuture<R> from(FluentFuture<R> task) { return task; }
        public boolean cancel(boolean interrupt) { return !done; }
        void addCallback(FutureDone<T> callback, Executor executor) {
            workers.add(() -> {
                // Even cancelled work can race completion; the production
                // generation check, not this double, must reject stale delivery.
                done = true;
                try {
                    T item = job.call();
                    executor.execute(() -> callback.success().accept(item));
                } catch (Exception e) {
                    executor.execute(() -> callback.failure().accept(e));
                }
            });
        }
    }
    static class Task {
        static <T> FluentFuture<T> submit(Callable<T> job, long timeout) { return new FluentFuture<>(job); }
        static <T> FutureDone<T> callback(Consumer<T> success, Consumer<Throwable> fail) {
            return new FutureDone<>(success, fail);
        }
    }
    static class LivePlaybackState { void reset() {} }
    static class PlaybackResult<T> {}
    static class LivePlayRequest {}
    static class Epg {}
    static class Notify {
        static int warnings;
        static void show(String msg){warnings++;}
        static String getError(Throwable t) { return t.getMessage(); }
    }
    static class Callback {
        public void start(){}
        public void success(){}
        public void error(String msg){}
    }
    record Config(){}
    static class Source {static Source get(){return new Source();}void exit(){}}
    record Group(String name, boolean hidden) {
        boolean isHidden() { return hidden; }
        void setPosition(int unused) {}
        Group current() { return this; }
    }
    static final Map<Live,String> urls=new IdentityHashMap<>(), plugins=new IdentityHashMap<>();
    static final Set<Live> loaded=Collections.newSetFromMap(new IdentityHashMap<>());
    record Live(String name, ZoneId zone) {
        String getUrl(){return urls.getOrDefault(this,"https://catalog.invalid/example");}
        String getApi(){return plugins.getOrDefault(this,"");}
        String getName(){return name;}
        boolean isEmpty() { return name.isEmpty() || name.equals("empty"); }
        List<Group> getGroups() {
            if (name.equals("empty") || (name.equals("none") && !loaded.contains(this))) return List.of();
            if (name.equals("hidden")) return List.of(new Group("keep",false),new Group("locked",true));
            return List.of(new Group("keep",false), new Group("station",false), new Group("extra",true));
        }
        Live() { this("empty", ZoneId.of("UTC")); }
        ZoneId getZoneId() { return zone; }
    }
    static class LiveConfig {
        static final LiveConfig INSTANCE = new LiveConfig();
        static LiveConfig get() { return INSTANCE; }
        static boolean isOnly(){return false;}
        Config restored;
        static void load(Config config,Callback cb){get().restored=config;}
        Live home;
        Live getHome() { return home; }
        int[] findKeepPosition(List<Group> visible) { return new int[]{1,0}; }
    }
    static class Lifecycle {
        enum State { CREATED, STARTED;
            boolean isAtLeast(State rank){ return ordinal()>=rank.ordinal(); }
        }
        State state=State.STARTED;
        State getCurrentState(){return state;}
    }
    static class PlayerSetting {
        static boolean background;
        static boolean isBackgroundOff(){return !background;}
    }
    static class Parent {
        Lifecycle lifecycle=new Lifecycle();
        Lifecycle getLifecycle(){return lifecycle;}
        protected void onStart(){}
        protected void onStop(){}
""" + method(base_activity,"isVisible(View view)") + (
    method(base_activity,"canUpdateTraffic(View progress)") if "canUpdateTraffic(" in base_activity else ""
) + """

        boolean destroyed, finishing;
        protected void onResume(){}
        protected void onDestroy(){destroyed=true;}
        boolean isDestroyed(){return destroyed;}
        boolean isFinishing(){return finishing;}
    }
    static class WarmResume {enum Surface {LIVE}}
    static class ImgUtil {static void resetNetworkFailures(){}}
    static class OkHttp {static void refreshForegroundNetwork(boolean unused){}}
    static class TvNetworkRecovery {
        // Drive the registered callback. The platform signal adapter is tested separately.
        static void ownerReady(Screen tv){if(tv.waiting)tv.wake.run();}
        static void resumed(Screen tv,WarmResume.Surface surface,java.util.function.BooleanSupplier owns,Runnable r) {
            if(surface!=WarmResume.Surface.LIVE)throw new AssertionError();
            tv.wake=()->{tv.waiting=!owns.getAsBoolean();if(!tv.waiting)r.run();};
        }
    }
    static class Screen extends Parent {
        Runnable wake, mR0, mR1, mR3, mR4;
        Screen mClock=this;
        void retireLiveSource(){}
        void stop(){}
        void release(){}
        void cancelLiveInput(){}
        boolean isOwner(){return true;}
        void setLive(Live item){throw new AssertionError("unexpected replacement");}
        Object mChannel;
        boolean binding=true, active, pending, retained, waiting;
        boolean isBindingOwner(){return binding;}
        boolean hasActivePlaybackSession(){return active;}
        // The preceding configuration fetch is exercised by check-home-reload.py.
        java.util.function.BooleanSupplier pendingLiveConfig, pendingLiveCatalog;
        boolean retryInitialConfig(){return false;}
        boolean retrySamePlaybackAfterWake(){return false;}
        boolean idleWithoutErrorFallback(){return false;}
        void refresh(){}
        Screen state=this;
        Object getChannel(){return retained?this:null;}
        Object getActiveRequest(){return pending?this:null;}
""" + method(activity, "canRecoverLive()") + method(activity, "initialConfigDelivered()") + method(
    activity, "initialCatalogDelivered()") + method(activity,"onResume()").replace("com.github.catvod.net.OkHttp.", "OkHttp.") + (
    method(controller,"hasPlaybackSelection()") if "public boolean hasPlaybackSelection()" in controller else ""
) + (
    "    boolean takeCatalogRetry(Live item){return model.takeCatalogRetry(item);}"
    if "public boolean takeCatalogRetry(Live item)" in model else ""
) + """

        Screen mViewModel=this, mLive=this, mGroupAdapter=this, fingmiPipe=this, mBinding=this, group=this;
        Group mGroup;
        Live mRouteCatalog,mParsedGuide;
        int xmlRequests, selections, clears;
        Screen control=this, action=this, widget=this;
        static class Progress extends View { View traffic=new View(); }
        Progress progress=new Progress();
        View home=new View(), error=new View(), message=new View(), text=new View();
        final Runnable mR2=this::setTraffic;
        LiveViewModel model;
        void parse(Live item){model.parse(item);}
        String getString(int id){return "label-"+id;}
        void hideCenter(){}
        void resetPlaybackForError(String msg){showError(msg);}
        List<Group> mItems=new ArrayList<>(), mHides=new ArrayList<>();
        void parseXml(Live live) { xmlRequests++; }
        void clearManualSelection() { clears++; }
        void selectGroup(Group g) {}
        void selectChannel(Group g) { selections++; }
        void setSelectedPosition(int unused) {}
        void notifyDataSetChanged() {}
        void setWidth(Live live) {}
""" + "".join(method(activity,s) for s in ["getCallback()","getCallback(Config config)","onDestroy()",
                                          "getLive()","showProgress()","hideProgress()","setTraffic()",
                                          "showError(String text)","hideError()","onLoadErrorObserved(String msg)"]
             ) + method(activity, "getHome()") + method(activity, "onLiveParsed(Live live)") + method(
    activity, "setGroup(Live live)") + method(activity, "setPosition(int[] position)") + method(
    adapter, "addAll(List<Group> items)") + method(adapter, "getItemCount()") + method(adapter, "get(int position)") + """
    }
    static class LiveApi {
        static Exception nextFailure;
        static void parse(Live item) throws Exception {
            if(nextFailure!=null){Exception e=nextFailure;nextFailure=null;throw e;}
            if (item.name().equals("error")) throw new IllegalStateException("old error");
            if (item.name().equals("blank")) throw new IllegalStateException();
            if (item.name().equals("noMessage")) throw new IllegalStateException("");
            if (item.name().equals("spaces")) throw new IllegalStateException("  ");
        }
    }
    static class Constant { static long TIMEOUT_LIVE=1,TIMEOUT_EPG=1,TIMEOUT_XML=1,TIMEOUT_PARSE_LIVE=1; }
    static """ + runner[runner.index("final class ViewModelTaskRunner"):] + """
    static class LiveViewModel {
        void closePlaybackGuide(){}
""" + section("    private final MutableLiveData", "    public LiveData") + section(
    "    public void parse(", "    public void parseXml") + section(
    "    private void handleParseError(", "    private void handleUrlError") + model[
    model.index("    private void setTimeZone("):].replace("    @Override", "") + """
    static void drain() { while (!ui.isEmpty()) ui.remove().run(); }
    static boolean run(String old, String next, String timing) {
        LiveViewModel vm = new LiveViewModel();
        ZoneId initial = vm.zoneId;
        Live first = new Live(old, ZoneId.of("Asia/Taipei"));
        Live second = new Live(next, ZoneId.of("America/New_York"));
        vm.parse(first);
        if (!timing.equals("workerLate")) workers.remove().run();
        if (next.equals("clear")) vm.onCleared();
        else vm.parse(second);
        if (timing.equals("workerLate")) workers.remove().run();
        if (timing.equals("bothQueued") && !workers.isEmpty()) workers.remove().run();
        drain();
        boolean before = workers.isEmpty() || (vm.live.posted.isEmpty() && vm.error.posted.isEmpty()
            && vm.zoneId.equals(initial));
        if (!workers.isEmpty()) workers.remove().run();
        drain();
        return before && vm.live.posted.equals(switch (next) {
            case "clear", "error" -> List.of();
            case "blank" -> List.of(new Live());
            default -> List.of(second);
        }) && vm.error.posted.equals(next.equals("error") ? List.of("old error") : List.of())
           && vm.zoneId.equals(next.equals("new") ? second.zone() : initial);
    }
    // Recreated observers see the last delivered value before the pending parse.
    // A cancelled-worker test cannot catch this: the old publication was valid.
    static boolean retained(String name, String mode) {
        LiveViewModel vm = new LiveViewModel();
        Screen tv = new Screen();
        Live old = new Live(name, ZoneId.of("UTC"));
        Live next = switch (mode) {
            case "refresh" -> old;
            case "error", "blank" -> new Live(mode, old.zone());
            default -> new Live(name, old.zone()); // same displayed name, different identity
        };
        LiveConfig.get().home = old;
        vm.parse(old);
        workers.remove().run(); drain();
        LiveConfig.get().home = next;
        vm.parse(next);
        tv.onLiveParsed(vm.live.posted.get(0));
        boolean refresh = old == next;
        boolean staleIgnored = refresh || (tv.mRouteCatalog == null && tv.selections == 0 && tv.clears == 0
                && tv.xmlRequests == 0 && tv.mHides.isEmpty() && tv.mItems.isEmpty());
        workers.remove().run(); drain();
        if (vm.live.posted.size() == 2) tv.onLiveParsed(vm.live.posted.get(1));
        if (!staleIgnored) return false;
        if (mode.equals("error")) return tv.mRouteCatalog == null && !vm.error.posted.isEmpty();
        if (mode.equals("blank")) return tv.mRouteCatalog != null && tv.mRouteCatalog.name().equals("empty")
                && tv.selections == 0 && tv.mHides.isEmpty();
        int count = name.equals("none") ? 0 : 1;
        return tv.mRouteCatalog == next && tv.clears == 1 && tv.mItems.size() == count*2
                && tv.mHides.size() == count && tv.selections == (refresh ? 2 : 1)*count;
    }
    static boolean emptyCatalog(String mode, boolean recreate) {
        var tv=new Screen();
        var vm=tv.model=new LiveViewModel();
        var next=new Live(mode,ZoneId.of("UTC"));
        if(recreate) {
            // The prior failure was delivered before this Activity was created.
            vm.parse(new Live("blank",next.zone()));
            workers.remove().run(); drain();
        }
        LiveConfig.get().home=next;
        tv.getLive();
        vm.live.observe=tv::onLiveParsed;
        vm.error.observe=tv::onLoadErrorObserved;
        if(vm.live.initialized)tv.onLiveParsed(vm.live.latest);
        boolean ok=tv.mRouteCatalog==null && tv.progress.visibility==View.VISIBLE && App.timers.contains(tv.mR2);
        if(App.timers.remove(tv.mR2))tv.mR2.run();
        if(!App.timers.contains(tv.mR2))ok=false;
        workers.remove().run();drain();
        if(mode.equals("healthy"))ok&=tv.selections==1 && tv.error.visibility==View.GONE;
        else {
            ok&=tv.selections==0 && tv.progress.visibility==View.GONE && !App.timers.contains(tv.mR2);
            if(mode.equals("hidden"))ok&=tv.mHides.size()==1 && tv.error.visibility==View.GONE;
            else ok&=tv.error.visibility==View.VISIBLE && !tv.text.value.isEmpty();
        }
        if(!mode.equals("healthy")){
            LiveConfig.get().home=new Live("recovered",next.zone());
            tv.getLive();
            ok&=tv.progress.visibility==View.VISIBLE && tv.error.visibility==View.GONE && tv.selections==0;
            workers.remove().run();drain();
            ok&=tv.selections==1 && tv.mHides.size()==1 && tv.mRouteCatalog==LiveConfig.get().home;
        }
        App.removeCallbacks(tv.mR2);
        return ok;
    }
    static boolean catalogOutcomes(){
        Util.tv=false;
        var phone=new LiveViewModel();
        var original=new Live("healthy",ZoneId.of("UTC"));
        phone.parse(original);workers.remove().run();drain();
        phone.parse(new Live("noMessage",original.zone()));
        if(phone.live.latest!=original)throw new AssertionError("changed non-TV retained data");
        workers.remove().run();drain();
        if(!"".equals(phone.error.latest)||phone.live.latest!=original)throw new AssertionError("changed non-TV error");
        Util.tv=true;
        int total=0,passed=0;
        for(String name:List.of("healthy","none","hidden","error","blank","noMessage","spaces"))
            for(boolean recreate:List.of(false,true)){
                total++;
                if(emptyCatalog(name,recreate))passed++;
                else System.err.println("CATALOG_OUTCOME_FAIL "+name+" recreate="+recreate);
            }
        System.out.println("TV_CATALOG_FINAL "+passed+"/"+total+" JVM; empty, locked, error, normal and replay");
        return passed==total;
    }
    static boolean restoredCatalog(String mode, boolean late) {
        var screen=new Screen();
        var vm=screen.model=new LiveViewModel();
        Util.tv=!mode.equals("mobile");
        var item=new Live(mode.equals("locked")?"hidden":"none", ZoneId.of("UTC"));
        LiveConfig.get().home=item;
        if(mode.equals("plugin"))plugins.put(item,"reader");
        if(mode.equals("local"))urls.put(item,"file:///example");
        if(mode.equals("http"))urls.put(item,"http://catalog.invalid/example");
        LiveApi.nextFailure=switch(mode){
            case "empty","locked"->null;
            case "ssl"->new javax.net.ssl.SSLHandshakeException("synthetic");
            case "named"->new java.net.UnknownHostException("non-empty error");
            case "second"->new java.net.ConnectException("first");
            case "io"->new java.io.IOException();
            case "format"->new IllegalStateException();
            case "taskTimeout"->new TimeoutException();
            case "readTimeout"->new java.net.SocketTimeoutException();
            case "route"->new java.net.NoRouteToHostException();
            case "connect"->new java.net.ConnectException();
            case "socket"->new java.net.SocketException();
            default->new java.net.UnknownHostException();
        };
        vm.live.observe=screen::onLiveParsed;
        vm.error.observe=screen::onLoadErrorObserved;
        screen.getLive();screen.onResume();
        if(late)screen.wake.run(); // one simulated handover before UI delivery
        workers.remove().run();
        if(mode.equals("stale")) {
            // A delivered failure must still belong to the current task, even for the same item.
            screen.getLive();workers.remove().run();
        }
        if(!late)drain();
        boolean ok=late || (workers.isEmpty() && screen.progress.visibility==View.GONE);
        switch(mode) {
            case "edited"->urls.put(item,"https://catalog.invalid/changed");
            case "pluginChanged"->plugins.put(item,"reader");
            case "replaced"->LiveConfig.get().home=new Live(item.name(),item.zone());
            case "loaded"->loaded.add(item);
            case "cleared"->vm.onCleared();
            case "selected"->screen.mChannel=item;
            case "retained"->screen.retained=true;
            case "pending"->screen.pending=true;
            case "active"->screen.active=true;
            case "unbound"->screen.binding=false;
            case "manual"->screen.getLive();
        }
        boolean eligible=List.of("dns","readTimeout","route","connect","socket","http","named","second").contains(mode);
        boolean dispatch=eligible||mode.equals("manual");
        if(late)drain();
        else{screen.wake.run();screen.wake.run();}
        ok&=workers.size()==(dispatch?1:0) && screen.progress.visibility==(dispatch?View.VISIBLE:View.GONE);
        if(mode.equals("second"))LiveApi.nextFailure=new java.net.UnknownHostException("again");
        else if(dispatch)loaded.add(item);
        while(!workers.isEmpty())workers.remove().run();
        drain();
        if(mode.equals("second")){
            boolean passed=ok && workers.isEmpty() && screen.selections==0 && screen.progress.visibility==View.GONE;
            App.removeCallbacks(screen.mR2);return passed;
        }
        ok&=screen.selections==(dispatch?1:0) && (!dispatch || screen.mRouteCatalog==item);
        loaded.remove(item);urls.remove(item);plugins.remove(item);LiveConfig.get().home=item;
        screen.wake.run();
        ok&=workers.isEmpty(); // success must disarm the prior failure
        while(!workers.isEmpty())workers.remove().run();
        drain();
        App.removeCallbacks(screen.mR2);
        Util.tv=true;
        return ok;
    }
    static boolean wakeCatalog() {
        int n=0,pass=0;
        for(String mode:List.of("dns","readTimeout","route","connect","socket","http","ssl","io","format",
                "taskTimeout","empty","locked","plugin","local","stale","edited","pluginChanged","replaced",
                "loaded","cleared","selected","retained","pending","active","unbound","manual","mobile")){
            n++;
            if(restoredCatalog(mode,false))pass++;
            else System.err.println("CATALOG_WAKE_FAIL "+mode);
        }
        for(String mode:List.of("dns","named","readTimeout","route","connect","socket","http","second",
                "ssl","io","format","taskTimeout","empty","locked","plugin","local","edited","pluginChanged",
                "replaced","loaded","selected","retained","pending","active","manual")){
            n++;
            if(restoredCatalog(mode,true))pass++;
            else System.err.println("CATALOG_LATE_FAIL "+mode);
        }
        System.out.println("TV_CATALOG_WAKE "+pass+"/"+n+" JVM; foreground callback, initial feed and active ownership");
        return n==pass;
    }
    static boolean callbackLifetime(){
        int n=0,pass=0;
        for(String outcome:List.of("ok","error","rollback"))
            for(String state:List.of("live","finishing","destroyed","recreated")){
                var screen=new Screen();
                var model=screen.model=new LiveViewModel();
                var config=new Config();
                LiveConfig.get().restored=null;
                LiveConfig.get().home=new Live("station",ZoneId.of("UTC"));
                var callback=outcome.equals("rollback")?screen.getCallback(config):screen.getCallback();
                Notify.warnings=0;
                callback.start();
                App.post(()->{if(outcome.equals("ok"))callback.success();else callback.error("offline");});
                if(state.equals("finishing"))screen.finishing=true;
                if(state.equals("destroyed") || state.equals("recreated")){
                    if(state.equals("destroyed"))model.onCleared();
                    screen.onDestroy();
                }
                drain();
                boolean active=state.equals("live"), parse=active && outcome.equals("ok");
                boolean rollback=outcome.equals("rollback");
                boolean ok=workers.size()==(parse?1:0) && Notify.warnings==(active&&!parse?1:0)
                        && LiveConfig.get().restored==(rollback?config:null);
                if(App.timers.remove(screen.mR2))screen.mR2.run();
                if(!state.equals("finishing"))ok&=App.timers.contains(screen.mR2)==parse;
                while(!workers.isEmpty())workers.remove().run();
                drain();App.removeCallbacks(screen.mR2);
                n++;
                if(ok)pass++;
                else System.err.println("CATALOG_CONFIG_OWNER_FAIL "+outcome+" "+state);
            }
        System.out.println("TV_CATALOG_CONFIG_OWNER "+pass+"/"+n+" JVM; delayed initial load and replacement rollback");
        return pass==n;
    }
    static abstract class StatusScreen extends Parent {
        StatusScreen mBinding=this,mClock=this,mInput=this,fingmiPipe=this;
        Screen.Progress progress=new Screen.Progress();
        Runnable mR2=this::runTick, mR3=this::runTick;
        abstract Runnable tick();
        abstract void runTick();
        abstract void show();
        abstract void hide();
        StatusScreen stop(){return this;}
        void parkBackgroundPipe(){} void restoreParked(boolean owns){} boolean isBindingOwner(){return true;}
        void start(){} void saveHistory(boolean ignored){}
        void hideError(){} void hideCenter(){} void cancelLiveInput(){} void cancelSeek(){}
    }
""" + ticker("LiveStatus", activity, "mR2") + ticker("VideoStatus", video, "mR3") + """
    static boolean lifecycle(StatusScreen screen,String mode){
        Runnable tick=screen.tick();
        Runnable unrelated=()->{};
        App.timers.clear();App.post(unrelated,1000);
        Traffic.updates=0;
        boolean ok=true;
        if(mode.equals("beforeStart"))screen.lifecycle.state=Lifecycle.State.CREATED;
        if(!mode.equals("late"))screen.show();
        if(mode.equals("beforeStart"))ok=!App.timers.contains(tick);
        if(!mode.equals("late") && !mode.equals("beforeStart")){
            ok&=App.timers.remove(tick);
            tick.run();
            ok&=Traffic.updates==1 && App.timers.contains(tick);
        }
        if(mode.equals("active")){
            screen.hide();
            return ok && App.timers.equals(Set.of(unrelated));
        }
        if(!mode.equals("beforeStart")){
            screen.lifecycle.state=Lifecycle.State.CREATED;
            screen.onStop();
        }
        if(mode.equals("late"))screen.show();
        if(mode.equals("done"))screen.hide();
        int last=Traffic.updates;
        ok&=!App.timers.contains(tick);
        tick.run(); // an already-dequeued event must not restart the loop
        ok&=Traffic.updates==last && !App.timers.contains(tick);
        screen.onStart();
        screen.lifecycle.state=Lifecycle.State.STARTED;
        if(!mode.equals("done")){
            ok&=App.timers.remove(tick);
            tick.run();
            ok&=Traffic.updates==last+1 && App.timers.contains(tick);
            screen.hide();
        }
        ok&=!App.timers.contains(tick);
        tick.run();
        return ok && App.timers.equals(Set.of(unrelated));
    }
    static boolean traffic(){
        int pass=0,n=0;
        for(boolean background:List.of(true,false))for(String mode:List.of("buffering","beforeStart","late","done","active"))
            for(var screen:List.of(new LiveStatus(),new VideoStatus())){
                PlayerSetting.background=background;
                n++;
                if(lifecycle(screen,mode))pass++;
                else System.err.println("TV_TRAFFIC_FAIL "+screen.getClass().getSimpleName()+" "+mode+" background="+background);
            }
        App.timers.clear();
        System.out.println("TV_TRAFFIC_LIFETIME "+pass+"/"+n+" JVM; stopped and visible, no device");
        return n==pass;
    }
    static class HomeFlow {
        static class Util { static boolean tv=true; static boolean isLeanback(){return tv;} }
        static class Notify {
            static int warnings;
            static String getError(Throwable t){return t.getMessage();}
            static void show(String text){warnings++;}
        }
        static class TextUtils {static boolean isEmpty(String s){return s==null || s.isEmpty();}}
        static class Site {
            String key, name;
            Site(String key){this.key=this.name=key;}
""" + method(site, "getKey()") + method(site,"getName()") + method(site,"isEmpty()") + method(
    site,"equals(@Nullable Object obj)").replace("@Nullable ","") + """
        }
        static class VodConfig {
            static final VodConfig INSTANCE=new VodConfig();
            static VodConfig get(){return INSTANCE;}
            Site home;
            Site getHome(){return home==null?new Site(""):home;}
            Config profile=new Config();
            Config getSelectedConfig(){return profile;}
        }
        static class Constant {static long TIMEOUT_VOD=1;}
        static class Result {
            int code;
            Result(int code){this.code=code;}
            int getCode(){return code;}
            static Result empty(){return new Result(0);}
            static Result error(String message){return new Result(1);}
        }
        static class SiteApi {
            static String outcome;
            static Result homeContent(Site site){
                if (outcome.equals("error")) throw new IllegalStateException("fixture"){
                    public void printStackTrace(){}
                };
                return new Result(outcome.equals("rejected") ? 1 : 0);
            }
        }
        static class RefreshEvent {
            static int category;
            static void homeContentLoaded(Config profile,Site site,Result value){category++;}
        }
        static class Cache {
            static int writes;
            static Cache clear(){return new Cache();}
            void put(Result r){writes++;}
        }
        static class ViewModelSearchRunner {}
        static class SiteViewModel {
            enum TaskType {RESULT, ACTION}
""" + section("    private final MutableLiveData","    public LiveData",site_vm) + section(
    "    public void homeContent()", "    public void categoryContent",site_vm) + method(
    site_vm, "handleError(TaskType type, MutableLiveData<Result> liveData, Throwable error)") + """
        }
        static class HomeScreen {
            boolean isFinishing(){return false;}
            boolean isDestroyed(){return false;}
            SiteViewModel mViewModel;
            Result mResult;
            int drawn;
            void addVideo(Result r){drawn++;}
            void clearRecommendations(){}
""" + method(home,"getHome()") + method(home,"onResult(Result result)") + """
        }
        static boolean afterSwitch(String mode,String outcome,boolean refresh,boolean tv){
            Util.tv=tv;
            Site original=new Site("same");
            VodConfig.get().home=mode.equals("empty")?null:original;
            SiteViewModel vm=new SiteViewModel();HomeScreen screen=new HomeScreen();
            screen.mViewModel=vm;
            SiteApi.outcome=outcome;Notify.warnings=RefreshEvent.category=0;
            vm.result.observe=r->{
                if(tv)screen.onResult(r);
                if(mode.equals("during"))VodConfig.get().home=new Site("same");
            };
            if(refresh)vm.refreshHomeContent(original);
            else vm.homeContent();
            if(!mode.equals("worker"))workers.remove().run();
            boolean stale=List.of("worker","ui","other","cleared","profile").contains(mode);
            if(mode.equals("profile")) VodConfig.get().profile=new Config();
            else if(stale)VodConfig.get().home=mode.equals("cleared")?null:
                    new Site(mode.equals("other")?"different":"same");
            if(mode.equals("worker"))workers.remove().run();
            drain();
            boolean admitted=!tv || !stale,ok=outcome.equals("ok");
            int values=admitted && (!refresh || ok)?1:0;
            return vm.result.posted.size()==values && screen.drawn==(tv?values:0)
                && Notify.warnings==(admitted && outcome.equals("error")?1:0)
                && RefreshEvent.category==(refresh && admitted && ok && (!tv || !mode.equals("during"))?1:0);
        }
        static boolean replay(String selection,String outcome){
            Util.tv=true;Site original=new Site("same");
            VodConfig.get().home=original;
            SiteViewModel vm=new SiteViewModel();HomeScreen screen=new HomeScreen();
            screen.mViewModel=vm;SiteApi.outcome=outcome;
            vm.homeContent();workers.remove().run();drain();
            Result retained=vm.result.posted.get(0);
            if(selection.equals("profile")) VodConfig.get().profile=new Config();
            else if(!selection.equals("same"))VodConfig.get().home=new Site(selection.equals("other")?"new":"same");
            if(selection.equals("pending"))vm.homeContent();
            screen.onResult(retained);
            boolean valid=screen.drawn==(selection.equals("same")?1:0);
            vm.result.observe=screen::onResult;
            if(!selection.equals("pending"))vm.homeContent();
            SiteApi.outcome="ok";workers.remove().run();drain();
            return valid && screen.mResult==vm.result.posted.get(1);
        }
        static boolean exercise(){
            int n=0,passed=0;
            for(String outcome:List.of("ok","rejected","error")){
                for(String mode:List.of("same","ui","worker","other","cleared","during","empty","profile"))
                for(boolean refresh:List.of(false,true))for(boolean tv:List.of(false,true)){
                    if(refresh && mode.equals("empty"))continue;
                    n++;
                    if(afterSwitch(mode,outcome,refresh,tv))passed++;
                    else System.err.println("HOME_FAIL "+mode+" "+outcome+" refresh="+refresh+" tv="+tv);
                }
                for(String selection:List.of("same","same-key","other","pending","profile")){
                    n++;
                    if(replay(selection,outcome))passed++;
                    else System.err.println("HOME_REPLAY_FAIL "+selection+" "+outcome);
                }
            }
            System.out.println("TV_HOME_CONTENT "+passed+"/"+n+" JVM; site ownership, saved result and notification");
            return n==passed;
        }
    }
    public static void main(String[] args) {
        // A single healthy load still waits for UI delivery. Other task
        // families retain their original direct callback delivery.
        LiveViewModel vm = new LiveViewModel();
        Live item = new Live("new", ZoneId.of("Asia/Taipei"));
        vm.parse(item);
        workers.remove().run();
        if (!vm.live.posted.isEmpty()) throw new AssertionError("premature delivery");
        drain();
        if (!vm.live.posted.equals(List.of(item))) throw new AssertionError("missing live data");
        List<Integer> unrelated = new ArrayList<>();
        vm.execute(LiveViewModel.TaskType.EPG, () -> 7, unrelated::add, error -> {throw new AssertionError();});
        workers.remove().run();
        if (!unrelated.equals(List.of(7)) || !ui.isEmpty()) throw new AssertionError("EPG shifted");
        int total=0, pass=0;
        for (String old:List.of("old","error","blank"))
            for (String next:List.of("new","error","blank","clear"))
                for (String timing:List.of("workerLate","bothQueued","deliverFirst")) {
                    total++;
                    if (run(old,next,timing)) pass++;
                    else System.err.println("FAIL "+old+" -> "+next+" "+timing);
                }
        System.out.println("TV_CATALOG_DELIVERY "+pass+"/"+total+" JVM; task completion vs UI queue");
        int ok=0, n=0;
        for (String name:List.of("station", "", "none"))
            for (String mode:List.of("refresh","replace","error","blank")) {
                n++;
                if (retained(name,mode)) ok++;
                else System.err.println("RETAINED_FAIL ["+name+"] "+mode);
            }
        System.out.println("TV_CATALOG_REATTACH "+ok+"/"+n+" JVM; delivered replay vs pending selection");
        if (!HomeFlow.exercise() || !catalogOutcomes() || !wakeCatalog() || !callbackLifetime() || !traffic() || total!=pass || ok!=n) System.exit(1);
    }
}
"""

with tempfile.TemporaryDirectory() as temp:
    work = Path(temp)
    source = work / "Catalog.java"
    source.write_text(java, encoding="utf-8")
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-proc:none",
                    "-d", str(work), str(source)], check=True)
    subprocess.run(["java", "-cp", str(work), "Catalog"], check=True)
