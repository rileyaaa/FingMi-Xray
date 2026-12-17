"""Run the real WholeProof.onStart against deterministic Android API stand-ins."""
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "media-proof-helper"
STUBS = {
    "android/accessibilityservice/AccessibilityServiceInfo.java": """
        package android.accessibilityservice;
        public class AccessibilityServiceInfo {public int flags;
          public static final int FLAG_REPORT_VIEW_IDS=1, FLAG_INCLUDE_NOT_IMPORTANT_VIEWS=2,
            FLAG_RETRIEVE_INTERACTIVE_WINDOWS=4;}
    """,
    "android/app/Activity.java": """
        package android.app; public class Activity {public static final int RESULT_OK=-1,RESULT_CANCELED=0;}
    """,
    "android/app/Instrumentation.java": """
        package android.app;
        import android.os.Bundle; import java.util.*;
        public class Instrumentation {
          public UiAutomation automation; public int result=99; public String signal;
          public List<String> probes=new ArrayList<>();
          public void onCreate(Bundle b){} public void start(){onStart();} public void onStart(){}
          public UiAutomation getUiAutomation(){return automation;}
          public void sendStatus(int code,Bundle b){if(code!=1||result!=99)throw new AssertionError();probes.add(b.getString("probe"));}
          public void finish(int r,Bundle b){if(result!=99)throw new AssertionError();result=r;signal=b.getString("signal");}
        }
    """,
    "android/app/UiAutomation.java": """
        package android.app;
        import android.accessibilityservice.AccessibilityServiceInfo;
        import android.view.KeyEvent;
        import android.view.accessibility.*;
        import java.util.*;
        public class UiAutomation {
          public record Frame(AccessibilityNodeInfo root,List<AccessibilityWindowInfo> windows){}
          public List<KeyEvent> keys=new ArrayList<>(); public int reads, flags; public boolean decline,unavailable;
          public Frame[] frames; Frame frame;
          public AccessibilityServiceInfo getServiceInfo(){return new AccessibilityServiceInfo();}
          public void setServiceInfo(AccessibilityServiceInfo s){if(unavailable)throw new IllegalStateException();flags=s.flags;}
          public AccessibilityNodeInfo getRootInActiveWindow(){if(flags!=7)throw new AssertionError();
            frame=frames[Math.min(reads++,frames.length-1)];return frame.root();}
          public List<AccessibilityWindowInfo> getWindows(){return frame.windows();}
          public android.graphics.Bitmap takeScreenshot(){throw new AssertionError("unscoped screenshot in close");}
          public boolean injectInputEvent(KeyEvent key,boolean sync){if(!sync)throw new AssertionError();keys.add(key);return !(decline&&keys.size()==1);}
        }
    """,
    "android/graphics/Bitmap.java": """
        package android.graphics; public class Bitmap{
          public enum Config{HARDWARE,ARGB_8888;}
          public Config getConfig(){return Config.ARGB_8888;} public Bitmap copy(Config c,boolean mutable){return null;}
          public int getWidth(){return 1920;} public int getHeight(){return 1080;}
          public int getPixel(int x,int y){return 0;} public void recycle(){}}
    """,
    "android/graphics/Rect.java": """
        package android.graphics;
        public class Rect {public int w,h; public int left,top,right,bottom; public boolean isEmpty(){return w<=0||h<=0;}
          public int width(){return w;} public int height(){return h;} public int centerX(){return w/2;}}
    """,
    "android/os/Build.java": """
        package android.os; public class Build {public static class VERSION {public static final int SDK_INT=30;}}
    """,
    "android/os/Bundle.java": """
        package android.os; public class Bundle extends java.util.HashMap<String,String>{
          public String getString(String k){return get(k);} public void putString(String k,String v){put(k,v);}}
    """,
    "android/os/SystemClock.java": """
        package android.os; public class SystemClock {public static long uptimeMillis(){return 1234;}}
    """,
    "android/view/InputDevice.java": """
        package android.view; public class InputDevice {public static final int SOURCE_DPAD=0x201,SOURCE_KEYBOARD=0x101;}
    """,
    "android/view/KeyEvent.java": """
        package android.view; public class KeyEvent {
          public static final int ACTION_DOWN=0,ACTION_UP=1,KEYCODE_BACK=4,KEYCODE_MENU=82,KEYCODE_TAB=61;
          public final long down,time; public final int action,code,source;
          public KeyEvent(long d,long t,int a,int c,int repeat,int meta,int device,int scan,int flags,int s)
            {down=d;time=t;action=a;code=c;source=s;}
          public static KeyEvent changeAction(KeyEvent k,int a){return new KeyEvent(k.down,k.time,a,k.code,0,0,-1,0,0,k.source);}
        }
    """,
    "android/view/accessibility/AccessibilityNodeInfo.java": """
        package android.view.accessibility;
        import java.util.*; import android.graphics.Rect;
        public class AccessibilityNodeInfo {
          public static final int FOCUS_INPUT=1,ACTION_CLICK=16,ACTION_SCROLL_FORWARD=4096,ACTION_SCROLL_BACKWARD=8192;
          public static class AccessibilityAction {public static final AccessibilityAction ACTION_SCROLL_RIGHT=new AccessibilityAction(),
            ACTION_SCROLL_LEFT=new AccessibilityAction();public int getId(){return 0;}}
          public final int window;
          public String id,text,pkg="com.fongmi.android.tv"; public int w=1920,h=1080;
          public boolean clickable, visible=true, focused; public AccessibilityNodeInfo focus;
          AccessibilityNodeInfo parent; List<AccessibilityNodeInfo> children=new ArrayList<>();
          public AccessibilityNodeInfo(int window,String id){this.window=window;this.id=id;}
          public AccessibilityNodeInfo add(String key){var c=new AccessibilityNodeInfo(window,key);c.parent=this;children.add(c);return c;}
          public CharSequence getPackageName(){return pkg;} public int getWindowId(){return window;}
          public boolean isVisibleToUser(){return visible;} public boolean isClickable(){return clickable;}
          public CharSequence getText(){return text;} public boolean isEnabled(){return true;}
          public boolean isFocused(){return focused;} public AccessibilityNodeInfo findFocus(int kind){return focus;}
          public boolean refresh(){return visible;} public boolean isSelected(){return false;}
          public AccessibilityNodeInfo getParent(){return parent;}
          public List<AccessibilityAction> getActionList(){return List.of();}
          public boolean performAction(int a){throw new AssertionError("unowned or repeated click");}
          public void getBoundsInScreen(Rect r){r.w=w;r.h=h;}
          public List<AccessibilityNodeInfo> findAccessibilityNodeInfosByViewId(String k){
            List<AccessibilityNodeInfo> out=new ArrayList<>();if(k.equals(pkg+":id/"+id))out.add(this);
            for(var c:children)out.addAll(c.findAccessibilityNodeInfosByViewId(k));return out;}
        }
    """,
    "android/view/accessibility/AccessibilityWindowInfo.java": """
        package android.view.accessibility;
        public record AccessibilityWindowInfo(AccessibilityNodeInfo root,int layer,boolean engaged,int type){
          public static final int TYPE_APPLICATION=1;
          public AccessibilityNodeInfo getRoot(){return root;} public int getId(){return root.getWindowId();}
          public boolean isFocused(){return engaged;} public boolean isActive(){return engaged;}
          public int getLayer(){return layer;} public int getType(){return type;}
        }
    """,
    "org/fingmi593/wholeproof/CloseCases.java": """
        package org.fingmi593.wholeproof;
        import android.app.UiAutomation; import android.app.UiAutomation.Frame; import android.os.Bundle;
        import android.view.*; import android.view.accessibility.*; import java.util.*;
        final class CloseCases {
          static final String A="ACLOSE",T="TCLOSE",OK="TRACK_CLOSE_WITNESSED",P="TRACK_CLOSE_";
          static final String AUDIO="Select audio track",TEXT="Select subtitle track";
          static AccessibilityNodeInfo dialog(int id,String label){var r=new AccessibilityNodeInfo(id,"root");
            r.add("title").text=label;var row=r.add("recycler").add("row");row.clickable=true;
            row.add("text").text="English, stereo";return r;}
          static AccessibilityNodeInfo full(int id){var r=new AccessibilityNodeInfo(id,"root");r.add("video");return r;}
          static Frame view(AccessibilityNodeInfo root){return new Frame(root,List.of(new AccessibilityWindowInfo(root,1,true,1)));}
          static Frame oldBehind(AccessibilityNodeInfo root,AccessibilityNodeInfo old){return new Frame(root,List.of(
            new AccessibilityWindowInfo(root,1,true,1),new AccessibilityWindowInfo(old,2,false,1)));}
          static int cases;
          static void witness(String name,String mode,String outcome,int sends,int samples,boolean decline,Frame... frames){
            var p=new WholeProof();var ui=new UiAutomation();ui.frames=frames;ui.decline=decline;
            ui.unavailable=name.equals("CONNECTION_EXCEPTION");p.automation=ui;
            var arg=new Bundle();arg.putString("mode",mode);p.onCreate(arg);
            boolean pass=outcome.equals(OK);int code=pass?-1:0;
            if(p.result!=code||!Objects.equals(p.signal,pass?"WITNESSED":"NO_MATCH")||
              !p.probes.equals(List.of(outcome))||ui.reads!=samples||ui.keys.size()!=sends)
              throw new AssertionError(name+" "+p.result+" "+p.probes+" "+ui.reads+" "+ui.keys.size());
            if(sends==2){var d=ui.keys.get(0);var u=ui.keys.get(1);
              if(d.action!=0||u.action!=1||d.code!=KeyEvent.KEYCODE_BACK||d.code!=u.code||d.source!=InputDevice.SOURCE_DPAD||
                 d.down!=u.down||d.time!=u.time)throw new AssertionError(name+" malformed BACK pair");}
            System.out.println("PASS "+name+" "+outcome+" snapshots="+samples+" keyevents="+sends);cases++;
          }
          static void navigation(String name,String outcome,int sends,boolean decline,Frame... frames){
            var p=new WholeProof();var ui=new UiAutomation();ui.frames=frames;ui.decline=decline;p.automation=ui;
            var arg=new Bundle();arg.putString("mode","LNAV");p.onCreate(arg);
            boolean pass=outcome.equals("LIVE_NAV_READY");
            if(p.result!=(pass?-1:0)||!p.probes.equals(List.of(outcome))||ui.keys.size()!=sends)
              throw new AssertionError(name+" "+p.result+" "+p.probes+" "+ui.keys.size());
            if(sends==2){var d=ui.keys.get(0);var u=ui.keys.get(1);
              if(d.action!=0||u.action!=1||d.code!=KeyEvent.KEYCODE_TAB||d.code!=u.code||d.source!=InputDevice.SOURCE_KEYBOARD||
                 d.down!=u.down||d.time!=u.time)throw new AssertionError(name+" malformed TAB pair");}
            System.out.println("PASS "+name+" "+outcome+" keyevents="+sends);
          }
          public static void main(String[] args){
            var audio=dialog(10,AUDIO);var text=dialog(11,TEXT);var full=full(1);var lost=new Frame(null,List.of());
            var a=view(audio);var b=view(text);var f=view(full);var otherFull=view(full(2));
            var partial=full(3);partial.findAccessibilityNodeInfosByViewId("com.fongmi.android.tv:id/video").get(0).h=333;
            var foreign=full(4);foreign.pkg="synthetic.foreign";var ext=view(foreign);
            var sameIdNewList=view(dialog(10,AUDIO));
            witness("AUDIO_STARTUP_AND_ANIMATION",A,OK,2,8,false,lost,f,a,a,a,oldBehind(full,audio),f,f);
            witness("TEXT_TRANSITION_NO_ACTIVE_WINDOW",T,OK,2,5,false,b,b,lost,f,f);
            witness("WRONG_TRACK_SURFACE",T,P+"WRONG_SURFACE",0,1,false,a);
            witness("REPLACED_WINDOW",A,P+"CHANGED",0,2,false,a,view(dialog(12,AUDIO)));
            witness("REPLACED_LIST_SAME_WINDOW",A,P+"CHANGED",0,2,false,a,sameIdNewList);
            witness("FOREGROUND_MISMATCH",A,P+"CHANGED",0,2,false,a,ext);
            witness("FOREIGN_WINDOW",A,P+"NOT_READY",0,8,false,ext);
            witness("NO_MODAL_ON_START",A,P+"NOT_READY",0,8,false,f);
            witness("KEY_ACK_WITHOUT_DISMISSAL",A,P+"UNCONFIRMED",2,16,false,a);
            witness("FULL_BUT_OLD_DIALOG_STILL_LISTED",A,P+"UNCONFIRMED",2,16,false,a,a,oldBehind(full,audio));
            witness("FULL_BUT_AFTER_FAKE_ONE_FRAME",A,P+"UNCONFIRMED",2,16,false,a,a,f,view(partial));
            witness("DIFFERENT_UNSTABLE_RESUMED_WINDOWS",A,OK,2,6,false,a,a,f,otherFull,f,f);
            witness("KEY_DOWN_REFUSED_ONE_PAIR",A,P+"KEY_REFUSED",2,2,true,a);
            witness("CONNECTION_EXCEPTION",A,P+"UNAVAILABLE",0,0,false,lost);
            System.out.println("ACTUAL_WHOLEPROOF_CLOSE_LIFECYCLE "+cases+"/"+cases+"; Android stubs only");
            var ready=full(1);ready.focus=ready.add("input-focus");ready.focus.focused=true;
            var modal=full(1);modal.add("control");
            var duplicates=full(1);duplicates.add("recycler");duplicates.add("recycler");
            var nextFocus=full(1);nextFocus.focus=nextFocus.add("another-focus");nextFocus.focus.focused=true;
            var wrongFocus=full(1);wrongFocus.focus=wrongFocus.add("focus");wrongFocus.focus.pkg="foreign";wrongFocus.focus.focused=true;
            navigation("LIVE_NAV_READY","LIVE_NAV_READY",2,false,f,f,view(ready),view(ready));
            navigation("LIVE_NAV_DELAYED_ROOT","LIVE_NAV_READY",2,false,lost,lost,f,f,view(ready),view(ready));
            navigation("LIVE_NAV_PANEL_BLOCKED","LIVE_NAV_NOT_READY",0,false,view(modal));
            navigation("LIVE_NAV_FOREIGN","LIVE_NAV_NOT_READY",0,false,ext);
            navigation("LIVE_NAV_WINDOW_CHANGED","LIVE_NAV_CHANGED",0,false,f,otherFull);
            navigation("LIVE_NAV_ACK_ONLY","LIVE_NAV_NOT_READY",2,false,f);
            navigation("LIVE_NAV_PANEL_AFTER_KEY","LIVE_NAV_PANEL_CHANGED",2,false,f,f,view(modal));
            navigation("LIVE_NAV_LOST_AFTER_KEY","LIVE_NAV_CHANGED",2,false,f,f,lost);
            navigation("LIVE_NAV_KEY_REFUSED","LIVE_NAV_KEY_REFUSED",2,true,f);
            navigation("LIVE_NAV_FOREIGN_FOCUS","LIVE_NAV_NOT_READY",2,false,f,f,view(wrongFocus));
            navigation("LIVE_NAV_DUPLICATE_PANEL_BLOCKED","LIVE_NAV_NOT_READY",0,false,view(duplicates));
            navigation("LIVE_NAV_DUPLICATE_PANEL_AFTER_KEY","LIVE_NAV_PANEL_CHANGED",2,false,f,f,view(duplicates));
            navigation("LIVE_NAV_FOCUS_CHANGES_BEFORE_STABLE","LIVE_NAV_PANEL_CHANGED",2,false,f,f,view(ready),view(nextFocus),view(modal));
            navigation("LIVE_NAV_FOCUS_REACQUIRES_AND_STABILIZES","LIVE_NAV_READY",2,false,f,f,view(ready),view(nextFocus),view(nextFocus));
            System.out.println("ACTUAL_WHOLEPROOF_LIVE_NAVIGATION 14/14; Android stubs only");

          }
        }
    """,
}

with tempfile.TemporaryDirectory(prefix="tv-track-close-") as tmp:
    dst = Path(tmp)
    for relative, source in STUBS.items():
        p = dst / relative
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(source, encoding="utf-8")
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-encoding", "UTF-8", "-d", tmp,
                    *map(str, dst.rglob("*.java")),
                    *map(str, (SOURCE / n for n in ("WholeProof.java", "ChipStrip.java", "ForegroundWindow.java", "CuePixels.java")))],
                   check=True, timeout=30)
    subprocess.run(["java", "-cp", tmp, "org.fingmi593.wholeproof.CloseCases"], check=True, timeout=52)
