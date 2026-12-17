"""Reject false subtitle-pixel outcomes; execute actual classifier and timeline code offline."""
from contextlib import contextmanager
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
CUE = runpy.run_path(str(HERE / "tv-ci-cue.py"))
MEDIA = runpy.run_path(str(HERE / "tv-ci-media.py"))
assert len(CUE["locked_fixture"]()) == CUE["PIN"][0]
assert len(CUE["locked_fixture"](catalog=True)) == CUE["CATALOG_PIN"][0]
assert CUE["CATALOG_PIN"] != CUE["PIN"] and CUE["CATALOG_TITLE"] != CUE["TITLE"]
G = MEDIA["parse_control_output"]

def wire(mark, success=True):
    p = "" if mark is None else f"INSTRUMENTATION_STATUS: probe={mark}\nINSTRUMENTATION_STATUS_CODE: 1\n"
    return SimpleNamespace(returncode=0,stdout=p+(
        "INSTRUMENTATION_RESULT: signal=WITNESSED\nINSTRUMENTATION_CODE: -1\n" if success else
        "INSTRUMENTATION_RESULT: signal=NO_MATCH\nINSTRUMENTATION_CODE: 0\n"))

count=0
for mode, mark in (("CUEEMPTY","TRACK_CUE_EMPTY"),("CUEOVERLAY","TRACK_CUE_OVERLAY")):
    for output, expected in ((wire(mark),"VERIFIED"),(wire(None),"PROTOCOL"),(wire(mark,False),"PROTOCOL"),
                             (wire("TRACK_SUBTITLE_PRESELECTED"),"PROTOCOL"),
                             (wire("TRACK_CUE_NOT_WITNESSED",False),"TRACK_CUE_NOT_WITNESSED")):
        result=G(mode,output)
        assert (bool(result),result.reason)==(expected=="VERIFIED",expected)
        count+=1
print(f"CUE_PIXELS_WIRE {count}/{count}; no selection/ACK promotion")

positions=(8000,8200,30000,31000,31200,53000,53200)
checks=(
    ("PASS_FULL",positions,-1,3,True),
    ("LATE_FIRST",(22000,),-1,0,False),
    ("NO_VISUAL_ON",positions,1,2,False),
    ("LOST_OWNER_AFTER_PIXEL",(8000,None),-1,1,False),
    ("LATE_ACTIVE_AFTER_IMAGE",(8000,8100,31000,41500),-1,2,False),
    ("MOVED_BACK_AFTER_IMAGE",(8000,7999),-1,1,False),
    ("WRONG_PIXELS_OFF",positions,0,1,False),
    ("NO_POST_CUE",positions,2,3,False),
    ("LATE_AFTER_READ",(8000,8200),-1,1,False),
)
for name, rows, fail, commands, expected in checks:
    class Fake:
        def __init__(self):
            self.pos=iter(rows);self.t=0;self.calls=[];self.results=[]
        def read(self):
            if name=="LATE_AFTER_READ" and self.calls:self.t+=60
            p=next(self.pos,None)
            return SimpleNamespace(position=p,updated=p) if p is not None else None
        def screen(self,mode,timeout):
            assert timeout==6
            self.calls.append(mode)
            return len(self.calls)-1!=fail
        def sleep(self,n):self.t+=n
    f=Fake()
    result=CUE["time_phases"](f.read,f.screen,lambda *v:f.results.append(v),f.sleep,lambda:f.t,60)
    assert result is expected and len(f.calls)==commands,(name,result,f.calls,f.results)
    if expected:
        assert f.results==[("CUE_LEAD","VERIFIED"),("CUE_ACTIVE","VERIFIED"),("CUE_TAIL","VERIFIED")]
    else:
        assert f.results[-1][1]=="ASSERTION_NOT_MET"
    print("PASS",name,"PIXEL_HELPER_CALLS",commands)
