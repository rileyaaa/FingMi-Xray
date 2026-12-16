# SPDX-License-Identifier: GPL-3.0-only
"""Exercise the actual search API, queued callbacks and TV dialog methods.
No socket, Android framework, credentials or external client in this projection.
"""
from pathlib import Path
import os
import re
import sys
import subprocess
import tempfile

main = Path(__file__).resolve().parents[2] / "app/src/main/java/com/fongmi/android/tv"
dialog = (main / "ui/dialog/DanmakuSearchDialog.java").read_text()
video = (main.parents[5] / "leanback/java/com/fongmi/android/tv/ui/activity/VideoActivity.java").read_text()
media = (main / "playback/vod/VodPlaybackMedia.java").read_text()
api = (main / "api/DanmakuApi.java").read_text()
callback = (main / "impl/ApiCallback.java").read_text()


def method(text, name, *, optional=False):
    match = re.search(rf"(?ms)^    (?:public|private|protected) [^\n]*?\b{name}\([^;{{}}]*\) \{{.*?^    \}}", text)
    if not match and optional:
        return ""
    return match[0]


source = """
import java.io.*;
import java.util.*;
import java.util.concurrent.atomic.*;
import java.util.function.*;
class Search {
    @interface NonNull {}
    @interface Nullable {}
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
    static class Notify {static final List<Object> notices=new ArrayList<>();static void show(Object s){notices.add(s);}}
    static class Util {static void hideKeyboard(Object v){}}
    static class DanmakuSetting {
        static String endpoint,fallback="";
        static String getEffectiveApiUrl(){return TextUtils.isEmpty(endpoint)?fallback:endpoint;}
        static void putApiUrl(String url){endpoint=url;}
        static boolean isLoad(){return true;}
        static boolean isAuto(){return true;}
        static boolean isSpiderFirst(){return true;}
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
    static class PlaybackDialog {
        // The HTTP subtitle gate projects the shared PlaybackDialog and Activity guards.
        static boolean ownsSearchPlayback(Search x,PlayerManager p){return p!=null&&!p.isEmpty()&&x.owner;}
    }
    boolean owner=true;
    static class PlayerManager {
        String id="program";
        Call.Factory scope;
        String getPlaybackId(){return id;}
        Call.Factory getScopedPlaybackCalls(){return scope;}
        boolean isEmpty(){return false;}
        MediaMetadata getMetadata(){return new MediaMetadata();}
        void setDanmaku(Danmaku item){chosen++;}
        void addDanmaku(Danmaku item){added++;}
        int added;
        int chosen;
    }
    final Search binding=this;
    private final DanmakuApi api=new DanmakuApi();
    private final List<Danmaku> adapter=new ArrayList<>();
    private final ViewPlaybackSearchBinding searchBar=new ViewPlaybackSearchBinding();
    private PlayerManager player;
    private String playbackId;
    private boolean inputsInitialized;
    int ready,errors,settings;
    boolean loading,visible;
    void onSetting(){settings++;}
    void showProgress(){loading=true;visible=false;}
    void showResults(boolean empty){loading=false;visible=!empty;if(!empty)ready++;else errors++;}
    void dismiss(){}
""" + "\n".join(l.replace("okhttp3.Call.", "Call.") for l in dialog.splitlines()
                 if " playbackCalls;" in l or "private String searchEndpoint;" in l) + "\n" + \
    "\n".join(method(dialog,n) for n in ["bindPlayer","bindSearchInputs","checkSearchPlayback","isCurrentPlayback",
    "clearResults","getKeyword","search","onSuccess","onError","onItemClick","setDanmakuApi"]) + \
    method(dialog, "checkSearchEndpoint", optional=True) + """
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
            case "preempted"->x.owner=false;
            case "direct"->{if(scoped)p.scope=null;else p.scope=new Client();}
            case "title"->p.id="replacement";
            case "unbind"->x.bindPlayer(null);
            case "second"->x.search();
            case "abandon"->x.api.cancel();
        }
        App.drain();
        if(action.equals("ok")||action.equals("lateClick")||action.equals("lostClick")){
            if(x.adapter.size()!=1||x.ready!=1)return false;
            if(action.equals("lateClick"))p.scope=new Client();
            if(action.equals("lostClick"))x.owner=false;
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
    static boolean endpoint(boolean scoped,boolean get,String event) {
        sent.clear();Notify.notices.clear();
        String sourceA="https://one.fixture.invalid/lookup"+(get?"/{name}/{episode}":"");
        String sourceB="https://two.fixture.invalid/lookup"+(get?"/{name}/{episode}":"");
        DanmakuSetting.endpoint=sourceA;DanmakuSetting.fallback="";
        var x=new Search();var p=new PlayerManager();
        if(scoped)p.scope=new Client();
        x.bindPlayer(p);x.search();
        Call first=sent.getFirst();
        boolean success=!event.equals("clearError") && !event.equals("externError");
        if(event.equals("clickOld")||event.equals("queryEmpty")) {first.finish(true);App.drain();}
        Danmaku old=x.adapter.isEmpty()?null:x.adapter.getFirst();
        switch(event) {
            case "clear","clearError" -> {
                first.finish(success);
                x.setDanmakuApi("");
            }
            case "extern","externError" -> {
                DanmakuSetting.endpoint="";
                first.finish(success);
            }
            case "clickOld" -> {
                DanmakuSetting.endpoint=sourceB;
                x.onItemClick(old);
            }
            case "queryEmpty" -> {
                x.searchBar.keyword.setText("");
                x.setDanmakuApi(sourceB);
            }
            case "fallback","reselect" -> {
                if(event.equals("fallback"))DanmakuSetting.fallback=sourceB;
                first.finish(true);
                x.setDanmakuApi(event.equals("fallback")?"":sourceA);
            }
            default -> throw new AssertionError();
        }
        App.drain();
        int expected=event.equals("clickOld")||event.equals("queryEmpty")?1:0;
        if(!Notify.notices.isEmpty()||p.chosen!=0||x.ready!=expected||!x.adapter.isEmpty()||x.visible)return false;
        if(event.equals("fallback")||event.equals("reselect")){
            if(sent.size()!=2||!first.cancelled||!x.loading)return false;
            Call chosen=sent.getLast();
            String prefix=event.equals("fallback")?"https://two.fixture.invalid":"https://one.fixture.invalid";
            if(!chosen.request.address().startsWith(prefix)||chosen.owner!=first.owner)return false;
            chosen.finish(true);App.drain();
            return x.ready==1&&x.adapter.size()==1&&x.visible&&!x.loading;
        }
        return sent.size()==1&&!x.loading
            && (!event.equals("clear")&&!event.equals("clearError")||first.cancelled);
    }
    static boolean capturedEndpoint() {
        sent.clear();
        DanmakuSetting.endpoint="https://two.fixture.invalid/lookup";
        var factory=new Client();
        var manual=new DanmakuApi();
        """ + ('manual.searchAt("https://one.fixture.invalid/lookup","A","3",factory,items->{},failure->{});'
              if "void searchAt(" in api else 'manual.search("A","3",factory,items->{},failure->{});') + """
        return sent.size()==1&&sent.getFirst().request.address().equals("https://one.fixture.invalid/lookup");
    }
    static class VodConfig {
        static final VodConfig instance=new VodConfig();
        static VodConfig get(){return instance;}
        VodConfig getSite(String key){return this;}
        boolean disabled;
        int getDanmaku(){return disabled?0:1;}
    }
    static class Episode {String getName(){return "3";}}
    static class Result {
        boolean spider;
        String getKey(){return "fixture";}
        List<Danmaku> getDanmaku(){return spider?List.of(new Danmaku()):List.of();}
    }
    static class History {String getVodName(){return "A";}}
    static class ExternalPlayback {
        static void apply(Result result,Object intent){}
        static long takePosition(Object intent,long p){return p;}
    }
    static class VodPlaybackMedia {
""" + media[media.index("    public static void searchDanmaku("):].replace("okhttp3.Call.", "Call.") + """
    static class Screen {
        final Screen mVod=this,fingmiPipe=this,mInput=this,mBinding=this,video=this;
        final PlayerManager player=new PlayerManager();
        final Client client=new Client();
        Result current;
        boolean protectedRoute,bound=true,canPlay=true,admitted=true;
        Consumer<Call.Factory> receipt;
        Object resolvedIdentity(){return current;}
        boolean prefers(Object id,boolean auto){return protectedRoute;}
        Screen captureResolvedSource(Result result){return isCurrentResult(result)?this:null;}
        boolean owns(Result item){return isCurrentResult(item);}
        boolean isCurrentResult(Result result){return result==current;}
        boolean isBindingOwner(){return bound;}
        boolean isNativePlaybackCurrent(){return bound;}
        Object getIntent(){return null;}
        PlayerManager player(){return player;}
        void cancelSeek(){} void stopWebPlayback(){} void stop(){}
        void scopedPlaybackBlocked(){} void resetPlaybackForError(String msg){}
        void discardIfInstalledFactory(Call.Factory calls){}
        boolean canAttachScopedHttpPlayback(Result result,boolean parse){return canPlay;}
        Screen getSite(){return this;}long getTimeout(){return 1;}String getHistoryKey(){return "fixture";}
        void open(Consumer<Call.Factory> ready,Runnable failed,Runnable reset){receipt=ready;}
        boolean startWebPlayback(Object view,Result result){return false;}
        void startPlayer(String key,Result r,boolean parse,long timeout,long pos,MediaMetadata meta){player.scope=null;}
        boolean startScopedVodPlayback(String key,Result r,long timeout,long pos,MediaMetadata meta,Call.Factory calls,Screen lease){
            if(!admitted||!bound||!lease.owns(r))return false;
            player.scope=calls;return true;
        }
""" + "\n".join(l.replace("okhttp3.Call.","Call.") for l in video.splitlines() if l.strip().endswith(" pendingComments;") and "private " in l) + "\n" + \
    "\n".join(method(video,n).replace("okhttp3.Call.","Call.") for n in ["loadDanmaku","startPlayback"]) + """
    }
    static boolean automatic(boolean scoped,boolean get,String action){
        DanmakuApi.cancelAutomaticSearch();sent.clear();
        DanmakuSetting.endpoint="https://fixture.invalid/comments"+(get?"/{name}/{episode}":"");
        VodConfig.get().disabled=action.equals("disabled");
        var x=new Screen();x.protectedRoute=scoped;
        var result=new Result();x.current=result;
        result.spider=action.equals("append");
        x.loadDanmaku(result,new History(),new Episode());
        boolean before=sent.isEmpty();
        x.admitted=!action.equals("refused");
        x.canPlay=!action.equals("unsupported");
        x.startPlayback(result,false,0,new MediaMetadata());
        if(scoped){
            if(action.equals("routeLost"))x.bound=false;
            if(action.equals("replaced"))x.current=new Result();
            if(x.receipt!=null)x.receipt.accept(x.client);
            if(!before)return false;
            if(Set.of("refused","unsupported","routeLost","replaced").contains(action))return sent.isEmpty();
        }
        if(action.equals("disabled"))return sent.isEmpty();
        if(sent.size()!=1)return false;
        var sentCall=sent.get(0);
        if(sentCall.owner!=(scoped?x.client:OkHttp.ordinary))return false;
        sentCall.finish(!action.equals("error"));
        if(action.equals("stale"))x.current=new Result();
        if(action.equals("handoff"))x.player.scope=new Client();
        if(action.equals("lost"))x.bound=false;
        if(action.equals("cancel"))DanmakuApi.cancelAutomaticSearch();
        App.drain();
        return x.player.added==(result.spider?1:0)&&x.player.chosen==(action.equals("normal")?1:0)
          &&sentCall.cancelled==action.equals("cancel");
    }
    public static void main(String[] args){
        int ok=0,total=0;
        for(boolean scoped:List.of(false,true))for(boolean get:List.of(false,true))
            for(String event:List.of("ok","failure","second","title","unbind","abandon","route","direct","lateClick","lostClick","preempted")){
                total++;if(exercise(scoped,get,event))ok++;
            }
        System.out.printf("TV_COMMENT_SEARCH %d/%d JVM manual GET/POST; synthetic queues only%n",ok,total);
        int endpoints=1,correct=capturedEndpoint()?1:0;
        for(boolean scoped:List.of(false,true))for(boolean get:List.of(false,true))
            for(String event:List.of("clear","clearError","extern","externError","clickOld","queryEmpty","fallback","reselect")){
                endpoints++;
                if(endpoint(scoped,get,event))correct++;
                else System.err.printf("COMMENT_ENDPOINT %s scoped=%s get=%s%n",event,scoped,get);
            }
        System.out.printf("TV_COMMENT_ENDPOINT %d/%d JVM; source removal, replacement and late receipts%n",correct,endpoints);
        DanmakuSetting.fallback="";
        int good=0,count=0;
        for(boolean scoped:List.of(false,true))for(boolean get:List.of(false,true))
            for(String event:List.of("normal","error","disabled","append","stale","lost","handoff","cancel",
                    "refused","unsupported","routeLost","replaced")){
                if(!scoped&&Set.of("refused","unsupported","routeLost","replaced").contains(event))continue;
                count++;if(automatic(scoped,get,event))good++;
            }
        System.out.printf("TV_COMMENT_AUTO %d/%d JVM activation, failure, delayed ownership%n",good,count);
        if(ok!=total||good!=count||correct!=endpoints)System.exit(1);
    }
}
"""

