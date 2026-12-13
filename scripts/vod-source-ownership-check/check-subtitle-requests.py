# SPDX-License-Identifier: GPL-3.0-only
"""Actual subtitle request building and playback handoff; no service, credentials, DNS or sockets."""
from pathlib import Path
import os
import re
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[2]
base = root / "app/src/main/java/com/fongmi/android/tv"
api = (base / "api/SubtitleApi.java").read_text()
dialog = (base / "ui/dialog/SubtitleSearchDialog.java").read_text()
owner = (base / "ui/dialog/PlaybackDialog.java").read_text()
screen = (base / "ui/activity/PlaybackActivity.java").read_text()


def method(src, name):
    return re.search(rf"(?ms)^    (?:public|private|protected) [^\n]*?\b{name}\([^;{{}}]*\) \{{.*?^    \}}", src)[0]


wire = api[api.index("    private static final int LOOKUP_TIMEOUT"):api.index("    public void search(")]
wire += api[api.index("    private static Request downloadRequest"):api.index("    private void unzip(")]
wire += api[api.index("    private static final class Strict"):]
source = """
package com.fingmi593.tv;
import okhttp3.*;
import java.util.*;
import java.io.*;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.Consumer;
class Subtitles {
    static final String TARGET="https://fixture.example.com/files";
    static OkHttpClient makeClient(){
        return new OkHttpClient.Builder().followRedirects(false).followSslRedirects(false)
            .dns(name->{throw new AssertionError("unexpected DNS");})
            .addInterceptor(new ScopedHttpRequests(()->true)).build();
    }
    static class OkHttp {
        static final OkHttpClient direct=makeClient();
        static int directUses;
        static OkHttpClient cancelled;
        static OkHttpClient client(){directUses++;return direct;}
        static void cancel(String tag){cancelled=direct;}
        static void cancel(OkHttpClient c,String tag){cancelled=c;}
    }
    static class NetOptions {static NetOptions from(String json){return new NetOptions();}}
    enum Service {PLAIN,SUBSOURCE}
    record Option(){}
    record SubtitleSearchItem(Service kind) {
        String getName(){return "fixture";}
        String getUrl(){return TARGET;}
        Service getService(){return kind;}
    }
    static class SubtitleServiceSource {
        static Request subSourceDownload(Option opt,String url){return new Request.Builder().url(url).build();}
    }
    record SubtitleDownloadCallback(SubtitleApi api,Download task,int id,SubtitleSearchItem item,
        Consumer<List<SubtitleSearchItem>> success,Consumer<Exception> error){}
    static class Download {
        final Request request;Call.Factory calls;
        boolean resume=true,cancelled;
        Download(Request request){this.request=request;}
        Download tag(String tag){return this;}
        Download resume(boolean value){resume=value;return this;}
        void start(SubtitleDownloadCallback cb){start(null,cb);}
        void start(Call.Factory calls,SubtitleDownloadCallback cb){this.calls=calls;}
        void cancel(){cancelled=true;}
    }
    static class SubtitleArchive {
        static Download createDownload(String name,Request request){return new Download(request);}
    }
    static class SubtitleApi {
""" + wire + """
    static class PlayerManager {
        Call.Factory calls;
        String id="first";
        Call.Factory getScopedPlaybackCalls(){return calls;}
        String getPlaybackId(){return id;}
        boolean released;
        boolean isReleased(){return released;}
        boolean isEmpty(){return false;}
        MediaMetadata getMetadata(){return null;}
    }
    static class MediaMetadata {String title;}
    static class SubtitleQuery {static String episodeInput(String s){return s;}}
    static class VodPlaybackMedia {static String episodeLabel(MediaMetadata data){return "";}}
    static class Util {static boolean tv=true;static boolean isLeanback(){return tv;}}
    static class PlaybackActivity {
        boolean initialized=true,destroyed,finishing,web,playbackReplaced,bound=true,key=true;
        Object mService=this;
        PlayerManager published,actual;
        PlaybackActivity getPlaybackPlayerState(){return this;}
        PlayerManager getValue(){return published;}
        PlayerManager player(){return actual;}
        boolean isBindingOwner(){return bound;}
        boolean isOwner(){return key;}
        boolean isWebPlaybackActive(){return web;}
        boolean isFinishing(){return finishing;}
        boolean isDestroyed(){return destroyed;}
""" + "\n".join(method(screen,n) for n in ("isNativePlaybackCurrent","isPlaybackCurrent","ownsNativeTrackSelection")) + """
    }
    static class PlaybackDialog {
""" + "\n".join(m.replace("Fragment fragment","Subtitles fragment") for m in re.findall(
    r"(?ms)^    static boolean (?:isCurrentPlayer|ownsSearchPlayback)\(.*?^    \}",owner)) + """
    }
    Object view=this;
    boolean added=true;
    boolean isAdded(){return added;}
    Object getView(){return view;}
    final PlaybackActivity host=new PlaybackActivity();
    PlaybackActivity requireActivity(){return host;}
    Subtitles(){host.published=host.actual=player;}
    final PlayerManager player=new PlayerManager();
    String playbackId;int reset;
    void clearSearch(){reset++;api.cancel();}
    void bindSearchSource(){}
    void setKeyword(CharSequence s){}
    void setEpisode(String s){}
""" + next(l for l in dialog.splitlines() if "SubtitleApi api =" in l) + "\n" + \
    "\n".join(method(dialog, n) for n in ["bindSearchInputs","checkSearchPlayback","hasSearchPlayback","isCurrentPlayback"]) + """
    static boolean exercise(boolean scoped,String action)throws Exception{
        var s=new Subtitles();
        var owner=scoped?makeClient():null;
        var direct=OkHttp.direct;
        s.player.calls=owner;
        s.bindSearchInputs();
        if(!s.checkSearchPlayback())return false;
        OkHttp.cancelled=null;
        OkHttp.directUses=0;
        var request=new Request.Builder().url(TARGET).build();
        switch(action){
            case "search": {
                var call=s.api.newStrictCall(request,8);
                return call.request().tag().equals(s.api.tag)
                    &&call.request().tag(NetOptions.class)==SubtitleApi.NO_REDIRECT
                    &&call.timeout().timeoutNanos()==TimeUnit.SECONDS.toNanos(8)
                    &&OkHttp.directUses==(scoped?0:1);
            }
            case "download","keyed": {
                boolean ordinary=action.equals("download");
                var row=new SubtitleSearchItem(ordinary?Service.PLAIN:Service.SUBSOURCE);
                s.api.downloadFile(1,new Option(),row,x->{},e->{});
                var transfer=s.api.download;
                boolean matched;
                if(ordinary)matched=transfer.calls==owner&&transfer.resume;
                else{
                    var call=transfer.calls.newCall(transfer.request);
                    matched=!transfer.resume&&call.request().tag(NetOptions.class)==SubtitleApi.NO_REDIRECT
                        &&call.timeout().timeoutNanos()==TimeUnit.SECONDS.toNanos(20)
                        &&OkHttp.directUses==(scoped?0:1);
                }
                s.api.cancel();
                return matched&&transfer.cancelled&&OkHttp.cancelled==(scoped?owner:direct);
            }
            case "change","same","retire","service","unsupported": {
                if(action.equals("service"))s.player.id="replacement";
                if(action.equals("change"))s.player.calls=makeClient();
                if(action.equals("retire"))s.player.calls=null;
                if(action.equals("unsupported"))s.player.calls=req->{throw new AssertionError("unknown scope");};
                boolean stable=action.equals("same")||(!scoped&&action.equals("retire"));
                if(s.checkSearchPlayback()!=stable||s.reset!=(stable?0:1))return false;
                return s.checkSearchPlayback()!=action.equals("unsupported");
            }
        }
        throw new AssertionError(action);
    }
    static boolean overlap(boolean scoped,boolean tv,String state){
        Util.tv=tv;
        var s=new Subtitles();
        s.player.calls=scoped?makeClient():null;
        s.bindSearchInputs();
        // LiveData may still point to the original manager during unbind/wake.
        switch(state){
            case "ok" -> {}
            case "release" -> s.player.released=true;
            case "closing" -> s.host.finishing=true;
            case "destroy" -> s.host.destroyed=true;
            case "lost" -> s.host.mService=null;
            case "binding" -> s.host.bound=false;
            case "replaced" -> s.host.playbackReplaced=true;
            case "web" -> s.host.web=true;
            case "view" -> s.view=null;
            case "reinit" -> s.host.initialized=false;
            case "handoff" -> s.host.actual=new PlayerManager();
            case "key" -> s.host.key=false;
            case "detach" -> s.added=false;
            case "unpublish" -> s.host.published=null;
            default -> throw new AssertionError(state);
        }
        boolean expected=state.equals("ok")||(!tv&&!state.equals("detach")&&!state.equals("unpublish"));
        return s.hasSearchPlayback()==expected && s.checkSearchPlayback()==expected;
    }
    static boolean strict(int status)throws Exception{
        var scoped=makeClient();
        var strict=new SubtitleApi(scoped).strictClient();
        if(strict.dispatcher()!=scoped.dispatcher()||strict.connectionPool()!=scoped.connectionPool()||
           strict.hostnameVerifier()!=scoped.hostnameVerifier()||strict.sslSocketFactory()!=scoped.sslSocketFactory()||
           strict.followRedirects()||strict.followSslRedirects()||!strict.interceptors().containsAll(scoped.interceptors()))return false;
        var hits=new AtomicInteger();
        var fixture=strict.newBuilder().addInterceptor(chain->{
            hits.incrementAndGet();
            return new Response.Builder().request(chain.request()).code(status).protocol(Protocol.HTTP_1_1).message("fixture")
                .header("Location","/synthetic").body(ResponseBody.create(new byte[0],null)).build();
        }).build();
        try(var response=fixture.newCall(new Request.Builder().url(TARGET).build()).execute()){
            return hits.get()==1&&response.code()==status&&(status==200||status==404);
        }catch(IOException e){
            return hits.get()==1&&"Subtitle lookup redirect refused".equals(e.getMessage())&&status/100==3;
        }
    }
    public static void main(String[] args)throws Exception{
        int ok=0,total=0;
        for(boolean scoped:List.of(false,true))for(String action:List.of("search","download","keyed","change","same","retire","service","unsupported")){
            total++;if(exercise(scoped,action))ok++;else System.err.println("mismatch scope="+scoped+" action="+action);
        }
        System.out.printf("TV_SUBTITLE_REQUEST %d/%d real OkHttp construction; fake queue and download, NO_SOCKETS%n",ok,total);
        int protectedCount=0;
        for(int status:new int[]{200,301,302,303,307,308,404})if(strict(status))protectedCount++;
        System.out.printf("TV_SUBTITLE_STRICT %d/7 real OkHttp interceptor chain; synthetic responses only%n",protectedCount);
        int owned=0,cases=0;
        for(boolean scoped:List.of(false,true))for(boolean tv:List.of(false,true))
            for(String state:List.of("ok","release","closing","destroy","lost","binding","replaced","web",
                    "view","reinit","handoff","key","detach","unpublish")){
                cases++;
                if(overlap(scoped,tv,state))owned++;
                else System.err.println("FAIL subtitle ownership tv="+tv+" scoped="+scoped+" "+state);
            }
        System.out.printf("TV_SUBTITLE_OWNER %d/%d projected TV/phone controls, stale LiveData, NO_SOCKETS%n",owned,cases);
        if(ok!=total||protectedCount!=7||owned!=cases)System.exit(1);
    }
}
"""

with tempfile.TemporaryDirectory() as tmp:
    out = Path(tmp)
    path = out / "Subtitles.java"
    path.write_text(source, encoding="utf-8")
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-proc:none", "-cp", sys.argv[1], "-d", out, path], check=True)
    subprocess.run(["java", "-cp", str(out) + os.pathsep + sys.argv[1], "com.fingmi593.tv.Subtitles"], check=True)
