"""Run the real WholeProof.onStart against deterministic Android API stand-ins."""
from pathlib import Path
import sys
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
        import android.graphics.Bitmap;
        import android.view.KeyEvent;
        import android.view.accessibility.*;
        import java.util.*;
        public class UiAutomation {
          public record Frame(AccessibilityNodeInfo root,List<AccessibilityWindowInfo> windows,Runnable before){
            public Frame(AccessibilityNodeInfo root,List<AccessibilityWindowInfo> windows){this(root,windows,null);}
          }
          public List<KeyEvent> keys=new ArrayList<>(); public int reads, flags, screenshotAttempts; public boolean decline,unavailable;
          public Frame[] frames; Frame frame;
          public java.util.function.Supplier<Bitmap> screen; public Runnable afterFirstShot;
          public java.util.List<Bitmap> shots=new ArrayList<>();
          public AccessibilityServiceInfo getServiceInfo(){return new AccessibilityServiceInfo();}
          public void setServiceInfo(AccessibilityServiceInfo s){if(unavailable)throw new IllegalStateException();flags=s.flags;}
          public AccessibilityNodeInfo getRootInActiveWindow(){if(flags!=7)throw new AssertionError();
            frame=frames[Math.min(reads++,frames.length-1)];if(frame.before()!=null)frame.before().run();return frame.root();}
          public List<AccessibilityWindowInfo> getWindows(){return frame.windows();}
          public Bitmap takeScreenshot(){
            screenshotAttempts++;
            if(screen==null)throw new AssertionError("unscoped screenshot");
            var image=screen.get();shots.add(image);
            if(shots.size()==1&&afterFirstShot!=null)afterFirstShot.run();
            return image; }
          public boolean injectInputEvent(KeyEvent key,boolean sync){if(!sync)throw new AssertionError();keys.add(key);return !(decline&&keys.size()==1);}
        }
    """,
    "android/graphics/Bitmap.java": """
        package android.graphics; public class Bitmap{
          public enum Config{HARDWARE,ARGB_8888;}
          public final java.awt.image.BufferedImage data; public final Config config;
          public Bitmap derived; public int reads,recycles;
          public Bitmap(java.awt.image.BufferedImage d, Config c){data=d;config=c;}
          public Config getConfig(){return config;}
          public Bitmap copy(Config c,boolean mutable){
            if(recycles>0||derived!=null||c!=Config.ARGB_8888||mutable)throw new AssertionError("scope of pixel copy");
            return derived=new Bitmap(data,c);
          }
          public int getWidth(){return data.getWidth();} public int getHeight(){return data.getHeight();}
          public int getPixel(int x,int y){
            if(recycles>0||config==Config.HARDWARE)throw new AssertionError("bitmap pixel access");
            reads++;return data.getRGB(x,y);
          }
          public void recycle(){if(++recycles!=1)throw new AssertionError("repeated bitmap recycle");}
        }
    """,
    "android/graphics/Rect.java": """
        package android.graphics;
        public class Rect {public int left,top,right,bottom; public boolean isEmpty(){return width()<=0||height()<=0;}
          public int width(){return right-left;} public int height(){return bottom-top;}
          public int centerX(){return left+width()/2;}
          public boolean contains(Rect r){return !isEmpty()&&left<=r.left&&top<=r.top&&right>=r.right&&bottom>=r.bottom;}
          public static boolean intersects(Rect a,Rect b){return a.left<b.right&&b.left<a.right&&a.top<b.bottom&&b.top<a.bottom;}
          public boolean equals(Object o){return o instanceof Rect r&&r.left==left&&r.top==top&&r.right==right&&r.bottom==bottom;}
        }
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
          public static final int ACTION_DOWN=0,ACTION_UP=1,KEYCODE_BACK=4,KEYCODE_MENU=82,KEYCODE_TAB=61,KEYCODE_DPAD_CENTER=23,KEYCODE_DPAD_LEFT=21,KEYCODE_DPAD_RIGHT=22;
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
          public String id,text,pkg="com.fongmi.android.tv"; public int w=1920,h=1080,x,y;
          public boolean clickable, visible=true, focused, selected, enabled=true; public AccessibilityNodeInfo focus;
          AccessibilityNodeInfo parent; public final List<AccessibilityNodeInfo> children=new ArrayList<>();
          public AccessibilityNodeInfo(int window,String id){this.window=window;this.id=id;}
          public AccessibilityNodeInfo add(String key){var c=new AccessibilityNodeInfo(window,key);c.parent=this;children.add(c);return c;}
          public CharSequence getPackageName(){return pkg;} public int getWindowId(){return window;}
          public boolean isVisibleToUser(){return visible;} public boolean isClickable(){return clickable;}
          public CharSequence getText(){return text;} public String getViewIdResourceName(){return pkg+":id/"+id;}
          public boolean isEnabled(){return enabled;}
          public boolean isFocused(){return focused;} public AccessibilityNodeInfo findFocus(int kind){return focus;}
          public boolean refresh(){return visible;} public boolean isSelected(){return selected;}
          public AccessibilityNodeInfo getParent(){return parent;}
          public List<AccessibilityAction> getActionList(){return List.of();}
          public boolean performAction(int a){throw new AssertionError("unowned or repeated click");}
          public void getBoundsInScreen(Rect r){r.left=x;r.top=y;r.right=x+w;r.bottom=y+h;}
          public List<AccessibilityNodeInfo> findAccessibilityNodeInfosByViewId(String k){
            List<AccessibilityNodeInfo> out=new ArrayList<>();if(k.equals(pkg+":id/"+id))out.add(this);
            for(var c:children)out.addAll(c.findAccessibilityNodeInfosByViewId(k));return out;}
        }
    """,
    "android/view/accessibility/AccessibilityWindowInfo.java": """
        package android.view.accessibility;
        public record AccessibilityWindowInfo(AccessibilityNodeInfo root,int layer,boolean focused,boolean active,int type){
          public AccessibilityWindowInfo(AccessibilityNodeInfo r,int layer,boolean both,int type){this(r,layer,both,both,type);}
          public static final int TYPE_APPLICATION=1;
          public AccessibilityNodeInfo getRoot(){return root;} public int getId(){return root.getWindowId();}
          public boolean isFocused(){return focused;} public boolean isActive(){return active;}
          public int getLayer(){return layer;} public int getType(){return type;}
          public void getBoundsInScreen(android.graphics.Rect r){root.getBoundsInScreen(r);}
        }
    """,
    "org/fingmi593/wholeproof/EngineCases.java": """
        package org.fingmi593.wholeproof;
        import android.app.UiAutomation;import android.app.UiAutomation.Frame;
        import android.view.KeyEvent;
        import android.view.accessibility.*;
        import java.util.*;
        final class EngineCases {
            static int checks;
            static EngineRemote.Read full=new EngineRemote.Read(EngineRemote.Surface.FULL,1,"full",List.of(),"","");
            static EngineRemote.Read strip(String focus,String running){return new EngineRemote.Read(
                EngineRemote.Surface.STRIP,1,"strip",List.of("next","prev","player"),focus,running);}
            static EngineRemote.Read picker(String focus,String running,int window){return new EngineRemote.Read(
                EngineRemote.Surface.PICKER,window,"modal",List.of(),focus,running);}
            static class Fake implements EngineRemote.Device {
                final List<Integer> keys=new ArrayList<>();
                final String fault; final String from,to;
                EngineRemote.Read ui=full; boolean check;
                Fake(String mode,String fault){
                    this.fault=fault;check=mode.contains("CHECK");to=mode.endsWith("MPV")?"MPV":"EXO";
                    from=check?to:to.equals("MPV")?"EXO":"MPV";
                }
                public EngineRemote.Read read(){return ui;}
                public void delay(){}
                public boolean key(int code){
                    keys.add(code);
                    if(fault.equals("REFUSE"))return false;
                    if(code==82&&ui==full)ui=strip(fault.equals("BAD_FOCUS")?"fingmiXray":"next",fault.equals("BAD_ENGINE")?to:from);
                    else if(code==22&&ui.surface()==EngineRemote.Surface.STRIP)
                        ui=strip(fault.equals("WRONG_STRIP_MOVE")?"player":ui.focus().equals("next")?"prev":"player",from);
                    else if(code==23&&ui.surface()==EngineRemote.Surface.STRIP&&ui.focus().equals("player")){
                        ui=fault.equals("NO_MPV")?new EngineRemote.Read(EngineRemote.Surface.PICKER_NO_MPV,2,"modal",List.of(),"EXO","EXO"):
                            picker(fault.equals("WRONG_PICKER_FOCUS")?to:from,from,fault.equals("SAME_WINDOW")?1:2);
                    }else if((code==22||code==21)&&ui.surface()==EngineRemote.Surface.PICKER&&ui.focus().equals(from))
                        ui=picker(fault.equals("WRONG_PICKER_MOVE")?from:to,fault.equals("PREMATURE_SELECTION")?to:from,fault.equals("DIFFERENT_MODAL")?3:2);
                    else if((code==23||code==4)&&ui.surface()==EngineRemote.Surface.PICKER)
                        ui=fault.equals("NO_RETURN")?ui:full;
                    else throw new AssertionError("unexpected key "+code+" "+ui);
                    return true;
                }
            }
            static void trial(String mode,String fault,String expect,Integer... keys)throws Exception{
                var d=new Fake(mode,fault);var result=EngineRemote.run(d,mode);
                if(!result.equals(expect)||!d.keys.equals(List.of(keys)))throw new AssertionError(fault+" "+result+" "+d.keys);
                checks++;
            }
            static AccessibilityNodeInfo node(AccessibilityNodeInfo p,String id,int x,int y,int w,int h,String label){
                var n=p.add(id);n.x=x;n.y=y;n.w=w;n.h=h;n.text=label;return n;
            }
            static Frame frame(AccessibilityNodeInfo root){return new Frame(root,List.of(new AccessibilityWindowInfo(root,1,true,1)));}
            static void snapshot(Frame f,EngineRemote.Surface surface,String selected,String focus){
                var u=new UiAutomation();u.flags=7;u.frames=new Frame[]{f};
                var read=EngineRemote.screen(u);
                if(surface==null){if(read!=null)throw new AssertionError(read);}
                else if(read==null||read.surface()!=surface||!read.engine().equals(selected)||!read.focus().equals(focus))throw new AssertionError(read);
                checks++;
            }
            public static void main(String[] ignored)throws Exception{
                String a="ENGINE_SWITCH_MPV", b="ENGINE_SWITCH_EXO", c="ENGINE_CHECK_MPV", ok=EngineRemote.WITNESS;
                trial(a,"",ok,82,22,22,23,22,23);
                trial(b,"",ok,82,22,22,23,21,23);
                trial(c,"",ok,82,22,22,23,4);
                trial(a,"REFUSE","ENGINE_MENU_KEY_REFUSED",82);
                trial(a,"BAD_FOCUS","ENGINE_STRIP_FOCUS_REFUSED",82);
                trial(a,"BAD_ENGINE","ENGINE_CURRENT_CHIP_UNWITNESSED",82);
                trial(a,"WRONG_STRIP_MOVE","ENGINE_STRIP_MOVE_UNWITNESSED",82,22);
                trial(a,"WRONG_PICKER_FOCUS","ENGINE_PICKER_UNWITNESSED",82,22,22,23);
                trial(a,"SAME_WINDOW","ENGINE_PICKER_UNWITNESSED",82,22,22,23);
                trial(a,"NO_MPV","ENGINE_MPV_OPTION_UNWITNESSED",82,22,22,23);
                trial(a,"WRONG_PICKER_MOVE","ENGINE_TARGET_FOCUS_UNWITNESSED",82,22,22,23,22);
                trial(a,"PREMATURE_SELECTION","ENGINE_TARGET_FOCUS_UNWITNESSED",82,22,22,23,22);
                trial(a,"DIFFERENT_MODAL","ENGINE_TARGET_FOCUS_UNWITNESSED",82,22,22,23,22);
                trial(c,"NO_RETURN","ENGINE_RETURN_UNWITNESSED",82,22,22,23,4);
                var dialog=new AccessibilityNodeInfo(2,"root");
                node(dialog,"title",10,550,150,70,"Engine");
                var exo=node(dialog,"exo",20,680,100,65,"EXO");exo.selected=true;exo.clickable=true;exo.focused=true;dialog.focus=exo;
                var mpv=node(dialog,"mpv",132,680,100,65,"MPV");mpv.clickable=true;
                snapshot(frame(dialog),EngineRemote.Surface.PICKER,"EXO","EXO");
                mpv.selected=true;snapshot(frame(dialog),null,"","");
                mpv.selected=false;mpv.visible=false;snapshot(frame(dialog),EngineRemote.Surface.PICKER_NO_MPV,"EXO","EXO");
                mpv.visible=true;mpv.x=60;snapshot(frame(dialog),null,"","");
                mpv.x=132;
                var blocker=new AccessibilityNodeInfo(3,"foreign");blocker.w=500;blocker.h=800;blocker.pkg="other.app";
                snapshot(new Frame(dialog,List.of(new AccessibilityWindowInfo(dialog,1,true,1),
                    new AccessibilityWindowInfo(blocker,2,false,1))),null,"","");
                System.out.println("ACTUAL_WHOLEPROOF_ENGINE_REMOTE "+checks+"/"+checks+" exact one-pair synthetic D-pad and owned picker");
            }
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
    "org/fingmi593/wholeproof/CueCases.java": """
        package org.fingmi593.wholeproof;
        import android.app.UiAutomation; import android.app.UiAutomation.Frame; import android.os.Bundle;
        import android.graphics.Bitmap; import android.view.accessibility.*; import java.util.*;
        import java.awt.*; import java.awt.image.BufferedImage;
        final class CueCases {
          static final String NO="TRACK_CUE_NOT_WITNESSED",EMPTY="TRACK_CUE_EMPTY",ON="TRACK_CUE_OVERLAY";
          static int count;
          static Frame scene(int window, int controls){
            var root=new AccessibilityNodeInfo(window,"root");root.w=640;root.h=360;
            var video=root.add("video");video.w=640;video.h=360;
            for(int i=0;i<controls;i++)root.add("control");
            return CloseCases.view(root);
          }
          static BufferedImage image(String pattern){
            var pic=new BufferedImage(640,360,BufferedImage.TYPE_INT_RGB);var g=pic.createGraphics();
            g.setColor(new Color(24,44,87));g.fillRect(0,0,640,360);
            if(!pattern.equals("BAD")){
              g.setColor(new Color(36,153,78));g.fillRect(64,48,96,36);
              g.setColor(new Color(192,77,42));g.fillRect(480,48,96,36);
            }
            if(pattern.equals("OVERLAY")){
              g.setColor(Color.WHITE);g.setFont(new Font(Font.SANS_SERIF,Font.PLAIN,24));g.drawString("Atlas593",267,336);
            }
            g.dispose();return pic;
          }
          static void go(String name,String mode,String want,String pixel,boolean hardware,int shots,int processed,
                         Runnable firstCapture,Frame... frames){
            var p=new WholeProof();var ui=new UiAutomation();ui.frames=frames;ui.afterFirstShot=firstCapture;p.automation=ui;
            ui.screen=()->new Bitmap(image(pixel),hardware?Bitmap.Config.HARDWARE:Bitmap.Config.ARGB_8888);
            var b=new Bundle();b.putString("mode",mode);p.onCreate(b);
            boolean pass=!want.equals(NO);int countProcessed=0;
            for(var screen:ui.shots){
              if(screen.recycles!=1)throw new AssertionError(name+" screenshot escaped");
              var raster=hardware?screen.derived:screen;
              if(raster!=null && raster.reads>0)countProcessed++;
              if(hardware&&raster!=null&&raster.recycles!=1)throw new AssertionError(name+" copy escaped");
            }
            if(p.result!=(pass?-1:0)||!p.probes.equals(java.util.List.of(want))||
               !Objects.equals(p.signal,pass?"WITNESSED":"NO_MATCH")||!ui.keys.isEmpty()||
               ui.shots.size()!=shots||countProcessed!=processed)
              throw new AssertionError(name+" got="+p.probes+" shots="+ui.shots.size()+" pixels="+countProcessed+
                                       " wanted="+want+" shots="+shots+" pixels="+processed);
            count++;System.out.println("PASS "+name+" "+want+" shots="+shots+" processed="+processed);
          }
          public static void main(String[] args){
            var full=scene(1,0);var other=scene(2,0);var replacement=scene(1,0);
            var panel=scene(3,2);var after=scene(4,0);
            var foreign=new AccessibilityNodeInfo(9,"root");foreign.pkg="synthetic.foreign";
            var blocked=new Frame(foreign,java.util.List.of(new AccessibilityWindowInfo(foreign,3,true,1),full.windows().get(0)));
            go("DUPLICATE_CONTROL_PRE","CUEOVERLAY",NO,"OVERLAY",false,0,0,null,panel);
            go("DUPLICATE_CONTROL_POST","CUEOVERLAY",NO,"OVERLAY",false,1,0,
               ()->{after.root().add("control");after.root().add("control");},after);
            go("WINDOW_CHANGED_AFTER_CAPTURE","CUEOVERLAY",NO,"OVERLAY",false,1,0,null,full,blocked,blocked);
            go("WINDOW_CHANGED_BETWEEN_CAPTURE_PAIRS","CUEOVERLAY",NO,"OVERLAY",false,2,2,null,full,full,other,other);
            go("SAME_WINDOW_REPLACED_VIDEO","CUEOVERLAY",NO,"OVERLAY",false,2,2,null,full,full,replacement,replacement);
            go("OWNED_STABLE_EMPTY","CUEEMPTY",EMPTY,"EMPTY",false,2,2,null,full);
            go("OWNED_STABLE_HARDWARE_OVERLAY","CUEOVERLAY",ON,"OVERLAY",true,2,2,null,full);
            go("OWNED_FRAME_WITHOUT_PIN_MARKERS","CUEEMPTY",NO,"BAD",false,10,10,null,full);
            System.out.println("ACTUAL_WHOLEPROOF_CUE_LIFECYCLE "+count+"/"+count+"; Android stand-ins and synthetic rasters");
          }
        }
    """,
    "org/fingmi593/wholeproof/OwnedFullscreenCases.java": """
        package org.fingmi593.wholeproof;
        import android.app.UiAutomation; import android.app.UiAutomation.Frame; import android.os.Bundle;
        import android.view.accessibility.*; import java.util.*;
        final class OwnedFullscreenCases {
          static final String MODE="OWNED_FULLSCREEN", YES=MODE+"_READY", NO=MODE+"_NOT_READY", CHANGE=MODE+"_CHANGED", ERROR=MODE+"_UNAVAILABLE";
          static final String ID=WholeProof.TARGET+":id/";
          static int passed;
          static AccessibilityNodeInfo vod(int id){
            var root=new AccessibilityNodeInfo(id,"root");
            var video=root.add("progressLayout").add("video");
            root.focus=video;video.focused=true;return root;
          }
          static AccessibilityNodeInfo node(AccessibilityNodeInfo root,String id){return root.findAccessibilityNodeInfosByViewId(ID+id).get(0);}
          static Frame app(AccessibilityNodeInfo root){return CloseCases.view(root);}
          static void check(String name,String expected,int reads,boolean unavailable,Frame... frames){
            var p=new WholeProof();var ui=new UiAutomation();ui.frames=frames;ui.unavailable=unavailable;p.automation=ui;
            var b=new Bundle();b.putString("mode",MODE);p.onCreate(b);
            boolean pass=YES.equals(expected);
            if(p.result!=(pass?-1:0)||!Objects.equals(p.signal,pass?"WITNESSED":"NO_MATCH")
               ||!p.probes.equals(List.of(expected))||ui.reads!=reads||!ui.keys.isEmpty()||ui.screenshotAttempts!=0)
              throw new AssertionError(name+" "+p.result+" "+p.probes+" reads="+ui.reads+" keys="+ui.keys.size()+" images="+ui.screenshotAttempts);
            passed++;System.out.println("PASS "+name+" "+expected+" reads="+reads+" keys=0 images=0");
          }
          public static void main(String[] args){
            var root=vod(1);var full=app(root);var other=app(vod(2));
            var lost=new Frame(null,List.of());
            var duplicate=vod(3);duplicate.add("control");duplicate.add("control");
            var hidden=vod(4);hidden.add("control").visible=false;hidden.add("control").visible=false;
            var drawer=vod(5);drawer.add("recycler");
            var pip=vod(6);node(pip,"video").w=400;node(pip,"video").h=225;
            var wrongLayout=new AccessibilityNodeInfo(7,"root");wrongLayout.add("video");
            var foreign=new AccessibilityNodeInfo(8,"root");foreign.pkg="synthetic.foreign";
            var inactive=new Frame(root,List.of(new AccessibilityWindowInfo(root,1,false,true,1)));
            var focusedOnly=new Frame(root,List.of(new AccessibilityWindowInfo(root,1,true,false,1)));
            var overlay=new Frame(root,List.of(new AccessibilityWindowInfo(root,1,true,1),new AccessibilityWindowInfo(foreign,2,false,1)));
            var foreignActive=new Frame(root,List.of(new AccessibilityWindowInfo(root,1,true,1),new AccessibilityWindowInfo(foreign,2,true,1)));
            var fallback=new Frame(null,full.windows());
            var wrongFocus=vod(9);wrongFocus.focus=wrongFocus.add("other");wrongFocus.focus.focused=true;
            var noFocus=vod(10);noFocus.focus=null;
            var disabled=vod(11);node(disabled,"video").enabled=false;
            var resized=vod(12);var initialSize=app(resized);
            var resizedFrame=new Frame(resized,initialSize.windows(),()->{var v=node(resized,"video");v.w-=10;v.x=1;});
            var replaced=app(vod(1));
            var corruptView=vod(13);node(corruptView,"video").x=-1;
            var large=vod(14);large.w=4900;
            var scoped=vod(15);scoped.focus=node(scoped,"video").add("player");scoped.focus.focused=true;
            var settings=vod(16);settings.add("scroll");settings.add("episode");
            var wrongWindowRoot=new Frame(root,List.of(new AccessibilityWindowInfo(vod(1),1,true,1)));
            check("STABLE_EXACT_VOD",YES,2,false,full);
            check("STABLE_HIDDEN_DUPLICATE_CONTROLS",YES,2,false,app(hidden));
            check("STABLE_FOCUS_WITHIN_VIDEO",YES,2,false,app(scoped));
            check("DELAYED_FIRST_OWNED_WINDOW",YES,4,false,lost,lost,full);
            check("VISIBLE_DUPLICATE_CONTROLS",NO,8,false,app(duplicate));
            check("VISIBLE_DRAWER",NO,8,false,app(drawer));
            check("VISIBLE_DETAIL_EPISODE_PANE",NO,8,false,app(settings));
            check("PARTIAL_VIDEO_VIEWPORT",NO,8,false,app(pip));
            check("VIDEO_WITHOUT_VOD_ROOT",NO,8,false,app(wrongLayout));
            check("FOREIGN_OVERLAY_NOT_FOCUSED",NO,8,false,overlay);
            check("FOREIGN_WINDOW_ENGAGED",NO,8,false,foreignActive);
            check("LIVE_FOCUS_NOT_ON_VIDEO",NO,8,false,app(wrongFocus));
            check("MISSING_FOCUS",NO,8,false,app(noFocus));
            check("VIDEO_DISABLED",NO,8,false,app(disabled));
            check("ACTIVE_BUT_NOT_FOCUSED",NO,8,false,inactive);
            check("FOCUSED_BUT_NOT_ACTIVE",NO,8,false,focusedOnly);
            check("NO_ACTIVE_ROOT_NO_FALLBACK",NO,8,false,fallback);
            check("ROOT_AND_WINDOW_DISAGREE",NO,8,false,wrongWindowRoot);
            check("VIDEO_OUTSIDE_WINDOW",NO,8,false,app(corruptView));
            check("WINDOW_EXCEEDS_BOUNDS",NO,8,false,app(large));
            check("WINDOW_CHANGED",CHANGE,2,false,full,other);
            check("SAME_WINDOW_NEW_VIDEO_NODE",CHANGE,2,false,full,replaced);
            check("SAME_NODE_MOVED_BOUNDS",CHANGE,2,false,initialSize,resizedFrame);
            check("PANEL_AFTER_FIRST_VALID_FRAME",CHANGE,2,false,full,app(duplicate),full);
            check("CONNECTION_UNAVAILABLE",ERROR,0,true,lost);
            System.out.println("ACTUAL_WHOLEPROOF_OWNED_FULLSCREEN "+passed+"/"+passed+"; read-only synthetic Android doubles");
          }
        }
    """,
    "org/fingmi593/wholeproof/VodDetailCases.java": """
        package org.fingmi593.wholeproof;
        import android.app.UiAutomation; import android.app.UiAutomation.Frame; import android.os.Bundle;
        import android.view.accessibility.*; import java.util.*;
        final class VodDetailCases {
          static final String READY="VOD_DETAIL_READY;", MODE="VOD_DETAIL", NO=MODE+"_NOT_READY",
             CHANGE=MODE+"_CHANGED", ERR=MODE+"_UNAVAILABLE";
          static final String[] EPS={"Atlas Episode One","Atlas Episode Two","Atlas Episode Three"};
          static final String SHAPE="430,25,780,75/0,400,1920,450/0,470,1920,520/20,479,110,511/135,479,180,511/20,408,255,439/270,408,505,439/520,408,755,439";
          static int cases;
          static AccessibilityNodeInfo box(AccessibilityNodeInfo parent,String id,String text,int x,int y,int w,int h){
            var n=parent.add(id); n.text=text;n.x=x;n.y=y;n.w=w;n.h=h;return n;
          }
          static Frame frame(AccessibilityNodeInfo root){
            return new Frame(root,List.of(new AccessibilityWindowInfo(root,1,true,1)));
          }
          static AccessibilityNodeInfo id(AccessibilityNodeInfo root,String name){
            return root.findAccessibilityNodeInfosByViewId("com.fongmi.android.tv:id/"+name).get(0);
          }
          static void focus(AccessibilityNodeInfo root,AccessibilityNodeInfo node){
            if(root.focus!=null)root.focus.focused=false;
            root.focus=node;
            if(node!=null)node.focused=true;
          }
          static AccessibilityNodeInfo detail(int w,boolean rev,String arrow){
            var r=new AccessibilityNodeInfo(w,"root");
            var layout=r.add("progressLayout");
            box(layout,"name","Atlas Series 593",430,25,350,50);
            var video=box(layout,"video",null,20,25,390,219);
            var flag=box(layout,"flag",null,0,350,1920,30);
            box(flag,"text","SENSITIVE_FIXTURE_FLAG_NOT_EMITTED",20,352,110,25);
            var ep=box(layout,"episode",null,0,400,1920,50);
            for(int i=0;i<3;i++)box(ep,"text",EPS[rev?2-i:i],20+250*i,408,235,31);
            var array=box(layout,"array",null,0,470,1920,50);
            box(array,"text","Reverse",20,479,90,32);
            box(array,"text",arrow,135,479,45,32);
            box(array,"text","1-3",210,479,60,32);
            focus(r,video);
            return r;
          }
          static void check(String name,String expected,Frame... frames){
            var p=new WholeProof();var ui=new UiAutomation();ui.frames=frames;p.automation=ui;
            ui.unavailable=name.equals("EXCEPTION");
            var arg=new Bundle();arg.putString("mode",MODE);p.onCreate(arg);
            boolean ready=expected.startsWith(READY);
            if(p.result!=(ready?-1:0)||!Objects.equals(p.signal,ready?"WITNESSED":"NO_MATCH")||
               !p.probes.equals(List.of(expected))||!ui.keys.isEmpty()||ui.screenshotAttempts!=0||
               ui.reads>8||(ready&&ui.reads<2))
              throw new AssertionError(name+" result="+p.result+" probes="+p.probes+" reads="+ui.reads);
            cases++;
          }
          public static void main(String[] args){
            var r=detail(17,false,"→");var good=frame(r);
            String forward=READY+"17;123;R;", back=READY+"19;321;L;";
            check("PREVIEW_OWNED",forward+"video,O,20,25,410,244;"+SHAPE,good);
            check("STARTUP_CAN_HAVE_NO_ACTIVE",forward+"video,O,20,25,410,244;"+SHAPE,new Frame(null,List.of()),good);
            check("LEGITIMATE_NO_FOCUS",forward+"N;"+SHAPE,new Frame(r,good.windows(),()->focus(r,null)));
            var flag=id(r,"flag");var flagFocus=id(flag,"text");
            focus(r,flagFocus);
            check("RAW_FLAG_CONTENT_NOT_EMITTED",forward+"flag,O,20,352,130,377;"+SHAPE,good);
            var array=id(r,"array");var direction=array.findAccessibilityNodeInfosByViewId("com.fongmi.android.tv:id/text").get(1);
            focus(r,direction);
            check("DIRECTION",forward+"array,R,135,479,180,511;"+SHAPE,good);
            focus(r,array.children.get(0));array.children.get(0).text="倒序";
            check("SORT_CANONICAL",forward+"array,S,20,479,110,511;"+SHAPE,good);
            focus(r,array.children.get(2));
            check("RANGE",forward+"array,G,210,479,270,511;"+SHAPE,good);
            var reverse=detail(19,true,"←");
            focus(reverse,id(reverse,"episode").children.get(1));
            check("REVERSED_ORDER_OWNED_EPISODE",back+"episode,E2,270,408,505,439;"+SHAPE,frame(reverse));
            for(String role:List.of("quality","part","quick")){
              var field=box(id(r,"progressLayout"),role,null,0,560,1920,50);
              var n=box(field,"text","DONT_EXPORT",20,562,110,30);
              focus(r,n);check(role,forward+role+",O,20,562,130,592;"+SHAPE,good);
            }
            focus(r,flagFocus);
            check("OWNER_WINDOW_REPLACED",CHANGE,good,frame(detail(18,false,"→")));
            check("SAME_WINDOW_DIRECTION_CHANGED",CHANGE,good,new Frame(r,good.windows(),()->direction.text="←"));
            direction.text="→";
            check("SAME_WINDOW_FOCUS_CHANGED",CHANGE,good,new Frame(r,good.windows(),()->focus(r,direction)));
            focus(r,flagFocus);
            check("SAME_WINDOW_GEOMETRY_CHANGED",CHANGE,good,new Frame(r,good.windows(),()->direction.x+=1));
            direction.x=135;
            var overlay=detail(20,false,"→");overlay.pkg="synthetic.foreign";
            check("ACTIVE_OVERLAY_REFUSED",NO,new Frame(r,List.of(new AccessibilityWindowInfo(r,1,true,1),
                new AccessibilityWindowInfo(overlay,2,true,1))));
            check("UNFOCUSED_OCCLUDER_REFUSED",NO,new Frame(r,List.of(new AccessibilityWindowInfo(r,1,true,1),
                new AccessibilityWindowInfo(overlay,2,false,1))));
            check("NOT_A_FOCUSED_ACTIVE_APPLICATION",NO,new Frame(r,List.of(new AccessibilityWindowInfo(r,1,false,true,1))));
            check("MISMATCHED_ROOT",NO,new Frame(r,List.of(new AccessibilityWindowInfo(detail(17,false,"→"),1,true,1))));
            check("INVALID_ID",NO,frame(detail(0,false,"→")));
            check("EXCEPTION",ERR,good);
            var other=detail(21,false,"→");var otherFrame=frame(other);
            var vod=id(other,"progressLayout");id(other,"name").text="Another Title";
            check("WRONG_TITLE",NO,otherFrame);
            id(other,"name").text="Atlas Series 593";
            box(vod,"name","Atlas Series 593",810,25,300,50);
            check("DUPLICATE_TITLE",NO,otherFrame);vod.children.remove(vod.children.size()-1);
            box(vod,"control",null,0,810,1920,150);
            check("VISIBLE_CONTROLS",NO,otherFrame);vod.children.remove(vod.children.size()-1);
            box(vod,"episode",null,0,625,1920,40);
            check("DUPLICATE_EPISODE_ROW",NO,otherFrame);vod.children.remove(vod.children.size()-1);
            var first=id(other,"episode").children.get(0);first.text=EPS[1];
            check("DUPLICATE_EPISODE_LABEL",NO,otherFrame);first.text=EPS[0];
            first.x=-17;check("EPISODE_OUTSIDE_BOUNDS",NO,otherFrame);first.x=20;
            var peer=id(other,"episode").children.get(1);
            peer.x=100;check("OVERLAPPING_EPISODES",NO,otherFrame);peer.x=270;
            var video=id(other,"video");video.w=1920;video.h=1080;video.x=0;video.y=0;
            check("FULLSCREEN_NOT_PREVIEW_FOCUS",READY+"21;123;R;N;"+SHAPE,otherFrame);
            focus(other,id(vod,"name"));check("UNKNOWN_FOCUS_NOT_ACTIONABLE",READY+"21;123;R;N;"+SHAPE,otherFrame);
            other.focus.pkg="foreign.pkg";check("FOREIGN_INPUT_FOCUS",NO,otherFrame);
            System.out.println("ACTUAL_WHOLEPROOF_VOD_DETAIL "+cases+"/"+cases+" read-only bounded synthetic accessibility");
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
                    *map(str, (SOURCE / n for n in ("WholeProof.java", "ChipStrip.java", "ForegroundWindow.java", "CuePixels.java", "EngineRemote.java")))],
                   check=True, timeout=30)
    if "--engine-only" in sys.argv[1:]:
        subprocess.run(["java", "-cp", tmp, "org.fingmi593.wholeproof.EngineCases"], check=True, timeout=25)
        sys.exit()
    if not set(sys.argv[1:]) & {"--fullscreen-only","--cue-only","--detail-only"}:
        subprocess.run(["java", "-cp", tmp, "org.fingmi593.wholeproof.EngineCases"], check=True, timeout=25)
    if "--detail-only" in sys.argv[1:]:
        subprocess.run(["java", "-cp", tmp, "org.fingmi593.wholeproof.VodDetailCases"], check=True, timeout=30)
        sys.exit()
    if "--fullscreen-only" not in sys.argv[1:]:
        if "--cue-only" not in sys.argv[1:]:
            subprocess.run(["java", "-cp", tmp, "org.fingmi593.wholeproof.CloseCases"], check=True, timeout=52)
        subprocess.run(["java", "-Djava.awt.headless=true", "-cp", tmp, "org.fingmi593.wholeproof.CueCases"],
                       check=True, timeout=25)
    if "--cue-only" not in sys.argv[1:]:
        subprocess.run(["java", "-cp", tmp, "org.fingmi593.wholeproof.OwnedFullscreenCases"], check=True, timeout=25)
    if not set(sys.argv[1:]) & {"--cue-only","--fullscreen-only"}:
        subprocess.run(["java", "-cp", tmp, "org.fingmi593.wholeproof.VodDetailCases"], check=True, timeout=30)
