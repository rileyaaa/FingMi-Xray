# SPDX-License-Identifier: GPL-3.0-only
"""Replay the TV detail handoff at a new Intent, a queued post and service reconnection.
Actual view-model, controller and Activity methods; local UI and task doubles only.
"""
from pathlib import Path
import re
import subprocess
import tempfile

src = Path(__file__).resolve().parents[2] / "app/src"
java = "java/com/fongmi/android/tv"
base = src / "main" / java
lean = src / "leanback" / java
model = (base / "model/VideoViewModel.java").read_text()
runner = (base / "model/ViewModelTaskRunner.java").read_text()
detail = (base / "playback/vod/VodDetailResult.java").read_text()
control = (base / "playback/vod/VodPlaybackController.java").read_text()
state = (base / "playback/vod/VodPlaybackState.java").read_text()
external = (base / "playback/ExternalPlayback.java").read_text()
player = (base / "ui/activity/PlaybackActivity.java").read_text()
activity = (lean / "ui/activity/VideoActivity.java").read_text()


def methods(source, *names):
    result = []
    for name in names:
        found = re.findall(r"(?ms)^    (?:public |private |protected |static )*[\w<>]+ "
                           + re.escape(name) + r"\([^\n]*?\) \{.*?^    \}", source)
        if not found:
            raise ValueError(name)
        result.extend(found)
    return "\n".join(result)


