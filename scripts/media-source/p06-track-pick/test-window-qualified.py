"""Exact helper A/B on synthesized API30-shaped windows, never runs Android."""
import argparse
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

J=Path(__file__).resolve().parent/"java"
STUBS={
"android/graphics/Rect.java":"""package android.graphics;
public final class Rect {
 public int left,top,right,bottom;
 public Rect(){} public Rect(int l,int t,int r,int b){left=l;top=t;right=r;bottom=b;}
 public void copy(Rect o){left=o.left;top=o.top;right=o.right;bottom=o.bottom;}
 public int width(){return right-left;} public int height(){return bottom-top;}
 public boolean isEmpty(){return width()<=0||height()<=0;}
 public boolean contains(Rect o){return !o.isEmpty()&&left<=o.left&&top<=o.top&&right>=o.right&&bottom>=o.bottom;}
 public static boolean intersects(Rect a,Rect b){return a.left<b.right&&b.left<a.right&&a.top<b.bottom&&b.top<a.bottom;}
 public boolean equals(Object o){return o instanceof Rect z&&left==z.left&&top==z.top&&right==z.right&&bottom==z.bottom;}
 public int hashCode(){return java.util.Objects.hash(left,top,right,bottom);}
}""",
"android/os/SystemClock.java":"""package android.os;
public final class SystemClock { public static long ticks=1;
 public static long uptimeMillis(){return ticks;} public static long elapsedRealtime(){return ticks;}
 public static void sleep(long n){ticks+=n;}
}""",
"android/view/Display.java":"""package android.view; public final class Display{public static final int DEFAULT_DISPLAY=0;}""",
"android/view/InputDevice.java":"""package android.view; public final class InputDevice{public static final int SOURCE_DPAD=513;}""",
"android/view/KeyEvent.java":"""package android.view;
public final class KeyEvent{
 public static final int ACTION_DOWN=0,ACTION_UP=1,KEYCODE_DPAD_UP=19,KEYCODE_DPAD_DOWN=20,KEYCODE_DPAD_CENTER=23;
 public final long at; public final int action,code,source;
 public KeyEvent(long at,long event,int action,int code,int repeat,int meta,int device,int sc,int flags,int source){
 this.at=at;this.action=action;this.code=code;this.source=source;}
 public static KeyEvent changeAction(KeyEvent e,int action){
 return new KeyEvent(e.at,e.at,action,e.code,0,0,-1,0,0,e.source);}
}""",
"android/view/accessibility/AccessibilityNodeInfo.java":"""package android.view.accessibility;
import android.graphics.Rect;
import java.util.*;
public class AccessibilityNodeInfo {
 public static final int FOCUS_INPUT=1;
 public final int win; public final String id; public final Rect rect;
 public String packageName="com.fongmi.android.tv",text;
 public boolean visible=true,focusable,clickable,selected,focused,enabled=true;
 public AccessibilityNodeInfo parent,focus;
 public final List<AccessibilityNodeInfo> children=new ArrayList<>();
 public AccessibilityNodeInfo(int w,String n,Rect r){win=w;id=n;rect=r;}
 public AccessibilityNodeInfo child(AccessibilityNodeInfo n){children.add(n);n.parent=this;return n;}
 public int getWindowId(){return win;} public boolean isVisibleToUser(){return visible;}
 public CharSequence getPackageName(){return packageName;} public AccessibilityNodeInfo getParent(){return parent;}
 public List<AccessibilityNodeInfo> findAccessibilityNodeInfosByViewId(String s){
  if(!packageName.equals("com.fongmi.android.tv"))throw new AssertionError("foreign subtree read");
  var result=new ArrayList<AccessibilityNodeInfo>();
  if(("com.fongmi.android.tv:id/"+id).equals(s))result.add(this);
  for(var c:children)result.addAll(c.findAccessibilityNodeInfosByViewId(s));
  return result;
 }
 public void getBoundsInScreen(Rect dst){dst.copy(rect);} public CharSequence getText(){return text;}
 public int getChildCount(){return children.size();} public AccessibilityNodeInfo getChild(int i){return children.get(i);}
 public AccessibilityNodeInfo findFocus(int k){if(k!=FOCUS_INPUT)throw new AssertionError();return focus;}
 public boolean isFocused(){return focused;} public boolean isFocusable(){return focusable;}
 public boolean isClickable(){return clickable;} public boolean isEnabled(){return enabled;} public boolean isSelected(){return selected;}
}""",
"android/view/accessibility/AccessibilityWindowInfo.java":"""package android.view.accessibility;
import android.graphics.Rect;
public final class AccessibilityWindowInfo {
 public static final int TYPE_APPLICATION=1,TYPE_SYSTEM=3;
 public int display=0,id,layer=3,type=TYPE_APPLICATION,rootCalls;
 public boolean active=true,focused=true;
 public Rect bounds=new Rect(0,0,850,500);
 public AccessibilityNodeInfo root;
 public AccessibilityWindowInfo(int id,AccessibilityNodeInfo root){this.id=id;this.root=root;}
 public int getId(){return id;} public int getDisplayId(){return display;} public int getLayer(){return layer;}
 public boolean isFocused(){return focused;} public boolean isActive(){return active;} public int getType(){return type;}
 public AccessibilityNodeInfo getRoot(){rootCalls++;return root;} public void getBoundsInScreen(Rect r){r.copy(bounds);}
}""",
"android/app/UiAutomation.java":"""package android.app;
import android.view.KeyEvent;
import android.view.accessibility.*;
import java.util.*;
import java.util.function.IntFunction;
public final class UiAutomation{
 public int reads;
 public IntFunction<AccessibilityNodeInfo> active;
 public IntFunction<List<AccessibilityWindowInfo>> windows;
 public final List<KeyEvent> events=new ArrayList<>();
 public AccessibilityNodeInfo getRootInActiveWindow(){return active.apply(++reads);}
 public List<AccessibilityWindowInfo> getWindows(){return windows.apply(reads);}
 public boolean injectInputEvent(KeyEvent e,boolean sync){if(!sync)throw new AssertionError(); events.add(e);return true;}
}""",
"org/fingmi593/wholeproof/QualifiedWindow.java":"""package org.fingmi593.wholeproof;
import android.app.*; import android.os.SystemClock; import android.graphics.Rect;
import android.view.*; import android.view.accessibility.*; import java.util.*;
public final class QualifiedWindow{
 static int checks=0;
 static void test(String code, boolean good){if(!good)throw new AssertionError(code);checks++;}
 record Screen(AccessibilityWindowInfo window,AccessibilityNodeInfo root){}
 static AccessibilityNodeInfo node(int w,String id,int l,int t,int r,int b){
  return new AccessibilityNodeInfo(w,id,new Rect(l,t,r,b));}
 static Screen screen(int n){
  var f=node(n,"decor",0,0,850,500);
  var title=f.child(node(n,"title",140,40,695,95));title.text="Select audio track";
  var list=f.child(node(n,"recycler",160,130,690,440));
  for(int i=0;i<3;i++){
   int y=135+i*80;
   var row=list.child(node(n,"radio",161,y,688,y+73));
   row.focusable=row.clickable=true;
   if(i==0){row.selected=row.focused=true;f.focus=row;}
   var label=row.child(node(n,"text",190,y+2,640,y+68));label.text=AudioFormatPanel.LABELS[i];
  }
  return new Screen(new AccessibilityWindowInfo(n,f),f);
 }
 record Nested(Screen screen,AccessibilityNodeInfo pane,AccessibilityNodeInfo header,
               AccessibilityNodeInfo track,AccessibilityNodeInfo other){}
 static Nested nested(){
  var x=screen(7);var r=x.root;
  var title=r.children.get(0);var list=r.children.get(1);var selected=r.focus;
  r.children.clear();
  var pane=r.child(node(7,"content",100,20,735,460));
  var header=pane.child(node(7,"header",110,30,720,119));header.child(title);
  pane.child(list);
  var alternate=header.child(node(7,"setting",800,38,824,90));
  alternate.clickable=alternate.focusable=true;
  selected.focused=false;pane.focused=true;r.focus=pane;
  return new Nested(x,pane,header,selected,alternate);
 }
 static UiAutomation ui(Screen x,boolean nil){
  SystemClock.ticks=1;
  var s=new UiAutomation();s.active=i->nil?null:x.root;s.windows=i->List.of(x.window);return s;
 }
 static String run(UiAutomation u,String m){return AudioFormatPanel.android(u,m);}
 static void denied(String label,UiAutomation u,String suffix){
  var o=run(u,"P06_FORMAT_AC3");
  test(label,o.equals("P06_FORMAT_REJECT_"+suffix)&&u.events.isEmpty());
 }
 static void prep(QualifiedWindow.Nested z,int wrappers){
  var root=z.screen().root();var pane=z.pane();
  root.children.clear();
  var above=root;
  for(int i=0;i<wrappers;i++)above=above.child(QualifiedWindow.node(7,"viewwrapper"+i,0,0,850,500));
  above.child(pane);
  pane.focused=false;z.track().focused=true;root.focus=z.track();
 }
 static String probe(QualifiedWindow.Nested z,String command,int keys){
   var ui=QualifiedWindow.ui(z.screen(),false);
   String r=QualifiedWindow.run(ui,command);
   if(ui.events.size()!=keys)throw new AssertionError("unexpected input "+r);
   return r;
 }
 static void must(String got,String want){if(!got.equals(want))throw new AssertionError(got+" != "+want);}
 public static void main(String[] args){
  boolean old=args.length==1&&args[0].equals("old");
  var x=screen(7);var s=ui(x,false);
  test("ordinary direct",run(s,AudioFormatPanel.READ).equals("P06_FORMAT_PRIVATE;0;0")&&s.events.isEmpty());
  x=screen(7);s=ui(x,true);
  if(old){
   test("old exact active null",run(s,AudioFormatPanel.READ).equals("P06_FORMAT_REJECT_ROOT")
     &&s.events.isEmpty()&&x.window.rootCalls==0);
   var hand=nested();s=ui(hand.screen,false);
   denied("exact binding pane focus is not decor",s,"FOREIGN_FOCUS");
   System.out.println("P06_EXACT_BASELINE_NULL_OR_CONTENT_FOCUS_REFUSED 3/3; refused before any key");return;
  }
  test("same current exact window can be read",run(s,AudioFormatPanel.READ).equals("P06_FORMAT_PRIVATE;0;0")
       &&x.window.rootCalls==6&&s.events.isEmpty());
  x=screen(7);s=ui(x,true);
  test("one ordinary D-pad pair",run(s,"P06_FORMAT_AC3").equals("P06_FORMAT_NAV_DOWN")
       &&s.events.size()==2&&s.events.get(0).action==0&&s.events.get(1).action==1
       &&s.events.get(0).code==20&&s.events.get(1).code==20&&s.events.get(0).at==s.events.get(1).at
       &&s.events.get(0).source==InputDevice.SOURCE_DPAD&&x.window.rootCalls==8);
  x=screen(7);s=ui(x,true); final var recon=x;
  s.active=i->i%2==0?recon.root:null;
  test("optional corroboration may appear",run(s,AudioFormatPanel.READ).equals("P06_FORMAT_PRIVATE;0;0")&&s.events.isEmpty());
  x=screen(7);s=ui(x,true);x.window.root=null;
  denied("no root both ways",s,"ROOT_MISSING");test("three bounded cold reads",x.window.rootCalls==3&&s.reads==3);
  x=screen(7);s=ui(x,true);x.root.packageName="org.unrelated.other";
  denied("foreign explicit root never traverse",s,"ROOT_FOREIGN");
  x=screen(7);s=ui(x,false);x.root.packageName="org.unrelated.other";
  denied("foreign active root no explicit fallback",s,"ROOT_FOREIGN");test("foreign active no root lookup",x.window.rootCalls==0);
  final var alt=screen(8);x=screen(7);s=ui(x,true);s.active=i->alt.root;
  denied("disagreeing active ID",s,"ROOT_DISAGREES");test("disagreeing ID no tree",x.window.rootCalls==0);
  final var altRoot=screen(7);x=screen(7);s=ui(x,false);x.window.root=altRoot.root;
  denied("disagreeing root identity same ID",s,"ROOT_DISAGREES");
  x=screen(7);s=ui(x,true);x.window.display=1;
  denied("secondary display",s,"WINDOW");test("no secondary root",x.window.rootCalls==0);
  x=screen(7);s=ui(x,true);x.window.type=AccessibilityWindowInfo.TYPE_SYSTEM;
  denied("system window",s,"WINDOW_FOCUS");test("no system root",x.window.rootCalls==0);
  final var split=screen(7);s=ui(split,true);s.windows=i->List.of(split.window,alt.window);
  denied("multiple active/focused",s,"WINDOW_FOCUS");test("neither competing root read",split.window.rootCalls==0&&alt.window.rootCalls==0);
  final var overlay=screen(8);overlay.window.active=false;overlay.window.focused=false;overlay.window.layer=4;
  final var under=screen(7);s=ui(under,true);s.windows=i->List.of(under.window,overlay.window);
  denied("overlapped panel",s,"WINDOW_OCCLUDER");test("overlay checked using geometry only",overlay.window.rootCalls==0&&under.window.rootCalls==0);
  final var dup=screen(7);s=ui(dup,true);s.windows=i->List.of(dup.window,dup.window);
  denied("duplicate ID in window metadata",s,"WINDOW");
  final var cur=screen(7);final var changed=screen(8);s=ui(cur,true);
  s.windows=i->i<7?List.of(cur.window):List.of(changed.window);
  denied("last instant changed dialog",s,"UNSTABLE");
  final var partial=screen(7);s=ui(partial,true);s.windows=i->i==2?List.of():List.of(partial.window);
  denied("window loss after reading",s,"UNSTABLE");
  final var stale=screen(7);final var sameWindowNewRoot=screen(7);s=ui(stale,true);
  s.windows=i->i%2==0?List.of(sameWindowNewRoot.window):List.of(stale.window);
  denied("same ID stale alternate accessibility root",s,"UNSTABLE");
  final var handoff=screen(7);final var system=screen(9);system.root.packageName="org.unrelated.other";
  s=ui(handoff,true);s.active=i->i==7?system.root:null;
  denied("final foreign active cannot use alternate",s,"ROOT_FOREIGN");
  final var slow=screen(7);s=ui(slow,true);s.windows=i->{if(i>=7)SystemClock.ticks=2102;return List.of(slow.window);};
  denied("last read cannot authorize late action",s,"DEADLINE");
  final var stock=nested();s=ui(stock.screen,false);
  s.active=i->{
   if(i>=3){stock.pane.focused=false;stock.track.focused=true;stock.screen.root.focus=stock.track;}
   return stock.screen.root;
  };
  test("stock temporary content focus settles, only then one ordinary D-pad pair",
       run(s,"P06_FORMAT_AC3").equals("P06_FORMAT_NAV_DOWN")&&s.reads>=10&&s.events.size()==2);
  final var held=nested();s=ui(held.screen,false);
  denied("binding pane held never triggers a key",s,"FOCUS_PENDING");
  final var settings=nested();s=ui(settings.screen,false);settings.pane.focused=false;
  settings.other.focused=true;settings.screen.root.focus=settings.other;
  denied("nearby header settings focus is not pending",s,"FOREIGN_FOCUS");
  final var wrongParent=nested();s=ui(wrongParent.screen,false);
  wrongParent.pane.child(node(7,"third-child",100,100,103,120));
  denied("lookalike container with extra row never waits or clicks",s,"FOREIGN_FOCUS");
  final var switched=nested();final var nextPane=nested();s=ui(switched.screen,false);
  s.active=i->{
   if(i>=3){nextPane.pane.focused=false;nextPane.track.focused=true;nextPane.screen.root.focus=nextPane.track;}
   return i<=2?switched.screen.root:nextPane.screen.root;
  };
  s.windows=i->List.of(i<=2?switched.screen.window:nextPane.screen.window);
  denied("new content root cannot finish the old pending handoff",s,"UNSTABLE");
  var z=QualifiedWindow.nested();prep(z,6);
   String input=AudioFormatPanel.READ;String prefix="P06_FORMAT_REJECT_";
   must(probe(z,input,0),"P06_FORMAT_PRIVATE;0;0");
   must(probe(z,"P06_FORMAT_AC3",2),"P06_FORMAT_NAV_DOWN");
   z=QualifiedWindow.nested();prep(z,13);
   must(probe(z,"P06_FORMAT_AC3",0),prefix+"DIALOG_TITLE");
   z=QualifiedWindow.nested();prep(z,7);z.pane().child(QualifiedWindow.node(7,"title",140,40,695,95)).text="Select audio track";
   must(probe(z,"P06_FORMAT_AC3",0),prefix+"DIALOG_DUPLICATE");
   z=QualifiedWindow.nested();prep(z,6);z.pane().child(QualifiedWindow.node(7,"additional",140,40,695,95));
   must(probe(z,"P06_FORMAT_AC3",0),prefix+"DIALOG_LAYOUT");
   z=QualifiedWindow.nested();prep(z,7);z.pane().children.remove(1);
   must(probe(z,"P06_FORMAT_AC3",0),prefix+"DIALOG_LIST");
   z=QualifiedWindow.nested();prep(z,6);z.header().children.get(0).text="Subtitle tracks";
   must(probe(z,"P06_FORMAT_AC3",0),prefix+"DIALOG_TITLE");
   z=QualifiedWindow.nested();prep(z,6);z.pane().parent.parent=z.pane().parent;
   must(probe(z,"P06_FORMAT_AC3",0),prefix+"DIALOG_TITLE");
   checks+=8;
  final var cold=screen(7);s=ui(cold,false);s.windows=i->i<=2?List.of():List.of(cold.window);
  test("cold empty list only read, then exact current unmodified proof",
       run(s,AudioFormatPanel.READ).equals("P06_FORMAT_PRIVATE;0;0")&&s.events.isEmpty()&&s.reads==8);
  final var action=screen(7);s=ui(action,false);s.windows=i->i<=2?List.of():List.of(action.window);
  denied("cold list never retries an action",s,"WINDOW_EMPTY");
  test("no extra read for input",s.reads==1);
  final var gone=screen(7);s=ui(gone,false);s.windows=i->List.of();
  test("cold list read times out after one bounded retry set",
       run(s,AudioFormatPanel.READ).equals("P06_FORMAT_REJECT_WINDOW_EMPTY")&&s.events.isEmpty()&&s.reads==3);
  final var focusLoss=screen(7);s=ui(focusLoss,false);
  focusLoss.window.active=false;
  test("no settling across known unsafe split active and focused",
       run(s,AudioFormatPanel.READ).equals("P06_FORMAT_REJECT_WINDOW_FOCUS")&&s.events.isEmpty()&&s.reads==1);
  final var broken=screen(7);s=ui(broken,false);s.windows=i->i==1?List.of():List.of(broken.window,overlay.window);
  test("unsafe later ownership cannot clear a cold read",
       run(s,AudioFormatPanel.READ).equals("P06_FORMAT_REJECT_WINDOW_OCCLUDER")&&s.events.isEmpty()&&s.reads==2);
  final var recold=screen(7);s=ui(recold,true);s.windows=i->i==2?List.of():List.of(recold.window);
  test("window loss after admission is not retried in read mode",
       run(s,AudioFormatPanel.READ).equals("P06_FORMAT_REJECT_UNSTABLE")&&s.events.isEmpty()&&s.reads==2);
  System.out.printf("P06_WINDOW_QUALIFIED_API30_DOUBLES %d/%d; no screenshot, APK, or Android claim%n",checks,checks);
 }
}"""
}

