"""Real FFmpeg/libass pixels through the exact existing cue checker; no wire or Android capture."""
from pathlib import Path
from tempfile import TemporaryDirectory
import re
import runpy
import subprocess as sp
import sys
import xml.etree.ElementTree as ET
from hashlib import sha256

HERE=Path(__file__).resolve().parent
EXACT=Path(sys.argv[1]).resolve()
S=runpy.run_path(str(HERE/"offset-case.py"))
PINS={"VideoActivity.java":"1b2ad7c5157bfc743d38417270a93191ad7e0cfd",
      "activity_video.xml":"8cf90b7d03702ccde182a5218c150dda3d9c9bb8",
      "WholeProof.java":"681dbcd7442d7869ce6abec5ff971ca10048c63b",
      "AssFrames.java":"4312320da13bdaa2b857465646f9df2e4dc009a4",
      "LibassPlaybackSession.java":"6c6641f7e324dc513f16a49ea4f114f9346f6da8",
      "SubtitleOffsets.java":"e7b4ea88c7732921fdea1f4570d4f4f3c56d5023",
      "SubtitleOffsetUtil.java":"256c9865aee8a9e67041f7a7dccad0f27e53a464",
      "CuePixels.java":"3f6f11bade9ccbd20a9937ede897a4ae3fe578d2",
      "ExoPlayerEngine.java":"f66083b1703ca8ab56214f63ace9e04edbd9b705",
      "ExoPlayerSession.java":"28966caff416b7a0b119fd44be33c42799f6c9d0",
      "tv-source.py":"5c072379f73daf64b3f732b00f21be3b7c1e5706"}
def command(*argv,cwd=None):
    return sp.check_output(tuple(map(str,argv)),cwd=cwd,timeout=35,stdin=sp.DEVNULL)
for file,pin in PINS.items():
    if command("git","hash-object",EXACT/file.strip()).decode().strip()!=pin:
        raise AssertionError("wrong source")
for file,pin in {"BaseSlider-excerpt.java":"05c1006b4b6667a2fb90ed03d56f3c05cffd2b3508403101f2292de8f0b82bec",
                 "Input-excerpt.java":"675a049dfc13d59b34d85704d7e0d60665c054d3e0a997943dfab2b524d3a8da"}.items():
    if sha256((EXACT/file).read_bytes()).hexdigest()!=pin:raise AssertionError("wrong tool excerpt")
def src(name):return (EXACT/name).read_text()
def only(p,s):
    v=re.findall(p,s)
    if len(v)!=1:raise AssertionError("source projection changed")
    return v[0]
def compile_java(files,tmp):
    command("java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17",
            "-Xlint:all,-options","-Werror","-d",tmp,*files)

native=only(r"first\.render\(request\.primary, request, (time - request\.firstDelay), request\.firstBottom\)",src("AssFrames.java"))
timed=only(r"private long time\(long input\) \{\s*(return [^;]+;)",src("LibassPlaybackSession.java"))
slider=only(r"(?s)(private float calculateStepIncrement\(\) \{.*?\n  \})",src("BaseSlider-excerpt.java"))
slider_fast=only(r"(?s)(private float calculateStepIncrement\(int stepFactor\) \{.*?\n  \})",src("BaseSlider-excerpt.java"))
if not all(x in src("Input-excerpt.java") for x in ("KeyEvent.ACTION_DOWN","KeyEvent.FLAG_LONG_PRESS","KeyEvent.ACTION_UP")):
    raise AssertionError("normal Android long key shape changed")
if not all(x in src("LibassPlaybackSession.java") for x in ("delay = SubtitleOffsets.ZERO","delay = value;")):
    raise AssertionError("owned delay changed")
if "session.libassPlaybackSession()." not in src("tv-source.py") or "libassPlaybackSession.close();" not in src("ExoPlayerSession.java"):
    raise AssertionError("staged owner mismatch")