def project():
    return """
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.Consumer;

class DetailHandoff {
    static final Queue<Runnable> ui=new ArrayDeque<>(), workers=new ArrayDeque<>();
    static class App {
        static void post(Runnable task){ui.add(task);}
        static void drain(){while(!ui.isEmpty())ui.remove().run();}
    }
    static class MoreExecutors {static Executor directExecutor(){return Runnable::run;}}
    static class Util {static boolean tv=true;static boolean isLeanback(){return tv;}}
    static class Constant {static final int TIMEOUT_VOD=1;}
    record Done<T>(Consumer<T> ok,Consumer<Throwable> error){}
    interface ListenableFuture<T>{boolean cancel(boolean interrupt);}
    static class FluentFuture<T> implements ListenableFuture<T>{
        Callable<T> task;
        FluentFuture(Callable<T> task){this.task=task;}
        static <T> FluentFuture<T> from(FluentFuture<T> f){return f;}
        public boolean cancel(boolean ignore){return false;} // race the old worker to completion
        void addCallback(Done<T> d, Executor deliver){
            workers.add(()->{
                try{T result=task.call();deliver.execute(()->d.ok().accept(result));}
                catch(Exception e){deliver.execute(()->d.error().accept(e));}
            });
        }
    }
    static class Task {
        static <T> FluentFuture<T> submit(Callable<T> task,long ignored){return new FluentFuture<>(task);}
        static <T> Done<T> callback(Consumer<T> ok,Consumer<Throwable> error){return new Done<>(ok,error);}
    }
    static """ + runner[runner.index("final class ViewModelTaskRunner"):] + """
    interface Observer<T>{void onChanged(T value);}
    static class MutableLiveData<T>{
        T value,pending;
        boolean queued, initialized;
        Observer<T> observer;
        void setValue(T next){initialized=true;value=next;if(observer!=null)observer.onChanged(next);}
        void postValue(T next){
            pending=next;if(queued)return;queued=true;
            App.post(()->{T n=pending;pending=null;queued=false;setValue(n);});
        }
        void attach(Observer<T> o){observer=o;if(initialized)o.onChanged(value);}
    }
    static class TextUtils {
        static boolean equals(String a,String b){return Objects.equals(a,b);}
        static boolean isEmpty(String s){return s==null||s.isEmpty();}
    }
    static class Vod {String name="source";void setName(String title){name=title;}}
    record Result(Vod item,String message){
        static Result empty(){return new Result(null,"");}
        static Result error(String msg){return new Result(null,msg);}
        List<Vod> getList(){return item==null?List.of():List.of(item);}
        boolean hasMsg(){return !message.isEmpty();}
        String getMsg(){return message;}
        Vod getVod(){return item;}
    }
    static class Notify {static String getError(Throwable t){return t.getMessage();}}
    static class SiteApi {
        static final String PUSH="push";
        static Result next;
        static Result detailContent(String key,String id,boolean builtin){
            if(next==null)throw new IllegalStateException("synthetic failure"){
                @Override public void printStackTrace(){}
            };
            return next;
        }
    }
    static class Source {static boolean isBuiltin(String id){return false;}}
    static class Intent{
        Map<String,String> values=new HashMap<>();
        Intent(String id,String title,String extra){
            values.put("key","site");values.put("id",id);values.put(ExternalPlayback.TITLE,title);
            if(!extra.isEmpty())values.put(extra,"rev");
        }
        boolean hasExtra(String name){return values.containsKey(name);}
        String getStringExtra(String name){return values.get(name);}
    }
    static class ExternalPlayback {
        static final String TITLE="title";
""" + methods(external, "applyTitle") + """
    }
""" + detail[detail.index("public record VodDetailResult"):] + """
    static class VideoViewModel {
        final MutableLiveData<VodDetailResult> detail=new MutableLiveData<>();
        enum TaskType {DETAIL,PLAYBACK,PRELOAD}
        final ViewModelTaskRunner<TaskType> requestTasks=new ViewModelTaskRunner<>(TaskType.class);
        void stopSearch(){}
""" + methods(model, "detailContent", "cancelContent", "handleError") + """
    }
    static class State {
        String detailKey="",detailId="";
        void setBuiltin(boolean x){}
        boolean isBuiltin(){return false;}
        void reset(){detailKey=detailId="";}
""" + methods(state,"isDetailRequested","setDetailRequest") + """
    }
    static class VodController {
        final Screen host;
        final VideoViewModel dataSource;
        final State state=new State();
        final VodController preloader=this;
        final String SEARCH_PREFIX="search://";
        VodController(Screen screen,VideoViewModel vm){host=screen;dataSource=vm;}
        String resolveVodId(){return host.getVodId();}
        void clear(){}
        void clearSkipState(){}
        void detailLoaded(Vod item){host.rendered.add(item.name);}
        void detailEmpty(boolean finish){host.rendered.add(finish?"failed":"empty");}
""" + methods(control, "onDetailResult","reset","checkId","requestDetail") + """
    }
    static class Parent {protected void onNewIntent(Intent intent){}}
    static class Screen extends Parent {
        final VideoViewModel vm=new VideoViewModel();
        final VodController mVod=new VodController(this,vm);
        final Screen mInput=this;
        final List<String> rendered=new ArrayList<>();
        boolean externalPlaybackCompleted,ready;
        Intent intent=new Intent("A","first","");
        Intent getIntent(){return intent;}
        void setIntent(Intent next){intent=next;}
        boolean canDispatch(){return ready;}
        void cancelSeek(){}
        void saveHistory(boolean flag){}
        void renderFallbackName(String s){}
        void updateNavigationKey(){}
        void showDetailMessage(String msg){}
        ServiceReadyObserver<VodDetailResult> observer;
        void bind(){observer=new ServiceReadyObserver<>(this::onDetailObserved);vm.detail.attach(observer);}
        void resume(){ready=true;observer.dispatch();}
""" + methods(activity,"onNewIntent","onDetailObserved","getKey","getId","getName",
              "getVodKey","getVodId","isSameVideo","checkId") + """
""" + player[player.index("    private final class ServiceReadyObserver"):].rsplit("\n}",1)[0] + """
    }
    static boolean replay(String outcome,String timing,String select){
        Screen tv=new Screen();
        tv.bind();tv.checkId();
        Vod old=new Vod();
        SiteApi.next=switch(outcome){
            case "success"->new Result(old,"");
            case "error"->null;
            default->Result.empty();
        };
        if(!timing.equals("worker"))workers.remove().run();
        if(timing.equals("deferred")||timing.equals("reattach"))App.drain();
        if(select.equals("aba"))tv.onNewIntent(new Intent("B","middle",""));
        tv.onNewIntent(new Intent(select.equals("different")?"C":"A","second",select));
        if(timing.equals("worker"))workers.remove().run();
        if(select.equals("aba"))workers.remove().run();
        if(timing.equals("reattach"))tv.bind();
        tv.resume();App.drain();
        boolean ignored=tv.rendered.isEmpty() && old.name.equals("source");
        SiteApi.next=new Result(new Vod(),"");
        workers.remove().run();
        boolean queued=tv.rendered.isEmpty();
        App.drain();
        return ignored && queued && workers.isEmpty() && tv.rendered.equals(List.of("second"));
    }
    static boolean healthy(String result,boolean immediate){
        Screen tv=new Screen();
        tv.bind();tv.checkId();
        if(immediate)tv.resume();
        SiteApi.next=switch(result){case "failed"->null;case "empty"->Result.empty();default->new Result(new Vod(),"");};
        workers.remove().run();App.drain();tv.resume();
        tv.onNewIntent(new Intent("A","ignored",""));
        return workers.isEmpty() && tv.rendered.equals(List.of(result));
    }
    public static void main(String[] args) {
        int total=0,ok=0;
        for(String result:List.of("success","empty","error"))
            for(String timing:List.of("worker","queued","deferred","reattach"))
                for(String select:List.of("history","playId","aba","different")){
                    total++;
                    if(replay(result,timing,select))ok++;
                    else System.err.println("STALE_DETAIL "+result+" "+timing+" "+select);
                }
        for(String source:List.of("id","key")){
            var tv=new Screen();
            var stale=new Vod();
            tv.onDetailObserved(new VodDetailResult(source.equals("key")?"other":"site",
                    source.equals("id")?"older":"A",new Result(stale,"")));
            total++;
            if(tv.rendered.isEmpty() && stale.name.equals("source"))ok++;
        }
        for(boolean tv:List.of(true,false))for(boolean now:List.of(true,false))
            for(String result:List.of("first","empty","failed")){
                Util.tv=tv;total++;
                if(healthy(result,now))ok++;
                else System.err.println("HEALTHY_DETAIL "+tv+" "+now+" "+result);
            }
        System.out.println("TV_VOD_DETAIL_OWNER "+ok+"/"+total+" JVM; Intent, worker, service and retained data");
        if(ok!=total)System.exit(1);
    }
}
"""


with tempfile.TemporaryDirectory() as tmp:
    out = Path(tmp)
    path = out / "DetailHandoff.java"
    path.write_text(project())
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-proc:none", "-d", out, path], check=True)
    subprocess.run(["java", "-cp", out, "DetailHandoff"], check=True)
