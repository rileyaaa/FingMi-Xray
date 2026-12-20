"""Actual L05 Python and exact Java helper logic under disposable host doubles."""
from pathlib import Path
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from types import SimpleNamespace

HERE=Path(__file__).resolve().parent
J=runpy.run_path(str(HERE/"journey.py"))

class Stop(Exception):pass

def need(ok, code):
    if not ok:raise Stop(code)

def result(wire, rc=0, code=-1):
    return SimpleNamespace(returncode=rc,stdout=f"INSTRUMENTATION_RESULT: l05={wire}\nINSTRUMENTATION_CODE: {code}")

def driver(mod, *, expired=5000, changed=None, old=False, action="LONG", select_wrong_ack=False):
    package=mod["PKG"]; owner=(83,"a12","LiveActivity"); kinds=[]; events=[]
    expected=mod["View"]("DRAWER","A12","N",7,3,1); stamp=4200
    def sh(*args,**_):
        nonlocal stamp
        if args==("dumpsys","window"):
            return f"  mCurrentFocus=Window{{{owner[1]} u0 {package}/.ui.activity.LiveActivity}}"
        if args==("pidof",package):return str(owner[0])
        if args[:2]==("am","instrument"):
            kind=args[args.index("mode")+1];kinds.append(kind)
            stamp+=850 if kind=="READ" else 510
            if stamp>expired:
                return result("L05_UNWITNESSED",code=0)
            if kind=="READ":
                return result("L05_1;"+expected.wire())
            if changed or args[args.index("expect")+1]!=expected.wire():
                return result("L05_UNWITNESSED",code=0)
            assert kind==action
            if select_wrong_ack:return result("L05_LONG_DISPATCHED")
            events.append(kind)
            return result("L05_SHORT_DISPATCHED" if kind=="SELECT" else "L05_LONG_DISPATCHED")
        raise AssertionError(args)
    d=mod["Driver"]({"shell":sh,"require":need,"Stop":Stop},{},None,time.monotonic()+100,None)
    d.group=lambda who,group: expected if (who,group)==(owner,"N") else None
    try:
        if action=="LONG":d.toggle(owner,"N","A12")
        else:d.dispatch_row(owner,d.row(owner,"N","A12"),"SELECT")
    except Stop as e:
        return str(e),kinds,events
    return "OK",kinds,events

assert driver(J)==("OK",["LONG"],["LONG"])
assert driver(J,action="SELECT")==("OK",["SELECT"],["SELECT"])
assert driver(J,expired=4600)==("L05_LONG_OK_NOT_ACKNOWLEDGED",["LONG"],[])
assert driver(J,changed="selection")==("L05_LONG_OK_NOT_ACKNOWLEDGED",["LONG"],[])
assert driver(J,changed="selection",action="SELECT")==("L05_TUNE_OK_NOT_ACKNOWLEDGED",["SELECT"],[])
assert driver(J,action="SELECT",select_wrong_ack=True)==("L05_TUNE_OK_NOT_ACKNOWLEDGED",["SELECT"],[])
if len(sys.argv)==3 and sys.argv[1]=="--against":
    old=runpy.run_path(sys.argv[2])
    assert driver(old)==("L05_CHANNEL_TARGET_MOVED",["READ"],[])
    assert driver(old,expired=10000)==("OK",["READ","LONG"],["LONG"])
    print("L05_PRODUCTION_DRIVER_TIMER_AB 2/2 baseline vs candidate plus replay; synthetic clock")
else:
    assert len(sys.argv)==1
for route in J["ACTIVATION_REFUSALS"]:
    assert J["packet"](result(route,code=0),"SELECT")==route
    assert J["packet"](result(route),"SELECT") is None
    assert J["packet"](result(route,code=0)) is None
assert J["packet"](result("L05_OTHER_DATA",code=0),"LONG") is None
print(f"L05_REAL_DRIVER_MATCHED_ONE_HELPER 6/6 + {3*len(J['ACTIVATION_REFUSALS'])+1} finite result guards; no Android")

