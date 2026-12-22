"""True FFmpeg-authored pixels through exact Java capture with framework doubles."""
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
from types import SimpleNamespace

HERE=Path(__file__).resolve().parent
F=runpy.run_path(str(HERE/"test-optics-http.py"))
doubles={
"android/graphics/Rect.java":"""package android.graphics;
public record Rect(int left,int top,int right,int bottom) {
 public int width(){return right-left;} public int height(){return bottom-top;}
 public int centerX(){return (left+right)/2;} public int centerY(){return (top+bottom)/2;}
}""".replace("public record Rect(int left,int top,int right,int bottom) {","""public final class Rect {
 public final int left,top,right,bottom;
 public Rect(int a,int b,int c,int d){left=a;top=b;right=c;bottom=d;}
 public boolean equals(Object r){return r instanceof Rect x&&left==x.left&&top==x.top&&right==x.right&&bottom==x.bottom;}
 public int hashCode(){return java.util.Objects.hash(left,top,right,bottom);}
 """),
"android/graphics/Bitmap.java":"""package android.graphics;
public final class Bitmap {
 public enum Config {ARGB_8888,HARDWARE}
 public boolean released; public final byte[] frame; public final int width,height;
 public final long scalarCost; private boolean billed;
 public Bitmap(byte[] f,int width,int height,long scalarCost){
   frame=f;this.width=width;this.height=height;this.scalarCost=scalarCost;
 }
 public Config getConfig(){return Config.ARGB_8888;}
 public Bitmap copy(Config c,boolean m){return new Bitmap(frame,width,height,scalarCost);}
 private int colour(int x,int y){if(released||x<0||x>=width||y<0||y>=height)throw new AssertionError();
  int i=(y*width+x)*3;
  return 0xff000000 | ((frame[i]&255)<<16)|((frame[i+1]&255)<<8)|(frame[i+2]&255);}
 public int getPixel(int x,int y){if(!billed){billed=true;android.os.SystemClock.now+=scalarCost;}
  return colour(x,y);}
 public void getPixels(int[] out,int offset,int stride,int x,int y,int width,int height){
  for(int j=0;j<height;j++)for(int i=0;i<width;i++)out[offset+j*stride+i]=colour(x+i,y+j);
 }
 public int getWidth(){return width;}public int getHeight(){return height;}
 public void recycle(){if(released)throw new AssertionError();released=true;}
}""",
"android/os/SystemClock.java":"""package android.os;
public final class SystemClock {
 public static long now; public static Runnable wake;
 public static long elapsedRealtime(){return now;}
 public static void sleep(long n){now+=n;if(wake!=null)wake.run();}
}""",
"android/view/accessibility/AccessibilityNodeInfo.java":"""package android.view.accessibility;
public final class AccessibilityNodeInfo {
 public final String pkg; public AccessibilityNodeInfo(String p){pkg=p;}
 public int getWindowId(){return 2;} public CharSequence getPackageName(){return pkg;}
}""",
"android/app/UiAutomation.java":"""package android.app;
import android.view.accessibility.AccessibilityNodeInfo;
import android.graphics.Bitmap;
import android.os.SystemClock;
public final class UiAutomation {
 public AccessibilityNodeInfo root=new AccessibilityNodeInfo("com.fongmi.android.tv");
 public final java.util.ArrayList<Bitmap> taken=new java.util.ArrayList<>();
 public byte[] a,b,outside; public Runnable callback;
 public int width=320,height=180;public long scalarCost=0;
 public long exposure=25; public boolean missingSecond;
 public AccessibilityNodeInfo getRootInActiveWindow(){return root;}
 public Bitmap takeScreenshot() {
  if(missingSecond&&!taken.isEmpty())return null;
  var f=taken.isEmpty()?a:outside!=null&&SystemClock.now>=43500?outside:b;
  var r=new Bitmap(f,width,height,scalarCost);taken.add(r);SystemClock.now+=exposure;
  if(callback!=null)callback.run();
  return r;
 }
}""",
"org/fingmi593/wholeproof/CameraProof.java":"""package org.fingmi593.wholeproof;
import android.app.UiAutomation;
import android.graphics.Rect;
import android.os.SystemClock;
import android.view.accessibility.AccessibilityNodeInfo;
import java.nio.file.*;
import java.util.*;
public final class CameraProof {
 static final class Scene {
  final UiAutomation ui=new UiAutomation();
  P09Capture.Anchor bounds=new P09Capture.Anchor(2,new Rect(0,0,320,180));
  Scene(byte[] a,byte[] b){SystemClock.now=41100;SystemClock.wake=null;ui.a=a;ui.b=b;}
  String get(){return P09Capture.pair(ui,()->bounds);}
 }
 static void check(boolean yes,String code){if(!yes)throw new AssertionError(code);}
 public static void main(String[] paths)throws Exception{
  byte[] a=Files.readAllBytes(Path.of(paths[0])),b=Files.readAllBytes(Path.of(paths[1]));
  for(String mode:List.of("PAIR","INITIAL_ROOT","ROOT_CHANGED","BOUNDS_CHANGED","SECOND_SPURIOUS_ROOT",
                          "LATE_SHUTTER","MISSING_SECOND","BROKEN_FRAME","LATE_WAKE","MOVED_BEFORE_SECOND")){
    final var x=new Scene(a,b);
    String want="P09_MGMT_PIXEL_OWNER";int count=1;
    switch(mode){
      case "PAIR" -> {want="P09_MGMT_PAIR;P09_MGMT_PIXEL_11_FULL,41100,41125;P09_MGMT_PIXEL_12_FULL,42175,42200";count=2;}
      case "INITIAL_ROOT" -> {x.ui.root=null;want="P09_MGMT_PIXEL_SURFACE";count=0;}
      case "ROOT_CHANGED" -> SystemClock.wake=()->x.ui.root=new AccessibilityNodeInfo("com.fongmi.android.tv");
      case "BOUNDS_CHANGED" -> SystemClock.wake=()->x.bounds=new P09Capture.Anchor(2,new Rect(1,0,320,180));
      case "SECOND_SPURIOUS_ROOT" -> {x.ui.callback=()->{if(x.ui.taken.size()==2)x.ui.root=new AccessibilityNodeInfo("android");};count=2;}
      case "LATE_SHUTTER" -> {x.ui.exposure=2300;want="P09_MGMT_PIXEL_PAIR_TIME";}
      case "MISSING_SECOND" -> {x.ui.missingSecond=true;want="P09_MGMT_PIXEL_SURFACE";}
      case "BROKEN_FRAME" -> {x.ui.b=new byte[320*180*3];want="P09_MGMT_PIXEL_CLOCK";count=2;}
      case "LATE_WAKE" -> {SystemClock.wake=()->SystemClock.now+=3100;want="P09_MGMT_PIXEL_PAIR_TIME";count=2;}
      case "MOVED_BEFORE_SECOND" -> SystemClock.wake=()->x.ui.root=null;
    }
    String out=x.get();
    check(want.equals(out),mode+" "+out);
    check(x.ui.taken.size()==count&&x.ui.taken.stream().allMatch(i->i.released),mode+" images were not recycled");
  }
  int slots=0;
  for(String mode:List.of("WAIT","ALREADY_IN_SLOT","LATE","INVALID_RANGE","TOO_FAR","LATE_WAKE",
                          "ROOT_CHANGED_WHILE_WAITING","SHIFTED_OWNER","MISSING_FIRST")){
    var x=new Scene(a,b);long lo=41600,hi=42200;
    int count=0;
    String wanted="P09_MGMT_PIXEL_SLOT";
    switch(mode){
      case "WAIT" -> {wanted="P09_MGMT_PAIR;P09_MGMT_PIXEL_11_FULL,41600,41625;P09_MGMT_PIXEL_12_FULL,42675,42700";count=2;}
      case "ALREADY_IN_SLOT" -> {SystemClock.now=41800;wanted="P09_MGMT_PAIR;P09_MGMT_PIXEL_11_FULL,41800,41825;P09_MGMT_PIXEL_12_FULL,42875,42900";count=2;}
      case "LATE" -> SystemClock.now=42201;
      case "INVALID_RANGE" -> hi=41849;
      case "TOO_FAR" -> {lo=43901;hi=44501;}
      case "LATE_WAKE" -> SystemClock.wake=()->SystemClock.now+=601;
      case "ROOT_CHANGED_WHILE_WAITING" -> {SystemClock.wake=()->x.ui.root=new AccessibilityNodeInfo("com.fongmi.android.tv");wanted="P09_MGMT_PIXEL_OWNER";}
      case "SHIFTED_OWNER" -> {SystemClock.wake=()->x.bounds=new P09Capture.Anchor(2,new Rect(2,0,320,180));wanted="P09_MGMT_PIXEL_OWNER";}
      case "MISSING_FIRST" -> {x.ui.root=null;wanted="P09_MGMT_PIXEL_SURFACE";}
    }
    var out=P09Capture.pair(x.ui,()->x.bounds,lo,hi);
    check(wanted.equals(out),mode+" "+out);
    check(x.ui.taken.size()==count&&x.ui.taken.stream().allMatch(i->i.released),mode+" images were not recycled");
    slots++;
  }
  System.out.println("P09_SAME_JAVA_CONNECTION_REAL_FFMPEG 10/10 plus "+slots+" exact guest clock slot cases; bitmap disposal; framework doubles");
  boolean baseline=paths.length==6;
  byte[] outside=Files.readAllBytes(Path.of(paths[4]));
  var slow=new Scene(a,Files.readAllBytes(Path.of(paths[2])));slow.ui.scalarCost=2050;slow.ui.exposure=200;
  slow.ui.outside=Files.readAllBytes(Path.of(paths[3]));SystemClock.now=41750;
  var pair=P09Capture.pair(slow.ui,()->slow.bounds,41450,41750);
  var wanted=baseline?"P09_MGMT_PAIR;P09_MGMT_PIXEL_11_FULL,41750,41950;P09_MGMT_PIXEL_14_FULL,44000,44200":
      "P09_MGMT_PAIR;P09_MGMT_PIXEL_11_FULL,41750,41950;P09_MGMT_PIXEL_13_FULL,43000,43200";
  check(wanted.equals(pair),"latency control: "+pair);
  check(slow.ui.taken.size()==2&&slow.ui.taken.stream().allMatch(i->i.released),"latency control disposal");
  var single=new Scene(a,b);single.ui.scalarCost=1600;
  check(P09Capture.read(single.ui,()->single.bounds).equals("P09_MGMT_PIXEL_11_FULL")&&
      SystemClock.now==42725&&single.ui.taken.size()==1,"single read changed");
  var scaled=new Scene(embed(a),embed(b));scaled.ui.width=666;scaled.ui.height=396;
  scaled.bounds=new P09Capture.Anchor(2,new Rect(17,21,657,381));
  check(scaled.get().equals("P09_MGMT_PAIR;P09_MGMT_PIXEL_11_FULL,41100,41125;P09_MGMT_PIXEL_12_FULL,42175,42200"),
      "scaled, offset crop changed");
  var invalid=new Scene(outside,b);invalid.ui.b=new byte[320*180*3];
  check(invalid.get().equals("P09_MGMT_PIXEL_CLOCK"),"invalid second still rejects");
  System.out.println("P09_CAMERA_ORDER "+(baseline?"BASELINE_FIRST_ANALYSIS_MISSES_CUE":"CANDIDATE_BOTH_SHUTTERS_IN_CUE")+
       " plus same single-read, offset/crop and invalid-frame controls");
  System.out.println("P09_PRIVATE_SYNTHETIC_WIRE="+pair);
 }
 static byte[] embed(byte[] frame) {
  byte[] out=new byte[666*396*3];
  for(int y=0;y<360;y++)for(int x=0;x<640;x++)
   System.arraycopy(frame,((y/2)*320+x/2)*3,out,((y+21)*666+x+17)*3,3);
  return out;
 }
}"""
}