print(f"CUE_MEDIA_TIMELINE {len(checks)}/{len(checks)}; no ADB")

class Stop(ValueError):
    pass

class Guest:
    """Execute cue.run with its real PID/owner/timestamp guard and loopback contract."""
    def __init__(self, variant):
        self.variant=variant;self.t=0;self.launched=False;self.stopped=0
        self.outputs=[];self.ops=[];self.opened=0;self.visual=0;self.explanations=[];self.closed_at=None
        self.catalog=variant=="CATALOG_LEAD_LATE"
        self.fixture_path=CUE["CATALOG_PATH" if self.catalog else "PATH"]
        self.fixture_title=CUE["CATALOG_TITLE" if self.catalog else "TITLE"]
    def shell(self,*a,**kw):
        if a==("am","force-stop","com.fongmi.android.tv"):
            self.launched=False;self.stopped+=1;return ""
        if a[:5]==("am","start","-W","-a","android.intent.action.VIEW"):
            assert a[5:]==("-d","http://127.0.0.1:4123"+self.fixture_path,"-t","video/x-matroska",
                          "--es","title",self.fixture_title,"-n","com.fongmi.android.tv/.ui.activity.ExternalActivity")
            self.launched=True;return SimpleNamespace(returncode=0,stdout="Status: ok\n")
        if a==("pidof","com.fongmi.android.tv"):
            switched=(self.variant=="WRONG_PID" or self.variant=="STALE_RECORD_PID_AFTER_PIXEL" and self.visual!=0
                      or self.variant=="STALE_RECORD_PID_BEFORE_PIXEL" and self.t>=7)
            return "34502" if switched else "34501"
        assert a==("dumpsys","media_session"),a
        if not self.launched:return ""
        pid="34502" if self.variant=="SWAP_AFTER_PIXEL" and self.visual else "34501"
        pts=1000+int(self.t*1000)
        state,rate=3,1.0
        if self.closed_at is not None:
            after=self.t-self.closed_at
            if self.variant=="CLOSE_FOREIGN_OWNER":
                pid="34502"
            if self.variant=="CLOSE_PAUSED":
                state,rate=2,0.0
            if (self.variant=="CLOSE_BUFFERING_RECOVERY" and after<.8) or self.variant=="CLOSE_BUFFERING_PERSISTS":
                state,rate=6,0.0
        return (f"    TestFixture com.fongmi.android.tv/TestFixture (userId=0)\n"
                f"      ownerPid={pid}, ownerUid=19876, userId=0\n      package=com.fongmi.android.tv\n"
                f"      active=true\n      state=PlaybackState {{state={state}, position={pts}, speed={rate}, updated={pts+500}}}\n"
                f"      metadata: size=2, description={self.fixture_title}, null\n")
    def wait(self,check,reason,secs):
        value=check()
        if not value:raise Stop(reason)
        return value
    def control(self,op,*,timeout):
        assert timeout in (6,8)
        self.ops.append(op)
        if op=="TCLOSE":
            self.closed_at=self.t
            if self.variant in ("CLOSE_ALREADY_LATE","CATALOG_LEAD_LATE"):
                self.t+=22
        if op=="TCHECK" and self.variant=="INITIAL_OFF" and "TARM" not in self.ops:return False
        if op.startswith("CUE"):
            self.visual+=1
            return not (self.variant=="NO_OVERLAY" and op=="CUEOVERLAY")
        return True
    def sleep(self,sec):self.t+=sec
    @contextmanager
    def server(self,_tv,files):
        assert files=={self.fixture_path:CUE["locked_fixture"](catalog=self.catalog)};self.opened+=1
        yield SimpleNamespace(files=files,hits=set(),media_delivery=SimpleNamespace(eligible=lambda family:set(files))),"http://127.0.0.1:4123"
    def drive(self):
        def remaining():return (130 if self.catalog else 87 if self.variant=="LOW_BUDGET" else 100)-self.t
        tv=dict(shell=self.shell,PKG="com.fongmi.android.tv",wait=self.wait,foreground=lambda:self.launched,
                remaining=remaining,Stop=Stop)
        return CUE["run"](tv,self.server,self.control,lambda *v:self.outputs.append(v),self.sleep,lambda:self.t,
                          explain=self.explanations.append,catalog=self.catalog)

