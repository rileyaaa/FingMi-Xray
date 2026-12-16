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
site_api = (base / "api/SiteApi.java").read_text()
detail = (base / "playback/vod/VodDetailResult.java").read_text()
control = (base / "playback/vod/VodPlaybackController.java").read_text()
state = (base / "playback/vod/VodPlaybackState.java").read_text()
external = (base / "playback/ExternalPlayback.java").read_text()
player = (base / "ui/activity/PlaybackActivity.java").read_text()
activity = (lean / "ui/activity/VideoActivity.java").read_text()
service = (base / "service/PlaybackService.java").read_text()
navigation = re.sub(r"(?m)^    ", "", activity[activity.index("private final PlaybackService.NavigationCallback"):])


def methods(source, *names):
    result = []
    for name in names:
        found = re.findall(r"(?ms)^    (?:public |private |protected |static )*[\w<>]+ "
                           + re.escape(name) + r"\([^\n]*?\)(?: throws Exception)? \{.*?^    \}", source)
        if not found:
            raise ValueError(name)
        result.extend(found)
    return "\n".join(result)


def project():
    parts = (lean / "ui/adapter/PartAdapter.java").read_text()
    def adapter(kind):
        return (lean / f"ui/adapter/{kind}Adapter.java").read_text()
    arrays = adapter("Array")
    history = (base / "bean/History.java").read_text()
    episodes = (base / "bean/Episode.java").read_text()
    flags = (base / "bean/Flag.java").read_text()
    util = (lean / "utils/PartUtil.java").read_text()
    part_init = re.search(r"mPartAdapter = (new PartAdapter\(.*\))\);", activity)[1]
    return """
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.Consumer;
import java.util.function.BooleanSupplier;
import java.util.function.Supplier;
import java.util.regex.*;

class DetailHandoff {
    static final Queue<Runnable> ui=new ArrayDeque<>(), workers=new ArrayDeque<>();
    static class App {
        static final Map<Runnable,Long> delayed=new HashMap<>();
        static long clock;
        static void post(Runnable task){ui.add(task);}
        static void post(Runnable task,long millis){delayed.put(task,clock+millis);}
        static void removeCallbacks(Runnable task){delayed.remove(task);}
        static void advance(long delta){
            clock+=delta;
            for(var task:List.copyOf(delayed.keySet()))if(delayed.get(task)<=clock){
                delayed.remove(task);task.run();
            }
        }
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
    static class Vod {
        String name="source",meta="";
        String getYear(){return meta;} String getArea(){return meta;} String getTypeName(){return meta;}
        String getDirector(){return meta;} String getActor(){return meta;} String getRemarks(){return meta;}
        String getContent(){return meta;}
        void setName(String title){name=title;}
        String getSiteKey(){return "alt";}
        String getId(){return "B";}
        String getPic(){return "";}
        String getName(){return name;}
        String getPlayId(){return "";}
        void setId(String id){}
        Vod setFlags(){return this;}
    }
    static class R {
        static class string {
            static final int error_episode_not_found=1,keep_del=2,keep_add=3,spider_test_title=90,push=91,local=92;
            static final int play_reverse=10,play_forward=11,play_backward=12,play_forward_hint=13,play_backward_hint=14;
            static final int detail_year=4,detail_area=5,detail_type=6,detail_site=7,detail_director=8,detail_actor=9;
        }
        static class drawable {static final int ic_detail_keep_off=0,ic_detail_keep_on=1;}
    }
    record Result(Vod item,String message){
        Result getUrl(){return this;}
        List<String> getValues(){return item==null?List.of():List.of("high","low");}
        static Result empty(){return new Result(null,"");}
        static Result error(String msg){return new Result(null,msg);}
        List<Vod> getList(){return item==null?List.of():List.of(item);}
        boolean hasMsg(){return !message.isEmpty();}
        String getMsg(){return message;}
        Vod getVod(){return item==null?new Vod():item;}
    }
    static class Notify {static void show(int id){} static String getError(Throwable t){return t.getMessage();}}
    static class ArrayMap<K,V> extends HashMap<K,V>{}
    static class SpiderTestSession {static boolean isPreview(String id){return false;} static void previewResult(String id){}}
    static class SpiderDebug {static void log(String a,String format,Object... args){}}
    static class ResUtil {static String getString(int resource){return "synthetic";}}
    record Config(int id){}
    record Site(String name) {
        boolean isEmpty(){return name.isEmpty();}
        int getType(){return 1;}
        Site recent(){return this;}
        Site spider(){return this;}
        String detailContent(List<String> ids){throw new AssertionError("not a spider fixture");}
    }
    static class SiteApi {
        static final String PUSH="push", LOCAL="local_file";
        static final List<String> siteCalls=new ArrayList<>();
        static Result next;
        static Runnable inFlight;
        static Result payload() {
            if(next==null)throw new IllegalStateException("synthetic failure"){
                @Override public void printStackTrace(){}
            };
            return next;
        }
        static Result callResult(Site site, Map<String,String> params, String flow) {
            siteCalls.add(site.name());
            if(inFlight!=null)inFlight.run();
            return payload();
        }
        static Result directDetail(String id,String raw,String title,int label){siteCalls.add("direct");return payload();}
        static String ac(int ignored){return "detail";}
        static boolean isSpider(Site s){return false;}
        static Result readSpiderResult(String label,String raw){throw new AssertionError();}
""" + methods(site_api,"detailContent").replace("@NonNull ","") + """
    }
    static class Source {
        static boolean isBuiltin(String id){return false;}
        static boolean isPush(String id){return id.startsWith("push://");}
        static Source get(){return new Source();}
        void parse(Vod vod){}
    }
    static class Intent{
        Map<String,String> values=new HashMap<>();
        Intent(String id,String title,String extra){
            values.put("key","site");values.put("id",id);values.put(ExternalPlayback.TITLE,title);
            if(!extra.isEmpty())values.put(extra,"rev");
        }
        void putExtra(String name,String value){values.put(name,value);}
        void removeExtra(String name){values.remove(name);}
        boolean hasExtra(String name){return values.containsKey(name);}
        String getStringExtra(String name){return values.get(name);}
    }
    static class ExternalPlayback {
        static final String TITLE="title",HEADERS="headers",SUBTITLE="sub",POSITION="pos";
""" + methods(external, "applyTitle","clearOptions") + """
    }
""" + detail[detail.index("public record VodDetailResult"):] + """
    static class VideoViewModel {
        final MutableLiveData<VodDetailResult> detail=new MutableLiveData<>();
        enum TaskType {DETAIL,PLAYBACK,PRELOAD}
        final ViewModelTaskRunner<TaskType> requestTasks=new ViewModelTaskRunner<>(TaskType.class);
        void stopSearch(){}
""" + methods(model, "detailContent", "cancelContent", "handleError") + "\n".join(re.findall(
    r"(?ms)^    private record DetailOwner\(.*?^    \}", model)) + """
    }
    static class History {
        final String key,name,pic;
        boolean revSort,revPlay;
        History(String k,String n,String p){key=k;name=n;pic=p;}
        String getKey(){return key;}
        String getVodName(){return name;}
        String getVodPic(){return pic;}
""" + methods(history,"isRevSort","setRevSort","isRevPlay","setRevPlay","getRevPlayText","getRevPlayHint") + """
    }
    static class AppDatabase {static final String SYMBOL="::";}
    static class VodConfig {
        static final VodConfig instance=new VodConfig();
        static int cid=7;
        static Config selected=new Config(1);
        static Site site=new Site("A");
        static int getCid(){return cid;}
        static VodConfig get(){return instance;}
        Config getSelectedConfig(){return selected;}
        Site getSite(String key){return site==null?new Site(""):site;}
    }
    static class Keep {
        static final Map<String,Keep> saved=new HashMap<>();
        static Keep find(String key){return saved.get(key);}
        String key,name,pic;
        void setKey(String s){key=s;} void setCid(int c){}
        void setVodName(String n){name=n;} void setVodPic(String p){pic=p;}
        void setSiteName(String name){} void setCreateTime(long ms){}
        void save(){saved.put(key,this);} void delete(){saved.remove(key);}
    }
    static class RefreshEvent {static int changes;static void keep(){changes++;}}
    interface Controls {Boolean isKept();boolean onKeep();}
    record Owner(Controls owner){}
    interface BrowsePlayback {Boolean isKept();boolean toggleKeep();}
    static class Service {
        final Owner navigation;
        Service(Screen tv){navigation=new Owner(tv.controls);}
        boolean canDispatchNavigation(){return true;}
        BrowsePlayback getBrowsePlayback(){return null;}
""" + methods(service,"getKeepState","toggleKeep") + """
    }
    static class State {
        String detailKey="",detailId="";
        void setBuiltin(boolean x){}
        final List<Flag> flags=new ArrayList<>();
        final List<Object> failedSitesById=new ArrayList<>(),sources=new ArrayList<>();
        Object playbackMetadata;
        Result quality;
        History history;
        String searchKeyword;
        int qualityPosition;
        boolean selectFirstSource,autoFallback,useParse,builtin;
        void clearPreload(){}
        void setAutoFallback(boolean x){}
        void clearPlayRequest(){}
        boolean isBuiltin(){return false;}
        Object getPlayingRequest(){return null;}
        Result getQuality(){return quality;}
""" + methods(state,"getFlags","setFlags","hasFlags","getFlag","getFlagPosition","getEpisode","hasEpisode",
              "getRelativeEpisode","isDetailRequested","setDetailRequest","getHistory","setHistory","reset","clearSourceState") + """
    }
    static class VodController {
        final Screen host;
        final VideoViewModel dataSource;
        final State state=new State();
        final VodController preloader=this;
""" + next(line for line in control.splitlines() if "String SEARCH_PREFIX =" in line) + """
        VodController(Screen screen,VideoViewModel vm){host=screen;dataSource=vm;}
        String resolveVodId(){return host.getVodId();}
        void clear(){}
        void clearSkipState(){}
        final List<String> queries=new ArrayList<>();
        void search(String keyword,boolean auto){queries.add(keyword);}
""" + methods(control,"search") + """
        void detailLoaded(Vod item){host.rendered.add(item.name);}
        final VodController fallbackPolicy=this;
        void restoreExpandedEpisodes(Flag item){} // already-expanded synthetic rows only
        void selectEpisode(Episode item){
            for(Flag flag:state.getFlags())flag.toggle(flag==state.getFlag(),item);
        }
        void update(Result quality){throw new AssertionError();}
""" + methods(control,"setRevSort","setRevPlay","reverseEpisode","reverseEpisodes","mergeFlags","mergeFlag",
              "findFlag","bindFlag","moveEpisode","nextEpisode","prevEpisode") + """
        void emptyDetail(){}
        void saveCurrentHistory(){host.saveHistory(false);}
        void showMissingEpisode(Object history,int msg){throw new AssertionError();}
""" + methods(control, "onDetailResult","reset","checkId","requestDetail","detailEmpty",
              "switchSource","selectSource","fallbackSource","ownsHistory") + """
    }
    @interface Nullable {} @interface NonNull {}
    record Drawable(String tag) {}
    interface Transition<T> {}
    static class CustomTarget<T> {
        boolean cleared;
        void onResourceReady(T resource,Transition<? super T> t){}
        void onLoadFailed(Drawable fallback){}
        void onLoadCleared(Drawable placeholder){}
    }
    static class ImgUtil {
        static void load(Screen tv,String url,CustomTarget<Drawable> target){tv.sent=target;}
    }
    static class Glide {
        static Glide with(Screen tv){return new Glide();}
        void clear(CustomTarget<Drawable> target){target.cleared=true;target.onLoadCleared(null);}
    }
    static class TextView {
        enum BufferType{SPANNABLE}
        Object tag; String text=""; int visibility;
        void setSelectedPosition(int row){}
        void setText(String value){text=value;}
        void setText(int id){text=Integer.toString(id);}
        void setText(String value,BufferType type){text=value;}
        String getText(){return text;}
        void setVisibility(int state){visibility=state;}
        void setLinkTextColor(int color){}
        void setTag(Object value){tag=value;}
    }
    static class Sniffer {static String buildClickable(String text,Consumer<Result> span){return text;}}
    static class MDColor {static final int YELLOW_500=1;}
    static class CustomMovement {static void bind(TextView field){}}
    static """ + util[util.index("public class PartUtil"):] + """
    static class PartAdapter {
        interface OnClickListener {void onItemClick(String name);}
        static class ViewHolder {
            ViewHolder binding=this,text=this;
            Consumer<Object> click;
            void setText(String label){} void setMaxWidth(int n){} void setNextFocusUpId(int id){}
            ViewHolder getRoot(){return this;}
            void setOnClickListener(Consumer<Object> c){click=c;}
        }
        final List<String> mItems=new ArrayList<>();
        final OnClickListener mListener;
        int maxWidth,nextFocusUp;
        PartAdapter(OnClickListener l){mListener=l;}
        void notifyDataSetChanged(){}
""" + "\n".join(re.findall(r"(?m)^    private int generation;", parts)) + """
""" + methods(parts,"addAll","clear","setNextFocusUp","getItemCount","onBindViewHolder") + """
    }
    static class OrderRows {
        static class ViewHolder {
            final ViewHolder binding=this;
            final TextView text=new TextView();
            int row;
            Consumer<Object> click;
            int getBindingAdapterPosition(){return row;}
            ViewHolder getRoot(){return this;}
            void setOnClickListener(Consumer<Object> handler){click=handler;}
        }
        final Screen mListener;
        final List<String> mItems=new ArrayList<>();
        final String reverse="10",forward="11",backward="12";
        OrderRows(Screen tv){mListener=tv;}
        void notifyDataSetChanged(){}
""" + "\n".join(re.findall(r"(?m)^    private int generation;", arrays)) + """
""" + methods(arrays,"addAll","clear","getItemCount","onBindViewHolder") + """
    }
    static class Flag {
        String flag="";
        boolean selected;
        int position=-1;
        List<Episode> episodes=new ArrayList<>();
""" + methods(flags,"getFlag","getEpisodes","isSelected","setSelected","getPosition","setPosition",
              "toggle","isPositionValid","mergeEpisodes","equals","hashCode") + """
    }
    static class Episode {
        String name="",url="";
        boolean selected;
""" + methods(episodes,"getName","getUrl","isSelected","setSelected","deselect","equals","hashCode") + """
    }
""" + "\n".join("""
    static class """ + kind + """Rows {
        final List<""" + kind + """> mItems=new ArrayList<>();
        void notifyDataSetChanged(){}
""" + methods(adapter(kind),"addAll","clear","getItemCount","getPosition") + """
    }
""" for kind in ("Episode","Flag")) + """
    static class QualityRows {
        Result result=Result.empty();
        void notifyDataSetChanged(){}
""" + methods(adapter("Quality"),"addAll","getItemCount") + """
    }
    static class View {
        static final int VISIBLE=0,GONE=8;
        boolean attached=true,shown=true;
        int getVisibility(){return VISIBLE;}
        boolean isAttachedToWindow(){return attached;}
        boolean isShown(){return shown && attached;}
    }
    static class Parent extends View {protected void onNewIntent(Intent intent){}}
    static class Screen extends Parent {
        History mHistory;
        final Controls controls=new Controls(){
""" + methods(navigation,"isKept","onKeep").replace("VideoActivity.this", "Screen.this") + """
        };
        final Screen keep=this,video=this;
        View mFocus1;
""" + methods(activity,"getFocus1") + """
        record Site(String getName){}
        Site getSite(){return new Site(getKey());}
        void requestFocus(){}
        void clickableSpan(Result v){}
        String getString(int id,String text){return id+":"+text;}
        final TextView director=new TextView(),actor=new TextView(),remark=new TextView(),year=new TextView(),
                area=new TextView(),type=new TextView(),site=new TextView(),content=new TextView(),
                title=new TextView(),subtitle=new TextView();
        final Screen widget=this,player=this;
        Drawable poster;
        CustomTarget<Drawable> sent;
        boolean isDestroyed(){return false;}
        boolean isFinishing(){return false;}
        void setDefaultArtwork(Drawable value){poster=value;}
""" + re.search(r"(?ms)^    private (?:final )?CustomTarget<Drawable> mArtworkTarget(?: = new CustomTarget<>\(\) \{.*?^    \})?;", activity)[0] + """
""" + methods(activity,"setText","renderArtwork","renderDescription",
              *(["clearDetailPresentation"] if "void clearDetailPresentation(" in activity else [])) + """
        void setCompoundDrawablesWithIntrinsicBounds(int i,int x,int y,int z){}
""" + methods(activity,"getHistoryKey","canKeep","onKeep","updateKeep","createKeep","checkKeepImg","renderDetail") + """
        final VideoViewModel vm=new VideoViewModel();
        final VodController mVod=new VodController(this,vm);
        final PartAdapter mPartAdapter=""" + part_init + """;
        final TextView part=new TextView();
        final TextView flag=new TextView(),episode=new TextView(),array=new TextView(),quality=new TextView();
        final OrderRows mArrayAdapter=new OrderRows(this);
        final EpisodeRows mEpisodeAdapter=new EpisodeRows();
        final FlagRows mFlagAdapter=new FlagRows();
        final QualityRows mQualityAdapter=new QualityRows();
        void renderFlagSelection(Flag flag){}
        void renderQualityVisible(boolean visible){}
        void showNoNext(boolean reversed){throw new AssertionError();}
        void showNoPrev(boolean reversed){throw new AssertionError();}
        String getString(int id){return Integer.toString(id);}
""" + methods(activity,"renderEpisodes","renderReverseEpisodes","setArrayAdapter","onRevSort","onRevPlay","setEpisodeAdapter","renderFlags",
              "setQualityVisible","renderQuality") + """
        void rows(){
            renderFlags(List.of(new Flag()));
            setEpisodeAdapter(List.of(new Episode(),new Episode()));
            renderQuality(new Result(new Vod(),""),true);
        }
        boolean visibleRows(boolean shown){
            return List.of(flag,episode,quality,array).stream().allMatch(v->v.visibility==(shown?0:8))
                    && mFlagAdapter.getItemCount()==(shown?1:0) && mEpisodeAdapter.getItemCount()==(shown?2:0)
                    && mQualityAdapter.getItemCount()==(shown?2:0) && mArrayAdapter.getItemCount()==(shown?3:0);
        }
        void setR2Callback(){}
""" + methods(activity,"setPartAdapter") + """
        static class Pipe {int stops;void stop(){stops++;}}
        final Pipe fingmiPipe=new Pipe();
        final Screen mInput=this,mBinding=this,mClock=this,scroll=this;
        final Runnable mR4=this::showEmpty;
        final EmptyPanel progressLayout=new EmptyPanel();
        class EmptyPanel {
            boolean loading;
            boolean isProgress(){return loading;}
            void showContent(){loading=false;}
            void showEmpty(){loading=false; rendered.add("timeout");}
        }
        class PlayerService {
            boolean bound=true;
            int resets,stops,clears;
            String key=getHistoryKey();
            boolean ownsBinding(Object cb){return bound && cb==Screen.this;}
            PlayerService player(){return this;}
            String getKey(){return key;}
            void reset(){resets++;}
            void stop(){stops++;}
            void clear(){clears++;key=null;}
        }
        PlayerService mService,mController;
        boolean playbackReplaced,webActive,resumeWebPlaybackOnResume;
        int webStops,webPlaybackState;
        static class Player {static final int STATE_IDLE=1;}
        Screen webView=this;
        boolean isPlaybackActive(){return webActive;}
        void stopPlayback(){webActive=false;webStops++;}
        Object getNavigationCallback(){return this;}
        Screen getSeekView(){return this;}
        void setPlayer(Object p){} void setVisibility(int i){} void onWebPlaybackChanged(boolean on){}
""" + methods(player,"player","isBindingOwner","isPlaybackCurrent","isOwner","isWebPlaybackActive",
              "stopWebPlayback","syncSeekPlayer").replace("PlayerManager ","PlayerService ") + """
""" + methods(activity,"getPlaybackKey", *(["retireVodSource"] if "void retireVodSource(" in activity else [])) + """
        int saves;
        boolean savedWeb;
        String savedKey;
        Screen(){mService=mController=new PlayerService();}
        void scrollTo(int x,int y){}
        void setCallback(Object cb){}
        void putPic(Intent i,String pic){}
        boolean isFromCollect(){return false;}
        void finishVod(){rendered.add("failed");}
        void renderEmptyDetail(){progressLayout.loading=false; rendered.add("empty");}
        final List<String> rendered=new ArrayList<>();
        boolean externalPlaybackCompleted,ready;
        Intent intent=new Intent("A","first","");
        Intent getIntent(){return intent;}
        void setIntent(Intent next){intent=next;}
        boolean canDispatch(){return ready;}
        void cancelSeek(){} void cancelControls(){}
        void saveHistory(boolean flag){
            saves++;savedWeb=webActive;savedKey=getHistoryKey();
        }
        void renderFallbackName(String s){}
        void updateNavigationKey(){}
        void showDetailMessage(String msg){}
        ServiceReadyObserver<VodDetailResult> observer;
        void bind(){observer=new ServiceReadyObserver<>(this::onDetailObserved);vm.detail.attach(observer);}
        void resume(){ready=true;observer.dispatch();}
""" + methods(activity,"onNewIntent","onDetailObserved","getKey","getId","getName",
              "getVodKey","getVodId","isSameVideo","checkId","getVodName","getVodPlayId",
              "showEmpty","onDetailFallbackScheduled","onDetailFallbackCancelled","onSearchResult",
              "prepareSource") + """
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
    static boolean timeout(String replace,int gap){
        var tv=new Screen();
        tv.bind();tv.resume();
        tv.intent.putExtra("name","old");
        tv.mVod.detailEmpty(false);
        App.advance(gap);
        switch(replace){
            case "ignored"->tv.onNewIntent(new Intent("A","ignored",""));
            case "blank"->tv.onNewIntent(new Intent("","blank",""));
            case "other"->tv.onNewIntent(new Intent("B","next",""));
            case "history","playId"->tv.onNewIntent(new Intent("A","new",replace));
            case "manual"->tv.mVod.selectSource(new Vod());
            case "auto"->tv.mVod.fallbackSource(new Vod());
            case "resolved"->tv.onSearchResult();
            case "newDeadline"->{
                var intent=new Intent(VodController.SEARCH_PREFIX+"other","next","");
                intent.putExtra("name","new");
                tv.onNewIntent(intent);
            }
        }
        boolean ignore=List.of("ignored","blank","noAction").contains(replace);
        boolean pending=List.of("other","history","playId","manual","auto").contains(replace);
        App.advance(10000-gap);
        boolean first=tv.rendered.equals(ignore?List.of("timeout"):List.of())&&workers.size()==(pending?1:0);
        App.advance(gap);
        workers.clear();App.drain();
        boolean replacesPlayer=pending||replace.equals("newDeadline");
        return first && tv.fingmiPipe.stops==(replacesPlayer?1:0)
                && tv.rendered.equals(ignore||replace.equals("newDeadline")?List.of("timeout"):List.of())
                && App.delayed.isEmpty();
    }
    static boolean retire(String choice,String binding,boolean web) {
        Screen tv=new Screen();
        tv.bind();
        tv.resume();
        tv.webActive=web;
        String before=tv.getHistoryKey();
        var nativePlayer=tv.mService;
        if(binding.equals("different"))nativePlayer.key="other-source";
        if(binding.equals("replaced"))nativePlayer.bound=false;
        if(binding.equals("lost"))tv.mService=tv.mController=null;
        try{
            switch(choice){
                case "ignored"->tv.onNewIntent(new Intent("A","same",""));
                case "empty"->tv.onNewIntent(new Intent("","empty",""));
                case "other"->tv.onNewIntent(new Intent("B","next",""));
                case "history","playId"->tv.onNewIntent(new Intent("A","different",choice));
                case "manual"->tv.mVod.selectSource(new Vod());
                case "auto"->tv.mVod.fallbackSource(new Vod());
            }
            // No replacement response has arrived. The old page or player
            // must not continue while an empty or failed source is loading.
            boolean changed=!choice.equals("ignored") && !choice.equals("empty");
            int nativeStops=changed && !web && binding.equals("owner")?1:0;
            return workers.size()==(changed?1:0)
                    && tv.saves==(changed?1:0) && (!changed || (tv.savedWeb==web && before.equals(tv.savedKey)))
                    && tv.fingmiPipe.stops==(changed?1:0) && tv.webStops==(changed && web?1:0)
                    && tv.webActive==(web && !changed)
                    && nativePlayer.resets==nativeStops && nativePlayer.stops==nativeStops
                    && nativePlayer.clears==nativeStops;
        } catch(NullPointerException lostService){
            System.out.println("lost playback service: "+choice+" "+binding);
            return false;
        } finally {workers.clear();App.drain();}
    }
    static void publish(Screen tv,String title) {
        History h=new History(tv.getHistoryKey(),title,title+"-poster");
        tv.mVod.state.setHistory(h);
        var v=new Vod();v.setName(title);tv.renderDetail(v,h);
    }
    static boolean keep(String change,boolean saved,String entry) {
        Keep.saved.clear();RefreshEvent.changes=0;VodConfig.cid=7;
        var tv=new Screen();var service=new Service(tv);
        tv.bind();tv.resume();
        if(!change.equals("initial"))publish(tv,"old");
        switch(change) {
            case "manual"->tv.mVod.selectSource(new Vod());
            case "auto"->tv.mVod.fallbackSource(new Vod());
            case "intent"->tv.onNewIntent(new Intent("B","next",""));
            case "history","playId"->tv.onNewIntent(new Intent("A","old",change));
            case "catalog"->VodConfig.cid=8;
            case "newOwner"->tv.mVod.state.setHistory(new History(tv.getHistoryKey(),"new","new-poster"));
        }
        String key=tv.getHistoryKey();
        if(saved){
            Keep book=new Keep();book.setKey(key);book.setVodName("prior");
            book.setVodPic("prior-poster");book.save();
        }
        boolean guarded;
        try {
            Boolean status=service.getKeepState();
            boolean accepted=false;
            switch(entry) {
                case "button"->tv.onKeep();
                case "notification"->accepted=service.toggleKeep();
                case "metadata"->tv.updateKeep();
            }
            Keep book=Keep.find(key);
            guarded=status==null && !accepted && RefreshEvent.changes==0
                    && (saved ? book!=null&&book.name.equals("prior")&&book.pic.equals("prior-poster") : book==null);
        } catch(NullPointerException stale){guarded=false;}
        workers.clear();App.drain();App.delayed.clear();
        publish(tv,"new");
        boolean updated=service.getKeepState()==saved
                && (!saved || Keep.find(key).name.equals("new")&&Keep.find(key).pic.equals("new-poster"));
        boolean toggled=service.toggleKeep() && service.getKeepState()!=saved;
        tv.onKeep();
        return guarded&&updated&&toggled&&service.getKeepState()==saved&&RefreshEvent.changes==2;
    }
    static boolean presentation(String choice,boolean cached,int edge) {
        var tv=new Screen();
        tv.bind();tv.resume();
        var a=new Vod();a.meta="prior";
        tv.renderDetail(a,new History(tv.getHistoryKey(),"A","A"));
        tv.renderDescription("prior");
        tv.title.setText("prior");tv.subtitle.setText("prior");
        var old=tv.sent;
        var before=new Drawable("A");
        if(cached)old.onResourceReady(before,null);
        List<TextView> fields=List.of(tv.actor,tv.area,tv.type,tv.director,tv.year,tv.remark);
        try{
            switch(choice){
                case "ignored"->tv.onNewIntent(new Intent("A","same",""));
                case "blank"->tv.onNewIntent(new Intent("","empty",""));
                case "other"->tv.onNewIntent(new Intent("B","next",""));
                case "history","playId"->tv.onNewIntent(new Intent("A","different",choice));
                case "manual"->tv.mVod.selectSource(new Vod());
                case "auto"->tv.mVod.fallbackSource(new Vod());
                case "aba"->{tv.onNewIntent(new Intent("B","next",""));tv.onNewIntent(new Intent("A","back",""));}
            }
            // An unresolved replacement does not yet start a second image request.
            if(!cached && !old.cleared)old.onResourceReady(before,null);
            if(choice.equals("ignored")||choice.equals("blank"))
                return !old.cleared && before.equals(tv.poster) && "prior".equals(tv.content.tag)
                    && fields.stream().allMatch(v->v.text.contains("prior") && v.visibility==0);
            boolean pending=old.cleared && tv.poster==null && tv.content.tag==null && tv.site.text.isEmpty()
                    && tv.title.text.isEmpty() && tv.subtitle.text.isEmpty()
                    && fields.stream().allMatch(v->v.text.isEmpty() && v.visibility==8);
            var b=new Vod();b.setName("second");
            tv.renderDetail(b,new History(tv.getHistoryKey(),"second","new"));
            var next=new Drawable("new");
            tv.sent.onResourceReady(next,null);
            if(edge==0)old.onResourceReady(before,null);
            if(edge==1)old.onLoadFailed(before);
            if(edge==2)old.onLoadCleared(null);
            boolean clean=fields.stream().allMatch(v->!v.text.contains("prior") && v.visibility==8)
                    && next.equals(tv.poster) && tv.site.text.endsWith(tv.getKey());
            b.meta="active";tv.setText(b);
            tv.setText(new Vod()); // sparse updates by the same owner retain their details
            return pending && clean && fields.stream().allMatch(v->v.text.contains("active") && v.visibility==0);
        } finally {workers.clear();App.drain();App.delayed.clear();}
    }
    static boolean order(String change,int button,boolean wasBackward) {
        var tv=new Screen();tv.bind();tv.resume();publish(tv,"first");
        var adapter=tv.mArrayAdapter;
        var held=new OrderRows.ViewHolder();held.row=button;
        tv.mHistory.setRevPlay(wasBackward);tv.rows();
        adapter.onBindViewHolder(held,button);
        var oldClick=held.click;
        try{
            boolean replaced=true,allow=false;
            switch(change){
                case "other"->tv.onNewIntent(new Intent("B","next",""));
                case "history","playId"->tv.onNewIntent(new Intent("A","different",change));
                case "aba"->{tv.onNewIntent(new Intent("B","next",""));tv.onNewIntent(new Intent("A","back",""));}
                case "manual"->tv.mVod.selectSource(new Vod());
                case "auto"->tv.mVod.fallbackSource(new Vod());
                default->{
                    replaced=false;
                    switch(change){
                        case "ignored"->{tv.onNewIntent(new Intent("A","same",""));allow=true;}
                        case "blank"->{tv.onNewIntent(new Intent("","empty",""));allow=true;}
                        case "rebind"->tv.rows();
                        case "detached"->held.row=-1;
                        case "moved"->held.row=1-button;
                    }
                }
            }
            boolean pending=tv.visibleRows(!replaced);
            if(replaced){publish(tv,"next");tv.mHistory.setRevPlay(wasBackward);tv.rows();}
            var current=tv.mHistory;
            oldClick.accept(null);
            boolean state=current.isRevSort()==(allow && button==0)
                    && current.isRevPlay()==(wasBackward^(allow && button==1));
            // Same holder and labels in the replacement are valid after a fresh bind.
            held.row=button;adapter.onBindViewHolder(held,button);
            held.click.accept(null);
            boolean valid=current.isRevSort()==(!allow && button==0)
                    && current.isRevPlay()==(wasBackward^(!allow && button==1));
            held.row=2;adapter.onBindViewHolder(held,2);
            return pending && state && valid && tv.visibleRows(true) && held.click==null;
        }finally{workers.clear();App.drain();App.delayed.clear();}
    }
    static boolean direction(boolean backward,boolean reuse,int taps) {
        var tv=new Screen();tv.bind();tv.resume();publish(tv,"first");
        try{
            tv.mHistory.setRevPlay(backward);tv.rows();
            var adapter=tv.mArrayAdapter;
            var initial=new OrderRows.ViewHolder();initial.row=1;
            adapter.onBindViewHolder(initial,1);
            for(int i=0;i<taps;i++)initial.click.accept(null);
            boolean expected=backward^((taps&1)!=0);
            String label=tv.getString(expected?R.string.play_backward:R.string.play_forward);
            if(tv.mHistory.isRevPlay()!=expected || !initial.text.getText().equals(label))return false;
            // Scrolling may detach a button or recycle the same holder as a page jump.
            initial.row=2;adapter.onBindViewHolder(initial,2);
            if(initial.click!=null || !initial.text.getText().equals("1-2"))return false;
            var rebound=reuse?initial:new OrderRows.ViewHolder();rebound.row=1;
            adapter.onBindViewHolder(rebound,1);
            if(!rebound.text.getText().equals(label))return false;
            rebound.click.accept(null);
            adapter.onBindViewHolder(rebound,1);
            return tv.mHistory.isRevPlay()!=expected &&
                    rebound.text.getText().equals(tv.getString(tv.mHistory.getRevPlayText()));
        }finally{workers.clear();App.drain();App.delayed.clear();}
    }
    static Flag source(String id,int count) {
        var row=new Flag();row.flag=id;
        for(int i=1;i<=count;i++){
            var e=new Episode();e.name=Integer.toString(i);e.url=id+i;row.episodes.add(e);
        }
        return row;
    }
    static boolean lateSource(boolean descending,boolean backward,boolean history,int size) {
        var tv=new Screen();tv.bind();tv.resume();publish(tv,"first");
        try{
            var c=tv.mVod;var state=c.state;var first=source("a",size);
            state.setFlags(List.of(first));c.bindFlag(first);
            int center=size/2;
            var saved=first.episodes.get(center);
            c.selectEpisode(saved);tv.mHistory.setRevPlay(backward);
            if(history){tv.mHistory.setRevSort(descending);if(descending)c.reverseEpisode(true);}
            else if(descending)tv.onRevSort();
            // A playback result supplies another source after the initial detail.
            var supplied=source("b",size);
            c.mergeFlags(List.of(supplied));
            if(state.getEpisode()!=saved || !saved.isSelected())return false;
            var added=state.getFlags().get(1);
            c.bindFlag(added);
            var list=tv.mEpisodeAdapter.mItems;
            if(!list.get(0).name.equals(Integer.toString(descending?size:1)) ||
                    !list.get(size-1).name.equals(Integer.toString(descending?1:size)))return false;
            var order=tv.mArrayAdapter.mItems;
            String page=descending?size+"-"+Math.max(1,size-19):"1-"+Math.min(size,20);
            if(!order.get(2).equals(page) || !order.get(1).equals(tv.getString(tv.mHistory.getRevPlayText())))return false;
            c.selectEpisode(list.get(center));c.nextEpisode(true);
            int index=center+(backward?-1:1);
            if(!state.getEpisode().name.equals(Integer.toString(descending?size-index:index+1)))return false;
            c.prevEpisode(true);
            var selected=state.getEpisode();
            tv.onRevSort();
            if(state.getEpisode()!=selected || tv.mEpisodeAdapter.getPosition()!=size-1-center
                    || tv.mHistory.isRevPlay()!=backward || tv.mHistory.isRevSort()==descending)return false;
            // Replaying the retained source must not reverse it twice. Later
            // additions to that same source must keep the selection by identity.
            c.mergeFlags(List.of(supplied));
            c.mergeFlags(List.of(source("b",size+2)));
            if(state.getFlags().size()!=2 || state.getEpisode()!=selected || list.size()!=size+2)return false;
            for(int i=0;i<list.size();i++)if(!list.get(i).name.equals(Integer.toString(descending?i+1:size+2-i)))return false;
            return list.get(tv.mEpisodeAdapter.getPosition())==selected;
        }finally{workers.clear();App.drain();App.delayed.clear();}
    }
    static boolean focus(String change,boolean attached,boolean shown) {
        var tv=new Screen();tv.bind();tv.resume();publish(tv,"first");tv.rows();
        var row=new View();tv.mFocus1=row;
        try{
            switch(change) {
                case "other"->tv.onNewIntent(new Intent("B","next",""));
                case "ignored"->tv.onNewIntent(new Intent("A","same",""));
                case "manual"->tv.mVod.selectSource(new Vod());
                case "auto"->tv.mVod.fallbackSource(new Vod());
            }
            row.attached=attached;row.shown=shown;
            return tv.getFocus1()==(change.equals("ignored") && attached && shown ? row : tv.video);
        }finally{workers.clear();App.drain();App.delayed.clear();}
    }
    static boolean words(String change,boolean same) {
        var tv=new Screen();
        tv.bind();tv.resume();
        tv.mHistory=new History(tv.getHistoryKey(),"First title","");
        tv.setPartAdapter();tv.part.setTag("First title");
        var adapter=tv.mPartAdapter;
        var held=new PartAdapter.ViewHolder();
        adapter.onBindViewHolder(held,0);
        try{
            switch(change) {
                case "other"->tv.onNewIntent(new Intent("B","next",""));
                case "history","playId"->tv.onNewIntent(new Intent("A","different",change));
                case "aba"->{tv.onNewIntent(new Intent("B","next",""));tv.onNewIntent(new Intent("A","back",""));}
                case "ignored"->tv.onNewIntent(new Intent("A","same",""));
                case "blank"->tv.onNewIntent(new Intent("","empty",""));
                case "manual"->tv.mVod.selectSource(new Vod());
                case "auto"->tv.mVod.fallbackSource(new Vod());
            }
            boolean reset=List.of("other","history","playId","aba").contains(change);
            held.click.accept(null);
            boolean pending=reset ? adapter.getItemCount()==0 && tv.part.visibility==8 && tv.part.tag==null && tv.mVod.queries.isEmpty()
                                  : adapter.getItemCount()==3 && tv.part.visibility==0 && tv.mVod.queries.equals(List.of("First title"));
            tv.mVod.queries.clear();
            String label=same?"First title":"Second";
            tv.mHistory=new History(tv.getHistoryKey(),label,"");
            tv.setPartAdapter();
            held.click.accept(null);
            var current=new PartAdapter.ViewHolder();
            adapter.onBindViewHolder(current,0);
            adapter.setNextFocusUp(42);
            current.click.accept(null);
            return pending && tv.part.visibility==0 && tv.mVod.queries.equals(List.of(label));
        } finally {workers.clear();App.drain();App.delayed.clear();}
    }
    static boolean split(String name,List<String> expected) {
        var tv=new Screen();
        tv.mHistory=new History(tv.getHistoryKey(),name,"");
        try{
            tv.setPartAdapter();
            return tv.mPartAdapter.mItems.equals(expected) && tv.part.visibility==(expected.isEmpty()?8:0);
        } catch(IndexOutOfBoundsException | NullPointerException e){
            System.out.println("TV_PART_SPLIT "+name+" "+e.getClass().getSimpleName());
            return false;
        }
    }
    static void newCatalog(String mode){
        if(!mode.equals("site"))VodConfig.selected=new Config(2);
        if(!mode.equals("profile"))VodConfig.site=new Site("B");
    }
    static boolean catalogDetail(String timing,String mode,boolean succeeds,boolean pending) {
        Util.tv=true; VodConfig.site=new Site("A"); VodConfig.selected=new Config(1);
        SiteApi.siteCalls.clear();
        try{
            var tv=new Screen();
            tv.bind();
            if(!timing.equals("deferred"))tv.resume();
            tv.progressLayout.loading=pending;
            tv.checkId();
            SiteApi.next=succeeds?new Result(new Vod(),""):null;
            if(timing.equals("before"))newCatalog(mode);
            if(timing.equals("inflight"))SiteApi.inFlight=()->newCatalog(mode);
            workers.remove().run();
            if(timing.equals("queued"))newCatalog(mode);
            App.drain();
            if(timing.equals("deferred")){
                newCatalog(mode);
                tv.resume();
            }
            tv.checkId(); // retired id does not implicitly become a lookup in the new catalog
            return SiteApi.siteCalls.equals(timing.equals("before")?List.of():List.of("A"))
                    && tv.rendered.equals(pending?List.of("empty"):List.of())
                    && !tv.progressLayout.isProgress() && workers.isEmpty() && App.delayed.isEmpty();
        }finally{ SiteApi.inFlight=null; workers.clear();App.drain(); }
    }
    static boolean detailProviderControl(String flavor) {
        Util.tv=!flavor.equals("mobile");
        VodConfig.site=flavor.equals("missing")?null:new Site("A");
        VodConfig.selected=new Config(1);
        SiteApi.siteCalls.clear();
        var model=new VideoViewModel();
        String key=switch(flavor){case "local"->SiteApi.LOCAL;case "push"->SiteApi.PUSH;default->"site";};
        model.detailContent(key,"current",flavor.equals("push"));
        SiteApi.next=new Result(new Vod(),"");
        if(!flavor.equals("present")&&!flavor.equals("missing"))newCatalog("both");
        workers.remove().run();
        App.drain();
        var value=model.detail.value;
        return switch(flavor) {
            case "missing" -> SiteApi.siteCalls.isEmpty() && value!=null && value.result().getList().isEmpty();
            case "local", "push" -> SiteApi.siteCalls.equals(List.of("direct")) && value!=null && value.matches(key,"current");
            case "mobile" -> SiteApi.siteCalls.equals(List.of("B")) && value!=null && value.matches(key,"current");
            default -> SiteApi.siteCalls.equals(List.of("A")) && value!=null && value.matches(key,"current");
        };
    }
    static boolean retiredOldRequestDoesNotStopNewProgress() {
        var tv=new Screen();
        tv.progressLayout.loading=true;
        var stale=""" + ("VodDetailResult.retired(\"other\",\"old\")" if "static VodDetailResult retired(" in detail
                          else 'new VodDetailResult("other","old",Result.empty())') + """;
        tv.onDetailObserved(stale);
        return tv.rendered.isEmpty() && tv.progressLayout.isProgress();
    }
    public static void main(String[] args) {
        int scope=1, scoped=retiredOldRequestDoesNotStopNewProgress()?1:0;
        for(String timing:List.of("before","inflight","queued","deferred"))
            for(String mode:List.of("site","profile","both"))
                for(boolean succeeds:List.of(false,true))for(boolean pending:List.of(false,true)){
                    scope++;
                    if(catalogDetail(timing,mode,succeeds,pending))scoped++;
                    else System.err.println("STALE_DETAIL_CATALOG "+timing+" "+mode+" "+succeeds+" "+pending);
                }
        for(String flavor:List.of("missing","present","local","push","mobile")){
            scope++;
            if(detailProviderControl(flavor))scoped++;
            else System.err.println("DETAIL_PROVIDER_CONTROL "+flavor);
        }
        System.out.println("TV_VOD_DETAIL_CATALOG "+scoped+"/"+scope+" JVM; exact site dispatch and deferred render");
        VodConfig.site=new Site("A"); VodConfig.selected=new Config(1); Util.tv=true;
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
        int deadlines=0,passed=0;
        Util.tv=true;
        for(String select:List.of("ignored","blank","other","history","playId","manual","auto",
                "noAction","resolved","newDeadline"))for(int gap:List.of(1,5000,9999)){
            deadlines++;
            if(timeout(select,gap))passed++;else System.err.println("STALE_TIMEOUT "+select+" "+gap);
        }
        System.out.println("TV_VOD_DEADLINE "+passed+"/"+deadlines+" JVM; Intent and source handoff");
        int bookmarks=0,kept=0;
        for(String change:List.of("initial","manual","auto","intent","history","playId","catalog","newOwner"))
            for(boolean saved:List.of(false,true))for(String entry:List.of("button","notification","metadata")){
                bookmarks++;
                if(keep(change,saved,entry))kept++;else System.err.println("STALE_KEEP "+change+" "+saved+" "+entry);
            }
        System.out.println("TV_VOD_KEEP "+kept+"/"+bookmarks+" JVM; detail, button and service");
        int handoffs=0,retired=0;
        for(String choice:List.of("ignored","empty","other","history","playId","manual","auto"))
            for(String binding:List.of("owner","different","replaced","lost"))for(boolean web:List.of(false,true)){
                handoffs++;
                if(retire(choice,binding,web))retired++;
                else System.err.println("STALE_MEDIA "+choice+" "+binding+" web="+web);
            }
        System.out.println("TV_VOD_SOURCE_RETIRE "+retired+"/"+handoffs+" JVM; before replacement detail");
        int cards=0,fresh=0;
        for(String change:List.of("ignored","blank","other","history","playId","manual","auto","aba"))
            for(boolean cached:List.of(true,false))for(int edge=0;edge<3;edge++){
                cards++;if(presentation(change,cached,edge))fresh++;
            }
        System.out.println("TV_VOD_DETAIL_PRESENTATION "+fresh+"/"+cards+" JVM; delayed poster and sparse fields");
        int handover=0;
        for(String choice:List.of("other","history","playId","aba","ignored","blank","manual","auto"))
            for(boolean same:List.of(false,true))if(words(choice,same))handover++;
        System.out.println("TV_VOD_SEARCH_TERMS "+handover+"/16 JVM; Intent reset, queued click and source fallback");
        int orders=0,active=0;
        for(String choice:List.of("other","history","playId","aba","manual","auto","ignored","blank","rebind","detached","moved"))
            for(int button:List.of(0,1))for(boolean backward:List.of(false,true)){
                orders++;if(order(choice,button,backward))active++;
            }
        System.out.println("TV_VOD_ORDER "+active+"/"+orders+" JVM; source rows, detached and reused order buttons");
        int arrows=0;
        for(boolean backward:List.of(false,true))for(boolean reuse:List.of(false,true))
            for(int taps:List.of(0,1,2,3))if(direction(backward,reuse,taps))arrows++;
        System.out.println("TV_VOD_DIRECTION "+arrows+"/16 JVM; arrow after toggle, scroll and rebind");
        int late=0,totalLate=0;
        for(boolean descending:List.of(false,true))for(boolean backward:List.of(false,true))
            for(boolean history:List.of(false,true))for(int size:List.of(3,20,21,42)){
                totalLate++;if(lateSource(descending,backward,history,size))late++;
            }
        System.out.println("TV_VOD_LATE_SOURCE "+late+"/"+totalLate+" JVM; sort, saved order, source switch and next/previous");
        int focused=0;
        for(String change:List.of("other","manual","auto","ignored"))
            for(boolean attached:List.of(false,true))for(boolean shown:List.of(false,true))
                if(focus(change,attached,shown))focused++;
        System.out.println("TV_VOD_FOCUS "+focused+"/16 JVM; return from fullscreen to current visible row or video");
        int titles=0;
        for(String name:List.of("(","((","(Pilot)"))if(split(name,List.of(name)))titles++;
        if(split("Title(Ep1)",List.of("Title(Ep1)","Title")))titles++;
        if(split("劇集第二季",List.of("劇集第二季","劇集")))titles++;
        if(split("Show2025",List.of("Show2025","Show")))titles++;
        if(split("A：B",List.of("A：B","A","B")))titles++;
        if(split("A A",List.of("A A","A")))titles++;
        if(split("",List.of()))titles++;
        if(split("  ",List.of()))titles++;
        if(split(null,List.of()))titles++;
        System.out.println("TV_VOD_SEARCH_TITLE "+titles+"/11 JVM; empty, split and malformed titles");
        if(scoped!=scope||ok!=total||passed!=deadlines||kept!=bookmarks||retired!=handoffs||fresh!=cards||handover!=16||titles!=11||active!=orders||focused!=16||arrows!=16||late!=totalLate)System.exit(1);
    }
}
"""


with tempfile.TemporaryDirectory() as tmp:
    out = Path(tmp)
    path = out / "DetailHandoff.java"
    path.write_text(project())
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-proc:none", "-d", out, path], check=True)
    subprocess.run(["java", "-cp", out, "DetailHandoff"], check=True)
