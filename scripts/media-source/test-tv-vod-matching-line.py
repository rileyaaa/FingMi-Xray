"""Normal TV automatic fallback must not switch to an unrelated or ambiguous episode."""
from contextlib import contextmanager
from hashlib import sha1
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import json
import re
import subprocess
import tempfile

import sys
D=Path(__file__).resolve().parents[2]
GEN=D/"scripts/media-source/tv-source.py"
ROOT=D/"app/src/main/java/com/fongmi/android/tv"
pin=lambda b:sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
original=sys.argv[1:]==["--expect-pinned-original"]
if sys.argv[1:] and (not original or pin(GEN.read_bytes())!="6f542adeacff6320643ea9e9a9be460ad3d25eeb"):
    raise SystemExit("The negative control requires the exact original TV generator")
files={name: ROOT/(folder+"/"+name) for folder,names in (
    ("bean",("Episode.java","Flag.java")),
    ("utils",("Util.java",)),
    ("playback/vod",("VodFallbackPolicy.java","VodHistoryPolicy.java","VodPlaybackController.java"))) for name in names}
PINS={
 "Episode.java":"cebccc08281a147f382185ba3e2f4d6c1ce9d98e",
 "Flag.java":"927cb12be43a80c5c6b376bcc8168db9cec7b66f",
 "Util.java":"a4f11ee90570461f7a93a11618f060da6cf9141b",
 "VodFallbackPolicy.java":"f8ab16ac881ac66e469cbbc057e27d542fd83f13",
 "VodHistoryPolicy.java":"14831896ec3242aff89f9df4ac90469ec7d2d75f",
 "VodPlaybackController.java":"1f63ec056dc2c1c59e0e3396c3096b1fde9464e8",
}
raw={}
for n,x in PINS.items():
    b=files[n].read_bytes()
    assert sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()==x
    raw[n]=b.decode()
import runpy
env=runpy.run_path(str(GEN))
def exact(src,name):
    start=src.index(name)
    first=src.index("{",start)
    d=1
    for z in range(first+1,len(src)):
        d+=(src[z]=="{")-(src[z]=="}")
        if not d:return src[start:z+1]
    raise AssertionError(name)

def read(cls, *names):
    return "\n".join(exact(raw[cls+".java"],n) for n in names)

episode=read("Episode","public int getScore(","public boolean matchesName(","public record Rule(")
flag=read("Flag","public Episode find(","public Episode findByName(","private boolean isPositionValid(")
util=read("Util","public static int getNumber(")
regex=next(l for l in raw["Util.java"].splitlines() if "Pattern EPISODE =" in l)
history=read("VodHistoryPolicy","public void updateEpisode(History history, Flag flag, Episode episode, boolean matchId)",
             "private boolean matchesEpisode(")
main=raw["VodPlaybackController.java"]
policy=raw["VodFallbackPolicy.java"]

def java():
    transformed="vod_automatic_fallback_player" in env
    c=env["vod_automatic_fallback_player"](main) if transformed else main
    p=env["vod_automatic_fallback_policy"](policy) if transformed else policy
    cp="\n".join(exact(c,k) for k in ("public void selectFlag(Flag item)",
        "private void selectFlag(Flag item, boolean force)", "private void bindFlag(Flag selected)",
        "public void selectEpisode(Episode item)", "private void seamless(Flag flag)",
        "private Episode findHistoryEpisode(Flag flag, History history)",
        "public boolean ownsHistory(History history)"))
    if transformed:
        cp+="\n"+"\n".join(exact(c,k) for k in ("boolean autoSelectMatchingLine(Flag flag)",
            "private boolean ownsFallbackChoice(", "private static Episode uniqueFallbackEpisode(", "private static boolean explicitEpisodeOrdinal(", "private static boolean visibleFallbackLabel("))
    fp="\n".join(exact(p,k) for k in ("void playbackError()", "private void fallbackToNextLineOrSource()",
        "private boolean fallbackToNextLine()", "private void fallbackToNextSource(boolean force)"))
    return (JAVA.replace("@EPISODE@",episode).replace("@FLAG@",flag).replace("@UTIL@",regex+"\n"+util)
                .replace("@HISTORY@",history).replace("@FLOW@",cp).replace("@POLICY@",fp))

