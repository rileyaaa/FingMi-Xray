# SPDX-License-Identifier: GPL-3.0-only
"""Run the external chooser's public entry with inert Android dispatch and player state."""
from pathlib import Path
import re
import subprocess
import tempfile

src = Path(__file__).resolve().parents[2] / "app/src"
main = src / "main/java/com/fongmi/android/tv"
base = main / "ui/activity/PlaybackActivity.java"
video = src / "leanback/java/com/fongmi/android/tv/ui/activity/VideoActivity.java"
intent = main / "playback/PlaybackIntent.java"


def methods(path, *names):
    code = path.read_text(encoding="utf-8")
    result = []
    for name in names:
        matches = re.findall(r"(?ms)^    (?:private|public|protected) [^{}\n]+\b" + name
                             + r"\([^{}\n]*\) \{.*?^    \}", code)
        assert matches, name
        result.extend(matches)
    return "\n".join(result)


add = ("launchExternalPlayer",) if "boolean launchExternalPlayer()" in base.read_text(encoding="utf-8") else ()
source = """
import java.util.*;
import java.util.function.*;
class ExternalLaunch {
    @interface Nullable {}
    static final int RESULT_OK=-1;
    static final long TIME_UNSET=Long.MIN_VALUE+1;
    static final String URI="https://fixture.invalid/video.mp4";
    static class Intent {
        static final String ACTION_VIEW="VIEW";
        static final int FLAG_GRANT_READ_URI_PERMISSION=1;
        String action;
        String mime;
        Uri data;
        int flags;
        final Map<String,Object> extras = new HashMap<>();
        Intent(String action){this.action=action;}
        Intent putExtra(String key,Object value){extras.put(key,value);return this;}
        Intent addFlags(int f){flags|=f;return this;}
        Intent setDataAndType(Uri data,String mime){this.data=data;this.mime=mime;return this;}
        Intent getExtras(){return this;}
        String getString(String k,String fallback){return extras.get(k) instanceof String s?s:fallback;}
        Object get(String k){return extras.get(k);}
    }
    record Uri(String value){static Uri parse(String s){return new Uri(s);}}
    static class FileUtil {
        static Uri getShareUri(String path){
            if(path.equals("/not-shared"))throw new IllegalArgumentException("fixture cannot make URI");
            return new Uri("content://fixture.invalid/file");
        }
    }
    static class Activity {
        boolean unableToStart;
        int attempts;
        int code;
        Intent external;
        void startActivityForResult(Intent result,int code){
            attempts++;
            if(unableToStart)throw new IllegalStateException("fixture Android dispatch denied");
            this.code=code;external=result;
        }
        protected void onActivityResult(int request,int result,Intent data){}
    }
    static class App { static void post(Runnable action){action.run();} }
    static class PlaybackIntent {
        static Intent getChooser(Intent intent){return intent;}
""" + methods(intent, "choose", "onExternalResult", "headerPairs") + """
    }
    static class PlayerManager {
        String url=URI,document="A";
        long position=60_000,seek=-1;
        boolean vod=true;
        String getUrl(){return url;}
        String getDocumentId(){return document;}
        Map<String,String> getHeaders(){return Map.of("X-Test","fixture");}
        boolean isVod(){return vod;}
        long getPosition(){return position;}
        String getMediaTitle(){return "title";}
        boolean canSeek(){return true;}
        void seekTo(long position){seek=position;}
    }
    static class Service {
        Object navigation=new Object();
        int changes,next;
        void setNavigationCallback(Object active,String key){navigation=active;changes++;}
        void dispatchNext(){next++;}
    }
    static class PlaybackActivity extends Activity {
        final Service mService=new Service();
        final PlayerManager manager=new PlayerManager();
        boolean redirect,hasSource=true;
        String getPlaybackKey(){return "fixture";}
        Object getNavigationCallback(){return this;}
        boolean hasPlaybackSource(){return hasSource;}
        PlayerManager player(){return manager;}
        Service service(){return mService;}
""" + methods(base, "setRedirect", "onChoose", *add) + """
    }
    static class VideoActivity extends PlaybackActivity {
        boolean isNativePlaybackCurrent(){return true;}
        boolean isDestroyed(){return false;}
        boolean isFinishing(){return false;}
        private String externalDocumentId;
""" + methods(video, "onChoose", "ownsExternalResult", "onActivityResult") + """
    }
    static int total,fail;
    static void check(boolean condition,String name){
        total++;if(!condition){fail++;System.out.println("FAIL "+name);}
    }
    static void timestamp(boolean vod,long pos){
        PlaybackActivity a=new VideoActivity();
        a.manager.vod=vod;a.manager.position=pos;
        a.onChoose();
        Intent sent=a.external;
        check(sent!=null && a.code==1001 && sent.action.equals(Intent.ACTION_VIEW)
                && sent.data.value().equals(URI) && sent.mime.equals("video/*")
                && sent.flags==Intent.FLAG_GRANT_READ_URI_PERMISSION && sent.get("title").equals("title")
                && Arrays.equals((String[])sent.get("headers"),new String[]{"X-Test","fixture"})
                && sent.get("return_result").equals(vod),"chooser contract "+vod+"/"+pos);
        Object signedPosition=sent==null?null:sent.get("position");
        check(vod && pos>=0 && pos<=Integer.MAX_VALUE
                ? Integer.valueOf((int)pos).equals(signedPosition) : signedPosition==null,
                "valid start position only "+vod+"/"+pos);
        check(a.redirect && a.mService.navigation==null && a.mService.changes==1,"real launch transfers navigation");
    }
    static void unsuccessful(boolean leanback,String fault){
        PlaybackActivity a=leanback?new VideoActivity():new PlaybackActivity();
        switch(fault){
            case "null" -> a.manager.url=null;
            case "empty" -> a.manager.url="";
            case "unshared" -> a.manager.url="/not-shared";
            case "enum" -> a.unableToStart=true;
            case "no-source" -> a.hasSource=false;
        }
        Object navigation=a.mService.navigation;
        a.onChoose();
        check(a.external==null && a.attempts==(fault.equals("enum")?1:0),"no launched activity "+leanback+"/"+fault);
        check(!a.redirect && a.mService.navigation==navigation && a.mService.changes==0,"retain active controls "+leanback+"/"+fault);
        if(leanback){
            a.onActivityResult(1001,RESULT_OK,new Intent("receipt").putExtra("end_by","user").putExtra("position",345));
            check(a.manager.seek==-1,"failed launch cannot handle a player receipt "+fault);
        }
    }
    static Intent receipt(int position){
        return new Intent("receipt").putExtra("end_by","user").putExtra("position",position);
    }
    static void originalReceipt(boolean changeDocument,boolean cancelled,boolean wouldFail){
        var a=new VideoActivity();
        a.onChoose();
        a.unableToStart=wouldFail;
        if(changeDocument)a.manager.document="B";
        a.onChoose(); // A is still outstanding; the shared code may not identify B yet.
        a.onActivityResult(1001,cancelled?0:RESULT_OK,cancelled?null:receipt(345));
        check(a.manager.seek==(changeDocument||cancelled?-1:345),
                "first request's return not attributed to another source "+changeDocument+"/"+cancelled+"/"+wouldFail);
        check(a.mService.changes==1 && a.attempts==1,"only one outstanding chooser "+wouldFail);
        a.unableToStart=false;
        a.onChoose();
        a.onActivityResult(1001,RESULT_OK,receipt(0));
        check(a.attempts==2 && a.manager.seek==0,"explicit zero after fresh handoff "+cancelled);
    }
    public static void main(String[] args){
        for(boolean vod:List.of(true,false))for(long p:new long[]{0,900,60_000,Integer.MAX_VALUE,
            (long)Integer.MAX_VALUE+1,4_294_967_333L,Long.MAX_VALUE,TIME_UNSET,-1,Long.MIN_VALUE})timestamp(vod,p);
        for(boolean tv:List.of(true,false))for(String fault:List.of("null","empty","unshared","enum","no-source"))
            unsuccessful(tv,fault);
        for(boolean changed:List.of(false,true))for(boolean cancelled:List.of(false,true))
            for(boolean wouldFail:List.of(false,true))originalReceipt(changed,cancelled,wouldFail);
        System.out.printf("TV_EXTERNAL_LAUNCH %d/%d JVM; actual chooser/redirect/result methods, Android doubles%n",total-fail,total);
        if(fail>0)throw new AssertionError(fail);
    }
}
"""
with tempfile.TemporaryDirectory() as tmp:
    file = Path(tmp) / "ExternalLaunch.java"
    file.write_text(source, encoding="utf-8")
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-proc:none",
                    "-encoding", "UTF-8", "-d", tmp, str(file)], check=True)
    subprocess.run(["java", "-cp", tmp, "ExternalLaunch"], check=True)