# The pinned HTTP gate also compiles the real Call/Request and form builder.
# Only the in-memory factory implements enqueue. No DNS, socket or player.
cp = []
if len(sys.argv) == 2:
    cp = ["-cp", sys.argv[1]]
    http = (main.parents[7] / "catvod/src/main/java/com/github/catvod/net/OkHttp.java").read_text()
    source = "import okhttp3.*;\n" + source[:source.index("    static class Response implements")] + """
    static class OkHttp {
        static Call newCall(String address, String tag) {throw new AssertionError("direct GET");}
        static Call newCall(String address, Object body, String tag) {throw new AssertionError("direct POST");}
""" + method(http,"toBody") + """
    }
""" + callback[callback.index("public record ApiCallback"):] + "\n    static " + \
    api[api.index("public final class DanmakuApi"):] + """
    public static void main(String[] args) throws Exception {
        int passed=0;
        for(String mode:List.of("automatic","manual","captured"))for(boolean get:List.of(false,true)) {
            boolean auto=mode.equals("automatic");
            var seen=new ArrayList<Request>();
            var sent=new AtomicInteger();
            var cancelled=new AtomicInteger();
            Call.Factory recorder=request -> {
                seen.add(request);
                return (Call)java.lang.reflect.Proxy.newProxyInstance(Call.class.getClassLoader(),new Class<?>[]{Call.class},
                    (obj, method, params) -> switch(method.getName()){
                        case "enqueue" -> {sent.incrementAndGet();yield null;}
                        case "cancel" -> {cancelled.incrementAndGet();yield null;}
                        default -> throw new AssertionError(method.getName());
                    });
            };
            String base="https://fixture.invalid/comments";
            String selected=base+(get?"/{name}/{episode}":"");
            DanmakuSetting.endpoint=mode.equals("captured")?"https://decoy.fixture.invalid":selected;
            var manual=new DanmakuApi();
            String title=get?"A":"A &B+";
            if(auto)DanmakuApi.searchInPlayback(title,"3",recorder,x->{});
            else if(mode.equals("captured")) """ + ('manual.searchAt(selected,title,"3",recorder,x->{},e->{});'
                                                  if "void searchAt(" in api else 'manual.search(title,"3",recorder,x->{},e->{});') + """
            else manual.search(title,"3",recorder,x->{},e->{});
            if(sent.get()!=1||seen.size()!=1||cancelled.get()!=0)throw new AssertionError("wrong call count");
            var req=seen.get(0);
            if(!(req.tag() instanceof String tag)||!tag.startsWith("DanmakuApi"))throw new AssertionError("tag");
            if(get){
                if(!req.method().equals("GET")||req.body()!=null||
                    !req.url().toString().equals(base+"/encoded-converted-A/encoded-converted-3"))
                    throw new AssertionError("GET path");
            }else{
                if(!req.method().equals("POST")||!req.url().toString().equals(base)||!(req.body() instanceof FormBody form))
                    throw new AssertionError("POST");
                var data=new okio.Buffer();
                form.writeTo(data);
                if(!Set.of(data.readUtf8().split("&")).equals(Set.of("name=converted-A+%26B%2B","episode=converted-3")))
                    throw new AssertionError("POST fields");
            }
            for(int i=0;i<2;i++)if(auto)DanmakuApi.cancelAutomaticSearch();else manual.cancel();
            if(cancelled.get()!=1)throw new AssertionError("cancel");
            passed++;
        }
        System.out.printf("TV_COMMENT_REQUEST %d/6 real OkHttp construction; fake transport, URI and conversion%n",passed);
    }
}
"""

with tempfile.TemporaryDirectory() as tmp:
    out = Path(tmp)
    path = out / "Search.java"
    path.write_text(source, encoding="utf-8")
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-proc:none", *cp, "-d", out, path], check=True)
    subprocess.run(["java", "-cp", str(out) + (os.pathsep + cp[-1] if cp else ""), "Search"], check=True)