def check(args):
    p=subprocess.run(args,capture_output=True,text=True,check=False,timeout=45)
    if p.returncode:
        raise SystemExit(f"host Java failed {p.returncode}\n{p.stdout}{p.stderr}")
    print(p.stdout,end="")

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--api-reference",type=Path)
    parser.add_argument("--baseline",type=Path)
    args=parser.parse_args()
    with TemporaryDirectory(prefix="p06-normal-window-") as td:
        d=Path(td)
        for name,content in STUBS.items():
            dest=d/"standins"/name
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_text(content,encoding="utf8")
        java=["java","-m","jdk.compiler/com.sun.tools.javac.Main","-encoding","UTF-8","-source","17","-target","17","-Xlint:-options"]
        m="org.fingmi593.wholeproof."
        if args.baseline:
            check(java+["-d",str(d/"released"),*(str(p) for p in sorted((d/"standins").rglob("*.java"))),str(args.baseline)])
            check(["java","-cp",str(d/"released"),m+"QualifiedWindow","old"])
        check(java+["-d",str(d/"now"),*(str(p) for p in sorted((d/"standins").rglob("*.java"))),str(J/"AudioFormatPanel.java"),str(J/"AudioFormatPanelTest.java")])
        check(["java","-cp",str(d/"now"),m+"QualifiedWindow"])
        check(["java","-cp",str(d/"now"),m+"AudioFormatPanelTest"])
        if args.api_reference:
            check(java+["-cp",str(args.api_reference.resolve()),"-d",str(d/"api-only"),str(J/"AudioFormatPanel.java")])
            print("P06_PUBLIC_ANDROID_FRAMEWORK_API_COMPILE pass; no DEX or SDK package")

if __name__=="__main__":main()
