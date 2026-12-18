"""Ordinary RTSP VOD route: deterministic stock Java projection, no network or native work."""
from pathlib import Path
import argparse,subprocess,tempfile

ROOT=Path(__file__).resolve().parent
FILE="app/src/leanback/java/com/fongmi/android/tv/ui/activity/VideoActivity.java"

def method(s,signature):
    start=s.index(signature)
    at=s.index("{",start)
    depth=0
    for i in range(at,len(s)):
        if s[i]=="{":depth+=1
        elif s[i]=="}":
            depth-=1
            if depth==0:return s[start:i+1]
    raise ValueError("INCOMPLETE_METHOD")

WRAP=r"""
import java.util.*;
import java.util.function.*;
import java.util.regex.*;
class Normal {
    static class Uri {
        final java.net.URI raw;
        Uri(String value){raw=java.net.URI.create(value);}
        String getScheme(){return raw.getScheme();}
        String getHost(){return raw.getHost();}
    }
    static class TextUtils {static boolean isEmpty(CharSequence c){return c==null||c.length()==0;}}
    static class UriUtil {
        static String stripQueryAndFragment(String s){return s.split("[?#]",2)[0];}
    }
    static class TvMediaPolicy { /* POLICY */ }
    static class Sniffer {
        /* PATTERN */
        static class Rule {
            List<String> getExclude(){return List.of();}
            List<Pattern> getExcludePatterns(){return List.of();}
            List<String> getRegex(){return List.of();}
            List<Pattern> getRegexPatterns(){return List.of();}
        }
        static boolean isVideoFormat(String url){return isVideoFormat(url,new Rule());}
        /* SNIFFER */
    }
    static class Url {
        final String raw;Url(String raw){this.raw=raw;}
        Uri uri(){return new Uri(raw);}
    }
    static class Result {
        final Url url;final String playUrl;int parse,jx;boolean drm;
        Result(String u,String playUrl){url=new Url(u);this.playUrl=playUrl;}
        Url getUrl(){return url;}String getPlayUrl(){return playUrl;}
        int getParse(){return parse;}int getJx(){return jx;}
        Object getDrm(){return drm?this:null;}
        void setParse(int p){parse=p;}
        /* NEED_PARSE */
    }
    static Result fromTypeOne(String id,String playerUrl){
        Result result=new Result(id,playerUrl);
        /* TYPE_ONE */
        return result;
    }
    static class MediaMetadata {}
    static class PlaySpec {
        final Result in;
        PlaySpec(Result in){this.in=in;}
        static PlaySpec from(Result in,String key,MediaMetadata metadata){return new PlaySpec(in);}
        static PlaySpec fromParse(Result in,String key,MediaMetadata metadata){return new PlaySpec(in);}
        PlaySpec setEnding(long ignored){return this;}
        void setInitialSpeed(Float ignored){}
    }
    static class ExternalPlayback {
        static void apply(Result r,Object intent){}
        static long takePosition(Object i,long start){return start;}
    }
    record Site(int type){int getType(){return type;}long getTimeout(){return 10;}}
    static class Lease {boolean owns(Result r){return true;}}
    static class VideoContext {
        int reset=0;
        Object resolvedIdentity(){return this;}
        Lease captureResolvedSource(Result result){return new Lease();}
    }
    final VideoContext mVod=new VideoContext();
    final Comment pendingOriginal=null;
    Comment pendingComments=pendingOriginal;
    static class Comment {void accept(Result r,Object calls){}}
    static class Binding {final Object video=new Object();}
    final Binding mBinding=new Binding();
    static class Input {void cancelSeek(){}}
    final Input mInput=new Input();
    final Set<String> discMenuHeldKeys=new HashSet<>();
    final MediaEngine engine=new MediaEngine();
    class MediaEngine {
        void parse(PlaySpec plan,Result r,boolean playUrl,long p){observed.add("WEB_PARSER");}
        void start(PlaySpec plan,long timeout,long p){observed.add("MEDIA");}
    }
    final List<String> observed=new ArrayList<>();
    MediaEngine player(){return engine;}
    final Pipe fingmiPipe=new Pipe();
    class Pipe {
        boolean protectedRoute;
        boolean prefers(Object route,boolean old){return protectedRoute;}
        void stop(){}
        void discardIfInstalledFactory(Object factory){}
        void open(Consumer<Object> begin,Runnable denied,Runnable replaced){observed.add("SCOPED_CASE");}
    }
    int siteType=1;
    boolean forcedWeb;
    Site getSite(){return new Site(siteType);}
    Object getIntent(){return this;}
    boolean isBindingOwner(){return true;}
    void stopWebPlayback(){}
    boolean canAttachScopedHttpPlayback(Result result,boolean parsed){return false;}
    void scopedPlaybackBlocked(){observed.add("SCOPED_BLOCKED");}
    String getHistoryKey(){return "test-show-key";}
    boolean startScopedVodPlayback(String key,Result r,long t,long p,MediaMetadata m,Object calls,Lease lease){return false;}
    void resetPlaybackForError(String label){observed.add("SCOPED_RESET");}
    boolean startWebPlayback(Object video,Result result){if(forcedWeb)observed.add("EXPLICIT_WEB");return forcedWeb;}
    void updateNavigationKey(String key){}
    long endingDurationMs(){return 0;}
    Float initialPlaybackSpeed(){return 1f;}
    void startPlayer(String key,Result result,boolean useParse,long timeout,long start,MediaMetadata data){
        startPlayerInternal(key,result,useParse,timeout,start,data);
    }
    /* REAL_START_PLAYER_INTERNAL */
    /* TV_START_PLAYBACK */
    /* DIRECT_HELPER */

    static int pass;
    static void check(Normal f,Result r,boolean useParse,String want,String why){
        f.startPlayback(r,useParse,0,new MediaMetadata());
        if(!f.observed.equals(List.of(want))){
            System.out.println("LOOPBACK_ORDINARY_RTSP_UNMET "+why+" "+f.observed);
        }else{pass++;System.out.println("LOOPBACK_ORDINARY_RTSP_OK "+why);}
    }
    public static void main(String[] args){
        for(String protocol: List.of("rtsp","rtspt","RTSP","RTSPT")){
            Result r=fromTypeOne(protocol+"://127.0.0.1:31422/atlas-rtsp","");
            if(r.getParse()!=1)throw new AssertionError("actual upstream parse classification changed");
            check(new Normal(),r,false,"MEDIA","direct type-1 "+protocol);
        }
        String plain="rtsp://127.0.0.1:31422/atlas-rtsp";
        check(new Normal(),fromTypeOne("http://127.0.0.1:30123/atlas-ep03.mp4",""),false,"MEDIA","normal MP4 unchanged");
        check(new Normal(),fromTypeOne("https://example.invalid/test/playlist.m3u8",""),false,"MEDIA","normal HLS unchanged");
        check(new Normal(),fromTypeOne("https://example.invalid/test/manifest.mpd",""),false,"MEDIA","normal DASH unchanged");
        check(new Normal(),fromTypeOne("https://example.invalid/test/not-video.html",""),false,"WEB_PARSER","normal webpage unchanged");
        check(new Normal(),fromTypeOne(plain,"configured-parser"),false,"WEB_PARSER","explicit configured prefix unchanged");
        check(new Normal(),fromTypeOne(plain,""),true,"WEB_PARSER","explicit parser selection unchanged");
        var dr=fromTypeOne(plain,"");dr.drm=true;
        check(new Normal(),dr,false,"WEB_PARSER","DRM config unchanged");
        var jx=fromTypeOne(plain,"");jx.jx=1;
        check(new Normal(),jx,false,"WEB_PARSER","explicit parse flag unchanged");
        var spider=new Normal();spider.siteType=3;
        check(spider,fromTypeOne(plain,""),false,"WEB_PARSER","different source policy unchanged");
        var protect=new Normal();protect.fingmiPipe.protectedRoute=true;
        check(protect,fromTypeOne(plain,""),false,"SCOPED_BLOCKED","protected branch still rejects unsupported transport");
        var web=new Normal();web.forcedWeb=true;
        check(web,fromTypeOne(plain,""),false,"EXPLICIT_WEB","forced web playback unchanged");
        check(new Normal(),fromTypeOne("rtsp:/missing-host",""),false,"WEB_PARSER","missing host unchanged");
        int expected=args[0].equals("old")?12:16;
        if(pass!=expected)throw new AssertionError("UNEXPECTED_PROJECTION "+pass);
        System.out.println("TV_NORMAL_RTSP_ADMISSION "+pass+"/16 no network, no Android");
    }
}
"""

