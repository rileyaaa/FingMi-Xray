#!/usr/bin/env python3
"""Execute exact current Home completion method; task delivery/value doubles only."""
from pathlib import Path
import subprocess,tempfile
R=Path(__file__).resolve().parents[2]
def method(s,a):
 assert s.count(a)==1;start=s.index(a);end=s.index('{',start)+1;depth=1
 while depth:depth+=(s[end]=='{')-(s[end]=='}');end+=1
 return s[start:end]
s=(R/'tv/overrides/app/src/main/java/com/fongmi/android/tv/model/SiteViewModel.java').read_text()
actual='\n'.join(method(s,a) for a in ('public void refreshHomeContent(Site site, Consumer<Boolean> completion)','private boolean currentHome(','private boolean ownsHome('))
java=r'''
import java.util.*;import java.util.concurrent.*;import java.util.function.*;
public class HomeTask {
 static int checks;static void yes(boolean v){checks++;if(!v)throw new AssertionError("check="+checks);}
 static class Config{}static class Site{boolean empty;boolean isEmpty(){return empty;}}
 static class Result{int code;int getCode(){return code;}}
 static class Util{static boolean isLeanback(){return true;}}
 static class VodConfig{static VodConfig value=new VodConfig();Config profile=new Config();Site site=new Site();static VodConfig get(){return value;}Config getSelectedConfig(){return profile;}Site getHome(){return site;}}
 static class Constant{static long TIMEOUT_VOD=30000;}
 enum TaskType{RESULT}
 static class SiteApi{static int calls;static Site requested;static Result value=new Result();static Result homeContentForRecovery(Site s){calls++;requested=s;return value;}}
 static class Task{Callable<Result> call;Consumer<Result>success;Consumer<Throwable>error;int submits;void execute(TaskType type,long timeout,Callable<Result>c,Consumer<Result>s,Consumer<Throwable>e){yes(type==TaskType.RESULT&&timeout==30000);call=c;success=s;error=e;submits++;}}
 Task tasks=new Task();int publications,errors;boolean changeDuringPublish;
 void onHomeContent(Config p,Site s,Result r,boolean categories){yes(categories&&ownsHome(p,s));publications++;if(changeDuringPublish)VodConfig.get().profile=new Config();}
 void handleHomeError(Config p,Site s,Throwable e){yes(ownsHome(p,s));errors++;}
 @METHODS@
 static HomeTask fresh(){VodConfig.value=new VodConfig();SiteApi.calls=0;SiteApi.requested=null;SiteApi.value=new Result();return new HomeTask();}
 public static void main(String[] args)throws Exception{
  HomeTask m=fresh();Site site=VodConfig.get().site;List<Boolean>done=new ArrayList<>();m.refreshHomeContent(site,done::add);yes(done.isEmpty()&&m.publications==0&&m.tasks.submits==1);m.tasks.success.accept(m.tasks.call.call());yes(done.equals(List.of(true))&&m.publications==1&&SiteApi.requested==site&&SiteApi.calls==1);
  m=fresh();site=VodConfig.get().site;done.clear();m.refreshHomeContent(site,done::add);VodConfig.get().profile=new Config();m.tasks.success.accept(new Result());yes(done.equals(List.of(false))&&m.publications==0);
  m=fresh();site=VodConfig.get().site;done.clear();m.refreshHomeContent(site,done::add);VodConfig.get().site=new Site();m.tasks.success.accept(new Result());yes(done.equals(List.of(false))&&m.publications==0);
  m=fresh();site=VodConfig.get().site;done.clear();m.refreshHomeContent(site,done::add);m.tasks.error.accept(new java.io.IOException());yes(done.equals(List.of(false))&&m.errors==1);
  m=fresh();site=VodConfig.get().site;done.clear();m.refreshHomeContent(site,done::add);VodConfig.get().profile=new Config();m.tasks.error.accept(new java.io.IOException());yes(done.equals(List.of(false))&&m.errors==0);
  m=fresh();site=VodConfig.get().site;done.clear();site.empty=true;m.refreshHomeContent(site,done::add);yes(done.equals(List.of(false))&&m.tasks.submits==0);
  m=fresh();done.clear();m.refreshHomeContent(new Site(),done::add);yes(done.equals(List.of(false))&&m.tasks.submits==0);
  m=fresh();site=VodConfig.get().site;done.clear();m.refreshHomeContent(site,done::add);Result error=new Result();error.code=1;m.tasks.success.accept(error);yes(done.equals(List.of(false)));
  m=fresh();site=VodConfig.get().site;done.clear();m.changeDuringPublish=true;m.refreshHomeContent(site,done::add);m.tasks.success.accept(new Result());yes(done.equals(List.of(false))&&m.publications==1);
  m=fresh();site=VodConfig.get().site;done.clear();m.refreshHomeContent(site,done::add);VodConfig.get().profile=new Config();try{m.tasks.call.call();throw new AssertionError("old request sent");}catch(CancellationException expected){yes(SiteApi.calls==0);}
  System.out.println("TV598_HOME_TASK "+checks+" CHECKS INERT_TASK_AND_VALUES_NOT_ANDROID");
 }
}
'''.replace('@METHODS@',actual)
with tempfile.TemporaryDirectory(prefix='tv598-home-task-')as folder:
 root=Path(folder);p=root/'HomeTask.java'
 def run(text,out):
  p.write_text(text);subprocess.run(['javac','--release','21','-d',str(out),str(p)],check=True)
  return subprocess.run(['java','-cp',str(out),'HomeTask'],text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=15)
 good=run(java,root/'good');print(good.stdout,end='');assert good.returncode==0
 before='if (!ownsHome(profile, site)) { completion.accept(false); return; }';assert java.count(before)==1
 bad=run(java.replace(before,''),root/'negative');assert bad.returncode and 'AssertionError'in bad.stdout
 print('TV598_HOME_TASK_OWNER_NEGATIVE_REJECTED')
