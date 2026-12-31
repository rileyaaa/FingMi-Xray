#!/usr/bin/env python3
"""Actual protected replay formatting/admission; inert provider values, no sockets."""
from pathlib import Path
import hashlib,os,subprocess,tempfile,urllib.request
R=Path(__file__).resolve().parents[2];O=R/'tv/overrides'
s=(O/'app/src/main/java/com/fongmi/android/tv/api/LiveApi.java').read_text()
def method(a):
 assert s.count(a)==1;start=s.index(a);end=s.index('{',start)+1;depth=1
 while depth:depth+=(s[end]=='{')-(s[end]=='}');end+=1
 return s[start:end].replace('@NonNull ','')
actual='\n'.join(method(a)for a in ('public static Result getUrl(@NonNull Channel item,@NonNull EpgData data,LiveSourceAdmission.Ticket ticket)','private static Result resolveUrl('))
java=r'''
import java.io.*;import java.util.*;import java.util.concurrent.CancellationException;
import com.fingmi593.tv.ProtectedCatchup;import com.fongmi.android.tv.bean.*;import com.fongmi.android.tv.playback.live.LiveSourceAdmission;
public class ProtectedReplay {
 static int checks;static void yes(boolean v){checks++;if(!v)throw new AssertionError("check="+checks);}
 interface Attempt{void run()throws Exception;}static void reject(Attempt a)throws Exception{try{a.run();throw new AssertionError("unsafe replay accepted");}catch(IllegalArgumentException expected){checks++;}}
 static Catchup template(String type,String text){Catchup c=Catchup.create();c.setType(type);c.setSource(text);return c;}
 static EpgData airing(){EpgData d=new EpgData();d.setStartTime(1710000000000L);d.setEndTime(1710000600000L);return d;}
 static class Channel{Catchup c;String url="https://media.example.com/entry.strm";int auth;Channel(Catchup c){this.c=c;}Channel playbackSource(){return this;}Catchup getCatchup(){return c;}boolean isRtsp(){return false;}void applyAuth(Result r){auth++;}Result result(){return new Result(url);}}
 static class Result{String url;LiveSourceAdmission.Ticket held;ProtectedCatchup replay;boolean timeshift=true;Result(String u){url=u;}Result getUrl(){return this;}String uri(){return url;}String v(){return url;}String getRealUrl(){return url;}void setUrl(String v){url=v;}void setHeldRemoteStrm(LiveSourceAdmission.Ticket t){held=t;}LiveSourceAdmission.Ticket getHeldRemoteStrm(){return held;}void setHeldCatchup(ProtectedCatchup p){replay=p;}void setParse(int p){}void setTimeshift(Object o){timeshift=false;}void setRtspRange(String s){throw new AssertionError();}}
 static class Strm{static boolean isRemotePointer(String u){return u.endsWith(".strm");}}
 static class Source{static Source s=new Source();static int requests;static boolean lastProtected;static Source get(){return s;}static boolean isPush(String s){return false;}void stop(){}String fetch(Result r,boolean protectedRoute){lastProtected=protectedRoute;requests++;return "https://media.example.com/live.m3u8";}}
 static class BaseLoader{static BaseLoader get(){return new BaseLoader();}void requireProxy(String s){}}
 static class RtspMediaSource{static String formatClockRange(long s,long e){throw new AssertionError();}}
 @METHODS@
 public static void main(String[]args)throws Exception{
  Catchup c=template("append","?from={utc}&to=${end}");EpgData d=airing();ProtectedCatchup p=ProtectedCatchup.capture(c,d);c.setSource("http://127.0.0.1/changed");d.setStartTime(1);d.setEndTime(2);
  Map<String,String>h=new HashMap<>();h.put("Authorization","synthetic-secret");var t=p.apply("https://media.example.com/live?key=x#local",h,false);
  yes(t.address().equals("https://media.example.com/live?key=x&from=1710000000&to=1710000600#local"));yes(!t.clearAuth()&&t.headers().equals(h));h.clear();yes(t.headers().size()==1);yes(!t.toString().contains("secret")&&!t.toString().contains("media.example.com"));
  yes(p.apply("https://media.example.com/live",Map.of("X-Token","x"),true).headers().isEmpty());
  for(String target:List.of("https://other.example.com/replay?from={utc}","https://media.example.com:8443/replay?from={utc}")){
   var x=ProtectedCatchup.capture(template("default",target),airing()).apply("https://media.example.com/live",Map.of("X-Token","x"),false);yes(x.clearAuth()&&x.headers().isEmpty());
  }
  for(String target:List.of("http://media.example.com/replay","https://127.0.0.1/replay","https://localhost/replay","https://user:pass@media.example.com/replay","file:///tmp/replay","rtsp://media.example.com/replay","https://media.example.com/nested.strm"))
   reject(()->ProtectedCatchup.capture(template("default",target),airing()).apply("https://media.example.com/live",Map.of(),false));
  EpgData invalid=airing();invalid.setEndTime(1);reject(()->ProtectedCatchup.capture(template("append","?s={utc}"),invalid));
  Channel channel=new Channel(template("append","?from={utc}&to=${end}"));var owner=new LiveSourceAdmission.Owner();var lease=owner.replace(true);
  Result r=getUrl(channel,airing(),lease);yes(r.held==lease&&r.replay!=null&&r.url.equals(channel.url)&&Source.requests==0&&channel.auth==1&&!r.timeshift);
  yes(r.replay.apply("https://media.example.com/stream",Map.of(),false).address().endsWith("from=1710000000&to=1710000600"));
  owner.retire();try{getUrl(channel,airing(),lease);throw new AssertionError("stale source admitted");}catch(CancellationException expected){checks++;}
  var direct=owner.replace(false);r=getUrl(channel,airing(),direct);yes(r.held==null&&r.replay==null&&Source.requests==1&&r.url.contains("/live.m3u8?from=")&&!Source.lastProtected);
  channel.url="https://media.example.com/stream.mp4";lease=owner.replace(true);r=getUrl(channel,airing(),lease);yes(r.held==null&&Source.requests==2&&Source.lastProtected);
  System.out.println("TV598_PROTECTED_CATCHUP "+checks+" CHECKS ACTUAL_FORMAT_AND_LIVE_ADMISSION_INERT_VALUES_NO_NETWORK");
 }
}
'''.replace('@METHODS@',actual)
with tempfile.TemporaryDirectory(prefix='tv598-protected-replay-')as folder:
 root=Path(folder);jars=[]
 for line in (R/'scripts/tv598/epg-jars.lock').read_text().splitlines():
  digest,size,origin,path=line.split();assert origin=='central';raw=urllib.request.urlopen('https://repo.maven.apache.org/maven2/'+path,timeout=30).read(int(size)+1);assert len(raw)==int(size)and hashlib.sha256(raw).hexdigest()==digest
  p=root/Path(path).name;p.write_bytes(raw);jars.append(str(p))
 fixtures={'android/text/TextUtils.java':'package android.text;public class TextUtils{public static boolean isEmpty(CharSequence s){return s==null||s.length()==0;}}','android/util/Log.java':'package android.util;public class Log{public static int w(String t,String s){return 0;}}','com/fongmi/android/tv/bean/EpgData.java':'package com.fongmi.android.tv.bean;public class EpgData{long start,end;public long getStartTime(){return start;}public long getEndTime(){return end;}public void setStartTime(long v){start=v;}public void setEndTime(long v){end=v;}public boolean isValidRange(){return start>0&&end>start;}}','ProtectedReplay.java':java}
 files=[]
 for n,text in fixtures.items():p=root/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(text);files.append(p)
 ui=(O/'app/src/leanback/java/com/fongmi/android/tv/ui/activity/LiveActivity.java').read_text();anchor='private void startHeldLivePointer(';assert ui.count(anchor)==1;start=ui.index(anchor);end=ui.index('{',start)+1;depth=1
 while depth:depth+=(ui[end]=='{')-(ui[end]=='}');end+=1
 p=root/'ProtectedCatchupUi.java';p.write_text((R/'scripts/tv598/ProtectedCatchupUi.java.in').read_text().replace('@METHOD@',ui[start:end]));files.append(p)
 p=root/'com/github/catvod/utils/Auth.java';p.parent.mkdir(parents=True,exist_ok=True);p.write_text('package com.github.catvod.utils;public class Auth{public static class Context{public static final Context NONE=new Context();}}');files.append(p)
 files+=[O/'app/src/main/java/com/fongmi/android/tv/bean/Catchup.java',O/'app/src/main/java/com/fongmi/android/tv/playback/live/LiveSourceAdmission.java',O/'tv-extension/src/main/java/com/fingmi593/policy/RemoteMediaAddress.java',O/'app/src/leanback/java/com/fingmi593/tv/ProtectedStrmReader.java']
 source=O/'app/src/leanback/java/com/fingmi593/tv/ProtectedCatchup.java';cp=os.pathsep.join(jars)
 def run(p,out):
  subprocess.run(['javac','--release','21','-cp',cp,'-d',str(out),*map(str,files),str(p)],check=True)
  return subprocess.run(['java','-cp',str(out)+os.pathsep+cp,'ProtectedReplay'],text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=15)
 good=run(source,root/'classes');print(good.stdout,end='');assert good.returncode==0
 subprocess.run(['java','-cp',str(root/'classes')+os.pathsep+cp,'ProtectedCatchupUi'],check=True,timeout=15)
 original=source.read_text();before='crossed ? Map.of() : Map.copyOf(headers)';assert original.count(before)==1;p=root/'ProtectedCatchup.java';p.write_text(original.replace(before,'Map.copyOf(headers)'))
 bad=run(p,root/'bad');assert bad.returncode and 'AssertionError'in bad.stdout
 print('TV598_PROTECTED_CATCHUP_CROSS_ORIGIN_NEGATIVE_REJECTED')
 ui_path=root/'ProtectedCatchupUi.java';original_ui=ui_path.read_text();before='if (!held.isCurrent() || !isBindingOwner()) return;';assert original_ui.count(before)==1
 ui_path.write_text(original_ui.replace(before,''));still=run(source,root/'late');assert still.returncode==0
 bad=subprocess.run(['java','-cp',str(root/'late')+os.pathsep+cp,'ProtectedCatchupUi'],text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=15)
 assert bad.returncode and 'AssertionError'in bad.stdout
 print('TV598_PROTECTED_CATCHUP_LATE_UI_NEGATIVE_REJECTED')
