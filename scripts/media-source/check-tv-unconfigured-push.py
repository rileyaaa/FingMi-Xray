"""Check actual TV and shared source conditions with ordinary host Java substitutes."""
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

repo=Path(__file__).resolve().parents[2]
site=repo/"app/src/main/java/com/fongmi/android/tv/bean/Site.java"
config=repo/"app/src/main/java/com/fongmi/android/tv/api/config/VodConfig.java"
vod=repo/"app/src/main/java/com/fongmi/android/tv/playback/vod/VodPlaybackController.java"
activity=repo/"app/src/leanback/java/com/fongmi/android/tv/ui/activity/VideoActivity.java"

def method(path, caption):
    src=path.read_text()
    rg=r"(?m)^    "+re.escape(caption)+r" \{\n[\s\S]*?^    \}"
    options=re.findall(rg,src)
    assert len(options)==1,(path,caption)
    return options[0]

projection = r"""
package com.fongmi.android.tv.player;
import java.util.List;
public final class PushWakePolicy {
    final FakeConfig config=new FakeConfig();
    String key, id="http://fixture.invalid/video.m3u8";
    Boolean pending;
    boolean resolved;
    static final class TextUtils {
        static boolean isEmpty(String s){return s==null || s.isEmpty();}
    }
    static final class SiteApi {static final String PUSH="push_agent";}
    static final class Uri {
        final java.net.URI parsed;
        Uri(String s){parsed=java.net.URI.create(s);}
        boolean isOpaque(){return parsed.isOpaque();}
        String getHost(){return parsed.getHost();}
        String getUserInfo(){return parsed.getUserInfo();}
    }
    static final class UriUtil {
        static Uri uri(String s){return new Uri(s);}
        static String scheme(Uri uri){
            String scheme=uri.parsed.getScheme();
            return scheme==null?"":scheme.toLowerCase(java.util.Locale.ROOT);
        }
    }
    // The production classifier already recognizes the synthetic .m3u8
    // and .mp4 shapes. No host network/Android API is impersonated here.
    static final class Sniffer { static boolean isVideoFormat(String s){return s.endsWith(".m3u8")||s.endsWith(".mp4");} }
    static final class Site {
        private String key,name;
        private Integer changeable;
        Site(){}
        Site(String key,String name,Integer flag){this.key=key;this.name=name;this.changeable=flag;}
SITE_BODY
    }
    static final class FakeConfig {
        List<Site> sites=List.of();
        List<Site> getSites(){return sites;}
CONFIG_BODY
    }
    static final class State {
        Boolean pending;
        Boolean getPendingRequest(){return pending;}
    }
    final State state=new State();
    final PushWakePolicy host=this;
    String getKey(){return key;}
    String getId(){return id;}
    Site getSite(){return config.getSite(getKey());}
    boolean isResolvedPlayback(){return resolved;}
ACTIVITY_BODY
VOD_BODY

    static void verify(boolean ok,String name) {
        if (!ok) throw new AssertionError(name);
        System.out.println("PUSH_WAKE_EXACT_GATE "+name);
    }
    public static void main(String[] args) {
        boolean old=args[0].equals("base");
        PushWakePolicy c=new PushWakePolicy();
        c.key=SiteApi.PUSH;
        verify(c.idleWithoutErrorFallback()!=old,"unconfigured_Push_matches_ordinary_direct_only");
        String normal=c.id;
        c.id="https://fixture.invalid/episode.mp4";
        verify(c.idleWithoutErrorFallback()!=old,"recognized_direct_https_media_has_same_scope");
        for (String target:List.of("https://fixture.invalid/catalog.html","rtsp://fixture.invalid/channel",
                                  "https://fixture.invalid/unknown","http:opaque.mp4",
                                  "https://sample@fixture.invalid/video.m3u8")) {
            c.id=target;
            verify(!c.idleWithoutErrorFallback(),"unknown_non_media_or_non_direct_input_unchanged");
        }
        c.id=normal;
        c.config.sites=List.of(new Site(SiteApi.PUSH,"Registered push editor",1));
        verify(!c.idleWithoutErrorFallback(),"configured_push_can_still_use_its_own_backup_policy");
        c.config.sites=List.of(new Site(SiteApi.PUSH,"Registered fixed push",0));
        verify(c.idleWithoutErrorFallback(),"configured_direct_only_push_can_recover");
        c.key="atlas-catalog";
        c.config.sites=List.of(new Site(c.key,"Known fixed catalog",0));
        verify(c.idleWithoutErrorFallback(),"catalog_configured_no_fallback_remains_eligible");
        c.config.sites=List.of(new Site(c.key,"Fallback catalog",1));
        verify(!c.idleWithoutErrorFallback(),"catalog_configured_with_fallback_unchanged");
        c.config.sites=List.of();
        verify(!c.idleWithoutErrorFallback(),"other_unknown_key_retains_existing_behavior");
        c.key=SiteApi.PUSH;
        c.state.pending=true;
        verify(!c.idleWithoutErrorFallback(),"pending_play_request_cannot_be_resumed");
        c.state.pending=null;
        c.resolved=true;
        verify(!c.idleWithoutErrorFallback(),"extracted_or_resolved_route_not_enrolled");
    }
}
"""

source=projection.replace("SITE_BODY","\n".join(method(site,caption) for caption in (
    "public String getKey()","public String getName()","public Integer getChangeable()",
    "public boolean isChangeable()","public boolean isEmpty()")))
source=source.replace("CONFIG_BODY",method(config,"public Site getSite(String key)"))
source=source.replace("ACTIVITY_BODY",method(activity,"public boolean isSiteChangeable()"))
source=source.replace("VOD_BODY",method(vod,"public boolean idleWithoutErrorFallback()"))
with TemporaryDirectory(prefix="tv-direct-push-host-") as folder:
    out=Path(folder)
    f=out/"PushWakePolicy.java"; f.write_text(source)
    subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17",
        "-Xlint:all,-options","-Werror","-encoding","UTF-8","-d",folder,str(f)],check=True,timeout=25)
    subprocess.run(["java","-cp",folder,"com.fongmi.android.tv.player.PushWakePolicy","candidate"],check=True,timeout=6)
