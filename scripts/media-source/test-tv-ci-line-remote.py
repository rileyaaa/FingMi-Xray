"""Exact helper focus/long-OK phase against ordinary synthetic API30 objects."""
import ast
from pathlib import Path
import subprocess as sp
import tempfile

HERE=Path(__file__).resolve().parent
H=HERE/"media-proof-helper"
old=ast.parse((HERE/"test-tv-ci-line-role.py").read_text())
fixture=next(ast.literal_eval(n.value) for n in old.body if isinstance(n,ast.Assign)
             and "fixture" in [t.id for t in n.targets if isinstance(t,ast.Name)])
fixture=fixture.replace("final class LineRoleProjection {","final class LineRemoteProjection {")
fixture=fixture.replace('''   boolean contains(Rect o){return left<=o.left&&top<=o.top&&right>=o.right&&bottom>=o.bottom;}''',
'''   boolean contains(Rect o){return left<=o.left&&top<=o.top&&right>=o.right&&bottom>=o.bottom;}
   static boolean intersects(Rect a,Rect b){return a.left<b.right&&a.right>b.left&&a.top<b.bottom&&a.bottom>b.top;}''')
fixture=fixture.replace("String text;boolean focus,visible=true,enabled=true,clickable=true,action=true;",
                       "String text;boolean focus,hideFind,visible=true,enabled=true,clickable=true,action=true;")
fixture=fixture.replace("for(var n:children)n.walk(cb);","for(var n:children)if(n!=null)n.walk(cb);")
fixture=fixture.replace("   void walk(java.util.function.Consumer<AccessibilityNodeInfo> cb){",
                       """   int getChildCount(){return children.size();}
   AccessibilityNodeInfo getChild(int i){return children.get(i);}
   void walk(java.util.function.Consumer<AccessibilityNodeInfo> cb){""")
fixture=fixture.replace("     reject(role==FOCUS_INPUT,\"unexpected role\");","     reject(role==FOCUS_INPUT,\"unexpected role\");if(hideFind)return null;")

