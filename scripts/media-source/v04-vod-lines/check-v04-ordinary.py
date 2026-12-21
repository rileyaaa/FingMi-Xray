#!/usr/bin/env python3
"""Local JVM + real fixture HTTP projection; not stock Android UI or decoding."""
import argparse,hashlib,http.server,pathlib,subprocess,tempfile,threading
from contextlib import contextmanager

PINS={"VideoActivity.java":"cbb0454d0f48e786a6de28084fa22a7b0a01fa3d",
      "VodPlaybackController.java":"1f63ec056dc2c1c59e0e3396c3096b1fde9464e8",
      "VodFallbackPolicy.java":"f8ab16ac881ac66e469cbbc057e27d542fd83f13",
      "VodPlayRequest.java":"cd1237a11876e51c47200a6aec0cebc9975cf3fb",
      "Flag.java":"927cb12be43a80c5c6b376bcc8168db9cec7b66f",
      "Episode.java":"cebccc08281a147f382185ba3e2f4d6c1ce9d98e"}

def src(base,name):
    data=(base/name).read_bytes()
    assert hashlib.sha1(f"blob {len(data)}\0".encode()+data).hexdigest()==PINS[name],name
    return data.decode()

def extraction(source, signatures):
    projected=[]
    for sig in signatures:
        bound="\n    "+sig+" {"
        assert source.count(bound)==1,sig
        offset=source.index(bound)+1
        end=source.index("\n    }",offset)
        projected.append(source[offset:end+6])
    return "\n".join(projected)

def execute(args, cwd):
    return subprocess.run(args,cwd=cwd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                          check=True,timeout=35,text=True).stdout

@contextmanager
def server(media):
    ledger=[]
    class Site(http.server.BaseHTTPRequestHandler):
        def log_message(self,*_):pass
        def do_GET(self):
            path=self.path
            if path not in media: self.send_error(404);return
            data=media[path]
            self.send_response(200 if data is not None else 404)
            self.send_header("Content-Length",str(len(data or b"")))
            self.end_headers()
            if data is not None:self.wfile.write(data)
            ledger.append(path)
    with http.server.HTTPServer(("127.0.0.1",0),Site) as httpd:
        t=threading.Thread(target=httpd.serve_forever,daemon=True);t.start()
        try:yield f"http://127.0.0.1:{httpd.server_port}",ledger
        finally:httpd.shutdown();t.join(3)