def run(project, snaps, legacy):
    original=(project/FILE).read_text()
    pattern,sniff,normalize,need,player,policy=snaps
    pure=method(original,"public void startPlayback(Result result, boolean useParse, long startPositionMs, MediaMetadata metadata)")
    direct=method(original,"private void selectDirectRtspForTypeOne(") if "private void selectDirectRtspForTypeOne(" in original else ""
    code=WRAP
    for marker,src in (("POLICY",policy),("PATTERN",pattern),("SNIFFER",sniff),("TYPE_ONE",normalize),
            ("NEED_PARSE",need),("REAL_START_PLAYER_INTERNAL",player),("TV_START_PLAYBACK",pure),("DIRECT_HELPER",direct)):
        code=code.replace("/* "+marker+" */",src)
    with tempfile.TemporaryDirectory(prefix="tv593-rtsp-ordinary-") as temp:
        out=Path(temp)
        java=out/"Normal.java"
        java.write_text(code)
        subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-d",str(out),str(java)],check=True,timeout=17)
        subprocess.run(["java","-cp",str(out),"Normal","old" if legacy else "new"],check=True,timeout=12)


def capture(support):
    def read(path):
        return (support/path).read_text()
    sniffer=read("app/src/main/java/com/fongmi/android/tv/utils/Sniffer.java")
    site=read("app/src/main/java/com/fongmi/android/tv/api/SiteApi.java")
    result=read("app/src/main/java/com/fongmi/android/tv/bean/Result.java")
    playback=read("app/src/main/java/com/fongmi/android/tv/ui/activity/PlaybackActivity.java")
    policy=read("open-media/src/main/java/androidx/media3/exoplayer/source/TvMediaPolicy.java")
    pattern,=tuple(line for line in sniffer.splitlines() if "public static final Pattern SNIFFER =" in line)
    old,=tuple(line for line in site.splitlines() if "result.setParse(Sniffer.isVideoFormat(id)" in line)
    return (pattern,method(sniffer,"static boolean isVideoFormat(String url, Rule rule)"),old,
            method(result,"public boolean needParse()"),method(playback,"private void startPlayerInternal("),
            method(policy,"public static boolean rtsp(String scheme)"))

if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("project",nargs="?",type=Path,default=ROOT.parents[1])
    cli.add_argument("--support",type=Path,default=None,help="Read-only exact TV sources for an isolated method projection.")
    cli.add_argument("--original",action="store_true")
    args=cli.parse_args()
    project=args.project.resolve(strict=True)
    run(project,capture((args.support or project).resolve(strict=True)),args.original)