a=fixture.index(" static final class KeyEvent {")
b=fixture.index(" static final class Scene {",a)
fixture=fixture[:a]+r"""
 static final class KeyEvent {
   static final int KEYCODE_TAB=61,KEYCODE_MENU=82, KEYCODE_DPAD_CENTER=23, KEYCODE_DPAD_RIGHT=22,
       KEYCODE_DPAD_LEFT=21,ACTION_DOWN=0,ACTION_UP=1,FLAG_LONG_PRESS=128;
   final long down,time; final int action, key, repeat, device, flags, source;
   KeyEvent(long down,long time,int action,int key,int repeat,int unused,int device,int scan,int flags,int source){
      this.down=down;this.time=time;this.action=action;this.key=key;this.repeat=repeat;this.device=device;
      this.flags=flags;this.source=source;
   }
   static KeyEvent changeAction(KeyEvent k,int a){return new KeyEvent(k.down,k.time,a,k.key,k.repeat,0,k.device,0,k.flags,k.source);}
   static KeyEvent changeTimeRepeat(KeyEvent k,long time,int count,int flags){
      return new KeyEvent(k.down,time,k.action,k.key,count,0,k.device,0,flags,k.source);
   }
 }
 static final class InputDevice {static final int SOURCE_DPAD=513,SOURCE_KEYBOARD=257;}
 static final class Thread {static void sleep(int t){SystemClock.now+=t;}}
 static final class SystemClock {
   static long now;
   static long uptimeMillis(){return now;}static long elapsedRealtime(){return now;}
 }
"""+fixture[b:]
a=fixture.index(" static final class UiAutomation {")
fixture=fixture[:a]+r"""
 static final class AccessibilityWindowInfo {
   static final int TYPE_APPLICATION=1;
   final AccessibilityNodeInfo r;final int layer;final boolean active;
   AccessibilityWindowInfo(AccessibilityNodeInfo r,int layer,boolean active){this.r=r;this.layer=layer;this.active=active;}
   int getLayer(){return layer;}int getId(){return r.window;}int getType(){return TYPE_APPLICATION;}
   boolean isActive(){return active;}boolean isFocused(){return active;}
   AccessibilityNodeInfo getRoot(){return r;}
   void getBoundsInScreen(Rect out){r.getBoundsInScreen(out);}
 }
 static final class UiAutomation {
    final Scene scene;final String fault;
    final List<String> gestures=new ArrayList<>();final List<Integer> rail=new ArrayList<>();
    final AccessibilityNodeInfo replacement=new AccessibilityNodeInfo("replaced",43,FULL);
    AccessibilityNodeInfo latest;
    int reads;
    KeyEvent held;
    boolean consumed;
    UiAutomation(String alias,boolean focus,String fault){
        scene=new Scene(alias);
        this.fault=fault;scene.panel.visible=false;scene.line.focus=false;scene.frame.focus=focus;
        if(fault.equals("obscured-panel")){scene.panel.visible=true;scene.line.focus=true;scene.frame.focus=false;}
        if(fault.equals("hidden-focus")){scene.frame.focus=true;scene.screen.hideFind=true;}
        if(fault.equals("foreign-focus")){scene.frame.focus=false;scene.screen.put("clock",STRIP).focus=true;}
        if(fault.equals("disabled-focus")){scene.frame.enabled=false;}
        if(fault.equals("child-unavailable")){scene.widget.children.add(null);scene.screen.hideFind=true;}
    }
    AccessibilityNodeInfo getRootInActiveWindow(){
        ++reads;
        if(fault.equals("focus-lost")&&reads>1)scene.frame.focus=false;
        if(fault.equals("late-snapshot")&&reads==3)SystemClock.now+=7500;
        if(fault.equals("before-key-root")&&reads>2||fault.equals("post-long-root")&&scene.panel.visible){
            replacement.children=List.of(scene.frame);scene.frame.parent=replacement;latest=replacement;
        }else{
            scene.frame.parent=scene.screen;latest=scene.screen;
        }
        return latest;
    }
    List<AccessibilityWindowInfo> getWindows(){
        var out=new ArrayList<AccessibilityWindowInfo>();out.add(new AccessibilityWindowInfo(latest,1,true));
        if(fault.equals("ambiguous-window")||fault.equals("upper-overlap")){
            var wrong=new AccessibilityNodeInfo("overlay",49,FULL,"test.foreign");
            out.add(new AccessibilityWindowInfo(wrong,2,!fault.equals("upper-overlap")));
        }
        return out;
    }
    boolean injectInputEvent(KeyEvent q,boolean sync){
        reject(sync,"unexpected async key");
        if(q.key==61){
            reject(q.source==InputDevice.SOURCE_KEYBOARD&&q.repeat==0,"TAB hardware semantics");
            gestures.add(q.action==0?"TAB_DOWN":"TAB_UP");
            if(q.action==1&&!fault.equals("tab-no-focus")){
                scene.frame.focus=true;
            }
            return !fault.equals("tab-refused");
        }
        reject(q.key==23&&q.source==InputDevice.SOURCE_DPAD&&q.device==-1,"normal virtual D-pad");
        gestures.add(q.action==1?"OK_RELEASE":q.repeat==0?"OK_DOWN":"OK_LONG_REPEAT");
        if(q.action==0&&q.repeat==0){
            held=q;
            // Separate Android11 AOSP exact ViewRootImpl/InputReplay evidence:
            // touch exit that acquires focus consumes the first DOWN.
            if(!scene.frame.focus){consumed=true;scene.frame.focus=true;}
        }else if(q.action==0){
            reject(q.repeat==1&&q.flags==128&&held!=null&&held.down==q.down&&q.time==held.time,"long identity/flag");
            if(fault.equals("partial-long"))return false;
            if(!consumed){
                scene.panel.visible=true;scene.frame.focus=false;
                if(fault.equals("natural-right")){scene.play.focus=true;scene.line.focus=false;}
                else scene.line.focus=true;
            }
        }else held=null;
        return true;
    }
 }
 static ForegroundWindow.Ready<AccessibilityNodeInfo> foreground(UiAutomation u){
    var x=u.getRootInActiveWindow();
    return new ForegroundWindow.Ready<>(x,"ACTIVE_TARGET",x.getWindowId());
 }
 static boolean injectDecoderKey(UiAutomation u,int key){
    reject(key==22||key==23,"only predicted action key");
    u.rail.add(key);
    if(key==22){u.scene.play.focus=false;u.scene.line.focus=true;}
    return !u.fault.equals("press-refused");
 }
 static void reject(boolean yes,String why){if(!yes)throw new AssertionError(why);}
 String observed;
 void mark(String reason){observed=reason;}
 static final List<String> LONG=List.of("OK_DOWN","OK_LONG_REPEAT","OK_RELEASE");
 static final List<String> TAB=List.of("TAB_DOWN","TAB_UP");
 static final List<String> PRIMED=List.of("TAB_DOWN","TAB_UP","OK_DOWN","OK_LONG_REPEAT","OK_RELEASE");
 static void check(String name,boolean focus,String fault,boolean select,boolean accepted,List<String> keys,
                   List<Integer> rail,String reason)throws Exception{
    SystemClock.now=1000;
    var product=new LineRemoteProjection();
    var ui=new UiAutomation(select?"Atlas Primary":"Atlas Alternate",focus,fault);
    var result=product.remoteLine(ui,select);
    reject(result==accepted&&ui.gestures.equals(keys)&&ui.rail.equals(rail)&&product.observed!=null&&
           product.observed.startsWith(reason),
           name+" got "+product.observed+" input="+ui.gestures+" rail="+ui.rail);
    reject(ui.held==null,"failed to release key");
    System.out.println("PASS "+name+" "+reason+" raw_keys="+ui.gestures.size()+" control="+ui.rail.size());
 }
 public static void main(String[] ignored)throws Exception{
    SystemClock.now=1000;
    var old=new UiAutomation("Atlas Primary",false,"");
    reject(lineRemoteGesture(old,false)&&old.consumed&&!old.scene.panel.visible&&old.gestures.equals(LONG),
           "old shell-equivalent first DOWN may be consumed");
    System.out.println("PASS OLD_UNPRIMED_LONG_ACK_BUT_PANEL_NOT_OPEN");
    check("PERSISTENT_REAL_FOCUS_0_TAB",true,"",true,true,LONG,List.of(23),"LIVE_LINE_PRIVATE;");
    check("FULLSCREEN_NO_FOCUS_ONE_TAB_THEN_LONG",false,"",true,true,PRIMED,List.of(23),"LIVE_LINE_PRIVATE;");
    check("ALTERNATE_INDEPENDENT_REENTRY_0_TAB",true,"",false,true,LONG,List.of(),"LIVE_LINE_ALTERNATE_LABEL");
    check("ALTERNATE_INDEPENDENT_REENTRY_ONE_TAB",false,"",false,true,PRIMED,List.of(),"LIVE_LINE_ALTERNATE_LABEL");
    check("NORMAL_RAIL_NEXT_MUST_REACH_EXACT_LINE",true,"natural-right",true,true,LONG,List.of(22,23),"LIVE_LINE_PRIVATE;");
    check("ONCE_TAB_NO_NEW_FOCUS",false,"tab-no-focus",true,false,TAB,List.of(),"LIVE_LINE_REMOTE_FOCUS_UNWITNESSED");
    check("TAB_REFUSAL_NO_LONG",false,"tab-refused",true,false,TAB,List.of(),"LIVE_LINE_REMOTE_TAB_REFUSED");
    check("VALID_FOCUS_VANISHES_ZERO_KEYS",true,"focus-lost",true,false,List.of(),List.of(),"LIVE_LINE_REMOTE_FOCUS_CHANGED");
    check("FOCUSED_NODE_OUTSIDE_VIDEO_ZERO_KEYS",false,"foreign-focus",true,false,List.of(),List.of(),"LIVE_LINE_REMOTE_SURFACE_UNWITNESSED");
    check("DISABLED_FOCUS_ZERO_KEYS",true,"disabled-focus",true,false,List.of(),List.of(),"LIVE_LINE_REMOTE_SURFACE_UNWITNESSED");
    check("CONTRADICTORY_FIND_FOCUS_ZERO_KEYS",false,"hidden-focus",true,false,List.of(),List.of(),"LIVE_LINE_REMOTE_SURFACE_UNWITNESSED");
    check("INCOMPLETE_WINDOW_TREE_ZERO_KEYS",false,"child-unavailable",true,false,List.of(),List.of(),"LIVE_LINE_REMOTE_SURFACE_UNWITNESSED");
    check("ALREADY_VISIBLE_PANEL_ZERO_KEYS",true,"obscured-panel",true,false,List.of(),List.of(),"LIVE_LINE_REMOTE_SURFACE_UNWITNESSED");
    check("AMBIGUOUS_WINDOW_ZERO_KEYS",true,"ambiguous-window",true,false,List.of(),List.of(),"LIVE_LINE_REMOTE_SURFACE_UNWITNESSED");
    check("LAYER_ABOVE_EVEN_NOT_FOCUSED_ZERO_KEYS",true,"upper-overlap",true,false,List.of(),List.of(),"LIVE_LINE_REMOTE_SURFACE_UNWITNESSED");
    check("SAME_NUMERIC_WINDOW_ROOT_CHANGED_BEFORE_HOLD",true,"before-key-root",true,false,List.of(),List.of(),"LIVE_LINE_REMOTE_FOCUS_CHANGED");
    check("SAME_NUMERIC_WINDOW_ROOT_CHANGED_AFTER_HOLD",true,"post-long-root",true,false,LONG,List.of(),"LIVE_LINE_WRONG_WINDOW");
    check("PARTIAL_LONG_RELEASED_ONCE_NOT_RETRIED",true,"partial-long",true,false,LONG,List.of(),"LIVE_LINE_REMOTE_LONG_OK_REFUSED");
    check("LATE_EXACT_FOCUS_BEYOND_INPUT_DEADLINE_ZERO_KEYS",true,"late-snapshot",true,false,List.of(),List.of(),"LIVE_LINE_REMOTE_FOCUS_CHANGED");
    System.out.println("LINE_REMOTE_FOCUS_PROJECTED_20_CASES; fake UiAutomation, no Android");
 }
}
"""
s=(H/"WholeProof.java").read_text()
def grab(a,b):return s[s.index(a):s.index(b,s.index(a))]
code="\n".join(grab(a,b) for a,b in (
       ("    static boolean own(", "    static boolean click("),
       ("    private static boolean actionAvailable(", "    private static String withinStrip("),
       ("    static boolean liveExitClear(", "    private boolean liveExitRead("),
       ("    private record LineRead(", "    private record OwnedFullscreen("),
       ("    private static boolean under(", "    private static OwnedFullscreen ownedVod("),
       ("    private static GuideRows.Box guideBox(", "    private record GuideChannel("),
       ("    private record LineRemoteOwner(", "    private void mark(")))
with tempfile.TemporaryDirectory() as d:
    p=Path(d)/"LineRemoteProjection.java"
    p.write_text(fixture[:fixture.rfind("}")]+code.replace("new android.graphics.Rect()","new Rect()")+"}\n")
    sp.run(("java","-m","jdk.compiler/com.sun.tools.javac.Main","-d",d,
            *(H/n for n in ("LiveLineFacts.java","LiveLineNav.java","GuideRows.java","ForegroundWindow.java")),p),
           check=True,timeout=20)
    sp.run(("java","-cp",d,"org.fingmi593.wholeproof.LineRemoteProjection"),check=True,timeout=20)
