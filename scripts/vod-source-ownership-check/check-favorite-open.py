# SPDX-License-Identifier: GPL-3.0-only
"""Run Leanback favorite selection with an in-memory catalog and controlled completion queue."""
import argparse
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
options = parser.parse_args()
root = options.root / "app/src"
activity = (root / "leanback/java/com/fongmi/android/tv/ui/activity/KeepActivity.java").read_text()
config = (root / "main/java/com/fongmi/android/tv/api/config/BaseConfig.java").read_text()


def methods(source, names, optional=False):
    out = []
    for name in names:
        found = re.findall(r"(?ms)^    (?:private|protected|public) [^\n]*?\b"
                           + name + r"\([^{};]*\) \{.*?^    \}", source)
        if not found and optional:
            continue
        if len(found) != 1:
            raise ValueError((name, len(found)))
        out.extend(found)
    return "\n".join(out)


def pending_model():
    found = re.search(r"(?ms)^    private static final class PendingFavorite \{.*?^    \}", activity)
    field = re.search(r"(?m)^    private (?:static )?PendingFavorite [ms]PendingFavorite;$", activity)
    return "\n".join(x.group() for x in (found, field) if x is not None)


PROBE = """
import java.lang.ref.WeakReference;
import java.util.*;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.BooleanSupplier;

final class FavoriteOpen {
    static final List<String> events=new ArrayList<>();
    static class Base {
        boolean finishing,destroyed;
        void onStop(){}
        boolean isFinishing(){return finishing;}
        boolean isDestroyed(){return destroyed;}
        Base getActivity(){return this;}
    }
    static class Callback {
        public void success(){}
        public void error(String s){}
    }
    static class Notify {static void show(String s){events.add("error:"+s);} }
    static class App {
        static final Deque<Runnable> queue=new ArrayDeque<>();
        static void post(Runnable r){queue.addLast(r);}
        static void drain(){while(!queue.isEmpty())queue.removeFirst().run();}
    }
    record Attempt(int id, Object stamp, Config selected, Callback callback) {}
    record Config(int id) {
        int getId(){return id;}
        void update(){}
        String getNotice(){return "done";}
        static Config find(int id){return id>0?new Config(id):null;}
    }
    record Keep(int cid,String key) {
        int getCid(){return cid;}
        String getSiteKey(){return "catalog-"+cid;}
        String getVodId(){return key;}
        String getVodName(){return key;}
        String getVodPic(){return "";}
        Keep delete(){return this;}
    }
    static class VideoActivity {
        static void start(Base host,String site,String id,String title,String art) {
            events.add("video:"+site+"/"+id);
        }
    }
    static class CollectActivity {
        static void start(Base host,String title){events.add("collect:"+title);}
    }
    static class KeepAdapter {
        void remove(Keep item,Runnable done){done.run();}
        int getItemCount(){return 1;}
        void setDelete(boolean active){}
    }
    static class VodConfig {
        static final VodConfig SOURCE=new VodConfig();
        static VodConfig get(){return SOURCE;}
        final AtomicInteger taskId=new AtomicInteger();
        final Object loadLock=new Object();
        final List<Attempt> submitted=new ArrayList<>();
        int completedLoadId;
        Object loadSelection=new Object(),completedSelection;
        Runnable afterSubmit;
        Config config;
        boolean ready;
        boolean isLoaded(){return ready;}
        static int getCid(){return SOURCE.config.id();}
        static void load(Config selected,Callback callback){loadTracked(selected,callback);}
        static BooleanSupplier loadTracked(Config selected,Callback callback){
            var s=SOURCE;
            s.selectBeforeQueue(selected);
            int id=s.taskId.incrementAndGet();
            Object stamp=s.loadSelection;
            s.submitted.add(new Attempt(id,stamp,selected,callback));
            Runnable concurrent=s.afterSubmit;
            s.afterSubmit=null;
            if(concurrent!=null)concurrent.run();
            return ()->s.taskId.get()==id&&s.loadSelection==stamp;
        }
        void selectBeforeQueue(Config selected){
            ready=false;
            [INVALIDATE]
            config=selected;
        }
        void reset(){
            taskId.set(0);completedLoadId=0;completedSelection=null;loadSelection=new Object();afterSubmit=null;
            submitted.clear();config=new Config(1);ready=true;
            events.clear();App.queue.clear();
        }
        void finish(int n){
            var job=submitted.get(n);
            if(taskId.get()!=job.id())return;
            ready=true;
            completeLoad(job.id(),[STAMP]job.selected(),job.callback(),()->{});
        }
        void fail(int n){
            var job=submitted.get(n);
            App.post(()->{if(taskId.get()==job.id())job.callback().error("failed");});
        }
        void cancel(){taskId.incrementAndGet();}
        [BASE_CONFIG]
    }
    static class KeepActivity extends Base {
        final KeepAdapter mAdapter=new KeepAdapter();
        [PENDING]
        [SCREEN]
    }
    static final VodConfig cfg=VodConfig.get();
    static final Keep a=new Keep(1,"A"), b=new Keep(2,"B"), c=new Keep(2,"C"), d=new Keep(3,"D"), no=new Keep(0,"missing");
    static KeepActivity screen(){cfg.reset();[RESET]return new KeepActivity();}
    static int passed,total;
    static boolean opened(String... list){return events.equals(List.of(list));}
    static void check(String name,boolean good){total++;if(good)passed++;System.out.println((good?"PASS ":"FAIL ")+name);}
    public static void main(String[] args){
        KeepActivity s=screen();s.onItemClick(b);s.onItemClick(c);
        check("same pending catalog waits without launching or refetching",opened()&&cfg.submitted.size()==1);
        cfg.finish(0);App.drain();
        check("only the latest favorite launches after the catalog is ready",opened("video:catalog-2/C"));

        s=screen();s.onItemClick(b);s.onItemClick(d);cfg.finish(0);cfg.finish(1);App.drain();
        check("different catalog still supersedes the old task",opened("video:catalog-3/D")&&cfg.submitted.size()==2);

        s=screen();s.onItemClick(b);s.onItemClick(a);cfg.finish(0);cfg.finish(1);App.drain();
        check("choosing the original catalog retires a pending switch",opened("video:catalog-1/A"));

        s=screen();s.onItemClick(b);s.onStop();cfg.finish(0);App.drain();
        check("late success after leaving favorites does not open a video",opened());
        s.onItemClick(c);
        check("return and choose from the now-ready catalog",opened("video:catalog-2/C")&&cfg.submitted.size()==1);

        s=screen();s.onItemClick(b);s.onStop();s.onItemClick(c);cfg.finish(0);App.drain();
        check("explicitly choosing again while loading works after return",opened("video:catalog-2/C")&&cfg.submitted.size()==1);

        s=screen();s.onItemClick(b);s.finishing=true;cfg.finish(0);App.drain();
        check("back before onStop still suppresses a late callback",opened());

        s=screen();s.onItemClick(b);s.onItemDelete(b);cfg.finish(0);App.drain();
        check("deleting the pending favorite does not play it",opened());

        s=screen();s.onItemClick(b);s.onLongClick();cfg.finish(0);App.drain();
        check("edit mode retires only the navigation intent",opened()&&cfg.ready);

        s=screen();s.onItemClick(b);s.onItemClick(no);cfg.finish(0);App.drain();
        check("missing-catalog search supersedes older pending playback",opened("collect:missing"));

        s=screen();s.onItemClick(b);cfg.cancel();s.onItemClick(c);
        check("canceled selected catalog retries instead of opening prematurely",opened()&&cfg.submitted.size()==2);

        s=screen();s.onItemClick(b);s.onStop();cfg.fail(0);App.drain();
        check("error belonging to a left screen is quiet",opened());

        s=screen();s.onItemClick(b);cfg.fail(0);App.drain();
        check("current failure is shown",opened("error:failed"));
        events.clear();s.onItemClick(c);
        check("after failure matching selected ID is not equivalent to ready",opened()&&cfg.submitted.size()==2);

        s=screen();s.onItemClick(b);cfg.config=new Config(4);cfg.finish(0);App.drain();
        check("the same request may finish through an existing catalog redirect",opened("video:catalog-2/B"));

        var child=new Keep(4,"child-favorite");
        s=screen();s.onItemClick(b);cfg.config=new Config(4);s.onItemClick(child);
        check("selected child ID is not ready while its parent load continues",opened()&&cfg.submitted.size()==1);
        cfg.finish(0);App.drain();
        check("parent task completion opens the latest child favorite",opened("video:catalog-4/child-favorite"));

        s=screen();s.onItemClick(b);cfg.config=new Config(4);s.onItemClick(c);
        check("reselecting a parent favorite during redirect does not refetch",opened()&&cfg.submitted.size()==1);
        cfg.finish(0);App.drain();
        check("redirect can still open the latest parent favorite",opened("video:catalog-2/C"));

        s=screen();s.onItemClick(b);cfg.config=new Config(4);cfg.fail(0);App.drain();
        events.clear();s.onItemClick(child);
        check("a failed child catalog must be reloaded before playback",opened()&&cfg.submitted.size()==2);

        s=screen();s.onItemClick(b);s.onStop();
        KeepActivity replacement=new KeepActivity();
        replacement.onItemClick(c);
        check("new Favorites screen safely joins the outstanding catalog",opened()&&cfg.submitted.size()==1);
        s.onStop();
        cfg.finish(0);App.drain();
        check("late old-screen stop cannot revoke the replacement's selection",opened("video:catalog-2/C"));

        s=screen();s.onItemClick(b);cfg.config=new Config(4);cfg.cancel();s.onItemClick(child);
        check("canceled parent after redirect may not open its unfinished child",opened()&&cfg.submitted.size()==2);

        s=screen();
        cfg.afterSubmit=()->VodConfig.load(new Config(3),new Callback(){});
        s.onItemClick(b);
        s.onItemClick(c);
        check("a concurrent catalog submission cannot lend its ticket to the old favorite",opened()&&cfg.submitted.size()==3);
        if(cfg.submitted.size()==3)cfg.finish(2);
        App.drain();
        check("fresh click after replacement owns the eventual navigation",opened("video:catalog-2/C"));

        s=screen();VodConfig.load(new Config(4),new Callback(){});
        s.onItemClick(child);
        check("an externally selected but unready catalog must wait",opened()&&cfg.submitted.size()==2);

        s=screen();s.onItemClick(b);cfg.finish(0);App.drain();events.clear();
        cfg.selectBeforeQueue(new Config(4));s.onItemClick(child);
        check("new selection before worker submission cannot reuse previous readiness",opened()&&cfg.submitted.size()==2);

        s=screen();cfg.ready=false;s.onItemClick(a);
        check("first selected catalog with no loaded sites is not ready",opened()&&cfg.submitted.size()==1);

        s=screen();s.onItemClick(b);VodConfig.load(new Config(2),new Callback(){});
        cfg.finish(1);App.drain();s.onItemClick(c);
        check("catalog successfully loaded by another task does not refetch",opened("video:catalog-2/C")&&cfg.submitted.size()==2);

        s=screen();s.onItemClick(a);
        check("already loaded catalog opens directly",opened("video:catalog-1/A")&&cfg.submitted.isEmpty());
        System.out.printf("TV favorite open ownership: %d/%d JVM; controlled catalog queue, no Android%n",passed,total);
        if(passed!=total)System.exit(1);
    }
}
"""
PROBE = PROBE.replace("[BASE_CONFIG]", methods(config, (r"currentLoad(?=\(Config )", "completeLoad")) +
                      "\n" + methods(config, (r"currentLoad(?=\(\))","hasCompletedAsyncLoad","invalidateLoadSelection","markLoadCompleted"), optional=True))
