"""Normal catalogue refresh of the already-playing TV episode.
Exact request/state/preloader classes and controller methods; no Android or native engine.
Real synthetic localhost body per queued episode.
"""
from hashlib import sha1
from pathlib import Path
import runpy,subprocess,sys,tempfile

D=Path(__file__).resolve().parent
R=D.parents[1]
A=R/"app/src/main/java/com/fongmi/android/tv"
SRC="playback/vod/"
PKG="com/fongmi/android/tv/"
PINS={
 SRC+"VodPlaybackController.java":"1f63ec056dc2c1c59e0e3396c3096b1fde9464e8",
 SRC+"VodPreloader.java":"7f6737b192e97d575b9f18a11f733223c577a315",
 SRC+"VodPlaybackState.java":"dc239333c177b1f947b13e6e782665111e83f58d",
 SRC+"VodPlayRequest.java":"cd1237a11876e51c47200a6aec0cebc9975cf3fb",
 SRC+"VodPlaybackHost.java":"fe773a3e0080c59a6a35838f9f07c12f0d02c66a",
 SRC+"VodDataSource.java":"f770d40a46303a08030c557ad0b5370740bc0c5f",
 SRC+"VodDetailResult.java":"879efb0c336e5b0b6acd3eb22339bae6826d2434",
 "playback/PlaybackResult.java":"915a5a2c2fa32f293ed7d4d7635692b804252995",
 "bean/Flag.java":"927cb12be43a80c5c6b376bcc8168db9cec7b66f",
}
def oid(data):return sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()
def pinned(p):
    b=(A/p).read_bytes()
    if oid(b)!=PINS[p]:raise ValueError("Review exact stock product first: "+p)
    return b.decode()
original=sys.argv[1:]==["--expect-pinned-original"]
entry=(R/"app/src/leanback/java/com/fongmi/android/tv/ui/activity/VideoActivity.java").read_bytes()
if (oid(entry)!=("1b3d3610e4a200af4356a546b3a650789e7fbee6" if original else "abebe7e0151f71dd6f346e0b366e1a11e2bf47d4") or
        b"RefreshEvent.Type.DETAIL) mVod.requestDetail();" not in entry or
        b"mVod.onDetailResult(result);" not in entry):
    raise ValueError("Review the current ordinary detail-refresh entry")
F=runpy.run_path(str(D/"tv-source.py"))
if sys.argv[1:] and (not original or oid((D/"tv-source.py").read_bytes())!="7263124fa3c839d04ed2dda4eb4e33b04e70359e"):
    raise SystemExit("Exact baseline required")
controller=F["vod_automatic_fallback_player"](pinned(SRC+"VodPlaybackController.java"))
if not original:controller=F["vod_detail_preload_owner"](controller)
def method(source,start):
    i=source.index(start);j=source.index("{",i);n=1
    for k in range(j+1,len(source)):
        n+=(source[k]=="{")-(source[k]=="}")
        if not n:return source[i:k+1]
    raise AssertionError(start)
methods=("public void onDetailResult(","private void detailLoaded(","private History applyDetail(","private void restoreDetail(",
    "private boolean restorePlaybackSelection(","public void reverseEpisode(","private void reverseEpisodes(",
    "public void onPreloadTransition(", "public void requestDetail(", "public void reset(")
flag=pinned("bean/Flag.java")
flag_methods="\n".join(method(flag,m) for m in ("public void setSelected(Flag item)","private void setSelected(Episode episode)",
    "public void toggle(boolean selected, Episode episode)"))
FOLDER=D/"vod-catalogue-preload"
fixture=(FOLDER/"fixture.java.in").read_text().replace("/*CONTROLLER*/","\n".join(method(controller,m) for m in methods))
if original:
    fixture=fixture.replace("/*DEFERRED*/","").replace("/*EXACT_MANAGER_GUARD*/","boolean hasUncommittedCataloguePreload(){return false;}")
    fixture=fixture.replace("/*EXACT_ENTRY_GUARD*/","boolean hasUncommittedCataloguePreload(){return false;}")
else:
    decl="private DeferredCatalogueDetail deferredCatalogueDetail;\n"+method(controller,"private record DeferredCatalogueDetail(")
    rawManager=(A/"player/PlayerManager.java").read_bytes()
    if oid(rawManager)!="c065730c39f697fc361bcc96d8919ae82594ad94":raise ValueError("Review actual queue owner first")
    newManager=F["vod_catalogue_manager"](F["manager"](rawManager.decode()))
    fixture=fixture.replace("/*DEFERRED*/",decl)
    fixture=fixture.replace("/*EXACT_MANAGER_GUARD*/",method(newManager,"public boolean hasUncommittedCataloguePreload("))
    fixture=fixture.replace("/*EXACT_ENTRY_GUARD*/",method(entry.decode(),"public boolean hasUncommittedCataloguePreload("))