@contextmanager
def origin():
    calls=[]
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*a):pass
        def do_GET(self):
            if self.path=="/A-unavailable":
                calls.append(self.path)
                self.send_response(404)
                self.send_header("Content-Length","0")
                self.end_headers()
                return
            if self.path not in ("/B-single","/B-tie1","/B-tie2","/B-good","/C-good","/C-other","/C-num","/C-movie"):
                self.send_error(404);return
            calls.append(self.path)
            b=("synthetic-control"+self.path).encode()
            self.send_response(200);self.send_header("Content-Length",str(len(b)));self.end_headers();self.wfile.write(b)
    with ThreadingHTTPServer(("127.0.0.1",0),Handler) as srv:
        t=Thread(target=srv.serve_forever,daemon=True);t.start()
        try:yield ("http://127.0.0.1:"+str(srv.server_port),calls)
        finally:srv.shutdown();t.join()

JAVA="""
import java.util.*;
import java.util.regex.*;
import java.net.*;
import java.io.*;

class Util {@UTIL@}
class C {static final long TIME_UNSET=-1L;}
class Episode {
    final String name,url;final int number;boolean selected;
    Episode(String name,String url){this.name=name;this.url=url;number=Util.getNumber(name);}
    String getName(){return name;} String getUrl(){return url;} int getNumber(){return number;}
    boolean isSelected(){return selected;}
    @EPISODE@
}
class Flag {
    final String key;final List<Episode> children;boolean selected;int position=-1;
    Flag(String key,Episode...children){this.key=key;this.children=List.of(children);}
    List<Episode> getEpisodes(){return children;}
    String getFlag(){return key;} int getPosition(){return position;}
    boolean isSelected(){return selected;}
    void setSelected(Flag f){selected=this==f;}
    void toggle(boolean active,Episode e){for(var x:children)x.selected=active&&x==e;if(active)position=children.indexOf(e);}
    @FLAG@
}
class SourceUrl {static boolean isResolved(String x){return false;}static boolean same(String a,String b){return a.equals(b);}}
class History {
    String key="profile-A/fixture";String label="Episode 2",flag="A",url="opaque-A2";long pos=4281,duration=150000;
    String getKey(){return key;} String getVodRemarks(){return label;} void setVodRemarks(String value){label=value;}
    String getVodFlag(){return flag;} void setVodFlag(String value){flag=value;}
    String getEpisodeUrl(){return url;} void setEpisodeUrl(String value){url=value;}
    Episode getEpisode(){return new Episode(label,url);}
    void setPosition(long x){pos=x;}void setDuration(long x){duration=x;}
}
class VodHistoryPolicy {@HISTORY@}
class Prefetch { Runnable onClear=()->{};void clear(){onClear.run();} boolean seek(Episode e){return false;} }
class Quality {
    Quality getUrl(){return this;} boolean isMulti(){return false;}
}
class State {
    final History history=new History();
    final List<Flag> flags;
    State(List<Flag> flags){this.flags=flags;flags.get(0).selected=true;}
    History getHistory(){return history;} boolean hasFlags(){return !flags.isEmpty();}
    List<Flag> getFlags(){return flags;}
    int getFlagPosition(){for(int i=0;i<flags.size();i++)if(flags.get(i).selected)return i;return 0;}
    Flag getFlag(){return flags.get(getFlagPosition());}
    Quality getQuality(){return new Quality();} boolean hasSources(){return false;}
    boolean isAutoFallback(){return true;}
}
class Host {
    final State state;String historyKey="profile-A/fixture";boolean finishing,siteChange=true,changeOwnerOnRender;
    final List<String> switches=new ArrayList<>();
    Host(State state){this.state=state;}
    String getHistoryKey(){return historyKey;} String getVodMark(){return "";} String getVodPlayId(){return "";}
    void clearVodPlayId(){} String getVodName(){return "Synthetic fixture";}
    boolean isSiteChangeable(){return siteChange;}boolean isHostFinishing(){return finishing;}
    void renderFlagSelection(Flag f){if(changeOwnerOnRender)historyKey="profile-B/fixture";}
    void renderQualityVisible(boolean b){} void renderEpisodes(List<Episode> e){} void renderEpisodeSelection(Episode e){}
    void showSwitchLine(Flag f){switches.add(f.key);}
}
class Controller{
    final State state;final Host host;final Prefetch preloader=new Prefetch();final VodHistoryPolicy historyPolicy=new VodHistoryPolicy();
    final String origin;String received;
    Controller(State s,Host h,String origin){state=s;host=h;this.origin=origin;}
    Flag resolveFlag(Flag f){return f;}
    void saveCurrentHistory(){}
    void playEpisode(Episode e){
        try{
            if(!e.url.matches("/[BC]-[a-z0-9]+"))throw new IllegalArgumentException("synthetic path only");
            var conn=new URL(origin+e.url).openConnection();
            conn.setConnectTimeout(1000);conn.setReadTimeout(1000);
            try(var data=conn.getInputStream()){received=new String(data.readAllBytes(),java.nio.charset.StandardCharsets.UTF_8);}
        }catch(IOException issue){throw new java.io.UncheckedIOException(issue);}
    }
    @FLOW@
}
class Policy {
    final State state;final Host host;final Controller controller;int sourceSearch;
    Policy(State s,Host h,Controller c){state=s;host=h;controller=c;}
    void search(String keyword,boolean auto){sourceSearch++;}
    void nextSource(){throw new AssertionError("no alternate site in fixture");}
    @POLICY@
}
public class Playback {
    record Run(State s,Host h,Controller c,Policy p){}
    static Run fresh(String origin, Flag... alternates){
        var f=new ArrayList<Flag>();f.add(new Flag("A",new Episode("Episode 1","opaque-A1"),new Episode("Episode 2","opaque-A2")));
        f.addAll(List.of(alternates));
        var s=new State(f);var h=new Host(s);var c=new Controller(s,h,origin);
        return new Run(s,h,c,new Policy(s,h,c));
    }
    static void need(boolean b,String why){if(!b)throw new AssertionError(why);}
    static Flag line(String key,Episode... e){return new Flag(key,e);}
    static Episode e(String name,String path){return new Episode(name,path);}
    static void ordinaryHttpFailure(String origin,Run r){
        try{
            var c=(java.net.HttpURLConnection)URI.create(origin+"/A-unavailable").toURL().openConnection();
            c.setConnectTimeout(1000);c.setReadTimeout(1000);
            try{need(c.getResponseCode()==404,"ordinary origin must really refuse initial media");}
            finally{c.disconnect();}
            r.p.playbackError();
        }catch(IOException issue){throw new java.io.UncheckedIOException(issue);}
    }
    public static void main(String[] flags){
        boolean old=flags[0].equals("old");String origin=flags[1];
        var missing=fresh(origin,line("B"),line("C",e("Episode 2","/C-good")));
        missing.p.playbackError();
        need(old?missing.c.received==null:missing.c.received!=null&&missing.c.received.endsWith("/C-good"),"empty intermediate must not stop next eligible line");
        need(missing.h.switches.equals(List.of(old?"B":"C")),"show only considered old/valid new line");
        var singleton=fresh(origin,line("B",e("Episode 1","/B-single")),line("C",e("Episode 2","/C-good")));
        ordinaryHttpFailure(origin,singleton);
        need(singleton.c.received.endsWith(old?"/B-single":"/C-good"),"singleton wrong episode must not steal history");
        need(singleton.s.history.pos==4281&&singleton.s.history.label.equals(old?"Episode 1":"Episode 2"),"explicitly assert the history row");
        var tied=fresh(origin,line("B",e("EP 2","/B-tie1"),e("Episode 02","/B-tie2")),line("C",e("Episode 2","/C-good")));
        tied.p.playbackError();
        need(old?tied.c.received.contains("/B-tie"):tied.c.received.endsWith("/C-good"),"ambiguous alternatives must not guess");
        var numeric=fresh(origin,line("B"),line("C",e("EP 02","/C-num")));
        numeric.p.playbackError();
        need(old?numeric.c.received==null:numeric.c.received!=null&&numeric.c.received.endsWith("/C-num"),"unique alternate label for same episode");
        need(numeric.s.history.pos==4281,"same episode retains dwell");
        var season=fresh(origin,line("B",e("S09E02","/B-single")),line("C",e("Episode 2","/C-good")));
        season.p.playbackError();
        need(season.c.received.endsWith(old?"/B-single":"/C-good"),"season-qualified rows cannot match by generic episode number alone");
        var all=fresh(origin,line("B"),line("C",e("Episode 1","/C-other")));
        all.p.playbackError();
        need(all.p.sourceSearch==(old?0:1)&&all.c.received==null,"use existing source search when no eligible line");
        var manual=fresh(origin,line("B",e("Episode 1","/B-single")));
        manual.c.selectFlag(manual.s.flags.get(1));
        need(manual.c.received.endsWith("/B-single"),"manual line chooser not changed");
        var blocked=fresh(origin,line("B",e("Episode 2","/B-good")));
        blocked.h.siteChange=false;blocked.p.playbackError();
        need(blocked.h.switches.isEmpty()&&blocked.c.received==null,"site forbids changing");
        var finish=fresh(origin,line("B",e("Episode 2","/B-good")));
        finish.h.finishing=true;finish.p.playbackError();
        need(old?finish.c.received!=null:finish.c.received==null,"finishing TV cannot start fallback");
        var willReplace=fresh(origin,line("B",e("Episode 2","/B-good")));
        willReplace.h.changeOwnerOnRender=true;willReplace.p.playbackError();
        need(old?willReplace.c.received!=null:willReplace.c.received==null&&willReplace.p.sourceSearch==0,"no callback after owner changed");
        var beforeSelection=fresh(origin,line("B",e("Episode 2","/B-good")));
        beforeSelection.c.preloader.onClear=()->beforeSelection.h.historyKey="profile-B/fixture";
        beforeSelection.p.playbackError();
        need(old?beforeSelection.c.received!=null:beforeSelection.c.received==null&&beforeSelection.h.switches.isEmpty()
             &&beforeSelection.p.sourceSearch==0, "no next line if the original owner is retired during preload clear");
        var film=fresh(origin,line("B",e("Synthetic Film","/B-good")));
        film.s.history.label="Synthetic Film";film.p.playbackError();need(film.c.received.endsWith("/B-good"),"ordinary exact film label supported");
        System.out.println("TV_V04_AUTOMATIC_SAME_EPISODE "+flags[0]+" 12/12; actual Flag/Episode/Util/history/controller/policy with real loopback");
    }
}
"""

n="old" if original else "new"
with tempfile.TemporaryDirectory(prefix="tv-vod-owned-fallback-") as t:
    root=Path(t)
    p=root/"Playback.java"
    p.write_text(java())
    subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17","-Xlint:-options","-d",str(root),str(p)],check=True)
    with origin() as (uri,calls):
        subprocess.run(["java","-cp",str(root),"Playback",n,uri],check=True)
        if original:
            assert calls.count("/B-single")==3 and "/B-tie1" in calls and calls.count("/B-good")==4 and calls.count("/A-unavailable")==1,calls
        else:
            assert calls==["/C-good","/A-unavailable","/C-good","/C-good","/C-num","/C-good","/B-single","/B-good"],calls
        print("LOOPBACK_OWNED_REQUESTS",n,len(calls),"synthetic")
