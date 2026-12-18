"""Exact Leanback duplicate-video-role projection; no device/input locally."""
import argparse
import hashlib
from pathlib import Path
import subprocess as sp
import tempfile
import xml.etree.ElementTree as ET

HERE=Path(__file__).resolve().parent
H=HERE/"media-proof-helper"
args=argparse.ArgumentParser()
args.add_argument("--baseline", type=Path, help="exact former 658bc0d7 WholeProof.java")
args=args.parse_args()
sources=[("new",(H/"WholeProof.java").read_text())]
if args.baseline:
    body=args.baseline.read_bytes()
    blob=hashlib.sha1(f"blob {len(body)}\0".encode()+body).hexdigest()
    if blob!="d205267863a743050dd8eb71007de7818be81795":
        raise ValueError("wrong baseline helper blob")
    sources.insert(0,("old",body.decode()))

root=HERE.parents[1]
layouts=root/"app/src/leanback/res/layout"
ns="{http://schemas.android.com/apk/res/android}"
def node(name,id):
    rows=[n for n in ET.parse(layouts/(name+".xml")).getroot().iter()
          if n.get(ns+"id")=="@+id/"+id]
    assert len(rows)==1
    return rows[0]
frame=node("activity_live","video")
assert frame.tag=="FrameLayout"
assert set(c.get(ns+"id") for c in frame)>={"@+id/player","@+id/widget","@+id/control"}
assert node("view_control_live","action").get("layout")=="@layout/view_control_live_action"
assert node("view_control_live_action","video").get(ns+"tag")=="2"
assert node("view_control_live_action","line").get(ns+"text") is None   # Same-channel alias supplied by product.
act=(root/"app/src/leanback/java/com/fongmi/android/tv/ui/activity/LiveActivity.java").read_text()
behavior=(root/"app/src/main/java/com/fongmi/android/tv/playback/PlaybackAction.java").read_text()
assert "mBinding.control.action.line.setText(mChannel.getLine());" in act
assert "mBinding.control.action.line.setVisibility(mChannel.getLineVisible());" in act
assert "setVisible(video, hasVideoTrack(player));" in behavior
assert "player.haveTrack(C.TRACK_TYPE_VIDEO)" in behavior
print("LAYOUT_FIXED_ROLES fullscreen frame and descendant Video track share identifier; 2-line chip label from channel",flush=True)

def grab(text,start,end):
    return text[text.index(start):text.index(end,text.index(start))]

