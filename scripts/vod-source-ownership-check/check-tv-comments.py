# SPDX-License-Identifier: GPL-3.0-only
"""Run the app's danmaku source selection against a deduplicating controller.
Host only: no custom Media3 internals, network, Android UI or actual playback.
"""
from pathlib import Path
import re
import subprocess
import tempfile

main = Path(__file__).resolve().parents[2] / "app/src/main/java/com/fongmi/android/tv"
screen = (main / "ui/activity/PlaybackActivity.java").read_text()
spec = (main / "player/media/PlaySpec.java").read_text()
dialog = (main / "ui/dialog/DanmakuDialog.java").read_text()
manager = (main / "player/PlayerManager.java").read_text()
live = (main / "player/LiveDanmaku.java").read_text()


def method(text, name):
    return re.search(rf"(?ms)^    (?:public|private|protected) [^\n]*?\b{name}\([^;{{}}]*\) \{{.*?^    \}}", text)[0]


source = """
import java.util.*;
class Sidecar {
    @interface Nullable {}
    record Uri(String scheme) {String getScheme(){return scheme;}}
    static class okhttp3 {
        interface Call {interface Factory {}}
        static class OkHttpClient implements Call.Factory {}
    }
    static class OkHttp {
        static final okhttp3.OkHttpClient normal=new okhttp3.OkHttpClient();
        static okhttp3.OkHttpClient player(){return normal;}
    }
    static class PlayerView {
        Object player=new Object();
        Object getPlayer(){return player;}
        void setPlayer(Object p){player=p;}
    }
    static class LiveDanmaku {
        Uri value;
        int starts;
        void setDataSource(Uri uri){value=uri;if(uri!=null)starts++;}
""" + method(live,"isLive") + """
    }
    static class Controller {
        Uri uri;
        int requests;
        okhttp3.OkHttpClient next=OkHttp.player(),running;
        void setOkHttpClient(okhttp3.OkHttpClient value){
            if(uri!=null)throw new AssertionError("old source still attached at client handoff");
            next=value;
        }
        void setDataSource(Uri value){
            if(Objects.equals(uri,value))return;
            uri=value;
            running=value==null?null:next;
            if(value!=null)requests++;
        }
    }
    record Danmaku(String url) {
        static Danmaku from(String name,String url){return new Danmaku(url);}
        void setSelected(boolean enabled){}
        boolean isEmpty(){return url.isEmpty();}
    }
    static class PlaySpec {
        final List<Danmaku> danmakus=new ArrayList<>();
        final okhttp3.Call.Factory scope;
        PlaySpec(okhttp3.Call.Factory scope){this.scope=scope;}
        okhttp3.Call.Factory getScopedCalls(){return scope;}
""" + "\n".join(l for l in spec.splitlines() if "Set<Uri> pickedDanmaku =" in l) + "\n" + \
    "\n".join(method(spec,n) for n in ["selectPickedDanmaku","selectDanmaku","isPickedDanmaku"]) + """
    }
    static class FileUtil { static String getDisplayName(Uri uri){return "chosen";} }
    static class PlaybackDialog { static boolean isCurrentPlayer(Sidecar screen,PlayerManager p){return true;} }
    Uri pendingDanmaku;
    void dismiss(){}
""" + method(dialog,"applyPendingDanmaku") + """
    static class PlayerManager {
        PlaySpec spec;
        Uri selected;
        Uri getSelectedDanmakuUri(){return selected;}
        void unbindPlayerView(PlayerView v){}
        int notifications;
        void notifyDanmakuSourceChanged(){notifications++;}
""" + "\n".join(method(manager,n) for n in ["getScopedPlaybackCalls","isPickedDanmaku","setPickedDanmaku"]) + """
    }
    static class ComponentName {}
    boolean initialized=true;
    Object pendingResume,mService=new Object();
    final Sidecar playbackPlayerState=this;
    final PlayerView view=new PlayerView();
    final LiveDanmaku liveDanmaku=new LiveDanmaku();
    final Controller danmakuController=new Controller();
    final PlayerManager player=new PlayerManager();
    boolean owner=true;
    boolean isOwner(){return owner;}
    PlayerManager player(){return player;}
    PlayerView getPlayerView(){return view;}
    void releaseController(){} void setValue(Object value){}
""" + "\n".join(l for l in screen.splitlines() if l.startswith("    ") and l.strip().endswith(" danmakuScope;")) + "\n" + \
    "\n".join(method(screen,n) for n in ["syncDanmakuSource","setDanmakuSource","detachPlayerView","onServiceDisconnected"]) + \
    (method(screen,"clearDanmakuSource") if "void clearDanmakuSource(" in screen else "") + """
    boolean choose(okhttp3.Call.Factory scope,Uri uri) {
        player.spec=new PlaySpec(scope);
        player.selected=uri;
        syncDanmakuSource();
        if(scope!=null){
            if(liveDanmaku.value!=null)return false;
            if(!(scope instanceof okhttp3.OkHttpClient)||uri==null||
               !Set.of("http","https","HTTPS").contains(uri.scheme()))return danmakuController.uri==null;
            return uri.equals(danmakuController.uri)&&danmakuController.running==scope;
        }
        if(LiveDanmaku.isLive(uri))return uri.equals(liveDanmaku.value)&&danmakuController.uri==null;
        return liveDanmaku.value==null && Objects.equals(danmakuController.uri,uri)
                && (uri==null||danmakuController.running==OkHttp.player());
    }
    public static void main(String[] args) {
        var a=new okhttp3.OkHttpClient();
        var b=new okhttp3.OkHttpClient();
        var unsupported=new okhttp3.Call.Factory(){};
        var clients=new okhttp3.Call.Factory[]{null,a,b,unsupported};
        int ok=0,total=0;
        for(String scheme:new String[]{"http","https","HTTPS","spider","file","content","none"})
            for(var prior:clients)for(var next:clients) {
                var x=new Sidecar();
                Uri uri=scheme.equals("none")?null:new Uri(scheme);
                boolean valid=x.choose(prior,uri);
                valid &= x.choose(next,uri);
                int count=x.danmakuController.requests;
                valid &= x.choose(next,uri);
                valid &= x.danmakuController.requests==count;
                x.owner=false;
                x.player.selected=new Uri("spider");
                x.syncDanmakuSource();
                valid &= x.danmakuController.requests==count;
                x.owner=true;
                valid &= x.choose(prior,uri);
                total++;if(valid)ok++;
            }
        for(String scheme:List.of("content","file","spider")){
            var x=new Sidecar();var uri=new Uri(scheme);
            boolean valid=x.choose(a,uri);
            x.pendingDanmaku=uri;
            x.applyPendingDanmaku();
            x.syncDanmakuSource();
            boolean file=!scheme.equals("spider");
            valid &= x.player.notifications==1 && x.liveDanmaku.starts==0;
            valid &= (x.danmakuController.running==a)==file;
            valid &= x.choose(b,uri);
            total++;if(valid)ok++;
        }
        for(boolean lost:List.of(false,true)){
            var x=new Sidecar();
            boolean valid=x.choose(a,new Uri("https"));
            if(lost)x.onServiceDisconnected(new ComponentName());else x.detachPlayerView();
            valid &= x.danmakuController.uri==null&&x.danmakuController.running==null;
            x.mService=new Object();x.view.setPlayer(new Object());
            valid &= x.choose(null,new Uri("https"));
            total++;if(valid)ok++;
        }
        System.out.printf("TV_DANMAKU_SCOPE %d/%d host; client selection, handoff and retirement; no HTTP%n",ok,total);
        if(ok!=total)System.exit(1);
    }
}
"""

with tempfile.TemporaryDirectory() as tmp:
    out = Path(tmp)
    path = out / "Sidecar.java"
    path.write_text(source, encoding="utf-8")
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-proc:none", "-d", out, path], check=True)
    subprocess.run(["java", "-cp", out, "Sidecar"], check=True)
