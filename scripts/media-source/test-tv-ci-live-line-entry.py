"""Project the actual WholeProof DPAD entry method for an offline normal UI contrast."""
from pathlib import Path
import argparse, hashlib, subprocess, tempfile
D=Path(__file__).resolve().parent
P=D/"media-proof-helper"
args=argparse.ArgumentParser()
args.add_argument("--baseline",type=Path,help="optional exact pre-change public helper; no fetch")
path=args.parse_args().baseline
new=(P/"WholeProof.java").read_text()
inputs=[("new",new)]
if path is not None:
    blob=path.read_bytes()
    assert hashlib.sha1(f"blob {len(blob)}\0".encode()+blob).hexdigest()=="681dbcd7442d7869ce6abec5ff971ca10048c63b"
    inputs.insert(0,("old",blob.decode("utf-8")))
method=lambda t:t[t.index('    private boolean liveLineDpad('):t.index('    private record OwnedFullscreen(')]
BODY='''package org.fingmi593.wholeproof;
import java.util.*;
final class Project {
 static final class Thread { static void sleep(int t) {} }
 static final class KeyEvent { static final int KEYCODE_MENU=82, KEYCODE_DPAD_CENTER=23, KEYCODE_DPAD_RIGHT=22, KEYCODE_DPAD_LEFT=21; }
 record AccessibilityNodeInfo(int key){}
 record LineRemoteOwner(int window,AccessibilityNodeInfo root){}
 static LineRemoteOwner lineRemoteOwner(UiAutomation u){throw new AssertionError("legacy path must not enter remote gate");}
 record LineKeyRead(int window,LiveLineNav.Key key,AccessibilityNodeInfo target,AccessibilityNodeInfo focus,AccessibilityNodeInfo expected){
    AccessibilityNodeInfo root(){throw new AssertionError("legacy path must not query remote root");}
 }
 record Screen(String root,int id){}
 record LineRead(LiveLineFacts.State state){}
 static final class SystemClock {static long elapsedRealtime(){return 10;}static long uptimeMillis(){return 10;}}
 static final AccessibilityNodeInfo LINE=new AccessibilityNodeInfo(1), SIDE=new AccessibilityNodeInfo(2);
 static final class UiAutomation {
   final String scenario; int reads,stripReads; boolean opened,moved;
   final List<Integer> keys=new ArrayList<>();
   UiAutomation(String s){scenario=s;}
 }
 static Screen foreground(UiAutomation u){
   int n=++u.reads;
   return switch(u.scenario){
     case "panel-already-open","read-only","natural-right","exact-recheck-changes","occluded-after-panel","no-focus" ->
       new Screen("PANEL",u.scenario.equals("occluded-after-panel")&&n>=2?-1:43);
     case "stable-closed","normal-menu-right" -> new Screen(u.opened?"PANEL":"CLEAR",43);
     case "closed-flicker" -> new Screen(n%2==0?"COVER":"CLEAR",43);
     case "other-alias" -> new Screen("WRONG",43);
     case "wrong-owner" -> new Screen("PANEL",n<2?43:48);
     default -> throw new AssertionError(u.scenario);
   };
 }
 static LineRead readLine(String t,int w,String label){
   return new LineRead(w<0?LiveLineFacts.State.WRONG_WINDOW:t.equals("PANEL")?
       LiveLineFacts.State.READY:t.equals("WRONG")?LiveLineFacts.State.ALIAS_MISMATCH:LiveLineFacts.State.PANEL_UNWITNESSED);
 }
 static boolean liveExitClear(String t,int w){return w>=0&&t.equals("CLEAR");}
 static LineKeyRead lineKeyRead(UiAutomation u,String expected,boolean select){
   if(u.scenario.equals("no-focus")||u.scenario.equals("exact-recheck-changes")&&++u.stripReads==3)return null;
   boolean right=select&&!u.moved&&(u.scenario.equals("natural-right")||u.scenario.equals("normal-menu-right"));
   return new LineKeyRead(43,right?LiveLineNav.Key.RIGHT:LiveLineNav.Key.CENTER,LINE,right?SIDE:LINE,LINE);
 }
 static boolean injectDecoderKey(UiAutomation u,int k){
   u.keys.add(k); if(k==82){if(u.opened)throw new AssertionError("menu toggled twice");u.opened=true;}
   if(k==22)u.moved=true;
   return true;
 }
 String result;
 void mark(String s){result=s;}
 static void expect(String scene,boolean select,boolean ok,List<Integer> keys,String result){
   var p=new Project();var tv=new UiAutomation(scene);
   try{
     if(p.liveLineDpad(tv,select)!=ok||!tv.keys.equals(keys)||!result.equals(p.result))
       throw new AssertionError(scene+": got "+p.result+" "+tv.keys+" wanted: "+result+" "+keys);
   }catch(InterruptedException x){throw new AssertionError(x);}
 }
 static void consecutive(){
   var e=new LiveLineNav.Entry();
   if(e.next(43,false,true)!=LiveLineNav.Entry.Step.WAIT||e.next(43,false,false)!=LiveLineNav.Entry.Step.WAIT||
     e.next(43,false,true)!=LiveLineNav.Entry.Step.WAIT||e.next(43,false,true)!=LiveLineNav.Entry.Step.MENU||
     e.next(43,false,true)!=LiveLineNav.Entry.Step.WAIT||e.next(43,true,false)!=LiveLineNav.Entry.Step.PANEL||
     e.next(43,false,true)!=LiveLineNav.Entry.Step.WAIT)throw new AssertionError("clear consecutive or exactly one Menu");
 }
 public static void main(String[] args){
   if(args[0].equals("old")){
      expect("panel-already-open",true,false,List.of(),"LIVE_LINE_SURFACE_NOT_WITNESSED");
      expect("read-only",false,false,List.of(),"LIVE_LINE_SURFACE_NOT_WITNESSED");
      System.out.println("L04 baseline projection: an exact already-open owned controls panel is missed for the full helper wait (2/2)");
      return;
   }
   expect("panel-already-open",true,true,List.of(23),"LIVE_LINE_PRIVATE;10");
   expect("read-only",false,true,List.of(),"LIVE_LINE_ALTERNATE_LABEL");
   expect("stable-closed",true,true,List.of(82,23),"LIVE_LINE_PRIVATE;10");
   expect("normal-menu-right",true,true,List.of(82,22,23),"LIVE_LINE_PRIVATE;10");
   expect("natural-right",true,true,List.of(22,23),"LIVE_LINE_PRIVATE;10");
   expect("closed-flicker",true,false,List.of(),"LIVE_LINE_SURFACE_NOT_WITNESSED");
   expect("other-alias",true,false,List.of(),"LIVE_LINE_ALIAS_MISMATCH");
   expect("no-focus",true,false,List.of(),"LIVE_LINE_DPAD_FOCUS_UNWITNESSED");
   expect("wrong-owner",true,false,List.of(),"LIVE_LINE_WRONG_WINDOW");
   expect("occluded-after-panel",true,false,List.of(),"LIVE_LINE_WRONG_WINDOW");
   expect("exact-recheck-changes",true,false,List.of(),"LIVE_LINE_SNAPSHOT_UNSTABLE");
   consecutive();
   try{
      var p=new Project();var closed=new UiAutomation("stable-closed");
      if(p.liveLineDpad(closed,true,false)||!closed.keys.isEmpty())throw new AssertionError("open-only must never send Menu");
      var visible=new UiAutomation("natural-right");
      if(!p.liveLineDpad(visible,true,false)||!visible.keys.equals(List.of(22,23)))throw new AssertionError("open-only absolute live target");
      var read=new UiAutomation("read-only");
      if(!p.liveLineDpad(read,false,false)||!read.keys.isEmpty())throw new AssertionError("read-only must never send remote");
   }catch(InterruptedException x){throw new AssertionError(x);}
   System.out.println("L04 normal independent visible/hidden and stale-owner projections 15/15; fake Android surface, NOT Android");
 }
'''
for label,scenario in inputs:
    with tempfile.TemporaryDirectory() as out:
        file=Path(out)/'Project.java'
        file.write_text(BODY+method(scenario)+'}\n')
        subprocess.run(['java','-m','jdk.compiler/com.sun.tools.javac.Main','-d',out,
                         P/'LiveLineNav.java',P/'LiveLineFacts.java',file],check=True,timeout=20)
        subprocess.run(['java','-cp',out,'org.fingmi593.wholeproof.Project',label],check=True,timeout=20)
