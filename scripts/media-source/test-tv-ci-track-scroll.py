"""Production WholeProof.openTrack projection with deterministic Android UI doubles."""
from pathlib import Path
import re
import subprocess
import argparse

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source",type=Path,help="media-proof-helper source directory")
parser.add_argument("out",type=Path,help="new isolated output directory")
parser.add_argument("java",type=Path,help="locked JBR bin directory")
parser.add_argument("side",choices=["base","candidate"])
args=parser.parse_args()
source,out,java,side=args.source,args.out,args.java,args.side
out.mkdir()
whole = (source/"WholeProof.java").read_text()
def methods(*names):
    result=[]
    for name in names:
        matches=list(re.finditer(r"(?m)^    (?:private )?(?:static )?[\w<>]+ "+name+r"\([^\n]*\)[^{\n]*\{[^\n]*",whole))
        assert len(matches)==1,(name,len(matches))
        m=matches[0]
        end=m.end() if m.group().rstrip().endswith("}") else whole.index("\n    }",m.end())+6
        result.append(whole[m.start():end])
    return "\n".join(result)
fields=next(l for l in whole.splitlines() if "Set<String> CONTROL_IDS" in l)
host="""package org.fingmi593.wholeproof;
import java.util.*;
import java.util.function.IntPredicate;
final class ScrollHostProof {
    static final String TARGET="com.fongmi.android.tv";
    static final String PREFIX=TARGET+":id/";
    String mode;
    String reason="NONE";
    void mark(String s){if(!reason.equals("NONE"))throw new AssertionError(reason);reason=s;}
    static final class Thread {static void sleep(long ms){SystemClock.t+=ms;}}
    static final class SystemClock {static long t;static long uptimeMillis(){return t;}}
    static final class InputDevice {static final int SOURCE_DPAD=1;}
    record KeyEvent(int action) {
        static final int ACTION_DOWN=0,ACTION_UP=1,KEYCODE_MENU=82;
        KeyEvent(long a,long b,int c,int d,int e,int f,int g,int h,int i,int j){this(c);}
        static KeyEvent changeAction(KeyEvent e,int a){return new KeyEvent(a);}
    }
    static final class AccessibilityNodeInfo {
        static final int ACTION_SCROLL_FORWARD=4096,ACTION_SCROLL_BACKWARD=8192,ACTION_CLICK=16;
        record AccessibilityAction(int id) {
            int getId(){return id;}
            static final AccessibilityAction ACTION_SCROLL_RIGHT=new AccessibilityAction(101);
            static final AccessibilityAction ACTION_SCROLL_LEFT=new AccessibilityAction(102);
        }
        final String id, ref;
        final int window, center, width;
        final List<AccessibilityNodeInfo> children=new ArrayList<>();
        List<AccessibilityAction> actions=List.of();
        IntPredicate action=o->false;
        boolean clickable=false, enabled=true,visible=true;
        String pkg=TARGET;
        AccessibilityNodeInfo(String id,String ref,int window,int center,int width){this.id=id;this.ref=ref;this.window=window;this.center=center;this.width=width;}
        AccessibilityNodeInfo add(AccessibilityNodeInfo n){children.add(n);return n;}
        String getPackageName(){return pkg;}
        boolean isVisibleToUser(){return visible;}
        boolean isClickable(){return clickable;}
        boolean isEnabled(){return enabled;}
        int getWindowId(){return window;}
        List<AccessibilityAction> getActionList(){return actions;}
        boolean performAction(int a){return action.test(a);}
        void getBoundsInScreen(android.graphics.Rect r){r.l=center-width/2;r.r=r.l+width;r.b=540;}
        public boolean equals(Object other){return other instanceof AccessibilityNodeInfo n&&window==n.window&&ref.equals(n.ref);}
        public int hashCode(){return Objects.hash(window,ref);}
        List<AccessibilityNodeInfo> findAccessibilityNodeInfosByViewId(String name){
            List<AccessibilityNodeInfo> found=new ArrayList<>();
            if((PREFIX+id).equals(name))found.add(this);
            for(var c:children)found.addAll(c.findAccessibilityNodeInfosByViewId(name));
            return found;
        }
    }
    static final class ForegroundWindow {record Ready<T>(T root,int id){}}
    static ForegroundWindow.Ready<AccessibilityNodeInfo> foreground(UiAutomation u){return u.snapshot();}
    static final class UiAutomation {
        final String scene, target;
        long ack=-1;
        int reads;
        boolean opened;
        final List<String> ops=new ArrayList<>();
        UiAutomation(String scene,String target){this.scene=scene;this.target=target;}
        boolean injectInputEvent(KeyEvent e,boolean sync){if(e.action==KeyEvent.ACTION_UP){opened=true;ops.add("MENU");}return true;}
        ForegroundWindow.Ready<AccessibilityNodeInfo> snapshot() {
            reads++;
            long elapsed=ack<0?0:SystemClock.t-ack;
            int window=scene.equals("WINDOW_DRIFT")&&elapsed>=125?2:1;
            String stripId=scene.equals("STRIP_DRIFT")&&elapsed>=125?"replacement":"strip";
            var root=new AccessibilityNodeInfo("root","root",window,450,900);
            root.add(new AccessibilityNodeInfo("video","surface",window,450,900));
            if(!opened)return new ForegroundWindow.Ready<>(root,window);
            var panel=root.add(new AccessibilityNodeInfo("control","control",window,450,900));
            var strip=panel.add(new AccessibilityNodeInfo("action",stripId,window,450,860));
            boolean left=scene.equals("SLOW_LEFT_TEXT");
            int scroll=left?102:101;
            strip.actions=List.of(new AccessibilityNodeInfo.AccessibilityAction(scroll));
            strip.action=act->{
                assert act==scroll:act;
                ops.add(left?"LEFT":"RIGHT");
                if(scene.equals("REFUSED"))return false;
                assert ack<0||scene.equals("SLOW_LEFT_TEXT"):"second scroll before viewport confirmation";
                ack=SystemClock.t;
                return true;
            };
            boolean shown=scene.equals("UNSAFE")||scene.equals("STALE_READY")||
                 (elapsed>=125&&(scene.equals("WINDOW_DRIFT")||scene.equals("STRIP_DRIFT")))||
                 (elapsed>=500&&(scene.startsWith("SLOW_")));
            int offset=shown?80:0;
            for(var key:List.of("player","reset","speed"))strip.add(new AccessibilityNodeInfo(key,key,window,150+offset,44));
            if(shown){
                var chip=strip.add(new AccessibilityNodeInfo(target,"chip",window,430,75));
                chip.clickable=true;
                chip.enabled=!scene.equals("UNSAFE")&&(!scene.equals("STALE_READY")||reads%2!=0);
                chip.action=act->{assert act==16;ops.add("CLICK");return true;};
            }
            return new ForegroundWindow.Ready<>(root,window);
        }
    }
"""
host+=fields+"\n"+methods("own","ids","id","center","actionAvailable","fullscreenShape","withinStrip","openTrack")
host+="""
    public static void main(String[] a) throws Exception {
        boolean base=a[0].equals("base");
        for(String scene:List.of("SLOW_RIGHT_AUDIO","SLOW_LEFT_TEXT","NO_MOVE","WINDOW_DRIFT","STRIP_DRIFT","REFUSED","UNSAFE","STALE_READY")){
            SystemClock.t=0;
            ScrollHostProof tester=new ScrollHostProof();
            tester.mode=scene.equals("SLOW_LEFT_TEXT")?"TEXT":"AUDIO";
            UiAutomation ui=new UiAutomation(scene,tester.mode.equals("TEXT")?"text":"audio");
            boolean ok=tester.openTrack(ui);
            String want=switch(scene){
                case "SLOW_RIGHT_AUDIO","SLOW_LEFT_TEXT"->base?"TRACK_NO_TARGET":"TRACK_CHIP_CLICKED";
                case "NO_MOVE"->base?"TRACK_NO_TARGET":"TRACK_SCROLL_UNCONFIRMED";
                case "WINDOW_DRIFT"->base?"TRACK_CHIP_CLICKED":"TRACK_FOREGROUND_CHANGED";
                case "STRIP_DRIFT"->base?"TRACK_CHIP_CLICKED":"TRACK_STRIP_CHANGED";
                case "REFUSED"->"TRACK_STRIP_SCROLL_REFUSED";
                case "UNSAFE"->"TRACK_PRESS_UNSAFE";
                default->"TRACK_CHIP_CHANGED";
            };
            boolean clicked=ui.ops.contains("CLICK");
            if(scene.equals("SLOW_LEFT_TEXT")&&Collections.frequency(ui.ops,"LEFT")!=(base?4:1))
                throw new AssertionError("unconfirmed left count: "+ui.ops);
            System.out.println((base?"OLD ":"NEW ")+scene+" "+tester.reason+" "+ui.ops+" ticks="+SystemClock.t/125);
            if(!tester.reason.equals(want)||ok!=want.equals("TRACK_CHIP_CLICKED")||clicked!=ok)throw new AssertionError(scene+" "+want);
        }
        System.out.println("MKV_PRODUCTION_OPEN_TRACK_HOST_DOUBLES 8/8; NO_ANDROID");
    }
}
"""
(out/"ScrollHostProof.java").write_text(host)
stub=out/"Rect.java"
stub.write_text("""package android.graphics; public final class Rect {
    public int l,r,t,b;
    public int width(){return r-l;}
    public int height(){return b-t;}
    public int centerX(){return (l+r)/2;}
    public boolean isEmpty(){return width()<=0||height()<=0;}
}""")
subprocess.run([str(java/"javac"),"-d",str(out),str(stub),str(source/"ChipStrip.java"),str(out/"ScrollHostProof.java")],check=True)
subprocess.run([str(java/"java"),"-ea","-cp",str(out),"org.fingmi593.wholeproof.ScrollHostProof",side],check=True)