src=(HERE/"L05Probe.java").read_text()
start=src.index("public final class L05Probe extends Instrumentation")
assert src.count("public final class L05Probe extends Instrumentation")==1
projection=src[start:].replace("public final class L05Probe extends Instrumentation",
                               "static final class L05Probe extends Instrumentation",1)
stubs=r'''
package org.fingmi593.l05proof;
import java.util.*;
final class Activation {
 static final class AccessibilityServiceInfo {static final int FLAG_REPORT_VIEW_IDS=16,FLAG_RETRIEVE_INTERACTIVE_WINDOWS=64;int flags;}
 static final class Bundle {
    private final Map<String,String> m=new HashMap<>();
    void putString(String k,String v){m.put(k,v);}
    String getString(String k,String other){return m.getOrDefault(k,other);}
 }
 static class Instrumentation {
    static UiAutomation attached;
    String wire;
    int finish;
    public void onCreate(Bundle args){}
    public void onStart(){}
    void start(){onStart();}
    UiAutomation getUiAutomation(){return attached;}
    void finish(int code,Bundle result){finish=code;wire=result.getString("l05","L05_UNWITNESSED");}
 }
 static final class SystemClock {static long now;static long uptimeMillis(){return now;}static void sleep(long d){now+=d;}}
 static final class ViewConfiguration {static long timeout=500;static long getLongPressTimeout(){return timeout;}}
 static final class Rect {
    int l,t,r,b;
    int width(){return r-l;} int height(){return b-t;} boolean isEmpty(){return width()<=0||height()<=0;}
    static boolean intersects(Rect a,Rect b){return a.l<b.r&&b.l<a.r&&a.t<b.b&&b.t<a.b;}
 }
 static final class InputDevice {static final int SOURCE_DPAD=513;}
 static record KeyEvent(long down,long now,int action,int key,int repeat,int meta,int device,int scan,int flags,int source) {
    static final int ACTION_DOWN=0,ACTION_UP=1,KEYCODE_DPAD_CENTER=23,FLAG_CANCELED=32;
 }
 static final class AccessibilityNodeInfo {
    final int win,bits;final String id,text,pkg;final List<AccessibilityNodeInfo> children=new ArrayList<>();
    AccessibilityNodeInfo(int w,int bits,String id,String text,String pkg){win=w;this.bits=bits;this.id=id;this.text=text;this.pkg=pkg;}
    CharSequence getPackageName(){return pkg;}int getWindowId(){return win;} boolean isVisibleToUser(){return true;}
    void getBoundsInScreen(Rect r){r.l=0;r.t=0;r.r=1000;r.b=600;}
    String getViewIdResourceName(){return id.isEmpty()?null:pkg+":id/"+id;}
    String getText(){return text;}boolean isClickable(){return (bits&1)!=0;}boolean isFocused(){return (bits&2)!=0;}
    boolean isFocusable(){return (bits&4)!=0;}boolean isSelected(){return (bits&8)!=0;}
    boolean isEnabled(){return (bits&16)!=0;}boolean isLongClickable(){return (bits&32)!=0;}
    int getChildCount(){return children.size();}AccessibilityNodeInfo getChild(int i){return children.get(i);}
 }
 static record AccessibilityWindowInfo(AccessibilityNodeInfo root,boolean active) {
    static final int TYPE_APPLICATION=1;
    int getType(){return TYPE_APPLICATION;} boolean isActive(){return active;}boolean isFocused(){return active;}
    int getId(){return root.win;}AccessibilityNodeInfo getRoot(){return root;}
    void getBoundsInScreen(Rect r){root.getBoundsInScreen(r);}
 }
 static final class UiAutomation {
    final String fault;final List<KeyEvent> keys=new ArrayList<>();
    final AccessibilityNodeInfo good,northA; final List<AccessibilityNodeInfo> steady; int captures;
    UiAutomation(String fault){this.fault=fault;good=tree(4,false,false);northA=tree(4,true,false);steady=List.copyOf(good.children);}
    AccessibilityServiceInfo getServiceInfo(){return new AccessibilityServiceInfo();}
    void setServiceInfo(AccessibilityServiceInfo x){if((x.flags&80)!=80)throw new AssertionError("flags");}
    List<AccessibilityWindowInfo> getWindows(){
       int i=++captures;
       if(fault.equals("unavailable")&&i==3)return List.of();
       if(fault.equals("warm-one")&&i==1||fault.equals("warm-two")&&i<=2||fault.equals("too-many-empty")&&i<=3||
          fault.equals("foreign-after-empty")&&i==1||fault.equals("carried-owner-lost")&&i==2)return List.of();
       if(fault.equals("no-enumeration"))return null;
       if(fault.equals("no-focus"))return List.of(new AccessibilityWindowInfo(good,false));
       if(fault.equals("tree-cross-owner"))good.children.add(new AccessibilityNodeInfo(9,16,"","","org.example.foreign"));
       if(fault.equals("duplicate"))return List.of(new AccessibilityWindowInfo(good,true),new AccessibilityWindowInfo(northA,true));
       AccessibilityNodeInfo o=good;
       if(fault.equals("other-pane")&&i==3)o=northA;
       if(fault.equals("stale-root")&&i==3)o=tree(4,false,false);
       if(fault.equals("other-window")&&i==3)o=tree(5,false,false);
       if(fault.equals("foreign-app")||fault.equals("foreign-after-empty"))o=tree(4,false,true);
       if(fault.equals("drawer-expired")&&SystemClock.now>4150)return List.of();
       if(fault.equals("late-read")&&i==2)SystemClock.now+=870;
       if(fault.equals("pair-root-changed")&&i==2)o=tree(4,false,false);
       if(fault.equals("pair-target-changed")&&i==2){good.children.clear();good.children.addAll(northA.children);}
       if(fault.equals("pending-layout")||fault.equals("incomplete-layout")){
          good.children.clear();
          if(fault.equals("pending-layout")&&i>1)good.children.addAll(steady);
       }
       return List.of(new AccessibilityWindowInfo(o,true));
    }
    boolean injectInputEvent(KeyEvent k,boolean sync){
       if(!sync||k.key()!=23||k.source()!=513||k.repeat()!=0)throw new AssertionError("not ordinary D-pad");
       keys.add(k);
       return !(fault.equals("down-refused")&&k.action()==0||fault.equals("up-refused")&&k.action()==1);
    }
 }
 private static AccessibilityNodeInfo tree(int win,boolean second,boolean foreign){
    var nodes=FactsTest.north();var values=new ArrayList<AccessibilityNodeInfo>();
    for(int i=0;i<nodes.size();i++){
       var n=nodes.get(i);String v=switch(n.text()){
           case "K"->"Keep";case "N"->"Atlas North";case "S"->"Atlas South";case "T"->"Atlas Twin";case "A"->"Atlas Anchor";
           default -> n.text();
       };
       int bits=n.mask();
       if(second&&i==12)bits&=~2;if(second&&i==15)bits|=2;
       var item=new AccessibilityNodeInfo(win,bits,n.id(),v,foreign?"org.example.notatlas":L05Facts.PKG);
       values.add(item);
       if(n.row()>=0)values.get(n.row()).children.add(item);
    }
    return values.get(0);
 }
 static int tested;
 static void check(String mode,String wanted,String fault,String wire,int keys,boolean held,boolean canceled){
    ViewConfiguration.timeout=fault.equals("timeout-policy")?150:500;
    SystemClock.now=4100;
    UiAutomation a=new UiAutomation(fault);Instrumentation.attached=a;
    Bundle b=new Bundle();b.putString("mode",mode);b.putString("expect",wanted);
    var p=new L05Probe();p.onCreate(b);
    if(!wire.equals(p.wire)||a.keys.size()!=keys||(p.finish<0)!=(wire.startsWith("L05_1;")||wire.endsWith("_DISPATCHED")))
        throw new AssertionError(mode+"/"+fault+" -> "+p.wire+" / "+a.keys.size()+" / "+p.finish);
    if(keys==2){
       var d=a.keys.get(0);var u=a.keys.get(1);
       if(d.action()!=0||u.action()!=1||d.down()!=u.down()||u.now()-d.now()!=(held?585:0)
          ||((u.flags()&32)!=0)!=canceled||a.captures!=(fault.equals("warm-two")?5:fault.equals("warm-one")||fault.equals("pending-layout")?4:3))
          throw new AssertionError("pair/authentication");
    }
    tested++;
 }
 public static void main(String[] args){
    String row="DRAWER,T11,N,7,3,1",no="L05_UNWITNESSED";
    check("SELECT",row,"","L05_SHORT_DISPATCHED",2,false,false);
    check("LONG",row,"","L05_LONG_DISPATCHED",2,true,false);
    check("READ",row,"","L05_1;"+row,0,false,false);
    for(String fault:List.of("other-pane","stale-root","other-window","unavailable"))
        check("SELECT",row,fault,"L05_ACTIVATION_LAST_FRAME_CHANGED",0,false,false);
    check("LONG",row,"warm-one","L05_LONG_DISPATCHED",2,true,false);
    check("LONG",row,"warm-two","L05_LONG_DISPATCHED",2,true,false);
    for(String fault:List.of("drawer-expired","carried-owner-lost"))
        check("SELECT",row,fault,"L05_ACTIVATION_WINDOW_LOST",0,false,false);
    check("SELECT",row,"too-many-empty","L05_ACTIVATION_WINDOWS_EMPTY",0,false,false);
    check("SELECT",row,"foreign-after-empty","L05_ACTIVATION_WINDOW_ROOT_SCOPE",0,false,false);
    check("SELECT",row,"foreign-app","L05_ACTIVATION_WINDOW_ROOT_SCOPE",0,false,false);
    check("SELECT",row,"duplicate","L05_ACTIVATION_WINDOW_CONFLICT",0,false,false);
    check("SELECT",row,"no-focus","L05_ACTIVATION_WINDOW_NOT_FOCUSED",0,false,false);
    check("SELECT",row,"no-enumeration","L05_ACTIVATION_WINDOW_LIST_REFUSED",0,false,false);
    check("SELECT",row,"tree-cross-owner","L05_ACTIVATION_WINDOW_TREE_REFUSED",0,false,false);
    check("LONG",row,"pending-layout","L05_LONG_DISPATCHED",2,true,false);
    check("LONG",row,"incomplete-layout","L05_ACTIVATION_SHAPE_INCOMPLETE",0,false,false);
    check("LONG",row,"pair-root-changed","L05_ACTIVATION_ROOT_CHANGED",0,false,false);
    check("LONG",row,"pair-target-changed","L05_ACTIVATION_TARGET_CHANGED",0,false,false);
    check("LONG",row,"late-read","L05_ACTIVATION_SETTLE_DEADLINE",0,false,false);
    check("LONG",row,"timeout-policy","L05_ACTIVATION_LONG_TIMEOUT_RANGE",0,false,false);
    check("SELECT","DRAWER,A12,N,7,3,1","","L05_ACTIVATION_TARGET_CHANGED",0,false,false);
    check("REPEAT",row,"",no,0,false,false);
    check("SELECT",row,"down-refused","L05_ACTIVATION_KEY_NOT_ACKNOWLEDGED",2,false,true);
    check("LONG",row,"up-refused","L05_ACTIVATION_KEY_NOT_ACKNOWLEDGED",2,true,false);
    System.out.println("L05_ACTUAL_JAVA_SCOPED_CENTER "+tested+"/"+tested+"; synthetic API doubles, Android NOT_RUN");
 }
'''
with TemporaryDirectory(prefix="l05-activation-") as tmp:
    work=Path(tmp)
    (work/"Activation.java").write_text(stubs+projection+"\n}\n")
    subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17",
                    "-encoding","UTF-8","-Xlint:all,-options","-Werror","-d",tmp,str(HERE/"L05Facts.java"),
                    str(HERE/"FactsTest.java"),str(work/"Activation.java")],check=True,timeout=20)
    subprocess.run(["java","-cp",tmp,"org.fingmi593.l05proof.Activation"],check=True,timeout=15)