def run(base):
    controller=src(base,"VodPlaybackController.java")
    product=extraction(controller,[
      "public void selectFlag(Flag item)","private void selectFlag(Flag item, boolean force)",
      "private void bindFlag(Flag selected)","public void selectEpisode(Episode item)",
      "private void playEpisode(Episode item)","private void requestSelectedEpisode()",
      "private void requestPlayer(Flag flag, Episode episode, long startPositionMs)",
      "private void seamless(Flag flag)","private Episode findHistoryEpisode(Flag flag, History history)",
      "private Flag resolveFlag(Flag item)","private Flag findFlag(Flag item)",
      "private boolean cannotApply(PlaybackResult<VodPlayRequest> playback)"])
    activity=src(base,"VideoActivity.java")
    screen=extraction(activity,["public void onItemClick(Flag item)"])
    # A normal TV flag row selects on real Leanback focus/holder, not on a
    # second OK. Project the exact block only, with the RecyclerView double.
    anchor="mBinding.flag.addOnChildViewHolderSelectedListener("
    assert activity.count(anchor)==1
    listener=activity.split(anchor,1)[1].split("\n        });",1)[0]+"\n        }"
    assert listener.count("onItemClick(mFlagAdapter.get(position))")==1
    fallback=extraction(src(base,"VodFallbackPolicy.java"),["void playbackError()",
        "private void fallbackToNextLineOrSource()","private boolean fallbackToNextLine()"])
    flag=extraction(src(base,"Flag.java"),["public String getFlag()","public List<Episode> getEpisodes()",
       "public void setEpisodes(String url)","public boolean isSelected()","public void setSelected(Flag item)",
       "private void setSelected(Episode episode)","public int getPosition()","public void setPosition(int position)",
       "public void toggle(boolean selected, Episode episode)","public Episode find(String remarks, boolean strict)",
       "public Episode findByName(String name)","private boolean isPositionValid()",
       "public boolean equals(@Nullable Object obj)","public int hashCode()"])
    episode=extraction(src(base,"Episode.java"),["public String getName()","public String getUrl()",
       "public int getNumber()","public boolean isSelected()","public void setSelected(boolean selected)",
       "public ExpansionParent getExpansionParent()","public void deselect()",
       "public int getScore(String name, int number)","public boolean equals(@Nullable Object obj)",
       "public int hashCode()"])
    request=src(base,"VodPlayRequest.java")
    start=request.index("public final class VodPlayRequest")
    request=request[start:].replace("public final class VodPlayRequest","final class VodPlayRequest",1)
    with tempfile.TemporaryDirectory(prefix="v04-") as td:
        p=pathlib.Path(td)
        media={}
        for slug,color in (("one","red"),("two","green"),("three","blue")):
            dst=p/(slug+".mp4")
            execute(["/usr/bin/ffmpeg","-nostdin","-v","error","-f","lavfi","-i",f"color={color}:s=160x90:r=8",
                    "-f","lavfi","-i","sine=frequency=440:sample_rate=48000","-t","2",
                    "-c:v","libx264","-threads:v","1","-pix_fmt","yuv420p","-c:a","aac","-movflags","+faststart",str(dst)],p)
            b=dst.read_bytes(); assert b[4:8]==b"ftyp"
            tracks=execute(["/usr/bin/ffprobe","-v","error","-show_entries","stream=codec_name","-of","csv=p=0",str(dst)],p)
            assert tracks.splitlines()==["h264","aac"],tracks
            media[f"/{slug}"]=b
        assert len({hashlib.sha256(z).hexdigest() for z in media.values()})==3
        with server({**media,"/bad":None}) as (origin,ledger):
            source=(JAVA.replace("/*SELECT*/",product).replace("/*SCREEN*/",screen)
                    .replace("/*FALLBACK*/",fallback).replace("/*LISTENER*/",listener)
                    .replace("/*FLAG*/",flag).replace("/*EPISODE*/",episode))
            main=p/"Fixture.java";main.write_text(source+request)
            wanted=[hashlib.sha256(media["/"+n]).hexdigest() for n in ("one","two","three")]
            execute(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-d",str(p),str(main)],p)
            out=execute(["java","-cp",str(p),"Fixture",origin,*wanted],p)
            assert ledger==["/one","/two","/bad","/three"],ledger
            print(out,end="")
            print("V04_LOOPBACK_BODY_AND_FIXED_ORDER 4/4")
            print("V04_ACTUAL_LEANBACK_CALLBACK_PROJECTION / NO EXTRA OK")
            print("V04_ANDROID PLAYBACK / PIXELS / AUDIO / DPAD NOT_RUN")

JAVA=r"""
import java.util.*;
import java.io.*;
import java.net.*;
import java.security.*;

@interface Nullable {}
@interface NonNull {}
class RecyclerView {
    record ViewHolder(int position){int getBindingAdapterPosition(){return position;}}
}
abstract class OnChildViewHolderSelectedListener {
    public abstract void onChildViewHolderSelected(RecyclerView list,RecyclerView.ViewHolder item,int position,int subposition);
}
class C { static final long TIME_UNSET=-9223372036854775807L; }
class TextUtils {
    static boolean equals(String a,String b){return Objects.equals(a,b);}
    static boolean isEmpty(String s){return s==null||s.isEmpty();}
}
class Util {
    // Fixture names are fixed English word labels; this does not test numeric-title parsing.
    static int getNumber(String s){if(!s.matches("Atlas Episode (One|Two)"))throw new AssertionError();return -1;}
}
class SourceUrl { static boolean isResolved(String s){ if (s.contains("://")) throw new AssertionError(); return false; } }
class Episode {
    final String name,url; boolean selected; int number=-1;
    private ExpansionParent expansionParent;
    Episode(String n,String u){name=n;url=u;}
    static Episode create(String n,String u){return new Episode(n,u);}
    record ExpansionParent(Episode row, boolean sharedId){}
    record Rule(Episode episode,int score){boolean find(){return score>0;}}
    /*EPISODE*/
}
class Flag {
    final String flag; List<Episode> episodes=new ArrayList<>(); boolean selected; int position=-1;
    Flag(String n,String wire){flag=n;setEpisodes(wire);}
    /*FLAG*/
}
class History {
    String flag="",id="",label="Atlas Episode One";
    String getEpisodeUrl(){return id;} String getVodFlag(){return flag;}
    String getVodRemarks(){return label;} void setVodRemarks(String s){label=s;}
}
class Result { final String flag; Result(String n){flag=n;} String getFlag(){return flag;} }
record PlaybackResult<T>(T request,Result result){}
class VodPlaybackState {
    final List<Flag> flags; final History h=new History(); VodPlayRequest pending;
    VodPlaybackState(List<Flag> f){flags=f;}
    boolean hasFlags(){return !flags.isEmpty();} List<Flag> getFlags(){return flags;}
    Flag getFlag(){return flags.stream().filter(Flag::isSelected).findFirst().orElseThrow();}
    int getFlagPosition(){return flags.indexOf(getFlag());}
    Episode getEpisode(){return getFlag().episodes.stream().filter(Episode::isSelected).findFirst().orElse(null);}
    boolean hasEpisode(){return getEpisode()!=null;} History getHistory(){return h;}
    boolean isBuiltin(){return false;} int getQualityPosition(){return 0;}
    VodPlayRequest getPendingRequest(){return pending;} void setPendingRequest(VodPlayRequest p){pending=p;}
    static class Quality { Quality getUrl(){return this;} boolean isMulti(){return false;} }
    Quality getQuality(){return new Quality();}
    record PreloadEntry(Result result,VodPlayRequest request){}
}
class Fixture {
    static int checks;
    static void check(boolean result){if(!result)throw new AssertionError("stage "+(checks+1)); checks++;}
    static Episode e(String id){return new Episode("Atlas Episode One",id);}
    static Flag f(String name,String id){return new Flag(name,"Atlas Episode One$"+id+"#Atlas Episode Two$"+id+"-alt");}
    final VodPlaybackState state; final Host host=new Host(); final Screen screen=new Screen(); final Fallback fallback=new Fallback();
    final List<VodPlayRequest> requests=new ArrayList<>(); final Preload preloader=new Preload();
    final Data dataSource=new Data(); final Fixture controller=this;
    final Policy historyPolicy=new Policy();
    Fixture(List<Flag> flags){state=new VodPlaybackState(flags);}
    class Screen {
        final Fixture mVod=Fixture.this;
        final Adapter mFlagAdapter=new Adapter();
        final OnChildViewHolderSelectedListener listener=/*LISTENER*/;
        final RecyclerView row=new RecyclerView();
        void selected(RecyclerView.ViewHolder holder,int at){listener.onChildViewHolderSelected(row,holder,at,0);}
        /*SCREEN*/
    }
    class Adapter {
        int getItemCount(){return state.flags.size();}
        Flag get(int i){return state.flags.get(i);}
    }
    class Fallback { /*FALLBACK*/ void fallbackToNextSource(boolean force){host.nextSource++;} }
    static class Host {
        int stops,nextSource; boolean allowed=true, finishing; String key="atlas-fixture",next="";
        String getVodKey(){return key;} String getVodPlayId(){return "";} void clearVodPlayId(){}
        String getVodMark(){return "";} boolean isHostFinishing(){return finishing;}
        void renderFlagSelection(Flag f){} void renderEpisodes(List<Episode> e){}
        void renderEpisodeSelection(Episode e){} void renderQualityVisible(boolean b){}
        void onPlaybackRequested(){} void stopPlaybackForEpisodeTransition(){stops++;}
        boolean isSiteChangeable(){return allowed;} void showSwitchLine(Flag f){next=f.getFlag();}
    }
    static class Preload {
        void clear(){} boolean seek(Episode ep){return false;}
        VodPlaybackState.PreloadEntry consume(Episode e){return null;}
    }
    class Data { void playerContent(VodPlayRequest r){requests.add(r);} }
    static class Policy {
        void updateEpisode(History h,Flag f,Episode e,boolean x){updateEpisode(h,f,e);}
        void updateEpisode(History h,Flag f,Episode e){h.flag=f.getFlag();h.id=e.url;h.label=e.name;}
    }
    void clearSkipState(){} void saveCurrentHistory(){} void publishPlaybackMetadata(Episode e){}
    void requestSavedEpisode(History h){throw new AssertionError("resolved URL excluded");}
    void applyPlaybackResult(Result r,VodPlayRequest p){throw new AssertionError("preload excluded");}
    /*SELECT*/
    String http(String origin,String route,boolean good) throws Exception {
        var con=(HttpURLConnection)URI.create(origin+"/"+route).toURL().openConnection(Proxy.NO_PROXY);
        con.setInstanceFollowRedirects(false);con.setReadTimeout(1500);con.setConnectTimeout(1500);
        try {
            check(con.getResponseCode()==(good?200:404));
            try(var stream=good?con.getInputStream():con.getErrorStream()){
                return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(stream==null?new byte[0]:stream.readAllBytes()));
            }
        } finally{con.disconnect();}
    }
    public static void main(String[] args) throws Exception {
        Flag one=f("AtlasPrimary","one"),two=f("AtlasAlternate","two"),
             bad=f("AtlasUnavailable","bad"),three=f("AtlasReserve","three");
        Fixture x=new Fixture(List.of(one,two,bad,three));x.bindFlag(one);x.selectEpisode(one.episodes.get(0));
        var first=x.state.pending;check(first.matches("atlas-fixture",one,one.episodes.get(0)));
        check(args[1].equals(x.http(args[0],first.getId(),true)));
        x.screen.selected(null,1);
        x.screen.selected(new RecyclerView.ViewHolder(99),99);
        x.screen.selected(new RecyclerView.ViewHolder(0),1);
        check(x.state.pending==first&&x.requests.size()==1);
        x.screen.selected(new RecyclerView.ViewHolder(1),1); // one normal right lands in alternate
        var second=x.state.pending;check(second!=first&&x.requests.size()==2&&x.host.stops==2);
        check(second.matches("atlas-fixture",two,two.episodes.get(0))&&!second.matches("atlas-other",two,two.episodes.get(0)));
        check(!second.matches("atlas-fixture",one,one.episodes.get(0))&&x.state.h.id.equals("two"));
        check(x.cannotApply(new PlaybackResult<>(first,new Result("AtlasPrimary"))));
        check(x.cannotApply(new PlaybackResult<>(second,new Result("AtlasPrimary"))));
        check(!x.cannotApply(new PlaybackResult<>(second,new Result("AtlasAlternate"))));
        check(args[2].equals(x.http(args[0],second.getId(),true)));
        x.screen.selected(new RecyclerView.ViewHolder(1),1);check(x.requests.size()==2&&second==x.state.pending);
        x.screen.selected(new RecyclerView.ViewHolder(2),2);var failed=x.state.pending;check(failed.getId().equals("bad"));
        x.http(args[0],failed.getId(),false);
        x.host.allowed=false;x.fallback.playbackError();check(x.state.pending==failed&&x.host.next.isEmpty());
        x.host.allowed=true;x.fallback.playbackError();var reserve=x.state.pending;
        check(x.requests.size()==4&&reserve.matches("atlas-fixture",three,three.episodes.get(0)));
        check(x.host.next.equals("AtlasReserve")&&x.host.nextSource==0&&x.host.stops==4);
        check(x.cannotApply(new PlaybackResult<>(failed,new Result("AtlasUnavailable"))));
        check(args[3].equals(x.http(args[0],reserve.getId(),true)));
        x.fallback.playbackError();check(x.host.nextSource==1&&x.requests.size()==4);
        x.host.finishing=true;check(x.cannotApply(new PlaybackResult<>(reserve,new Result("AtlasReserve"))));
        System.out.println("V04_TV_FLAG_REQUEST_AND_FALLBACK_PROJECTION "+checks+"/"+checks);
    }
}
"""
if __name__=="__main__":
    args=argparse.ArgumentParser();args.add_argument("pins",type=pathlib.Path)
    run(args.parse_args().pins.resolve())
