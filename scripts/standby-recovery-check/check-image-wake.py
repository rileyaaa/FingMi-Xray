# SPDX-License-Identifier: GPL-3.0-only
"""Retire stale image failures and route later requests through the current API client."""
from pathlib import Path
import re
import subprocess
import tempfile

root = Path(__file__).resolve().parents[2]
utils = root / "app/src/main/java/com/fongmi/android/tv/utils"
tv = root / "app/src/leanback/java/com/fongmi/android/tv/ui/activity"
img = (utils / "ImgUtil.java").read_text(encoding="utf-8")
module = (utils / "OkGlideModule.java").read_text(encoding="utf-8")
http = (root / "catvod/src/main/java/com/github/catvod/net/OkHttp.java").read_text(encoding="utf-8")


def method(src, signature):
    found = re.findall(r"(?ms)^    (?:private|public|protected) [^\n]*? " + re.escape(signature) + r" \{.*?^    \}", src)
    if len(found) != 1:
        raise ValueError(signature)
    return found[0]


def retire(cls):
    page = (tv / (cls + "Activity.java")).read_text(encoding="utf-8")
    wake = method(page, "recoverHome()" if cls == "Home" else "onResume()")
    calls = [line.strip().replace("com.github.catvod.net.", "") for line in wake.splitlines()
             if "refreshForegroundNetwork(" in line or "resetNetworkFailures(" in line]
    return " ".join(calls)


fields = "\n".join(s for s in img.splitlines() if "static " in s and (" failed " in s or " failureEpoch" in s))
reset = method(img, "resetNetworkFailures()") if "resetNetworkFailures()" in img else ""
java = """
import java.util.*;
import java.io.InputStream;
class ImageWake {
    @interface NonNull {} @interface Nullable {}
    record Drawable(String text){}
    interface Target<T>{}
    static class GlideException {}
    static class DataSource {}
    interface RequestListener<T> {
        boolean onLoadFailed(GlideException e,Object model,Target<T> target,boolean first);
        boolean onResourceReady(T resource,Object model,Target<T> target,DataSource origin,boolean first);
    }
    static class View { static int GONE=8,VISIBLE=0; }
    static class ImageView {
        Drawable visible; int renders;
        void setVisibility(int value){}
        void setScaleType(int value){}
        void setImageDrawable(Drawable d){visible=d; renders++;}
    }
    static class TextUtils { static boolean isEmpty(String s){return s==null || s.isEmpty();} }
    static class RequestBuilder<T>{
        RequestListener<T> listener;
        RequestBuilder<T> listener(RequestListener<T> l){listener=l; return this;}
        RequestBuilder<T> centerCrop(){return this;}
        RequestBuilder<T> fitCenter(){return this;}
        void into(ImageView v){submitted.add(this);}
    }
    static List<RequestBuilder<?>> submitted=new ArrayList<>();
    static class Glide {
        static Glide with(ImageView v){return new Glide();}
        void clear(ImageView v){}
        RequestBuilder<Drawable> load(Object url){return new RequestBuilder<>();}
    }
    static class ImgUtil {
        static int CENTER_CROP,FIT_CENTER;
        static Object getUrl(String url){return url;}
        static Drawable getTextDrawable(String s,boolean vod){return new Drawable(s);}
""" + fields + reset + "\n".join(method(img, sig) for sig in (
    "load(String text, String url, ImageView view, boolean vod)",
    "loadImage(String text, String url, ImageView view, boolean vod)",
    "getListener(String text, String url, ImageView view, boolean vod)")) + """
    }
    static class OkHttpClient implements Factory {
        public OkHttpClient newCall(Object request){return this;}
        OkHttpClient build(){return this;}
        OkHttpClient connectionPool(){return this;}
        void evictAll(){}
    }
    static class Dns { void renewTransport(){} }
    static class OkHttp {
        static OkHttp instance;
        static OkHttp get(){return instance;}
        OkHttpClient client, player;
        Dns dns;
        static OkHttpClient getBuilder(){return new OkHttpClient();}
        static void cancelAll(OkHttpClient c){}
""" + method(http,"client()") + method(http,"refreshForegroundNetwork(boolean homeRecovery)") + """
    }
    static class Context {}
    interface Factory {OkHttpClient newCall(Object request);}
    static class OkHttpUrlLoader {
        record Factory(ImageWake.Factory factory){}
    }
    static class GlideUrl {}
    static class Registry {
        Factory client;
        void replace(Class<?> key,Class<?> type,OkHttpUrlLoader.Factory factory){client=factory.factory();}
    }
""" + method(module, "registerComponents(@NonNull Context context, @NonNull Glide glide, Registry registry)") + """
    static void wake(String surface) {
        switch(surface){
""" + "\n".join('            case "' + name + '" -> { ' + retire(name) + ' }' for name in ("Home", "Live", "Video")) + """
        }
    }
    static int checks,failed;
    static void check(boolean ok, String id){
        checks++;
        if(!ok && ++failed<8) System.err.println("IMG_FAIL "+id);
    }
    void run(String owner,boolean vod) {
        String id=owner+"-"+vod;
        String url="https://example.invalid/"+id;
        var view=new ImageView();
        var registry=new Registry();
        submitted.clear();
        OkHttp.instance=new OkHttp();
        registerComponents(new Context(),new Glide(),registry);
        var initial=OkHttp.client();
        check(registry.client.newCall(url)==initial,id+" initial transport");
        ImgUtil.load("old",url,view,vod);
        var stale=submitted.get(0).listener;
        stale.onLoadFailed(null,url,null,true);
        int seen=view.renders;
        check(seen==1,id+" initial error");
        ImgUtil.load("same",url,view,vod);
        check(submitted.size()==1 && view.renders==seen+1,id+" ordinary suppression");
        var lateView=new ImageView();
        String later=url+"/late";
        ImgUtil.load("late",later,lateView,vod);
        var late=submitted.get(1).listener;
        wake(owner);
        check((initial!=OkHttp.client())==owner.equals("Home"),id+" unexpected API retirement");
        check(registry.client.newCall(url)==OkHttp.client(),id+" stale loader");
        ImgUtil.load("new",url,view,vod);
        check(submitted.size()==3,id+" failure not reset");
        lateView.setImageDrawable(new Drawable("fresh"));
        check(late.onLoadFailed(null,later,null,true) && lateView.renders==1 &&
                lateView.visible.text().equals("fresh"), id+" stale image");
        int before=submitted.size();
        ImgUtil.load("second",later,lateView,vod);
        check(submitted.size()==before+1,id+" stale suppression");
        if(submitted.size()>before){
            submitted.get(before).listener.onLoadFailed(null,later,null,true);
            ImgUtil.load("third",later,lateView,vod);
            check(submitted.size()==before+1,id+" current failure must stick");
        } else check(false,id+" no current listener");
        wake("Home");
        check(registry.client.newCall(url)==OkHttp.client(),id+" second retirement");
        ImgUtil.load("retry",later,lateView,vod);
        check(submitted.size()==before+2,id+" second wake");
    }
    public static void main(String[] args){
        for(String s:List.of("Home","Live","Video")) for(boolean vod:List.of(true,false)) new ImageWake().run(s,vod);
        System.out.println("TV_WAKE_IMAGES "+(checks-failed)+"/"+checks+"; JVM doubles, Glide UI and network NOT_RUN");
        if(failed>0) throw new AssertionError(failed);
    }
}
"""
with tempfile.TemporaryDirectory() as temp:
    target = Path(temp) / "ImageWake.java"
    target.write_text(java, encoding="utf-8")
    subprocess.run(["java", str(target)], check=True)
