#!/usr/bin/env python3
"""Actual async source submission/completion and Live entry/publication methods.
Deterministic executor/store and catalog-validation boundaries; not Android.
The real HTTP parser suite and full ordinary UI regression remain separate.
"""
from pathlib import Path
import subprocess,tempfile
R=Path(__file__).resolve().parents[2];B=R/'tv/overrides/app/src/main/java/com/fongmi/android/tv/api/config'
def method(s,anchor):
 assert s.count(anchor)==1,anchor
 start=s.index(anchor);end=s.index('{',start)+1;depth=1
 while depth:depth+=(s[end]=='{')-(s[end]=='}');end+=1
 return s[start:end]
b=(B/'BaseConfig.java').read_text();l=(B/'LiveConfig.java').read_text()
base='\n'.join(method(b,a) for a in [
 'public final BooleanSupplier currentLoad(', 'protected final BooleanSupplier loadOwner(',
 'public void load(Callback callback)', 'public void loadWithNetworkNotice(', 'protected final BooleanSupplier loadOwned(',
 'protected final BooleanSupplier loadCandidate(', 'protected void candidateStarted()',
 'private BooleanSupplier submitLoad(Config selected, Callback callback, Runnable disconnected)',
 'private BooleanSupplier submitLoad(Config selected, Callback callback, Runnable disconnected, boolean candidate)',
 'public void cancel()', 'private void loadConfig(', 'private void completeLoad(', 'protected boolean persistCompletedSelection()',
 'private void markLoadCompleted(', 'protected boolean isCanceled(', 'protected final void changeLoadSelection(',
 'protected final BooleanSupplier selectionOwner(', 'protected final <T> T publishLoad(', 'protected final void invalidateLoadSelection('])