# Exact block has no reset during an ordinary new-media prepare on the same session.
prep=only(r"public void prepareForNewMedia\(\) \{([^}]+)\}",src("ExoPlayerEngine.java"))
assert "prepareForNewMedia()" in prep and "setSubtitleOffsets" not in prep
toggle=only(r"(?s)(private void onToggle\(\) \{.*?\n    \})",src("VideoActivity.java"))
assert "isFullscreen() && KeyUtil.isMenuKey(event) && !event.isCanceled()) onToggle()" in src("VideoActivity.java")
assert '"control","action","recycler","channel","scroll","episode","error"' in src("WholeProof.java")
android="{http://schemas.android.com/apk/res/android}"
layout=ET.fromstring(src("activity_video.xml"))
assert layout.attrib[android+"id"]=="@+id/progressLayout"
surface=only(r'android:id="(@\+id/video)"',src("activity_video.xml"))
video=next(x for x in layout if x.attrib.get(android+"id")==surface)
assert sum(x.attrib.get(android+"id")=="@+id/control" for x in video)==1
MENU=r'''
class MenuProjection {
    static final class Node {}
    static final class Control {
        final Node node = new Node();
        Node getRoot() {return node;}
    }
    static final class Binding { final Control control = new Control(); }
    final Binding mBinding = new Binding();
    boolean visible;
    int hides, shows;
    boolean isVisible(Node n) {
        if (n != mBinding.control.node) throw new AssertionError();
        return visible;
    }
    void hideControl() {visible=false;hides++;}
    Node getFocus2() {return mBinding.control.node;}
    void showControl(Node n) {
        if (n != mBinding.control.node) throw new AssertionError();
        visible=true;shows++;
    }
    [TOGGLE]
    public static void main(String[] args) {
        MenuProjection m = new MenuProjection();
        m.visible=true;
        m.onToggle();
        if (m.visible || m.hides!=1 || m.shows!=0) throw new AssertionError();
        m.onToggle();
        if (!m.visible || m.hides!=1 || m.shows!=1) throw new AssertionError();
        System.out.println("VISIBLE_HIDES HIDDEN_SHOWS");
    }
}
'''.replace("[TOGGLE]",toggle)
J=r'''
import androidx.media3.common.text.SubtitleOffsets;
import com.fongmi.android.tv.utils.SubtitleOffsetUtil;
class Projection {
    record Lane(long firstDelay) {}
    float valueFrom=-300000, valueTo=300000, stepSize=100;
    [SLIDER]
    [FAST]
    boolean secondary;
    SubtitleOffsets delay=SubtitleOffsets.ZERO;
    long time(long input) { [TIMED] }
    static long actual(long time,Lane request) {return [NATIVE];}
    public static void main(String[] args) {
        Projection p=new Projection();
        long step=(long)(p.calculateStepIncrement()+p.calculateStepIncrement(20));
        if(step!=30100||p.delay!=SubtitleOffsets.ZERO) throw new AssertionError();
        for(long d:new long[]{0,step,-step,0}){
            p.delay=SubtitleOffsetUtil.shift(SubtitleOffsets.ZERO,d,true,false);
            if(p.delay==null||p.delay.primaryMs!=d||p.delay.secondaryMs!=0)throw new AssertionError();
            long start=40000+d,end=54000+d;
            if(p.time(start*1000)!=40000000||p.time(end*1000)!=54000000||actual(start,new Lane(d))!=40000||
                    actual(end,new Lane(d))!=54000||actual(start-1,new Lane(d))!=39999)throw new AssertionError();
            System.out.println(d+" "+start+" "+end);
        }
        if(SubtitleOffsetUtil.shift(SubtitleOffsets.ZERO,301000,true,false)!=null)throw new AssertionError();
    }
}
'''.replace("[SLIDER]",slider).replace("[FAST]",slider_fast).replace("[TIMED]",timed).replace("[NATIVE]",native)
JPIX=r'''
package org.fingmi593.wholeproof;
import java.nio.file.*;
public final class OffsetPixels {
    public static void main(String[] a) throws Exception {
        for (String f:a) {
            var data=Files.readAllBytes(Path.of(f));
            if(data.length!=640*360*3)throw new AssertionError();
            System.out.println(CuePixels.judge((x,y)->{
                int p=(y*640+x)*3;
                return (data[p]&255)<<16|(data[p+1]&255)<<8|(data[p+2]&255);
            },640,360));
        }
    }
}
'''
def stamp(ms):
    h,sub=divmod(ms,3600000); m,sub=divmod(sub,60000); s,tail=divmod(sub,1000)
    return f"{h:02d}:{m:02d}:{s:02d},{tail:03d}"