prefix=["FULL","TEXT","TCHECK","TCLOSE"]
for name, expected, ops, stages in (
    ("DEFAULT_SELECTED",True,prefix+["CUEEMPTY","CUEOVERLAY","CUEEMPTY"],4),
    ("INITIAL_OFF",True,["FULL","TEXT","TCHECK","TOFF","TARM","TEXT","TCHECK","TCLOSE","CUEEMPTY","CUEOVERLAY","CUEEMPTY"],4),
    ("WRONG_PID",False,[],0),
    ("SWAP_AFTER_PIXEL",False,prefix+["CUEEMPTY"],2),
    ("STALE_RECORD_PID_AFTER_PIXEL",False,prefix+["CUEEMPTY"],2),
    ("STALE_RECORD_PID_BEFORE_PIXEL",False,prefix,2),
    ("NO_OVERLAY",False,prefix+["CUEEMPTY","CUEOVERLAY"],3),
    ("LOW_BUDGET",None,[],0),
):
    j=Guest(name)
    assert j.drive() is expected and j.ops==ops and len(j.outputs)==stages,(name,j.ops,j.outputs)
    assert not j.launched and j.stopped==2*int(expected is not None) and j.opened==int(expected is not None)
    print("PASS CUE_ENTRY",name,"SCOPED_UI",len(ops),"STAGES",stages)
print("CUE_RUNNER_ENTRY 8/8; synthetic process, loopback, helper and receipt transitions")
for variant, expected, reason in (
    ("CLOSE_BUFFERING_RECOVERY",True,"CUE_CLOSE_PLAYING_RECOVERED"),
    ("CLOSE_BUFFERING_PERSISTS",False,"CUE_CLOSE_SETTLE_TIMEOUT_OR_PID"),
    ("CLOSE_FOREIGN_OWNER",False,"CUE_SESSION_CHANGED"),
    ("CLOSE_PAUSED",False,"CUE_PLAY_STATE_NOT_READY"),
    ("CLOSE_ALREADY_LATE",False,"CUE_LEAD_WINDOW_ALREADY_PASSED"),
):
    j=Guest(variant)
    assert j.drive() is expected and reason in j.explanations,(variant,j.explanations,j.ops)
    assert j.ops==prefix+(["CUEEMPTY","CUEOVERLAY","CUEEMPTY"] if expected else []),j.ops
    print("CUE_CLOSE_GUARD",variant,reason,"CUE_CAPTURE_COUNT",j.visual)
j=Guest("CATALOG_LEAD_LATE")
assert j.drive() is True and j.ops==prefix+["CUEEMPTY","CUEOVERLAY","CUEEMPTY"] and j.visual==3
assert j.outputs==[(field,"VERIFIED") for field in ("CUE_TRACK","CUE_LEAD","CUE_ACTIVE","CUE_TAIL")]
print("CUE_CATALOG_V2_TIMELINE 1/1; same missed legacy read is inside specifically pinned longer lead, three real witnesses still required")

