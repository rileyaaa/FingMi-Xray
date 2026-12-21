"""True FFmpeg-authored pixels through exact Java capture with framework doubles."""
from pathlib import Path
import runpy
import subprocess
import tempfile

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
 public boolean released; public final byte[] frame;
 public Bitmap(byte[] f){frame=f;}
 public Config getConfig(){return Config.ARGB_8888;}
 public Bitmap copy(Config c,boolean m){return new Bitmap(frame);}
 public int getPixel(int x,int y){if(released)throw new AssertionError();int i=(y*320+x)*3;
  return 0xff000000 | ((frame[i]&255)<<16)|((frame[i+1]&255)<<8)|(frame[i+2]&255);}
 public int getWidth(){return 320;}public int getHeight(){return 180;}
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
 public byte[] a,b; public Runnable callback;
 public long exposure=25; public boolean missingSecond;
 public AccessibilityNodeInfo getRootInActiveWindow(){return root;}
 public Bitmap takeScreenshot() {
  if(missingSecond&&!taken.isEmpty())return null;
  var r=new Bitmap(taken.isEmpty()?a:b);taken.add(r);SystemClock.now+=exposure;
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
 }
}"""
}

if __name__=="__main__":
    with tempfile.TemporaryDirectory(prefix="p09-authored-capture-unit-") as tmp:
        d=Path(tmp)
        clip=d/"authored.mp4";clip.write_bytes(F["F"]["sealed_movie"]())
        frames=[]
        for sec in (11,12):
            f=d/f"f{sec}";f.write_bytes(F["actual"](clip,sec,(0,1,2,3)));frames.append(f)
        for filename,data in doubles.items():
            at=d/filename;at.parent.mkdir(exist_ok=True,parents=True);at.write_text(data)
        sources=[*map(str,d.rglob("*.java")),str(HERE/"P09Capture.java"),str(HERE/"P09Optics.java")]
        subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-d",str(d),*sources],timeout=30,check=True)
        subprocess.run(["java","-cp",str(d),"org.fingmi593.wholeproof.CameraProof",*frames],check=True,timeout=10)