live='\n'.join(method(l,a) for a in ['public static void load(Config config, Callback callback)', 'protected void candidateStarted()', 'private void acceptCatalogSelection('])
java=r'''
import java.util.*;import java.util.concurrent.*;import java.util.concurrent.atomic.*;import java.util.function.*;
import java.io.InterruptedIOException;import java.net.SocketTimeoutException;
class LiveCandidate {
 static int checks;static void yes(boolean v){checks++;if(!v)throw new AssertionError("candidate check "+checks);}
 static class App{static final Queue<Runnable> q=new ArrayDeque<>();static void post(Runnable r){q.add(r);}static void drain(){while(!q.isEmpty())q.remove().run();}}
 static class Task{static final Queue<FutureTask<Void>> q=new ArrayDeque<>();static Future<?> submit(Runnable r){var f=new FutureTask<Void>(r,null);q.add(f);return f;}static void drain(){while(!q.isEmpty())q.remove().run();}}
 static class Server{static final Server s=new Server();static Server get(){return s;}void start(){}}
 static class OkHttp{static void cancel(String t){}}
 static class TextUtils{static boolean isEmpty(String s){return s==null||s.isEmpty();}}
 static class R{static class string{static final int error_config_get=1;}}
 static class Notify{static void show(String s){}static String getError(int code,Throwable e){return "rejected";}}
 static class Callback{int started,success,errors;void start(){started++;}void success(){success++;}void error(String s){errors++;}}
 static class Config{
  static int inserts,updates;static String selected;int id;String url;boolean valid;
  Config(int id,String u,boolean good){this.id=id;url=u;valid=good;}
  int getId(){return id;}void setId(int n){id=n;}String getUrl(){return url;}String getNotice(){return "";}int getType(){return 1;}boolean isEmpty(){return url.isEmpty();}
  static Config find(String url,int type){inserts++;return new Config(100+inserts,url,true);}
  Config update(){updates++;selected=url;return this;}
  public boolean equals(Object o){return o instanceof Config c&&c.id==id;}
 }
 static class VodConfig{static String getUrl(){return "vod";}}
 static abstract class BaseConfig{
  static final int VOD=0,LIVE=1,WALL=2;
  private final AtomicInteger taskId=new AtomicInteger();private final Object loadLock=new Object();protected volatile Config config;
  private volatile Future<?> future;private volatile int completedLoadId;private volatile Object loadSelection=new Object();private volatile Object completedSelection;
  interface NoticeLoad{Runnable load(Config c,BooleanSupplier current)throws Throwable;}
  abstract NoticeLoad noticeLoad();String getTag(){return "owned source";}void cancelLoad(){}void postEvent(){}
  Config getConfig(){return config;}
  BASE
 }
 static class LiveConfig extends BaseConfig{
  static LiveConfig instance;static LiveConfig get(){return instance;}
  String home;BooleanSupplier homeSelection;boolean sync;int reads;
  LiveConfig clear(){changeLoadSelection(()->home=null);return this;}
  LiveConfig config(Config c){changeLoadSelection(()->config=c);return this;}
  LIVE
  NoticeLoad noticeLoad(){return (input,current)->{
   reads++;
   if(!input.valid)throw new java.io.IOException("authored invalid content");
   publishLoad(current,()->{acceptCatalogSelection(input);home=input.url;homeSelection=selectionOwner();return null;});
   return null;
  };}
  void replace(Config c){changeLoadSelection(()->{config=c;home=c.url;homeSelection=selectionOwner();});}
 }
 static LiveConfig seed(){Task.q.clear();App.q.clear();Config.inserts=Config.updates=0;Config.selected="a";LiveConfig f=new LiveConfig();LiveConfig.instance=f;f.replace(new Config(1,"a",true));return f;}
 public static void main(String[]args){
  LiveConfig f=seed();Config a=f.getConfig();Callback bad=new Callback();LiveConfig.load(new Config(0,"bad",false),bad);
  yes(f.getConfig()==a&&f.home.equals("a")&&Config.inserts==0&&Config.updates==0);yes(bad.started==1&&f.homeSelection.getAsBoolean());
  Task.drain();App.drain();yes(bad.errors==1&&bad.success==0&&f.getConfig()==a&&f.home.equals("a")&&Config.selected.equals("a"));yes(Config.inserts==0&&Config.updates==0);
  Callback b=new Callback(),c=new Callback();LiveConfig.load(new Config(0,"b",true),b);LiveConfig.load(new Config(0,"c",true),c);yes(f.getConfig()==a&&Config.inserts==0);
  Task.drain();yes(f.home.equals("c")&&f.getConfig().getId()>0&&Config.selected.equals("c"));yes(Config.inserts==1&&Config.updates==1&&f.reads==2);
  App.drain();yes(b.success==0&&b.errors==0&&c.success==1&&c.errors==0);
  Config saved=f.getConfig();Callback late=new Callback();LiveConfig.load(new Config(0,"d",true),late);Task.drain();yes(f.home.equals("d")&&Config.selected.equals("d"));
  Callback newer=new Callback();LiveConfig.load(new Config(0,"newer-bad",false),newer);App.drain();yes(late.success==0);Task.drain();App.drain();yes(newer.errors==1&&f.home.equals("d")&&Config.selected.equals("d"));
  int writes=Config.updates;Callback canceled=new Callback();LiveConfig.load(new Config(0,"canceled",true),canceled);f.cancel();Task.drain();App.drain();yes(f.home.equals("d")&&writes==Config.updates&&canceled.success==0);
  Callback restored=new Callback();LiveConfig.load(new Config(0,"late-after-restore",true),restored);f.replace(saved);Task.drain();App.drain();yes(f.getConfig()==saved&&f.home.equals("c")&&restored.success==0&&writes==Config.updates);
  Callback same=new Callback();Config copy=new Config(saved.id,saved.url,true);LiveConfig.load(copy,same);yes(f.getConfig()==saved);Task.drain();App.drain();yes(f.getConfig()==copy&&same.success==1&&Config.inserts==2);
  try{f.loadCandidate(null,new Callback());throw new AssertionError("null candidate accepted");}catch(IllegalArgumentException expected){checks++;}
  // The explicit empty-source operation still goes through the old clear path.
  Callback clear=new Callback();LiveConfig.load(new Config(0,"",false),clear);yes(f.home==null&&f.getConfig().url.isEmpty());Task.drain();App.drain();yes(clear.errors==1);
  // Non-candidate ordinary reload remains compatible with already selected config.
  f=seed();Callback reload=new Callback();f.load(reload);Task.drain();App.drain();yes(reload.success==1&&f.getConfig().url.equals("a"));
  System.out.println("TV598_LIVE_CANDIDATE "+checks+" exact submission/completion checks; inert executor/store/validation boundary, NOT Android");
 }
}
'''.replace('  BASE',base).replace('  LIVE',live)
with tempfile.TemporaryDirectory(prefix='tv598-live-candidate-') as tmp:
 root=Path(tmp);source=root/'LiveCandidate.java'
 def execute(code,folder):
  source.write_text(code);out=root/folder;out.mkdir()
  subprocess.run(['java','-m','jdk.compiler/com.sun.tools.javac.Main','-d',str(out),str(source)],check=True,timeout=25)
  return subprocess.run(['java','-cp',str(out),'LiveCandidate'],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=20)
 good=execute(java,'normal');print(good.stdout);assert good.returncode==0
 bad=execute(java.replace('else get().loadCandidate(config, callback);','else get().clear().config(config).load(callback);'),'negative')
 assert bad.returncode and 'candidate check 1' in bad.stdout
 print('TV598_LIVE_CANDIDATE_EAGER_REPLACEMENT_NEGATIVE_REJECTED')
