# SPDX-License-Identifier: GPL-3.0-only
"""Real SpiderLoader and TV foreground retirement with no user code, devices or network."""
from pathlib import Path
import re
import subprocess
import tempfile


root = Path(__file__).resolve().parents[2]
main = root / "app/src/main/java/com/fongmi/android/tv"
loader = main / "api/loader"
base = (loader / "BaseLoader.java").read_text()
spider = (loader / "SpiderLoader.java").read_text()
task = (root / "catvod/src/main/java/com/github/catvod/utils/Task.java").read_text()
home = (root / "app/src/leanback/java/com/fongmi/android/tv/ui/activity/HomeActivity.java").read_text()
util = (main / "utils/Util.java").read_text()
config = (main / "api/config/VodConfig.java").read_text()
if "if (exiting) BaseLoader.get().destroy();" not in config or "VodConfig.get().destroy();" not in home:
    raise SystemExit("inspect retirement owner again")


def method(source, signature):
    matches = re.findall(r"(?ms)^    (?:private|public|protected) [^\n]*? " + re.escape(signature) + r" \{.*?^    \}", source)
    if len(matches) != 1:
        raise ValueError(signature)
    return matches[0]


# Preserve real Java cancellation, monitors, latches and the uncaught worker boundary.
# Only scheduling of retirement is controlled: a single worker is allowed to drain per command.
java = """
import java.util.*;
import java.util.concurrent.*;
import java.util.function.*;
import java.util.stream.Stream;

final class RetirementReplay {
    static class BuildConfig { static String FLAVOR="leanback"; }
    static class Util {
""" + method(util, "isLeanback()") + """
    }
    static int warnings;
    static class Log {
        static int w(String tag, String text){
            if ((tag+text).contains("DO_NOT_LOG")) throw new AssertionError("private exception leaked");
            warnings++;
            return 0;
        }
    }
    static class Task {
        static final Queue<Runnable> jobs=new ArrayDeque<>();
        static final Executor executor=jobs::add;
""" + method(task, "execute(Runnable task)") + """
        static Throwable drain() throws Exception {
            check(jobs.size()==1,"jobs");
            var worker=new Thread(jobs.remove());
            Throwable[] error={null};
            worker.setUncaughtExceptionHandler((thread,cause)->error[0]=cause);
            worker.start();worker.join(5000);
            if(worker.isAlive())throw new AssertionError("cleanup stalled");
            return error[0];
        }
    }
    static class Context {}
    static class SpiderLoadException extends RuntimeException {
        private static final long serialVersionUID=1L;
        SpiderLoadException(Throwable t){super(t);}
    }
    static class Spider {
        int closes, destroys;
        Throwable closeFailure, destroyFailure;
        void init(Context c,String ext)throws Exception{}
        void close(){closes++;fail(closeFailure);}
        void destroy(){destroys++;fail(destroyFailure);}
        void fail(Throwable v){
            if(v instanceof RuntimeException r)throw r;
            if(v instanceof Error e)throw e;
        }
    }
    static """ + spider[spider.index("abstract class SpiderLoader"):] + """
    static class JarLoader extends SpiderLoader {}
    static class NodeLoader extends SpiderLoader {}
    static class PyLoader extends SpiderLoader {PyLoader(PyLoader old){}}
    static class JsLoader extends SpiderLoader {JsLoader(JsLoader old){}}
    static """ + base[base.index("public class BaseLoader"):base.index("    private static boolean isJs(")] + """
""" + base[base.index("    public void clear()"):base.index("    public Spider getSpider(")] + """
        static class Loader {static final BaseLoader INSTANCE=new BaseLoader();}
    }
    static class Site {boolean isEmpty(){return false;}}
    static class ViewModel {int refreshes;void refreshHomeContent(Site s){refreshes++;}}
    static class ImgUtil {static void resetNetworkFailures(){}}
    static class OkHttp {static void refreshForegroundNetwork(boolean home){if(!home)throw new AssertionError();}}
    static class VodConfig {static VodConfig get(){throw new AssertionError();}void load(Object c){}}
    static class HomeActivity {
        final ViewModel mViewModel=new ViewModel();BooleanSupplier retryHomeConfig;
        Site getHome(){return new Site();} Object getCallback(){throw new AssertionError();}
""" + method(home,"canRecoverHome()") + method(home,"recoverHome()").replace("com.fongmi.android.tv.api.loader.BaseLoader.","BaseLoader.") + """
    }
    static int checked, failed;
    static void check(boolean ok,String label){
        checked++;
        if(!ok){failed++;System.err.println("TV_RETIRE_FAIL "+label);}
    }
    static Spider add(SpiderLoader owner,String name,Spider value){
        return owner.load(name,null,"",()->value);
    }
    static void scope(String label,Throwable close,Throwable destroy,boolean tv,boolean fatal) throws Exception {
        BuildConfig.FLAVOR=tv?"leanback":"mobile";
        warnings=0;
        var base=BaseLoader.get();
        var owner=base.jarLoader;
        var first=add(owner,"first",new Spider());
        var second=add(owner,"second",new Spider());
        var other=add(base.nodeLoader,"other",new Spider());
        first.closeFailure=close;first.destroyFailure=destroy;
        var h=new HomeActivity();
        h.recoverHome();
        check(h.mViewModel.refreshes==1 && first.closes==0 && owner!=base.jarLoader,label+"-asynchronous");
        var fresh=add(base.jarLoader,"first",new Spider());
        Throwable error=Task.drain();
        check(error==(!tv||fatal?close:null),label+"-uncaught-clear");
        check(first.closes==1 && second.closes==1 && other.closes==1 && first.destroys==0,label+"-clear-all");
        check(fresh.closes==0 && fresh.destroys==0,label+"-replacement");
        try{add(owner,"late",new Spider()); check(false,"reopened");}
        catch(CancellationException expected){check(true,"closed");}
        base.destroy();
        error=Task.drain();
        check(error==(!tv||fatal?destroy:null),label+"-uncaught-destroy");
        for(Spider s:List.of(first,second,other,fresh))check(s.closes==1 && s.destroys==1,label+"-destroy-all");
        check(warnings==(tv&&!fatal?(close==null?0:1)+(destroy==null?0:1):0),label+"-redacted");
    }
    static void mixed(boolean fatal) throws Exception {
        warnings=0;
        var base=BaseLoader.get();
        var primary=new IllegalStateException("DO_NOT_LOG");
        var other=fatal?new InternalError():new AssertionError("DO_NOT_LOG");
        add(base.nodeLoader,"first",new Spider()).closeFailure=primary;
        add(base.jarLoader,"second",new Spider()).closeFailure=other;
        new HomeActivity().recoverHome();
        check(Task.drain()==(fatal?primary:null),"aggregate-boundary");
        check(primary.getSuppressed().length==1 && primary.getSuppressed()[0]==other,"aggregate-identity");
        check(warnings==(fatal?0:1),"aggregate-warning");
        base.destroy();check(Task.drain()==null,"aggregate-exit");
    }
    static void delayed() throws Exception {
        BuildConfig.FLAVOR="leanback";
        var base=BaseLoader.get();
        var old=base.jarLoader;
        var entered=new CountDownLatch(1);var done=new CountDownLatch(1);
        var late=new Spider(){
            @Override void init(Context c,String ext)throws InterruptedException{
                entered.countDown();
                try{done.await();}catch(InterruptedException ignored){done.await();}
            }
        };
        var attempt=new FutureTask<>(()->add(old,"delayed",late));
        var thread=new Thread(attempt);thread.setDaemon(true);thread.start();
        if(!entered.await(5,TimeUnit.SECONDS))throw new AssertionError("init");
        try{
            new HomeActivity().recoverHome();
            check(Task.drain()==null,"clear-pending");
            base.destroy();check(Task.drain()==null,"destroy-pending");
            check(late.closes==0 && late.destroys==0,"pending-still-in-init");
        } finally {done.countDown();}
        try{attempt.get(5,TimeUnit.SECONDS);check(false,"stale-delivery");}
        catch(ExecutionException expected){check(expected.getCause() instanceof CancellationException,"late-load-retired");}
        check(late.closes==1 && late.destroys==1,"late-once");
    }
    public static void main(String[] args)throws Exception{
        scope("healthy",null,null,true,false);
        scope("plugin",new IllegalStateException("DO_NOT_LOG"),new IllegalArgumentException("DO_NOT_LOG"),true,false);
        scope("missing-api",new NoSuchMethodError("DO_NOT_LOG"),new AssertionError("DO_NOT_LOG"),true,false);
        scope("non-tv",new IllegalStateException(),new AssertionError(),false,false);
        scope("fatal",new InternalError(),new InternalError(),true,true);
        mixed(false);mixed(true);delayed();
        System.out.println("TV_LOADER_RETIRE "+(checked-failed)+"/"+checked+" JVM, synthetic plugins; Android NOT_RUN");
        if(failed!=0)System.exit(1);
    }
}
"""

with tempfile.TemporaryDirectory() as tmp:
    target = Path(tmp) / "RetirementReplay.java"
    target.write_text(java, encoding="utf-8")
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-source", "17", "-target", "17",
                    "-Xlint:all,-classfile,-options", "-Werror", "-proc:none", "-d", tmp, target], check=True)
    subprocess.run(["java", "-cp", tmp, "RetirementReplay"], check=True, timeout=30)
