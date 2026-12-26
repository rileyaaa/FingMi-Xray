"""TV-only scoped admission projection and real local socket retirement. No Android claim."""
from pathlib import Path
import runpy, subprocess, tempfile

base=Path(__file__).resolve().parent
root=base.parents[1]
tv=root/"app/src/leanback/java/com/fingmi593/tv"
app=root/"app/src/main/java/com/fongmi/android/tv"
g=runpy.run_path(str(base/"tv-source.py"))
h=runpy.run_path(str(base/"test-tv-rtsp-catalog-owner.py"))
method=h["method"]
activity=g["tv_catalog_playback_lifecycle"]((app/"ui/activity/PlaybackActivity.java").read_text())
admit=method(activity,"protected boolean canAttachScopedHttpPlayback(")
factory=g["media_source"]((app/"player/exo/ExoMediaSourceFactory.java").read_text())
create=method(factory,"public MediaSource createMediaSource(")
assert create.index("ExoPreloadAdmission.scopedRoute") < create.index("TvPlaybackProxy.rtsp") < create.index("createMediaSourceFactory(")
proxy=(tv/"TvPlaybackProxy.java").read_text()
assert ".setForceUseRtpTcp(true)" in proxy and ".setSocketFactory(sockets)" in proxy
assert "TvRtspLease.denied()" in proxy
video=(root/h["FILE"]).read_text()
code=h["WRAP"].split("    public static void main")[0]
for key,part in zip(("PATTERN","SNIFFER","TYPE_ONE","NEED_PARSE","REAL_START_PLAYER_INTERNAL","POLICY"),h["capture"](root),strict=True):
    code=code.replace("/* "+key+" */",part)
for key,sig in (("TV_START_PLAYBACK","public void startPlayback("),("DIRECT_HELPER","private void selectDirectRtspForTypeOne(")):
    code=code.replace("/* "+key+" */",method(video,sig))
code=code.replace("static class UriUtil {","static class UriUtil {static String scheme(String s){return new Uri(s).getScheme();}")
code=code.replace("final Url url;", "String getRealUrl(){return playUrl+url.raw;} final Url url;")
code=code.replace("boolean canAttachScopedHttpPlayback(Result result,boolean parsed){return false;}",
    admit.replace("com.fingmi593.tv.TvPlaybackProxy.accepts","accepts")+method(proxy,"public static boolean accepts("))
code="package com.fingmi593.tv;\n"+code+"""
    Object getPlaybackError(Result result){return null;}
    static class UrlUtil {static boolean isWebView(String s){return false;}}
    public static void main(String[] args){
        for(String protocol:List.of("rtsp","rtspt","RTSP","RTSPT")){
            String uri=protocol+"://media.invalid:8554/track";
            for(String mode:List.of("ready","drm","parse","jx","prefix","malformed")){
                var n=new Normal();n.fingmiPipe.protectedRoute=true;
                var r=fromTypeOne(mode.equals("malformed")?protocol+":/bad":uri,mode.equals("prefix")?"parser":"");
                r.drm=mode.equals("drm");if(mode.equals("jx"))r.jx=1;
                check(n,r,mode.equals("parse"),mode.equals("ready")?"SCOPED_CASE":"SCOPED_BLOCKED",protocol+" "+mode);
            }
        }
        if(pass!=24)throw new AssertionError("unexpected admission");
        System.out.println("TV_RTSP_SCOPE 24/24 source methods only");
    }
}
"""
with tempfile.TemporaryDirectory() as directory:
    dest=Path(directory)
    java=dest/"Normal.java"
    java.write_text(code)
    subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17","-Xlint:-options",
        "-d",dest,java,tv/"TvRtspLease.java",base/"TvRtspLeaseCheck.java"],check=True,timeout=30)
    for name in ("Normal","TvRtspLeaseCheck"):
        subprocess.run(["java","-cp",dest,"com.fingmi593.tv."+name],check=True,timeout=25)
