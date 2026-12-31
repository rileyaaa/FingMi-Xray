#!/usr/bin/env python3
"""Compile actual Home config callback together with its unrelated cast overload."""
from pathlib import Path
import tempfile,subprocess
R=Path(__file__).resolve().parents[2]
s=(R/'tv/overrides/app/src/leanback/java/com/fongmi/android/tv/ui/activity/HomeActivity.java').read_text()
def method(a):
 assert s.count(a)==1;start=s.index(a);end=s.index('{',start)+1;depth=1
 while depth:depth+=(s[end]=='{')-(s[end]=='}');end+=1
 return s[start:end]
actual='\n'.join(method(a) for a in ('private Callback getCallback()','private Callback getHomeCallback('))
java=r'''
import java.util.*;import java.util.function.*;
public class HomeActivity {
 static int checks;static void yes(boolean v){checks++;if(!v)throw new AssertionError("check="+checks);}
 interface Callback{void success();void error(String m);}static class CastEvent{}
 private Callback getCallback(CastEvent e){throw new AssertionError("wrong overload");}
 static class Config{String url="http://fixture.invalid/";String getUrl(){return url;}}
 static class Site{boolean empty;boolean isEmpty(){return empty;}}
 static class VodConfig{static VodConfig c=new VodConfig();Config source=new Config();static VodConfig get(){return c;}Config getSelectedConfig(){return source;}BooleanSupplier currentLoad(Config s){return ()->s==source;}}
 static class Notify{static void show(String m){}}
 static class TvNetworkRecovery{static int ready;static void ownerReady(HomeActivity h){ready++;}}
 static class Model{int calls;Consumer<Boolean>done;void refreshHomeContent(Site site,Consumer<Boolean> c){calls++;done=c;}}
 Model mViewModel=new Model();Site site=new Site();boolean destroyed,finishing,actionReady,homeResumed=true;BooleanSupplier returnedHomeLoad,retryHomeConfig;
 Site getHome(){return site;}boolean isDestroyed(){return destroyed;}boolean isFinishing(){return finishing;}void onConfigReady(){actionReady=true;}
 @METHODS@
 static HomeActivity fresh(){VodConfig.c=new VodConfig();return new HomeActivity();}
 public static void main(String[]args){
  HomeActivity h=fresh();h.getCallback().success();yes(h.actionReady&&h.mViewModel.calls==0);
  List<Boolean>done=new ArrayList<>();h=fresh();Callback c=h.getHomeCallback(done::add);c.success();yes(h.mViewModel.calls==1&&done.isEmpty());h.mViewModel.done.accept(true);yes(done.equals(List.of(true)));
  for(int mode=0;mode<5;mode++){
   h=fresh();done.clear();c=h.getHomeCallback(done::add);
   switch(mode){case 0->h.homeResumed=false;case 1->VodConfig.get().source=new Config();case 2->VodConfig.get().source.url="http://changed.invalid/";case 3->h.site.empty=true;case 4->h.destroyed=true;}
   c.success();yes(done.equals(List.of(false))&&h.mViewModel.calls==0);
  }
  h=fresh();done.clear();c=h.getHomeCallback(done::add);c.error("synthetic");yes(done.equals(List.of(false))&&h.retryHomeConfig.getAsBoolean());VodConfig.get().source.url="http://changed.invalid/";yes(!h.retryHomeConfig.getAsBoolean());
  System.out.println("TV598_HOME_CONFIG_CALLBACK "+checks+" CHECKS INERT_CONFIG_NOT_ANDROID");
 }
}
'''.replace('@METHODS@',actual)
with tempfile.TemporaryDirectory(prefix='tv598-home-callback-')as f:
 p=Path(f)/'HomeActivity.java';p.write_text(java);subprocess.run(['javac','--release','21','-d',f,str(p)],check=True);subprocess.run(['java','-cp',f,'HomeActivity'],check=True,timeout=15)