JAVA='''
package org.fingmi593.wholeproof;
import java.nio.file.*;
import java.awt.*;
import java.awt.image.BufferedImage;
final class CuePixelCases {
  static final int W=640,H=360;
  static int count;
  static void run(String tag,CuePixels.Result actual,CuePixels.Result expected){
    if(actual!=expected)throw new AssertionError(tag+" got "+actual+" expected "+expected);
    count++;System.out.println("PASS "+tag+" "+actual);
  }
  static BufferedImage base(){var img=new BufferedImage(W,H,BufferedImage.TYPE_INT_RGB);var g=img.createGraphics();
    g.setColor(new Color(24,44,87));g.fillRect(0,0,W,H);
    g.setColor(new Color(36,153,78));g.fillRect(64,48,96,36);
    g.setColor(new Color(192,77,42));g.fillRect(480,48,96,36);g.dispose();return img;}
  static void test(String name,BufferedImage image,CuePixels.Result expect){run(name,CuePixels.judge(image::getRGB,W,H),expect);}
  static void paint(BufferedImage img,int x,int y,int w,int h){var g=img.createGraphics();
    g.setColor(Color.WHITE);g.fillRect(x,y,w,h);g.dispose();}
  static void words(BufferedImage img,int y){var g=img.createGraphics();g.setColor(Color.WHITE);
    g.setFont(new Font(Font.SANS_SERIF,Font.PLAIN,24));g.drawString("Atlas593",267,y);g.dispose();}
  public static void main(String[] args)throws Exception{
    var empty=CuePixels.Result.EMPTY;var overlay=CuePixels.Result.OVERLAY;var reject=CuePixels.Result.UNVERIFIED;
    test("EMPTY",base(),empty);
    var good=base();words(good,336);test("GLYPHS",good,overlay);
    var small=base();var sg=small.createGraphics();sg.setColor(Color.WHITE);sg.setFont(new Font(Font.SANS_SERIF,Font.PLAIN,17));
    sg.drawString("Atlas593",284,342);sg.dispose();test("DEFAULT_FRACTION_GLYPHS",small,overlay);
    var block=base();paint(block,270,319,100,17);test("SOLID_BAR",block,reject);
    var high=base();words(high,243);test("WRONG_VERTICAL",high,reject);
    var bad=base();paint(bad,70,55,70,20);words(bad,336);test("MISSING_FIDUCIAL",bad,reject);
    var large=base();paint(large,125,232,400,122);test("CONTROL_OVERLAY",large,reject);
    var dark=base();var dg=dark.createGraphics();dg.setColor(Color.BLACK);dg.fillRect(170,280,300,70);dg.dispose();
    test("OCCLUDED_EMPTY_IS_NOT_BASELINE",dark,reject);
    var edge=base();var eg=edge.createGraphics();eg.translate(120,0);eg.setColor(Color.WHITE);
    eg.setFont(new Font(Font.SANS_SERIF,Font.PLAIN,24));eg.drawString("Atlas593",267,336);eg.dispose();test("OFF_CENTER",edge,reject);
    run("WRONG_GEOMETRY",CuePixels.judge(good::getRGB,100,100),reject);
    for(int i=0;i<args.length;i++){
      byte[] rgb=Files.readAllBytes(Path.of(args[i]));if(rgb.length!=W*H*3)throw new AssertionError("frame size");
      run("DECODED_SYNTHETIC_FRAME_"+i,CuePixels.judge((x,y)->{
        int j=3*(y*W+x);return (rgb[j]&255)<<16|(rgb[j+1]&255)<<8|(rgb[j+2]&255);
      },W,H),i==1?overlay:empty);
    }
    System.out.println("CUE_PIXEL_CLASSIFIER "+count+"/"+count+"; HOST RASTER, NOT ANDROID");
  }
}
'''
assert len(sys.argv) in (1,4), "optionally pass three local fixture RGB24 frames (lead/active/tail)"
with tempfile.TemporaryDirectory(prefix="tv-cue-pixels-") as tmp:
    src=Path(tmp)/"CuePixelCases.java"
    src.write_text(JAVA)
    subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-d",tmp,str(src),
                    str(HERE/"media-proof-helper/CuePixels.java")],check=True,timeout=20)
    subprocess.run(["java","-Djava.awt.headless=true","-cp",tmp,"org.fingmi593.wholeproof.CuePixelCases",*sys.argv[1:]],
                   check=True,timeout=20)