files={
 PKG+SRC+"VodCatalogueProof.java":fixture,
 PKG+SRC+"VodPreloader.java":pinned(SRC+"VodPreloader.java"),
 PKG+SRC+"VodPlaybackState.java":pinned(SRC+"VodPlaybackState.java"),
 PKG+SRC+"VodPlayRequest.java":pinned(SRC+"VodPlayRequest.java"),
 PKG+SRC+"VodPlaybackHost.java":pinned(SRC+"VodPlaybackHost.java") if original else F["vod_catalogue_host"](pinned(SRC+"VodPlaybackHost.java")),
 PKG+SRC+"VodDataSource.java":pinned(SRC+"VodDataSource.java"),
 PKG+SRC+"VodDetailResult.java":pinned(SRC+"VodDetailResult.java"),
 PKG+"playback/PlaybackResult.java":pinned("playback/PlaybackResult.java"),
 "android/os/SystemClock.java":"package android.os;public class SystemClock{public static long elapsedRealtime(){return 0;}}",
 "android/text/TextUtils.java":"package android.text;public class TextUtils{public static boolean equals(CharSequence a,CharSequence b){return java.util.Objects.equals(a,b);}}",
 "androidx/annotation/Nullable.java":"package androidx.annotation;public @interface Nullable{}",
 "androidx/media3/common/C.java":"package androidx.media3.common;public class C{public static final long TIME_UNSET=-9223372036854775807L;}",
 "androidx/media3/common/MediaMetadata.java":"package androidx.media3.common;public class MediaMetadata{}",
 PKG+"R.java":"package com.fongmi.android.tv;public class R{public static class string{public static final int error_episode_not_found=1;}}",
 PKG+"App.java":"""package com.fongmi.android.tv;public class App {
  private static final java.util.ArrayDeque<Runnable> queued=new java.util.ArrayDeque<>();
  public static void post(Runnable r){queued.add(r);}
  public static int pending(){return queued.size();}
  public static void drain(){while(!queued.isEmpty())queued.remove().run();}
 }""",
 PKG+"utils/SourceUrl.java":"package com.fongmi.android.tv.utils;public class SourceUrl{public static boolean isResolved(String u){return false;}}",
 PKG+"player/extractor/Source.java":"package com.fongmi.android.tv.player.extractor;public class Source{public static Source get(){return new Source();}public boolean canPreload(String u){return u!=null&&!u.isEmpty();}}",
 PKG+"bean/Site.java":"package com.fongmi.android.tv.bean;public class Site{}",
 PKG+"bean/Episode.java":"""package com.fongmi.android.tv.bean;
 public class Episode{
   private final String id,name;private boolean selected;public Episode(String id,String name){this.id=id;this.name=name;}
   public String getUrl(){return id;}public String getName(){return name;}
   public boolean isSelected(){return selected;}public void setSelected(boolean b){selected=b;}public void deselect(){selected=false;}
   public record ExpansionParent(Episode row){}public ExpansionParent getExpansionParent(){return null;}
 }""",
 PKG+"bean/Flag.java":"""package com.fongmi.android.tv.bean;
 import java.util.*; public class Flag{
   private final String name;private List<Episode> episodes;private int position=-1;private boolean selected;
   public Flag(String name,Episode... rows){this.name=name;episodes=new ArrayList<>(List.of(rows));}
   public String getFlag(){return name;} public List<Episode> getEpisodes(){return episodes;}
   public int getPosition(){return position;}public void setPosition(int p){position=p;}
   public boolean isSelected(){return selected;}public boolean equals(Object o){return o instanceof Flag f&&f.name.equals(name);}
   public int hashCode(){return name.hashCode();}
 """+flag_methods+"}",
 PKG+"bean/History.java":"""package com.fongmi.android.tv.bean;
 public class History{public boolean revSort,revPlay;public long position=7125;
 public String current="e2";public boolean isRevSort(){return revSort;}public boolean isRevPlay(){return revPlay;}
 public String getEpisodeUrl(){return current;}public Flag getFlag(){return new Flag("line");}}""",
 PKG+"bean/Vod.java":"""package com.fongmi.android.tv.bean;import java.util.*;
 public class Vod{private final List<Flag> f;public Vod(Flag flag){f=List.of(flag);}public List<Flag> getFlags(){return f;}
 public void checkPic(String p){}public void checkName(String n){}}""",
 PKG+"bean/Result.java":"""package com.fongmi.android.tv.bean;import java.util.*;
 public class Result{
 public String id="";public Vod vod; public boolean parse;
 public Result(){}public Result(String id){this.id=id;}
 public static Result empty(){return new Result();}
 public String getFlag(){return "line";}public boolean hasMsg(){return false;}public String getMsg(){return "";}
 public boolean needParse(){return parse;} public boolean isUseParse(){return false;}
 public String getRealUrl(){return id;}public Url getUrl(){return new Url();}
 public List<Vod> getList(){return vod==null?List.of():List.of(vod);} public Vod getVod(){return vod;}
 public class Url{public List<String> getValues(){return List.of(id);}public void set(int n){}public String uri(){return id;}public boolean isMulti(){return false;}}
 }""",
}
with tempfile.TemporaryDirectory(prefix="vod-normal-catalogue-") as td:
    p=Path(td)
    for n,s in files.items():
        x=p/n;x.parent.mkdir(parents=True,exist_ok=True);x.write_text(s)
    subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","--add-modules","jdk.httpserver",
                    "-d",td,*map(str,sorted(p.rglob("*.java")))],timeout=40,check=True)
    subprocess.run(["java","--add-modules","jdk.httpserver","-cp",td,"com.fongmi.android.tv.playback.vod.VodCatalogueProof",
                    "old" if original else "new"],timeout=34,check=True)
