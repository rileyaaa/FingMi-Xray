# SPDX-License-Identifier: GPL-3.0-only
"""Run the real VOD state and fallback policy with inert search results on a JVM."""
from pathlib import Path
import re
import subprocess
import tempfile

base = Path(__file__).resolve().parents[2] / "app/src/main/java/com/fongmi/android/tv/playback/vod"
state = (base / "VodPlaybackState.java").read_text()
control = (base / "VodPlaybackController.java").read_text()
policy = (base / "VodFallbackPolicy.java").read_text()

main = base.parent.parent
lean = main.parents[5] / "leanback/java/com/fongmi/android/tv"
player = (main / "ui/activity/PlaybackActivity.java").read_text()
site = (main / "model/SiteViewModel.java").read_text()
video = (main / "model/VideoViewModel.java").read_text()
runner = (main / "model/ViewModelSearchRunner.java").read_text()
activity = (lean / "ui/activity/VideoActivity.java").read_text()
adapter = (lean / "ui/adapter/QuickAdapter.java").read_text()


def area(source, start, end):
    return source[source.index(start):source.index(end, source.index(start))]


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
import java.util.function.*;

class FallbackIdentity {
    @interface Nullable {}
    static class C {static final long TIME_UNSET=-1;}
    static class MediaMetadata {}
    record History(String getEpisodeUrl) {}
    record Episode(String name) {}
    record Flag(List<Episode> getEpisodes) {
        boolean isSelected(){return false;}
        int getPosition(){return 0;}
    }
    static class Source {static boolean isBuiltin(String id){return false;}}
    static class SourceUrl {static boolean isResolved(String id){return id.equals("resolved");}}
    record VodPlayRequest(String site,Episode episode,int quality) {
        static VodPlayRequest create(String key,Flag f,Episode e,boolean builtin,int quality,long start){
            return new VodPlayRequest(key,e,quality);
        }
        boolean matches(String key,Flag flag,Episode episode){return false;}
    }
    record Result(List<Vod> getList){
        static Result list(List<Vod> rows){return new Result(rows);}
        static Result empty(){return new Result(List.of());}
    }
    record Vod(String getSiteKey,String getId,String getName) {}
    record Site(String key,boolean isQuickSearch) {
        boolean isChangeable(){return true;}
        boolean isSearchable(){return true;}
    }
    static class VodConfig {
        static VodConfig get(){return new VodConfig();}
        static List<Site> providers=List.of();
        List<Site> getSites(){return providers;}
    }
    static class Util {
        static boolean tv;
        static boolean isLeanback(){return tv;}
    }
    static final Queue<Runnable> workers=new ArrayDeque<>(),ui=new ArrayDeque<>();
    static class App {static void post(Runnable r){ui.add(r);}}
    static void drain(){while(!ui.isEmpty())ui.remove().run();}
    static class MoreExecutors {static Executor directExecutor(){return Runnable::run;}}
    static class Constant {static final int TIMEOUT_SEARCH=1;}
    static class SiteApi {
        static final String PUSH="push";
        static Result searchContent(Site site,String keyword,boolean quick,String page){
            return Result.list(List.of(new Vod(site.key(),"7",keyword)));
        }
    }
    static class ListenableFuture<T> extends FutureTask<T>{
        ListenableFuture(Callable<T> task){super(task);}
        @Override public boolean cancel(boolean interrupt){return false;} // finish even if stopped
    }
    static class Task {
        static <T> ListenableFuture<T> submitLarge(Callable<T> task,long timeout){return new ListenableFuture<>(task);}
        static <T> Consumer<T> callback(Consumer<T> ok){return ok;}
    }
    static class Futures {
        static <T> void addCallback(ListenableFuture<T> f,Consumer<T> ok,Executor delivery){
            workers.add(()->{
                f.run();
                try{T v=f.get();delivery.execute(()->ok.accept(v));}
                catch(Exception e){throw new AssertionError(e);}
            });
        }
    }
    static class ViewModelTaskRunner<T>{
        ViewModelTaskRunner(Class<T> type,Executor... exec){}
    }
    static class VodDetailResult{}
    static class PlaybackResult<T>{}
    interface Observer<T>{void onChanged(T next);}
    static class MutableLiveData<T>{
        T value,pending;
        boolean queued,initialized;
        Observer<T> observer;
        void postValue(T next){
            pending=next;if(queued)return;queued=true;
            App.post(()->{T n=pending;queued=false;pending=null;setValue(n);});
        }
        void setValue(T next){initialized=true;value=next;if(observer!=null)observer.onChanged(next);}
        void attach(Observer<T> listener){observer=listener;if(initialized)observer.onChanged(value);}
    }
    static """ + runner[runner.index("final class ViewModelSearchRunner"):] + """
    static class SiteViewModel {
""" + area(site,"    private final MutableLiveData","    public LiveData") + area(
    site,"    public void searchContent(List","    private void execute") + methods(site,"stopSearch") + """
""" + site[site.index("    private record SearchTask"):].rsplit("\n}",1)[0] + """
        void observe(Observer<Result> observer){search.attach(observer);}
    }
    static class VodDataSource extends SiteViewModel {
        enum TaskType {DETAIL,PLAYBACK,PRELOAD}
""" + area(video,"    private final MutableLiveData","    public LiveData").replace(
    "public VideoViewModel()", "public VodDataSource()") + """
    }
    static class View {static final int GONE=8,VISIBLE=0;}
    static class AdapterBase {
        public int getItemCount(){return 0;}
        void notifyDataSetChanged(){}
        void notifyItemRangeInserted(int index,int count){}
        void notifyItemRangeRemoved(int index,int count){}
        void notifyItemRemoved(int index){}
    }
    static class QuickAdapter extends AdapterBase {
        final List<Vod> mItems=new ArrayList<>();
""" + area(adapter,"    public void addAll","    @NonNull") + """
    }
    static class Root {protected void onResume(){}}
    static class ImgUtil {static void resetNetworkFailures(){}}
    static class OkHttp {static void refreshForegroundNetwork(boolean cancel){}}
    static class WarmResume {enum Surface {VIDEO}}
    static class TvNetworkRecovery {
        static void resumed(Root root,WarmResume.Surface surface,BooleanSupplier current,Runnable callback){
            if(current.getAsBoolean())callback.run();
        }
    }
    static class VodPlaybackHost extends Root {
        boolean playing;
        int metadata;
        boolean isBindingOwner(){return active;}
        boolean hasActivePlaybackSession(){return playing;}
        boolean hasPlaybackSession(){return playing;}
        boolean retrySamePlaybackAfterWake(){throw new AssertionError("site is changeable");}
        void stopPlaybackForRefresh(){}
        void renderPlaybackMetadata(MediaMetadata m){metadata++;}
        void onPlaybackRequested(){}
""" + methods(activity,"onResume").replace("com.github.catvod.net.OkHttp.", "OkHttp.") + """
        Vod current;
        final QuickAdapter mQuickAdapter=new QuickAdapter();
        final VodPlaybackHost mBinding=this,quick=this,part=this;
        final List<Vod> rendered=mQuickAdapter.mItems;
        VodPlaybackController mVod;
        int switches;
        void prepareSource(Vod item){switches++;current=item;}
""" + area(activity, "    public void onItemClick(Vod item)", "\n    }") + """
    }
        int visibility=View.GONE;
        boolean active=true;
        boolean canDispatch(){return active;}
        void setVisibility(int v){visibility=v;}
        void setTag(String tag){}
        ServiceReadyObserver<Result> listener;
        void attach(SiteViewModel model){
            listener=new ServiceReadyObserver<>(this::onSearchObserved);
            model.observe(listener);
        }
        void resume(){active=true;listener.dispatch();}
        String getVodKey(){return current.getSiteKey();}
        String getVodId(){return current.getId();}
        String getVodName(){return current.getName();}
        boolean isSiteChangeable(){return true;}
        void onSearchResult(){}
""" + methods(activity,"onSearchStarted","renderSources","onSearchObserved") + """
""" + player[player.index("    private final class ServiceReadyObserver"):].rsplit("\n}",1)[0] + """
        void showSwitchSource(Vod item){}
        void showSwitchLine(Flag flag){}
    }
    static class VodPlaybackController {
        final VodPlaybackHost host;
        final VodPlaybackState state;
        final VodPlaybackController preloader=this;
        VodFallbackPolicy fallbackPolicy;
        VodPlaybackController(VodPlaybackHost host,VodPlaybackState state){
            this.host=host;this.state=state;
        }
        void selectFlag(Flag flag){}
        final VodPlaybackController historyPolicy=this,dataSource=this;
        final List<VodPlayRequest> requests=new ArrayList<>();
        Object activeSkip;
        boolean manualEndingTriggered;
        int savedRequests;
        void clear(){state.clearPreload();}
        void saveCurrentHistory(){}
        void update(Result result){}
        void updateEpisode(History history,Flag flag,Episode episode){}
        void publishPlaybackMetadata(Episode episode){}
        void detailContent(String key,String id,boolean builtin){}
        void requestSavedEpisode(History history){savedRequests++;}
        void playerContent(VodPlayRequest request){requests.add(request);}
        void restorePlaybackSelection(VodPlayRequest previous){}
""" + methods(control,"requestDetail","refresh","reloadPlayback","requestSelectedEpisode","requestPlayer",
              "clearSkipState","onPlaybackServiceReady","idleWithoutErrorFallback","isResolvedPlayback") + """
""" + methods(control,"onSearchResult","selectSource","fallbackSource","switchSource","manualSwitchSource") + """
""" + methods(control,"selectQuickSource") + """
    }

    static """ + state[state.index("public class VodPlaybackState"):] + """
    static """ + policy[policy.index("class VodFallbackPolicy"):] + """

    static int ok,total;
    static void check(boolean condition,String name) {
        total++;
        if(condition)ok++;else if(total-ok<=6)System.err.println("MISMATCH "+name);
    }
    static class Trial {
        final VodPlaybackHost host=new VodPlaybackHost();
        final VodPlaybackState state=new VodPlaybackState();
        final VodDataSource model=new VodDataSource();
        final VodPlaybackController controller=new VodPlaybackController(host,state);
        final VodFallbackPolicy policy=new VodFallbackPolicy(controller,state,host,model);

        Trial(String key,String id){
            host.current=new Vod(key,id,"Show");controller.fallbackPolicy=policy;
            host.mVod=controller;host.attach(model);
        }
        boolean accepts(Vod row,boolean automatic){
            policy.search("Show",automatic);
            policy.onSearchResult(new Result(List.of(row)));
            return automatic ? host.current==row : host.rendered.equals(List.of(row));
        }
        void failFirst(){
            if(!accepts(new Vod("B","9","Show"),true))throw new AssertionError("fixture setup");
        }
    }

    static void deliveries(){
        int priorOk=ok,priorTotal=total;
        Util.tv=true;
        Site a=new Site("A",true),b=new Site("B",true),c=new Site("C",true),empty=new Site("D",false);
        for(boolean auto:List.of(true,false))for(boolean ready:List.of(true,false))
            for(boolean burst:List.of(true,false))for(boolean emptyLast:List.of(true,false)){
                VodConfig.providers=emptyLast?List.of(a,b,c,empty):List.of(a,b,c);
                Trial t=new Trial("X","8");
                t.host.active=ready;
                t.policy.search("Show",auto);
                while(!workers.isEmpty()){workers.remove().run();if(!burst)drain();}
                drain();t.host.resume();
                List<Vod> expected=new ArrayList<>();
                if(!auto)expected.add(new Vod("A","7","Show"));
                expected.add(new Vod("B","7","Show"));expected.add(new Vod("C","7","Show"));
                String tag="burst="+burst+" ready="+ready+" auto="+auto+" empty="+emptyLast;
                check(t.host.current.getSiteKey().equals(auto?"A":"X"),"first "+tag);
                check(t.host.rendered.equals(expected)&&t.state.getSources().equals(expected),"list "+tag);
                t.policy.manualSwitchSource();
                check(t.host.current.equals(expected.remove(0))&&t.host.rendered.equals(expected),"next "+tag);
                t.host.attach(t.model);t.host.resume();
                check(t.host.rendered.equals(expected),"reattach "+tag);
                t.model.stopSearch();
                check(t.host.rendered.isEmpty()&&!t.state.hasSources()&&t.host.visibility==View.GONE,"stop "+tag);
                workers.clear();drain();
            }
        for(String timing:List.of("worker","posted","deferred","painted"))
            for(boolean stop:List.of(true,false))for(boolean auto:List.of(true,false)){
                VodConfig.providers=List.of(a);
                Trial t=new Trial("X","8");
                t.host.active=!timing.equals("deferred");
                t.policy.search("Show",false);
                if(!timing.equals("worker"))workers.remove().run();
                if(timing.equals("deferred")||timing.equals("painted"))drain();
                if(stop){t.model.stopSearch();t.state.reset();}
                else {VodConfig.providers=List.of(b);t.policy.search("Show",auto);}
                if(timing.equals("worker"))workers.remove().run();
                drain();t.host.resume();t.host.attach(t.model);
                String tag="timing="+timing+" stop="+stop+" auto="+auto;
                check(t.host.current.getSiteKey().equals("X")&&t.host.rendered.isEmpty()&&!t.state.hasSources(),"old "+tag);
                if(!stop){
                    workers.remove().run();drain();
                    Vod expected=new Vod("B","7","Show");
                    check(auto?t.host.current.equals(expected):t.host.rendered.equals(List.of(expected)),"replacement "+tag);
                }
            }
        for(boolean tv:List.of(false,true)){
            Util.tv=tv;
            SiteViewModel model=tv?new SiteViewModel():new VodDataSource();
            List<Result> received=new ArrayList<>();
            model.observe(received::add);model.searchContent(List.of(a,b),"Show",true);
            while(!workers.isEmpty())workers.remove().run();
            drain();model.stopSearch();
            check(received.equals(List.of(Result.list(List.of(new Vod("B","7","Show"))))),"non-TV or regular search");
        }
        System.out.println("TV_VOD_SOURCE_DELIVERY "+(ok-priorOk)+"/"+(total-priorTotal)+" JVM; search to QuickAdapter");
    }
    static void clicks(){
        int priorOk=ok,priorTotal=total;
        Util.tv=true;
        VodConfig.providers=List.of(new Site("A",true),new Site("B",true),new Site("C",true));
        for(boolean reconnect:List.of(false,true))for(int index:List.of(0,1,2)){
            Trial t=new Trial("X","8");
            t.host.active=!reconnect;
            t.policy.search("Show",false);
            while(!workers.isEmpty())workers.remove().run();
            drain();t.host.resume();
            var left=new ArrayList<>(t.host.rendered);
            var clicked=left.remove(index);
            t.host.onItemClick(clicked);
            check(t.host.current==clicked&&t.host.rendered.equals(left)&&t.state.getSources().equals(left),"consume "+index);
            t.host.onItemClick(clicked);
            check(t.host.switches==1,"double tap "+index);
            t.controller.manualSwitchSource();
            check(t.host.current==left.remove(0)&&t.host.rendered.equals(left),"next after click "+index);
            workers.clear();drain();
        }
        for(boolean reconnect:List.of(true,false))for(boolean committed:List.of(true,false)){
            Trial t=new Trial("X","8");
            t.policy.search("Show",false);
            while(!workers.isEmpty())workers.remove().run();
            drain();
            var stale=t.host.rendered.get(0);
            t.host.active=!reconnect;
            t.policy.search("Show",false);
            if(committed){
                while(!workers.isEmpty())workers.remove().run();
                drain();t.host.resume();
            }
            t.host.onItemClick(stale);
            check(t.host.switches==0&&t.host.current.getSiteKey().equals("X"),"obsolete click "+reconnect+" "+committed);
            if(!committed){
                while(!workers.isEmpty())workers.remove().run();
                drain();t.host.resume();
            }
            var current=t.host.rendered.get(0);
            t.host.onItemClick(current);
            check(t.host.switches==1&&current!=stale&&t.host.current==current,"current click");
        }
        System.out.println("TV_VOD_QUICK_CLICK "+(ok-priorOk)+"/"+(total-priorTotal)+" JVM; stale, duplicate and next");
    }
    static void wake(){
        int priorOk=ok,priorTotal=total;
        Util.tv=true;
        VodConfig.providers=List.of();
        for(boolean auto:List.of(true,false))for(boolean saved:List.of(true,false))
            for(boolean connected:List.of(true,false))for(boolean active:List.of(true,false)){
                Trial t=new Trial("A","7");
                var ep=new Episode("old");
                var req=new VodPlayRequest("A",ep,3);
                t.state.setFlags(List.of(new Flag(List.of(ep))));
                t.state.setPlayingRequest(req);
                t.state.setPlaybackMetadata(new MediaMetadata());
                t.state.setHistory(new History(saved?"resolved":"normal"));
                t.state.setQualityPosition(3);t.state.setUseParse(true);
                t.state.setQuality(Result.list(List.of(t.host.current)));
                t.state.beginPreload(req);
                t.controller.activeSkip=ep;t.controller.manualEndingTriggered=true;
                var b=new Vod("B","7","Show");var c=new Vod("C","7","Show");
                t.policy.search("Show",auto);
                t.policy.onSearchResult(Result.list(List.of(b,c)));
                if(!auto)t.host.onItemClick(b);
                String tag=auto+" "+saved+" "+connected+" "+active;
                check(t.host.current==b&&t.state.isDetailRequested("B","7")&&t.state.getSources().equals(List.of(c))
                        &&t.state.isAutoFallback()==auto&&t.state.getSearchKeyword().equals("Show"),"source "+tag);
                check(!t.state.hasEpisode()&&t.state.getHistory()==null&&t.state.getActiveRequest()==null
                        &&t.state.getQuality().getList().isEmpty()&&!t.state.isUseParse()&&t.state.getPreload()==null
                        &&t.controller.activeSkip==null&&!t.controller.manualEndingTriggered,"reset "+tag);
                t.host.playing=active;
                if(connected)t.controller.onPlaybackServiceReady();
                t.host.onResume();
                if(!connected)t.controller.onPlaybackServiceReady();
                check(t.controller.requests.isEmpty()&&t.controller.savedRequests==0,"old request "+tag);
                check(t.host.metadata==0,"old metadata "+tag);
                var next=new Episode("new");
                t.state.setFlags(List.of(new Flag(List.of(next))));
                t.state.setHistory(new History("normal"));
                t.host.playing=false;
                t.host.onResume();
                check(t.controller.requests.equals(List.of(new VodPlayRequest("B",next,0))),"new request "+tag);
            }
        Util.tv=false;
        var mobile=new Trial("M","8");
        var old=new Episode("mobile");
        mobile.state.setFlags(List.of(new Flag(List.of(old))));
        mobile.state.setPlayingRequest(new VodPlayRequest("M",old,1));
        mobile.controller.selectSource(new Vod("X","1","Show"));
        check(mobile.state.getEpisode()==old&&mobile.state.getPlayingRequest()==null,"mobile unchanged");
        Util.tv=true;
        System.out.println("TV_VOD_SOURCE_WAKE "+(ok-priorOk)+"/"+(total-priorTotal)+" JVM; old and replacement episode");
    }
    public static void main(String[] args) {
        for(boolean tv:List.of(true,false))for(boolean auto:List.of(true,false)){
            Util.tv=tv;
            for(String key:List.of("A","B","C",""))for(String id:List.of("7","9","11"))
                for(String title:List.of("Show","Show II","Other")){
                    Vod row=new Vod(key,id,title);
                    boolean match=title.equals("Show")||(!auto&&title.equals("Show II"));
                    boolean differentA=tv&&(key.equals("B")||key.equals("C"));
                    boolean differentB=tv&&(key.equals("A")||key.equals("C"));
                    boolean fromA=!id.equals("7")||differentA;
                    boolean fromB=!id.equals("9")||differentB;
                    Trial test=new Trial("A","7");
                    check(test.accepts(row,auto)==(match&&fromA),"current "+tv+" "+auto+" "+row);
                    test=new Trial("A","7");
                    test.failFirst();
                    check(test.accepts(row,auto)==(match&&fromA&&fromB),"failed "+tv+" "+auto+" "+row);
                }
            Trial test=new Trial("A","7");
            test.failFirst();
            test.state.reset();
            check(test.accepts(new Vod("A","7","Show"),auto),"reset");
            test=new Trial("","7");
            check(!test.accepts(new Vod("C","7","Show"),auto),"unknown current");
            test.failFirst();
            check(!test.accepts(new Vod("C","7","Show"),auto),"unknown failed");
            test=new Trial("A|B","7");
            test.failFirst();
            check(test.accepts(new Vod("A","B|7","Show"),auto),"delimiter");
            test=new Trial("A","");
            check(!test.accepts(new Vod("C","","Show"),auto),"both IDs missing");
        }
        System.out.println("TV_VOD_SOURCE_IDENTITY "+ok+"/"+total+" JVM; manual, auto, failed and reset");
        deliveries();
        clicks();
        wake();
        if(ok!=total)System.exit(1);
    }
}
"""


with tempfile.TemporaryDirectory() as tmp:
    out = Path(tmp)
    path = out / "FallbackIdentity.java"
    path.write_text(project())
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-proc:none", "-d", out, path], check=True)
    subprocess.run(["java", "-cp", out, "FallbackIdentity"], check=True)
