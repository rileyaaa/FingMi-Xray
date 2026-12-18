"""Attested product Java runner methods under deterministic UI and IO doubles."""
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

EXACT=Path(sys.argv[1]).resolve()
PIN={
    "SiteViewModel.java":"9e435e3fbe9cd56684aec0e5dcf756f185933f6a",
    "ViewModelSearchRunner.java":"a7e6be2320de4eee1fc0b51123a29a6a2e3f517a",
    "CollectActivity.java":"73e5fd88b6dd5794d33c09ccf121b51b1827f4d5",
    "CollectFragment.java":"4477563c5d62416e96f88b31a7290141a3faf7e9",
    "VideoActivity.java":"1b2ad7c5157bfc743d38417270a93191ad7e0cfd",
    "PlaybackActivity.java":"8980425c49f798607c542856335241257662ca01",
    "VideoViewModel.java":"2885044ef4053361446545693724b67b5f3aa7da",
    "ViewModelTaskRunner.java":"ee9918af8b9682c9ec630b65141adfb33b3f5644",
    "VodDetailResult.java":"879efb0c336e5b0b6acd3eb22339bae6826d2434",
    "SiteApi.java":"4453c7ad4662eccb4307b0ad62601fc429294ad5",
}
for file,pin in PIN.items():
    assert subprocess.check_output(["git","hash-object",EXACT/file],text=True,timeout=5).strip()==pin,file
def src(file):return (EXACT/(file+".java")).read_text()
def projected(file,head):
    s=src(file)
    q=re.findall(r"(?ms)^    ("+head+r" \{.*?^    \})",s)
    assert len(q)==1,(file,head)
    return q[0]