stamped = "void invalidateLoadSelection(" in config
PROBE = PROBE.replace("[INVALIDATE]", "invalidateLoadSelection();" if stamped else "")
PROBE = PROBE.replace("[STAMP]", "job.stamp()," if stamped else "")
PROBE = PROBE.replace("[PENDING]", pending_model())
PROBE = PROBE.replace("[RESET]", "KeepActivity.sPendingFavorite=null;" if "static PendingFavorite sPendingFavorite;" in activity else "")
PROBE = PROBE.replace("[SCREEN]", methods(activity, ("loadConfig", "onItemClick", "onItemDelete", "onLongClick")) +
                      "\n" + methods(activity, ("onStop", "openFavorite","discardFavoriteIntent"), optional=True))

# Run the real scheduler/receipt method bodies too. No actual resolver, server or executor is invoked.
SCHEDULER = """
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.BooleanSupplier;

final class FavoriteLoadTicket {
    record Config(int id) {void update() {} String getNotice(){return "";}}
    static class Callback {public void start(){} public void success(){}}
    static class Notify {static void show(String msg){}}
    static class App {
        static final Deque<Runnable> main=new ArrayDeque<>();
        static void post(Runnable r){main.add(r);}
        static void drain(){while(!main.isEmpty())main.removeFirst().run();}
    }
    static class Job extends FutureTask<Void>{
        Job(Runnable r){super(r,null);}
    }
    static class Task {
        static final Deque<Job> worker=new ArrayDeque<>();
        static Job submit(Runnable r){var job=new Job(r);worker.add(job);return job;}
        static void next(){worker.removeFirst().run();}
    }
    interface NoticeLoad {}
    static class Server {
        static Server get(){return new Server();}
        void start(){}
    }
    static class Actual {
        final AtomicInteger taskId=new AtomicInteger();
        final Object loadLock=new Object();
        Future<?> future;
        Config config;
        int completedLoadId;
        Object loadSelection=new Object(),completedSelection;
        boolean loaded=true;
        boolean isLoaded(){return loaded;}
        Config read;
        Runnable duringSync;
        Config defaultConfig(){return new Config(0);}
        String getTag(){return "fixture";}
        void load(Config source){
            read=source;
            loaded=true;
            if(duringSync!=null)duringSync.run();
        }
        void cancelLoad(){}
        NoticeLoad noticeLoad(){return new NoticeLoad(){};}
        void loadConfig(int id,[STAMP_DEF]Config selected,Callback callback,NoticeLoad ignored,Runnable notice){
            if(id!=taskId.get())return;
            read=selected;
            completeLoad(id,[STAMP_PARAM]selected,callback,null);
        }
        [METHODS]
    }
    static int done, failed;
    static void check(String note,boolean ok){done++;if(!ok)failed++;System.out.println((ok?"PASS ":"FAIL ")+note);}
    public static void main(String[] args){
        var x=new Actual();
        var one=new Config(1); var two=new Config(2);
        x.config=one;
        check("before first submission no unfinished job",x.hasCompletedAsyncLoad());
        BooleanSupplier a=x.loadOwned(one,new Callback(){
            @Override public void start(){x.config=two;x.loadWithNetworkNotice(new Callback(){},null);}
        });
        check("actual submit returns its own token after another task intervenes",!a.getAsBoolean()&&!x.hasCompletedAsyncLoad());
        Task.next(); Task.next();
        check("newer worker read its own source and readiness waits for UI success",x.read==two&&!x.hasCompletedAsyncLoad());
        App.drain();
        check("completed UI delivery identifies the newest successful task",x.hasCompletedAsyncLoad());
        [STAMP_CHECK]
        [SYNC_CHECK]
        int before=x.taskId.get();
        BooleanSupplier rejected=x.loadOwned(one,new Callback(){});
        check("already replaced selection doesn't submit a stale owned load",!rejected.getAsBoolean()&&x.taskId.get()==before&&Task.worker.isEmpty());
        x.config=one;
        BooleanSupplier own=x.loadOwned(one,new Callback(){});
        x.config=two;
        Task.next(); App.drain();
        check("owned worker receives submitted catalog not later selection",own.getAsBoolean()&&x.read==one);
        x.config=one;
        x.loadWithNetworkNotice(new Callback(){},null);
        x.config=two;
        Task.next(); App.drain();
        check("legacy load still reads current configuration at worker start",x.read==two);
        System.out.printf("TV catalog exact submission/receipt: %d/%d JVM%n",done-failed,done);
        if(failed>0)System.exit(1);
    }
}
"""
SCHEDULER = SCHEDULER.replace("[METHODS]", methods(config,
    ("loadOwned","submitLoad","loadWithNetworkNotice","hasCompletedAsyncLoad","completeLoad","invalidateLoadSelection","markLoadCompleted","ensureLoaded"), optional=True))
