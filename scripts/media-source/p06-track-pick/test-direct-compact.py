"""Exact current AudioFormatPanel, qualified platform APIs only; no Android or input."""
import runpy
from pathlib import Path
import tempfile,subprocess

D=Path(__file__).resolve().parent
S=runpy.run_path(str(D/"test-window-qualified.py"))["STUBS"]
TEST="""package org.fingmi593.wholeproof;
import android.app.*;import android.graphics.Rect;import android.os.SystemClock;
import android.view.accessibility.*;import java.util.*;
public class DirectCompact {
 static final String PREFIX="P06_COMPACT_READ_";
 record Case(AccessibilityWindowInfo w,AccessibilityNodeInfo root,AccessibilityNodeInfo pane,
             AccessibilityNodeInfo video,AccessibilityNodeInfo title){}
 static int count;
 static AccessibilityNodeInfo node(int win,String id,int x,int y,int a,int b){
   return new AccessibilityNodeInfo(win,id,new Rect(x,y,a,b));}
 static Case fix(int win,boolean full){
   var root=node(win,"decor",0,0,1280,640);
   var pane=root.child(node(win,"progressLayout",0,0,1280,640));
   var video=pane.child(node(win,"video",24,24,full?1280:824,full?640:474));
   var title=pane.child(node(win,"name",854,30,1024,90));
   title.text="Atlas593";video.focusable=video.focused=video.clickable=true;
   root.focus=video;
   video.child(node(win,"player",26,26,822,472));
   var w=new AccessibilityWindowInfo(win,root);w.bounds=new Rect(0,0,1280,640);
   return new Case(w,root,pane,video,title);
 }
 static UiAutomation ui(Case x){
   SystemClock.ticks=1;var u=new UiAutomation();
   u.active=i->x.root();u.windows=i->List.of(x.w());return u;
 }
 static void got(UiAutomation u,String reason){
   var s=AudioFormatPanel.compactReadOnly(u);
   if(!s.equals(PREFIX+reason)||!u.events.isEmpty())throw new AssertionError(s+" != "+reason);
   count++;
 }
 public static void main(String[] argv){
   var g=fix(7,false);got(ui(g),"FOCUSED");
   var wide=fix(7,true);got(ui(wide),"GEOMETRY");
   var absent=fix(7,false);absent.root().focus=null;got(ui(absent),"NO_INPUT_FOCUS");
   var title=fix(7,false);title.title().text="Another synthetic";got(ui(title),"TITLE");
   var clicked=fix(7,false);clicked.video().clickable=false;got(ui(clicked),"FOCUS_DIFFERENT");
   var duplicate=fix(7,false);duplicate.pane().child(node(7,"video",25,25,800,400));got(ui(duplicate),"ROLE_AMBIGUOUS");
   var wrong=fix(7,false);wrong.pane().children.remove(wrong.title());got(ui(wrong),"ROLE_MISSING");
   var notProgress=fix(7,false);notProgress.video().children.clear();got(ui(notProgress),"ROLE_MISSING");
   var track=fix(7,false);track.root().focus=track.title();track.title().focused=true;got(ui(track),"FOCUS_DIFFERENT");
   var mismatch=fix(7,false);var ghost=fix(7,false);mismatch.w().root=ghost.root();
   got(ui(mismatch),"OWNER_ROOT_DISAGREES");
   var occluded=fix(7,false);occluded.video().child(node(7,"control",27,320,700,400));got(ui(occluded),"OBSCURED");
   var pending=fix(7,false);pending.video().child(node(7,"progress",27,320,700,400));got(ui(pending),"OBSCURED");
   var foreign=fix(7,false);foreign.root().packageName="testing.foreign.synthetic";
   got(ui(foreign),"OWNER_ROOT_FOREIGN");
   var another=fix(9,false);another.w().display=1;got(ui(another),"OWNER_WINDOW");
   var changed=fix(7,false);var later=fix(7,false);var u=ui(changed);u.active=i->i<=2?changed.root():later.root();
   u.windows=i->List.of(i<=2?changed.w():later.w());got(u,"CHANGED");
   var expiry=fix(7,false);u=ui(expiry);u.active=i->{if(i==2)SystemClock.ticks=1650;return expiry.root();};
   got(u,"DEADLINE");
   System.out.printf("P06_COMPACT_PUBLIC_API_READ_ONLY %d/16; exact guarded app window; zero keys, XML or captures%n",count);
 }
}
"""
with tempfile.TemporaryDirectory(prefix="p06-compact-android-interface-doubles-") as tmp:
    root=Path(tmp)
    dst=root/"sources"
    for k,v in S.items():
        if not k.startswith("android/"):continue
        p=dst/k;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(v)
    g=dst/"org/fingmi593/wholeproof";g.mkdir(parents=True)
    make=runpy.run_path(str(D/"project_audio.py"))["scoped_panel"]
    original=(D/"java/AudioFormatPanel.java").read_bytes()
    assert make(original,False,Path.read_bytes)==original
    (g/"AudioFormatPanel.java").write_bytes(make(original,True,Path.read_bytes))
    (g/"DirectCompact.java").write_text(TEST)
    command=["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17","-Xlint:-options",
             "-d",str(root/"classes"),*map(str,sorted(dst.rglob("*.java")))]
    p=subprocess.run(command,timeout=15,check=False,capture_output=True,text=True)
    if p.returncode!=0:raise SystemExit(p.stderr)
    subprocess.run(["java","-cp",str(root/"classes"),"org.fingmi593.wholeproof.DirectCompact"],timeout=8,check=True)