with TemporaryDirectory(prefix="p08-real-pixels-") as temp:
    t=Path(temp)
    proj=t/"Projection.java";proj.write_text(J)
    stub=t/"C.java";stub.write_text("package androidx.media3.common; public class C { public static final long TIME_UNSET = -9223372036854775807L; }")
    annotation=t/"Nullable.java";annotation.write_text("package androidx.annotation; public @interface Nullable {}")
    compile_java([proj,stub,annotation,EXACT/"SubtitleOffsets.java",EXACT/"SubtitleOffsetUtil.java"],t)
    got=[tuple(map(int,l.split())) for l in command("java","-cp",t,"Projection").decode().splitlines()]
    assert got==[(0,40000,54000),(30100,70100,84100),(-30100,9900,23900),(0,40000,54000)]
    print("P08 exact Material+Android key and Exo/ASS time projection: 0 / +30.100 / -30.100 / reset, secondary unchanged")
    print("P08 exact-source lifetime: new media prepare on same Exo session does not zero timing; fresh libass owner starts zero; Android API not run")
    menu=t/"MenuProjection.java";menu.write_text(MENU)
    compile_java([menu],t)
    assert command("java","-cp",t,"MenuProjection").decode().strip()=="VISIBLE_HIDES HIDDEN_SHOWS"
    print("P08 exact TV VideoActivity onToggle: visible hides, hidden shows; existing fullscreen helper refuses visible overlays")
    main=t/"OffsetPixels.java";main.write_text(JPIX)
    compile_java([main,EXACT/"CuePixels.java"],t)
    movie=HERE/"data/timed.mkv"
    assert S["fixture"](movie,S["MOVIE"])
    stock_mkv=command("ffprobe","-v","error","-select_streams","s","-show_entries","stream=codec_name:stream_disposition=default",
                     "-of","compact",movie).decode().strip()
    assert "codec_name=subrip" in stock_mkv and "disposition:default=1" in stock_mkv
    def raster(a,b,when,index):
        srt=t/"shifted.srt"
        srt.write_text(f"1\n{stamp(a)} --> {stamp(b)}\nATLAS\n")
        name=f"frame-{index}"
        # Use filter graph timestampts, not a one-frame image with forced caption state.
        expr=f"scale=640:360,subtitles=shifted.srt:force_style='Fontsize=16,Alignment=2,MarginV=20',select='gte(t,{when/1000})'"
        raw=command("ffmpeg","-nostdin","-v","error","-protocol_whitelist","file","-i",movie,"-an",
                    "-vf",expr,"-frames:v","1","-pix_fmt","rgb24","-f","rawvideo","pipe:1",cwd=t)
        (t/name).write_bytes(raw)
        return t/name
    files=[];wants=[]
    for (phase,(_,parts)),(_,a,b) in zip(S["SLICES"].items(),got,strict=True):
        for lo,hi,flag in parts:
            files.append(raster(a,b,(lo+hi)//2+250,len(files)))
            wants.append("OVERLAY" if flag else "EMPTY")
    # Counterfactual tiles: wrong delay-sign/unchanged delay would produce the opposite
    # or no glyph at the very same deliberately separated witness positions.
    for start,end,time,want in ((40000,54000,47000,"OVERLAY"),(40000,54000,76750,"EMPTY"),
            (70100,84100,15800,"EMPTY"),(9900,23900,76900,"EMPTY")):
        files.append(raster(start,end,time,len(files)));wants.append(want)
    actual=command("java","-cp",t,"org.fingmi593.wholeproof.OffsetPixels",*files).decode().splitlines()
    if actual!=wants:raise AssertionError((actual,wants))
    print("P08 real FFmpeg/libass raster + exact CuePixels: 12/12 temporal phases and 4/4 wrong-offset controls, not Android")