fixture=r"""
package org.fingmi593.wholeproof;
import java.util.*;
final class LineRoleProjection {
 static final String TARGET="com.fongmi.android.tv",PREFIX=TARGET+":id/";
 static final class Rect {
   int left,top,right,bottom;
   Rect(){}
   Rect(int l,int t,int r,int b){left=l;top=t;right=r;bottom=b;}
   int width(){return right-left;} int height(){return bottom-top;}
   boolean isEmpty(){return width()<=0||height()<=0;}
   boolean contains(Rect o){return left<=o.left&&top<=o.top&&right>=o.right&&bottom>=o.bottom;}
 }
 static final Rect FULL=new Rect(0,0,1280,720), STRIP=new Rect(25,625,1250,713);
 static final class AccessibilityNodeInfo {
   static final int FOCUS_INPUT=1,ACTION_CLICK=16;
   final String id, pkg;final int window;final Rect box;
   List<AccessibilityNodeInfo> children=new ArrayList<>();AccessibilityNodeInfo parent;
   String text;boolean focus,visible=true,enabled=true,clickable=true,action=true;
   AccessibilityNodeInfo(String id,int w,Rect box){this(id,w,box,TARGET);}
   AccessibilityNodeInfo(String id,int w,Rect box,String pkg){this.id=id;this.window=w;this.box=box;this.pkg=pkg;}
   AccessibilityNodeInfo put(String id,Rect b){var n=new AccessibilityNodeInfo(id,window,b);attach(n);return n;}
   void attach(AccessibilityNodeInfo n){children.add(n);n.parent=this;}
   String getPackageName(){return pkg;} boolean isVisibleToUser(){return visible;}
   int getWindowId(){return window;} AccessibilityNodeInfo getParent(){return parent;}
   void getBoundsInScreen(Rect out){out.left=box.left;out.top=box.top;out.right=box.right;out.bottom=box.bottom;}
   boolean isEnabled(){return enabled;} boolean isClickable(){return clickable;}
   boolean isFocusable(){return enabled;} boolean isFocused(){return focus;}
   String getText(){return text;} boolean refresh(){return true;}
   boolean performAction(int unused){throw new AssertionError("no accessibility click in long-OK entry");}
   record Action(int id){int getId(){return id;}}
   List<Action> getActionList(){return action?List.of(new Action(ACTION_CLICK)):List.of();}
   List<AccessibilityNodeInfo> findAccessibilityNodeInfosByViewId(String query){
     List<AccessibilityNodeInfo> found=new ArrayList<>();
     walk(n->{if((PREFIX+n.id).equals(query))found.add(n);});
     return found;
   }
   void walk(java.util.function.Consumer<AccessibilityNodeInfo> cb){
     if(!visible)return;cb.accept(this);for(var n:children)n.walk(cb);
   }
   AccessibilityNodeInfo findFocus(int role){
     reject(role==FOCUS_INPUT,"unexpected role");
     List<AccessibilityNodeInfo> found=new ArrayList<>();walk(n->{if(n.focus)found.add(n);});
     return found.size()==1?found.get(0):null;
   }
 }
 static final class KeyEvent {
   static final int KEYCODE_MENU=82,KEYCODE_DPAD_CENTER=23,KEYCODE_DPAD_RIGHT=22,KEYCODE_DPAD_LEFT=21,
       ACTION_DOWN=0,ACTION_UP=1;
   KeyEvent(long a,long b,int c,int d,int e,int f,int g,int h,int i,int j){}
   static KeyEvent changeAction(KeyEvent k,int a){return k;}
 }
 static final class InputDevice {static final int SOURCE_DPAD=513;}
 static final class Thread {static void sleep(int t){}}
 static final class SystemClock {static long uptimeMillis(){return 100;}static long elapsedRealtime(){return 100;}}
 record LineRemoteOwner(int window,AccessibilityNodeInfo root){}
 static LineRemoteOwner lineRemoteOwner(UiAutomation u){throw new AssertionError("legacy path must not enter remote gate");}
 static final class Scene {
   final AccessibilityNodeInfo screen=new AccessibilityNodeInfo("root",43,FULL);
   final AccessibilityNodeInfo frame=screen.put("video",FULL);
   final AccessibilityNodeInfo widget=frame.put("widget",FULL);
   final AccessibilityNodeInfo panel=frame.put("control",new Rect(0,550,1280,720));
   final AccessibilityNodeInfo rail=panel.put("action",STRIP);
   final AccessibilityNodeInfo play=rail.put("playPause",new Rect(90,650,150,706));
   final AccessibilityNodeInfo line=rail.put("line",new Rect(153,650,260,706));
   final AccessibilityNodeInfo track=rail.put("video",new Rect(275,650,350,706));
   Scene(String alias){line.text=alias;line.focus=true;}
 }
 static final class UiAutomation {
   final Scene scene;final List<Integer> keys=new ArrayList<>();
   final AccessibilityNodeInfo alternateRoot=new AccessibilityNodeInfo("otherRoot",43,FULL);
   final String fault;int reads;
   UiAutomation(Scene s,String f){scene=s;fault=f;}
   boolean injectInputEvent(KeyEvent q,boolean sync){throw new AssertionError("open-only must not send Menu");}
 }
 static ForegroundWindow.Ready<AccessibilityNodeInfo> foreground(UiAutomation u){
   var s=u.scene;
   var root=s.screen;
   if(u.fault.equals("same-id-new-root")&&++u.reads%2==0){
       root=u.alternateRoot;root.children=List.of(s.frame);s.frame.parent=root;
   }else s.frame.parent=root;
   var own=List.of(new ForegroundWindow.Candidate<>(43,1,true,true,true,root));
   if(u.fault.equals("foreign-overlay")){
      var above=new AccessibilityNodeInfo("dialog",44,FULL,"test.foreign");
      own=List.of(own.get(0),new ForegroundWindow.Candidate<>(44,2,true,true,false,above));
   }
   return ForegroundWindow.pick(root,root.window,true,own);
 }
 static boolean injectDecoderKey(UiAutomation u,int key){
   reject(key!=82,"unexpected Menu");
   u.keys.add(key);
   if(key==22){u.scene.play.focus=false;u.scene.line.focus=true;}
   return true;
 }
 static void reject(boolean yes,String problem){if(!yes)throw new AssertionError(problem);}
 String observed;
 void mark(String outcome){observed=outcome;}
 static void check(String name,Scene x,String fault,boolean select,boolean accepted,List<Integer> keys,String outcome) throws Exception{
   var driver=new LineRoleProjection();
   var ui=new UiAutomation(x,fault);
   boolean hit=driver.liveLineDpad(ui,select,false);
   reject(hit==accepted&&ui.keys.equals(keys)&&outcome.equals(driver.observed),
          name+" got "+driver.observed+" keys="+ui.keys+" expected="+outcome);
   System.out.println("PASS "+name+" "+driver.observed+" key_count="+ui.keys.size());
 }
 public static void main(String[] args)throws Exception{
   final boolean old=args[0].equals("old");
   String primary="Atlas Primary",alt="Atlas Alternate";
   var plain = new Scene(primary);plain.track.visible=false;
   check("SINGLE_VIDEO_STRIP_UNCHANGED",plain,"",true,true,List.of(23),"LIVE_LINE_PRIVATE;100");
   check("VISIBLE_SECOND_VIDEO_IS_KNOWN_TRACK_ROLE",new Scene(primary),"",true,!old,
       old?List.of():List.of(23),old?"LIVE_LINE_SURFACE_NOT_WITNESSED":"LIVE_LINE_PRIVATE;100");
   check("ALT_LABEL_READ_ONLY_WITH_TRACK_PRESENT",new Scene(alt),"",false,!old,
       List.of(),old?"LIVE_LINE_SURFACE_NOT_WITNESSED":"LIVE_LINE_ALTERNATE_LABEL");
   if(old){System.out.println("BASELINE reproduced duplicate identifier refusal twice with the correct visible control and zero inputs");return;}
   var moving = new Scene(primary);moving.line.focus=false;moving.play.focus=true;
   check("NATURAL_FOCUS_RIGHT_THEN_EXACT_CENTER",moving,"",true,true,List.of(22,23),"LIVE_LINE_PRIVATE;100");
   var noAction = new Scene(primary);noAction.line.action=false;
   check("DPAD_WITHOUT_CLICK_ACCESSIBILITY_ACTION",noAction,"",true,true,List.of(23),"LIVE_LINE_PRIVATE;100");
   var unknown = new Scene(primary);unknown.track.visible=false;unknown.screen.put("video",FULL);
   check("UNEXPLAINED_SECOND_VIDEO_REFUSED",unknown,"",true,false,List.of(),"LIVE_LINE_SURFACE_NOT_WITNESSED");
   var duplicates = new Scene(primary);duplicates.rail.put("video",new Rect(360,650,405,706));
   check("DUPLICATE_TRACK_IN_SAME_RAIL_REFUSED",duplicates,"",true,false,List.of(),"LIVE_LINE_SURFACE_NOT_WITNESSED");
   var role = new Scene(primary);role.widget.visible=false;
   check("MISSING_OWNED_WIDGET_REFUSED",role,"",true,false,List.of(),"LIVE_LINE_SURFACE_NOT_WITNESSED");
   var wrongRail = new Scene(primary);wrongRail.panel.visible=false;wrongRail.screen.put("control",FULL)
       .put("action",STRIP).put("video",new Rect(275,650,350,706));
   check("FOREIGN_ROLE_CONTROL_SAME_PACKAGE_REFUSED",wrongRail,"",true,false,List.of(),"LIVE_LINE_SURFACE_NOT_WITNESSED");
   var drawer = new Scene(primary);drawer.screen.put("channel",new Rect(30,40,550,690));
   check("CHANNEL_DRAWER_BLOCKS_INPUT",drawer,"",true,false,List.of(),"LIVE_LINE_SURFACE_NOT_WITNESSED");
   var error = new Scene(primary);error.screen.put("error",FULL);
   check("VISIBLE_ERROR_BLOCKS_INPUT",error,"",true,false,List.of(),"LIVE_LINE_SURFACE_NOT_WITNESSED");
   check("OCCLUDED_BY_FOREIGN_WINDOW",new Scene(primary),"foreign-overlay",true,false,List.of(),"LIVE_LINE_WRONG_WINDOW");
   check("SAME_ID_REPLACED_ROOT_NEVER_INPUT",new Scene(primary),"same-id-new-root",true,false,List.of(),"LIVE_LINE_SNAPSHOT_UNSTABLE");
   var focused = new Scene(primary);focused.line.focus=false;
   check("READY_CONTROL_WITHOUT_INPUT_FOCUS",focused,"",true,false,List.of(),"LIVE_LINE_DPAD_FOCUS_UNWITNESSED");
   check("WRONG_ALTERNATE_LABEL_NEVER_INPUT",new Scene(alt),"",true,false,List.of(),"LIVE_LINE_ALIAS_MISMATCH");
   var hidden=new Scene(primary);hidden.panel.visible=false;
   check("PLAIN_OWNED_VIDEO_BUT_CONTROL_UNWITNESSED",hidden,"",true,false,List.of(),"LIVE_LINE_PANEL_UNWITNESSED");
   var clipped=new Scene(primary);clipped.line.box.right=1270;
   check("CLIPPED_LINE_CONTROL_NEVER_INPUT",clipped,"",true,false,List.of(),"LIVE_LINE_CHIP_OUTSIDE_CONTROL_BOUNDS");
   System.out.println("LINE_ROLE_PROJECTED_17_CASES; no Android and no new long-OK");
 }
}
"""
# Project the real methods; only Android objects, geometry, clocks and input
# are doubled. Keep the known duplicate resource tree identical for A/B.

for kind,source in sources:
    code="\n".join(grab(source,a,b) for a,b in (
       ("    static boolean own(", "    static boolean click("),
       ("    private static boolean actionAvailable(", "    private static String withinStrip("),
       ("    static boolean liveExitClear(", "    private boolean liveExitRead("),
       ("    private record LineRead(", "    private record OwnedFullscreen("),
       ("    private static boolean under(", "    private static OwnedFullscreen ownedVod("),
       ("    private static GuideRows.Box guideBox(", "    private record GuideChannel(")))
    # Bind Android's Rect type to the fixture geometry API; no logic rewritten.
    out=fixture[:fixture.rfind("}")]+code.replace("new android.graphics.Rect()","new Rect()")+"}\n"
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/"LineRoleProjection.java";p.write_text(out)
        sp.run(("java","-m","jdk.compiler/com.sun.tools.javac.Main","-d",d,
                *(H/x for x in ("LiveLineFacts.java","LiveLineNav.java","ForegroundWindow.java","GuideRows.java")),p),
               check=True,timeout=20)
        sp.run(("java","-cp",d,"org.fingmi593.wholeproof.LineRoleProjection",kind),check=True,timeout=20)