if __name__=="__main__":
    with tempfile.TemporaryDirectory(prefix="p09-authored-capture-unit-") as tmp:
        d=Path(tmp)
        clip=d/"authored.mp4";clip.write_bytes(F["F"]["sealed_movie"]())
        frames=[]
        for sec in (11,12,13,14,1):
            f=d/f"f{sec}";f.write_bytes(F["actual"](clip,sec,(0,1,2,3) if sec>1 else ()));frames.append(f)
        for filename,data in doubles.items():
            at=d/filename;at.parent.mkdir(exist_ok=True,parents=True);at.write_text(data)
        source=Path(sys.argv[1]).resolve() if len(sys.argv)==2 else HERE/"P09Capture.java"
        sources=[*map(str,d.rglob("*.java")),str(source),str(HERE/"P09Optics.java")]
        subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-d",str(d),*sources],timeout=30,check=True)
        baseline=len(sys.argv)==2
        result=subprocess.run(["java","-cp",str(d),"org.fingmi593.wholeproof.CameraProof",*frames,
                               *(["baseline"] if baseline else [])],check=True,timeout=10,
                              capture_output=True,text=True)
        *counts,wire=result.stdout.splitlines()
        assert wire.startswith("P09_PRIVATE_SYNTHETIC_WIRE=")
        case=runpy.run_path(str(HERE/"case.py")); codec=runpy.run_path(str(HERE.parent/"tv-ci-vod-codec.py"))
        def publication(tick):
            return SimpleNamespace(updated=tick,position=tick-30000,owner=(481,10142,0),
               record_tag=17,status="PLAYING",title="TITLE_MATCH",speed=1.,active=True)
        end=46250 if baseline else 43250
        before,after=publication(41000), publication(end-10)
        matched,reason=case["paired_observation"](wire.split("=",1)[1],before,after,41400,end,("481","ab30"),"FULL",codec)
        assert reason==("CORRELATED_SINGLE_OUTSIDE_CUE" if baseline else "CORRELATED_PAIR"),reason
        assert (matched is None) is baseline
        if not baseline:assert matched.second==13
        print(*counts,sep="\n")
        print("P09_HOST_UNCHANGED_PAIR_GATE",reason)