S={
"android/text/TextUtils.java":'''package android.text;
public final class TextUtils {public static boolean equals(CharSequence a,CharSequence b){return java.util.Objects.equals(a,b);}}''',
"com/fongmi/android/tv/Constant.java":'''package com.fongmi.android.tv;
public final class Constant {public static final long TIMEOUT_SEARCH=30000,TIMEOUT_VOD=30000;}''',
"com/google/common/util/concurrent/ListenableFuture.java":'''package com.google.common.util.concurrent;
public interface ListenableFuture<V> extends java.util.concurrent.Future<V> {
 void addListener(Runnable callback,java.util.concurrent.Executor delivery);
}''',
"com/google/common/util/concurrent/Futures.java":'''package com.google.common.util.concurrent;
public final class Futures {
 public record Hook<V>(java.util.function.Consumer<V> success,java.util.function.Consumer<Throwable> failure){}
 public static <V> void addCallback(ListenableFuture<V> f,Hook<V> h,java.util.concurrent.Executor e) {
  f.addListener(()->{try {h.success().accept(f.get());}catch(java.util.concurrent.CancellationException ex){h.failure().accept(ex);}
   catch(InterruptedException|java.util.concurrent.ExecutionException ex){throw new AssertionError(ex);}},e);
 }
}''',
"com/google/common/util/concurrent/MoreExecutors.java":'''package com.google.common.util.concurrent;
public final class MoreExecutors {public static java.util.concurrent.Executor directExecutor(){return Runnable::run;}}''',
"com/google/common/util/concurrent/FluentFuture.java":'''package com.google.common.util.concurrent;
import java.util.concurrent.*;
public record FluentFuture<V>(ListenableFuture<V> base) implements ListenableFuture<V> {
 public static <V> FluentFuture<V> from(ListenableFuture<V> base){return new FluentFuture<>(base);}
 public void addCallback(Futures.Hook<V> h,Executor e){Futures.addCallback(base,h,e);}
 public void addListener(Runnable r,Executor e){base.addListener(r,e);}
 public boolean cancel(boolean f){return base.cancel(f);}
 public boolean isCancelled(){return base.isCancelled();}
 public boolean isDone(){return base.isDone();}
 public V get() throws ExecutionException,InterruptedException{return base.get();}
 public V get(long t,TimeUnit u) throws ExecutionException,InterruptedException,TimeoutException{return base.get(t,u);}
}''',
"com/github/catvod/utils/Task.java":'''package com.github.catvod.utils;
import com.google.common.util.concurrent.*;import java.util.*;import java.util.concurrent.*;import java.util.function.*;
public final class Task {
 public static final List<Job<?>> jobs=new ArrayList<>();
 public static <V> ListenableFuture<V> submit(Callable<V> fn,long timeout){
   Job<V> j=new Job<>(fn);jobs.add(j);return j;
 }
 public static <V> ListenableFuture<V> submitLarge(Callable<V> fn,long timeout){return submit(fn,timeout);}
 public static <V> Futures.Hook<V> callback(Consumer<V> a){
   return callback(a,e->{if(!(e instanceof CancellationException))throw new AssertionError(e);});
 }
 public static <V> Futures.Hook<V> callback(Consumer<V> a,Consumer<Throwable>b){return new Futures.Hook<>(a,b);}
 public static final class Job<V> implements ListenableFuture<V>{
   final Callable<V> fn;Runnable next;Executor out;V value;boolean done,cancelled;
   Job(Callable<V> f){fn=f;}
   public void finish() throws Exception { if(done)return;value=fn.call();done=true;out.execute(next); }
   public void addListener(Runnable r,Executor e){next=r;out=e;if(done)e.execute(r);}
   public boolean cancel(boolean interrupt){if(done)return false;cancelled=done=true;out.execute(next);return true;}
   public boolean isCancelled(){return cancelled;}
   public boolean isDone(){return done;}
   public V get(){if(cancelled)throw new CancellationException();if(!done)throw new AssertionError();return value;}
   public V get(long t,TimeUnit u){return get();}
 }
}''',
"com/fongmi/android/tv/bean/Site.java":'''package com.fongmi.android.tv.bean;
public record Site(String key) { public boolean isEmpty(){return key.isEmpty();} }''',
"com/fongmi/android/tv/bean/Vod.java":'''package com.fongmi.android.tv.bean;
public record Vod(String getId,String getName,String content,java.util.List<String> episodes,Site getSite) {
 public String getSiteKey(){return getSite.key();}public boolean isAction(){return false;}
 public boolean isFolder(){return false;}public String getAction(){throw new AssertionError();}
}''',
"com/fongmi/android/tv/bean/Result.java":'''package com.fongmi.android.tv.bean;
public record Result(java.util.List<Vod> getList){
 public static Result empty(){return new Result(java.util.List.of());}
 public static Result folder(Vod v){throw new AssertionError();}
 public Vod getVod(){return getList.get(0);}
}''',
}
s='''package com.fongmi.android.tv.model;
import com.fongmi.android.tv.Constant;
import com.fongmi.android.tv.bean.*;
import com.fongmi.android.tv.playback.vod.VodDetailResult;
import com.github.catvod.utils.Task;
import java.util.*;
import java.util.concurrent.Callable;
import java.util.function.*;
public final class ProductProbe {
 static final String ID="same-id", NAME="same-title";
 static final Site N=new Site("north"),S=new Site("south");
 static final ArrayDeque<Runnable> main=new ArrayDeque<>();
 record Config(int gen){}
 enum TaskType { DETAIL }
 static final class App { static void post(Runnable r){main.add(r);} }
 static final class Util { static boolean isLeanback(){return true;} }
 static final class VodConfig {
   static final VodConfig conf=new VodConfig();
   Config profile=new Config(1);
   final Map<String,Site> sites=new HashMap<>(Map.of("north",N,"south",S));
   static VodConfig get(){return conf;} Site getSite(String k){return sites.getOrDefault(k,new Site(""));}
   Config getSelectedConfig(){return profile;}
 }
 static final class SiteApi {
   static final String LOCAL="local",PUSH="push";
   static int version=1;
   static Result row(Site site,String name) {
     return new Result(List.of(new Vod(ID,name,site.key()+": synopsis "+version,List.of(site.key()+" ep"+version),site)));
   }
   static Result detailContent(String k,String id,boolean b) throws Exception {
     return detailContent(k,id,b,()->VodConfig.conf.getSite(k));
   }
   static Result detailContent(String k,String id,boolean b,Supplier<Site> s) {
     if(!id.equals(ID)||!s.get().key().equals(k))throw new AssertionError("cross-source lookup");
     return row(s.get(),k+" detail "+version);
   }
 }
 static final class State<T>{
   Consumer<T> observer=x->{};
   T value;
   void setValue(T v){value=v;observer.accept(v);}
   void postValue(T v){setValue(v);}
 }
 record SearchTask(Site site,String keyword,boolean quick,String page) implements Callable<Result> {
   public Result call(){return SiteApi.row(site,keyword);}
 }
 static final class SearchVm {
   final ViewModelSearchRunner searches=new ViewModelSearchRunner();
   final State<List<Result>> groupedSearch=new State<>();
   final boolean collectVideoSources=false;
   [GROUPED]
   [STOP]
 }
 record Collect(Site site,List<Vod> getList) {
   static Collect create(List<Vod> items){return new Collect(items.get(0).getSite(),items);}
 }
 static final class Pages{
   final List<Vod> all=new ArrayList<>();
   final List<Site> sites=new ArrayList<>();
   void appendAll(List<Vod> items){all.addAll(items);}
   void addSite(Collect collect,int p){sites.add(collect.site());}
   void notifyDataSetChanged(){}
 }
 static final class Groups{
   final Pages mPages=new Pages();
   int mDeliveredGroups;
   final Adapter mAdapter=new Adapter();
   [PUBLISH]
 }
 static final class Adapter {int getItemCount(){return 1;}}
 static final class Activity {
   static final int RESULT_OK=1;
   int result; String key,id;
   void setResult(int r){result=r;}
 }
 static final class VideoActivity {
   static void collect(Activity a,String k,Vod v) {
     a.key=k;a.id=v.getId();
   }
 }
 static final class VodActivity {static void start(Activity a,String k,Result b){throw new AssertionError();}}
 static final class CollectFragment {
   final Activity activity=new Activity();Activity requireActivity(){return activity;}
   final ProductProbe mViewModel=new ProductProbe();
   [PICK]
 }
 void action(String site,String action){throw new AssertionError();}
 static final class Vm{
   final ViewModelTaskRunner<TaskType> requestTasks=new ViewModelTaskRunner<>(TaskType.class);
   final State<VodDetailResult> detail=new State<>();
   Result handleError(Throwable e){throw new AssertionError(e);}
   void stopSearch(){}
   [DETAIL]
   [OWNER]
   [CANCEL]
 }
 static final class ExternalPlayback {static void applyTitle(Result r,Object i){}}
 static final class Screen {
   boolean ready=false;
   String key,id=ID;
   final List<Vod> drawn=new ArrayList<>();
   final Progress mBinding=new Progress();
   final Screen mVod=this;
   final ServiceReadyObserver<VodDetailResult> obs=new ServiceReadyObserver<>(this::onDetailObserved);
   interface Observer<T> {void onChanged(T v);}
   static final class Progress{final Progress progressLayout=this;boolean isProgress(){return false;}}
   boolean canDispatch(){return ready;} Object getIntent(){return this;}
   String getVodKey(){return key;} String getVodId(){return id;}
   void renderEmptyDetail(){throw new AssertionError("unexpected empty");}
   void onDetailResult(VodDetailResult d){drawn.add(d.result().getVod());}
   [OBSERVATION]
   [SERVICE]
 }
 static void collectCase()throws Exception{
   SearchVm vm=new SearchVm();Groups out=new Groups();vm.groupedSearch.observer=out::publishGroups;
   vm.searchGrouped(List.of(N,S),NAME);
   finish(1);finish(0);flush();
   ok(out.mPages.all.size()==2&&out.mPages.sites.equals(List.of(S,N)),"both same ID/title provider rows survived");
   for(var item:out.mPages.all) {
     var click=new CollectFragment();click.onItemClick(item);
     ok(click.activity.result==Activity.RESULT_OK&&ID.equals(click.activity.id)
       &&item.getSiteKey().equals(click.activity.key),"ordinary row click keeps "+item.getSiteKey());
   }
   Task.jobs.clear();vm.searchGrouped(List.of(N,S),"retired");finish(0);
   vm.stopSearch();vm.searchGrouped(List.of(N,S),"fresh");Groups newer=new Groups();vm.groupedSearch.observer=newer::publishGroups;
   finish(3);finish(2);flush();
   ok(newer.mPages.all.size()==2&&newer.mPages.all.stream().allMatch(v->"fresh".equals(v.getName())),
      "queued old response cannot enter new search");
 }
 static void detailCase()throws Exception{
   Task.jobs.clear(); Vm vm=new Vm(); Screen screen=new Screen();vm.detail.observer=screen.obs::onChanged;
   screen.key="north";vm.detailContent("north",ID,false);finish(0);
   screen.key="south";vm.cancelContent();vm.detailContent("south",ID,false);SiteApi.version=2;
   finish(1);flush();screen.ready=true;screen.obs.dispatch();
   ok(screen.drawn.size()==1&&screen.drawn.get(0).content().equals("south: synopsis 2")
      &&screen.drawn.get(0).episodes().equals(List.of("south ep2"))
      &&screen.drawn.get(0).getName().equals("south detail 2"),"same raw ID cannot replace newer station fields");
   screen.obs.onChanged(new VodDetailResult("north",ID,SiteApi.row(N,"older")));
   ok(screen.drawn.size()==1,"same id but different key rejected after service delivery");
   Task.jobs.clear(); screen.ready=false;screen.key="north";vm.detailContent("north",ID,false);finish(0);flush();
   vm.cancelContent();vm.detailContent("north",ID,false);
   screen.ready=true;screen.obs.dispatch();
   ok(screen.drawn.size()==1,"cancel and re-open same key and id clears deferred detail");
   SiteApi.version=3;
   finish(1);flush();
   ok(screen.drawn.size()==2&&screen.drawn.get(1).getName().equals("north detail 3")&&
      screen.drawn.get(1).content().equals("north: synopsis 3")&&screen.drawn.get(1).episodes().equals(List.of("north ep3")),
      "fresh reopened key/id alone renders new title synopsis episodes");
   Task.jobs.clear(); vm.detailContent("north",ID,false);finish(0);
   vm.cancelContent();vm.detailContent("north",ID,false);
   flush();
   ok(screen.drawn.size()==2,"same key/id queued detail cannot overwrite while new request is loading");
 }
 static int totals;
 static void ok(boolean v,String label){if(!v)throw new AssertionError(label);totals++;System.out.println("PASS "+label);}
 static void finish(int i)throws Exception{Task.jobs.get(i).finish();}
 static void flush(){while(!main.isEmpty())main.removeFirst().run();}
 public static void main(String[] args)throws Exception{collectCase();detailCase();System.out.println("V09 EXACT PRODUCT JVM "+totals+"/9; no Android");}
}
'''
subs={
 "GROUPED":("SiteViewModel",r"public void searchGrouped\(List<Site> sites, String keyword\)"),
 "STOP":("SiteViewModel",r"public void stopSearch\(\)"),
 "PUBLISH":("CollectActivity",r"private void publishGroups\(List<Result> groups\)"),
 "PICK":("CollectFragment",r"public void onItemClick\(Vod item\)"),
 "DETAIL":("VideoViewModel",r"public void detailContent\(String key, String id, boolean builtin\)"),
 "OWNER":("VideoViewModel",r"private record DetailOwner\(String key, Config profile, Site site\)"),
 "CANCEL":("VideoViewModel",r"public void cancelContent\(\)"),
 "OBSERVATION":("VideoActivity",r"private void onDetailObserved\(VodDetailResult result\)"),
 "SERVICE":("PlaybackActivity",r"private final class ServiceReadyObserver<T> implements Observer<T>"),
}
for key,(f,m) in subs.items():
    meth=projected(f,m)
    assert "[%s]"%key in s
    s=s.replace("[%s]"%key,meth)
