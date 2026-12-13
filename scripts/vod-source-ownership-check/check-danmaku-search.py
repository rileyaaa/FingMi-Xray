# SPDX-License-Identifier: GPL-3.0-only
"""Exercise the actual search API, queued callbacks and TV dialog methods.
No socket, Android framework, credentials or external client in this projection.
"""
from pathlib import Path
import re
import subprocess
import tempfile

main = Path(__file__).resolve().parents[2] / "app/src/main/java/com/fongmi/android/tv"
dialog = (main / "ui/dialog/DanmakuSearchDialog.java").read_text()
api = (main / "api/DanmakuApi.java").read_text()
callback = (main / "impl/ApiCallback.java").read_text()


def method(text, name):
    return re.search(rf"(?ms)^    (?:public|private|protected) [^\n]*?\b{name}\([^;{{}}]*\) \{{.*?^    \}}", text)[0]


source = """
import java.io.*;
import java.util.*;
import java.util.concurrent.atomic.*;
import java.util.function.*;
class Search {
    @interface NonNull {}
    static class App {
        static final ArrayDeque<Runnable> tasks=new ArrayDeque<>();
        static void post(Runnable r){tasks.add(r);}
        static void drain(){while(!tasks.isEmpty())tasks.remove().run();}
    }
    static class Danmaku {
        static List<Danmaku> arrayFrom(String text){return List.of(new Danmaku());}
    }
    static class ArrayMap<K,V> extends HashMap<K,V>{}
    static class TextUtils {static boolean isEmpty(String s){return s==null||s.isEmpty();}}
    static class Uri {static String encode(String s){return "encoded-"+s;}}
    static class Trans {static String t2s(String s){return "converted-"+s;}}
    static class R {static class string {static final int error_empty=1,error_play_url=2;}}
    static class ResUtil {static String getString(int n){return String.valueOf(n);}}
    static class Notify {static void show(Object s){}}
    static class Util {static void hideKeyboard(Object v){}}
    static class DanmakuSetting {
        static String endpoint;
        static String getEffectiveApiUrl(){return endpoint;}
        static boolean isLoad(){return true;}
        static boolean isAuto(){return true;}
    }
    static class Response implements AutoCloseable {
        String string(){return "fixture";}
        Response body(){return this;}
        boolean isSuccessful(){return true;}
        int code(){return 200;}String message(){return "ok";}
        public void close(){}
    }
    interface Callback {
        void onResponse(Call call,Response response);
        void onFailure(Call call,IOException e);
    }
    record Request(String address,Object body,Object marker){
        static class Builder {
            String address;Object marker,body;
            Builder url(String v){address=v;return this;}
            Builder tag(Object t){marker=t;return this;}
            Builder post(Object b){body=b;return this;}
            Request build(){return new Request(address,body,marker);}
        }
    }
    static class Call {
        interface Factory {Call newCall(Request request);}
        final Request request;
        final Client owner;
        Callback callback;
        boolean cancelled;
        Call(Client owner,Request request){this.owner=owner;this.request=request;}
        void enqueue(Callback cb){callback=cb;}
        void cancel(){cancelled=true;}
        void finish(boolean ok){
            if(ok)callback.onResponse(this,new Response());else callback.onFailure(this,new IOException("fixture"));
        }
    }
    static class Client implements Call.Factory {
        public Call newCall(Request request){
            var result=new Call(this,request);
            sent.add(result);
            return result;
        }
    }
    static final List<Call> sent=new ArrayList<>();
    static class OkHttp {
        static final Client ordinary=new Client();
        static Map<String,String> toBody(ArrayMap<String,String> values){return values;}
        static Call newCall(String url,String tag){return newCall(url,null,tag);}
        static Call newCall(String url,Object body,String tag){return ordinary.newCall(new Request(url,body,tag));}
        static void cancel(String tag){for(var call:sent)if(call.owner==ordinary&&tag.equals(call.request.marker()))call.cancel();}
    }
""" + callback[callback.index("public record ApiCallback"):]+ "\n    static " + \
    api[api.index("public final class DanmakuApi"):].replace("okhttp3.Request.","Request.") + """
    static class Text {
        String s="";
        void setText(String s){this.s=s;}
        String getText(){return s;}
        int length(){return s.length();}
        void setSelection(int i){}
    }
    static class MediaMetadata {String title="A",artist="3";}
    static class ViewPlaybackSearchBinding {
        final Text keyword=new Text(),episode=new Text();
    }
    static class PlaybackDialog {static boolean isCurrentPlayer(Search x,PlayerManager player){return player!=null;}}
    static class PlayerManager {
        String id="program";
        Call.Factory scope;
        String getPlaybackId(){return id;}
        Call.Factory getScopedPlaybackCalls(){return scope;}
        boolean isEmpty(){return false;}
        MediaMetadata getMetadata(){return new MediaMetadata();}
        void setDanmaku(Danmaku item){chosen++;}
        int chosen;
    }
    final Search binding=this;
    private final DanmakuApi api=new DanmakuApi();
    private final List<Danmaku> adapter=new ArrayList<>();
    private final ViewPlaybackSearchBinding searchBar=new ViewPlaybackSearchBinding();
    private PlayerManager player;
    private String playbackId;
    private boolean inputsInitialized;
    int ready,errors;
    void onSetting(){throw new AssertionError();}
    void showProgress(){}
    void showResults(boolean empty){if(!empty)ready++;else errors++;}
    void dismiss(){}
""" + "\n".join(l.replace("okhttp3.Call.", "Call.") for l in dialog.splitlines() if " playbackCalls;" in l) + "\n" + \
    "\n".join(method(dialog,n) for n in ["bindPlayer","bindSearchInputs","checkSearchPlayback","isCurrentPlayback",
    "clearResults","getKeyword","search","onSuccess","onError","onItemClick"]) + """
    static boolean exercise(boolean scoped,boolean get,String action){
        sent.clear();
        var x=new Search();
        var p=new PlayerManager();
        if(scoped)p.scope=new Client();
        var owner=scoped?p.scope:OkHttp.ordinary;
        DanmakuSetting.endpoint="https://fixture.invalid/comments"+(get?"/{name}/{episode}":"");
        x.bindPlayer(p);
        x.search();
        if(sent.size()!=1)return false;
        Call first=sent.get(0);
        boolean valid=first.owner==owner && first.request.marker()!=null && (get?
            first.request.address().endsWith("/encoded-converted-A/encoded-converted-3") && first.request.body()==null:
            first.request.body().equals(Map.of("name","converted-A","episode","converted-3")));
        first.finish(!action.equals("failure"));
        switch(action){
            case "route"->p.scope=new Client();
            case "direct"->{if(scoped)p.scope=null;else p.scope=new Client();}
            case "title"->p.id="replacement";
            case "unbind"->x.bindPlayer(null);
            case "second"->x.search();
            case "abandon"->x.api.cancel();
        }
        App.drain();
        if(action.equals("ok")||action.equals("lateClick")){
            if(x.adapter.size()!=1||x.ready!=1)return false;
            if(action.equals("lateClick"))p.scope=new Client();
            x.onItemClick(x.adapter.get(0));
            return valid && p.chosen==(action.equals("ok")?1:0);
        }
        valid &= x.ready==0 && x.adapter.isEmpty();
        if(action.equals("failure"))valid &= x.errors==1;
        if(action.equals("second")){
            valid &= first.cancelled&&sent.size()==2&&sent.get(1).owner==owner;
            sent.get(1).finish(true);App.drain();
            valid &= x.ready==1&&x.adapter.size()==1;
        }
        if(action.equals("abandon")||action.equals("unbind"))valid &= first.cancelled;
        return valid;
    }
    public static void main(String[] args){
        int ok=0,total=0;
        for(boolean scoped:List.of(false,true))for(boolean get:List.of(false,true))
            for(String event:List.of("ok","failure","second","title","unbind","abandon","route","direct","lateClick")){
                total++;if(exercise(scoped,get,event))ok++;
            }
        System.out.printf("TV_COMMENT_SEARCH %d/%d JVM manual GET/POST; synthetic queues only%n",ok,total);
        if(ok!=total)System.exit(1);
    }
}
"""

with tempfile.TemporaryDirectory() as tmp:
    out = Path(tmp)
    path = out / "Search.java"
    path.write_text(source, encoding="utf-8")
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-proc:none", "-d", out, path], check=True)
    subprocess.run(["java", "-cp", out, "Search"], check=True)