SCHEDULER = SCHEDULER.replace("[STAMP_DEF]", "Object selection," if stamped else "")
SCHEDULER = SCHEDULER.replace("[STAMP_PARAM]", "selection," if stamped else "").replace("[STAMP_CHECK]",
    'x.invalidateLoadSelection();check("old success cannot lend readiness to a not-yet-submitted selection",!x.hasCompletedAsyncLoad());'
    if stamped else "")
SCHEDULER = SCHEDULER.replace("[SYNC_CHECK]", """
        var sync=new Actual();
        sync.config=one;
        sync.loaded=false;
        sync.loadOwned(one,new Callback(){});
        Task.next();App.drain();
        sync.invalidateLoadSelection();
        sync.ensureLoaded();
        check("genuine synchronous recovery makes the selected source ready",sync.read==one&&sync.hasCompletedAsyncLoad());
        sync.invalidateLoadSelection();
        sync.loaded=false;
        sync.duringSync=sync::invalidateLoadSelection;
        sync.ensureLoaded();
        check("synchronous work finishing after a selection change cannot mark it ready",!sync.hasCompletedAsyncLoad());
        sync.duringSync=null;
        sync.loaded=false;
        sync.loadOwned(one,new Callback(){});
        sync.ensureLoaded();
        check("synchronous fallback cannot claim the still queued async operation",!sync.hasCompletedAsyncLoad());
        Task.next(); App.drain();
    """ if "void markLoadCompleted(" in config else "")

with TemporaryDirectory(prefix="favorite-open-") as d:
    source = Path(d, "FavoriteOpen.java")
    source.write_text(PROBE)
    result = subprocess.run(["java", "-Dfile.encoding=UTF-8", str(source)], check=False)
    if result.returncode or "BooleanSupplier loadOwned(" not in config:
        raise SystemExit(result.returncode)
    scheduler = Path(d, "FavoriteLoadTicket.java")
    scheduler.write_text(SCHEDULER)
    raise SystemExit(subprocess.run(["java", "-Dfile.encoding=UTF-8", str(scheduler)], check=False).returncode)