# Keep the actual SiteApi attribution in the reviewed package, independently of the stub.
assert 'for (Vod vod : result.getList()) vod.setSite(site);' in src("SiteApi")
assert 'mAdapter.get(0).getList().addAll(items);' in src("CollectActivity")
S["com/fongmi/android/tv/model/ProductProbe.java"]=s
# Result page count and State<Search> are inert here; neither changes the extracted methods.
S["com/fongmi/android/tv/bean/Result.java"]=S["com/fongmi/android/tv/bean/Result.java"].replace(
    'public Vod getVod()', 'public int getPageCount(){return 1;} public Vod getVod()')
S["com/fongmi/android/tv/model/ProductProbe.java"]=S["com/fongmi/android/tv/model/ProductProbe.java"].replace(
    'final boolean collectVideoSources=false;', 'final State<Result> search=new State<>(); final boolean collectVideoSources=false;')
for f in ("ViewModelTaskRunner","ViewModelSearchRunner","VodDetailResult"):
    place="playback/vod" if f=="VodDetailResult" else "model"
    S["com/fongmi/android/tv/"+place+"/"+f+".java"]=src(f)

with TemporaryDirectory(prefix="v09-exact-java-") as tmp:
    path=Path(tmp)
    def build(mutant=""):
        for item,value in S.items():
            here=path/item
            here.parent.mkdir(parents=True,exist_ok=True)
            if mutant=="search" and item.endswith("ViewModelSearchRunner.java"):
                value=value.replace("if (epoch.get() == current) onResult.accept(result);","onResult.accept(result);")
            if mutant=="detail" and item.endswith("ViewModelTaskRunner.java"):
                value=value.replace("if (taskId.get() == currentId) onSuccess.accept(result);","onSuccess.accept(result);")
            here.write_text(value)
        subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17",
                        "-Xlint:all,-options","-Werror","-d",path,*[path/name for name in S]],check=True,timeout=20)
        return subprocess.run(["java","-cp",path,"com.fongmi.android.tv.model.ProductProbe"],timeout=10,text=True,capture_output=True)
    exact=build();print(exact.stdout,end="")
    if exact.returncode!=0:sys.exit(exact.stderr)
    assert "9/9" in exact.stdout
    wrong=build("search")
    assert wrong.returncode!=0 and "queued old response cannot enter new search" in wrong.stderr
    print("V09 negative control: disabling only the projected search epoch causes actual assertion failure")
    stale=build("detail")
    assert stale.returncode!=0 and "same key/id queued detail cannot overwrite" in stale.stderr
    print("V09 negative control: disabling only the projected content generation causes actual assertion failure")
