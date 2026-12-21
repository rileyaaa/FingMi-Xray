package org.fingmi593.wholeproof;

import android.app.UiAutomation;
import android.graphics.Rect;
import android.os.SystemClock;
import android.view.Display;
import android.view.InputDevice;
import android.view.KeyEvent;
import android.view.accessibility.AccessibilityNodeInfo;
import android.view.accessibility.AccessibilityWindowInfo;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.function.LongSupplier;
import java.util.function.Supplier;
import java.util.regex.Pattern;

/** Normal, single-key, independently scoped test adapter. Ordinary D-pad keys only; no file access or screenshot capture. */
final class AudioFormatPanel {
    private static final String TARGET="com.fongmi.android.tv";
    private static final String PREFIX=TARGET+":id/";
    static final String READ="P06_FORMAT_PANEL_READ";
    static final String REFUSED="P06_FORMAT_PANEL_UNWITNESSED";
    static final String WIRE="P06_FORMAT_PRIVATE;";
    private static final Set<String> TITLES=Set.of("Select audio track","選擇音軌","选择音轨");
    static final String[] LABELS={"Atlas AAC Stereo, Stereo","Atlas AC-3 5.1, 5.1 surround sound",
                                      "Atlas E-AC-3 5.1, 5.1 surround sound"};
    private static final String RATE="(?:0|[1-9][0-9]{0,3})\\.[0-9]{2} Mbps";
    private record LocaleLabels(String delimiter,String stereo,String surround) {}
    // Exact Media3 1.11.1 resources for the three app titles, no partial label
    // or invented channel count, no text crossing partially matching locales.
    private static final java.util.Map<String,LocaleLabels> NAMES=java.util.Map.of(
            "Select audio track",new LocaleLabels(", ","Stereo","5.1 surround sound"),
            "選擇音軌",new LocaleLabels("、","立體聲","5.1 環繞音效"),
            "选择音轨",new LocaleLabels("，","立体声","5.1 环绕声"));
    private static final String[] AUTHORED={"Atlas AAC Stereo","Atlas AC-3 5.1","Atlas E-AC-3 5.1"};
    private static final class Roles {
        static int from(String s,String title) {
            if(s==null||s.length()>96||title==null)return -1;
            var names=NAMES.get(title);
            if(names==null)return -1;
            var separator=names.delimiter();
            for(int i=0;i<AUTHORED.length;i++){
                String exact=AUTHORED[i]+separator+(i==0?names.stereo():names.surround());
                if(s.matches(Pattern.quote(exact)+"(?:"+Pattern.quote(separator)+RATE+")?"))return i;
            }
            return -1;
        }
    }

    record Cell(Object identity,int track,int top,int bottom,boolean selected,boolean focused) {}
    record Focused(Object window,List<Cell> cells) {}
    enum Decision { DECLINE, READ_ONLY, CENTER, UP, DOWN }
    enum Fault { ROOT_MISSING, ROOT_FOREIGN, ROOT_DISAGREES, WINDOW, WINDOW_EMPTY, WINDOW_FOCUS, WINDOW_OCCLUDER, GEOMETRY, DIALOG, DIALOG_TITLE, DIALOG_LIST, DIALOG_DUPLICATE, DIALOG_LAYOUT, INVENTORY, FOREIGN_FOCUS, ROW, LABEL,
                 SELECTION, FOCUS_PENDING, UNSTABLE, DEADLINE, INPUT }
    record Probe(Focused panel,Fault fault) {}
    static Probe no(Fault f){return new Probe(null,f);}
    static Probe waiting(Focused f){return shape(f,false)?new Probe(f,Fault.FOCUS_PENDING):no(Fault.SELECTION);}
    static Probe ready(Focused f){return shape(f)?new Probe(f,null):no(Fault.SELECTION);}
    static String refusal(Fault f){return "P06_FORMAT_REJECT_"+f.name();}

    // The stock dialog temporarily focuses its root until its normal
    // OneShotPreDrawListener focuses the selected row. Do not press a key to
    // force it. The window/rows/geometry/selection may not be replaced while
    // waiting. A label inventory or foreign focus failure is never retried.
    static Probe settled(Supplier<Probe> read, LongSupplier clock, Runnable pause,long end){
        return settled(read,clock,pause,end,false);
    }

    static Probe settled(Supplier<Probe> read, LongSupplier clock, Runnable pause,long end,boolean readOnly){
        if(clock.getAsLong()>=end)return no(Fault.DEADLINE);
        Probe p=read.get();
        // The existing accessibility service-info setup clears the framework cache.
        // Bound only a cold null-root handoff in this owned synthetic dialog; a
        // foreign/invalid root or any loss after admission is never retried.
        for(int i=0;(p.fault()==Fault.ROOT_MISSING||readOnly&&p.fault()==Fault.WINDOW_EMPTY)&&i<2;i++){
            if(clock.getAsLong()>=end)return no(Fault.DEADLINE);
            pause.run();
            if(clock.getAsLong()>=end)return no(Fault.DEADLINE);
            p=read.get();
        }
        Focused admitted=p.panel();
        if(admitted==null)return p;
        for(int i=0;p.fault()==Fault.FOCUS_PENDING&&i<8;i++){
            if(clock.getAsLong()>=end)return no(Fault.DEADLINE);
            pause.run();
            if(clock.getAsLong()>=end)return no(Fault.DEADLINE);
            p=read.get();
            if(p.panel()==null)return p;
            if(!sameExceptFocus(admitted,p.panel()))return no(Fault.UNSTABLE);
        }
        if(p.fault()!=null)return p;
        pause.run();
        if(clock.getAsLong()>=end)return no(Fault.DEADLINE);
        Probe b=read.get();
        Probe c=read.get();
        if(clock.getAsLong()>=end)return no(Fault.DEADLINE);
        if(b.panel()==null)return b;
        if(c.panel()==null)return c;
        return p.equals(b)&&p.equals(c)?p:no(Fault.UNSTABLE);
    }
    static boolean sameExceptFocus(Focused a, Focused b){
        if(!shape(a,false)||!shape(b,false)||!a.window().equals(b.window()))return false;
        for(int i=0;i<3;i++){
            Cell x=a.cells().get(i),y=b.cells().get(i);
            if(!x.identity().equals(y.identity())||x.track()!=y.track()||
               x.top()!=y.top()||x.bottom()!=y.bottom()||x.selected()!=y.selected())return false;
        }
        return true;
    }

    static int role(String s){return Roles.from(s, "Select audio track");}
    static int chosen(Focused playing){
        if(playing==null)return -1;
        for(var c:playing.cells())if(c.selected())return c.track();
        return -1;
    }
    static int focused(Focused playing){
        if(playing==null)return -1;
        for(var c:playing.cells())if(c.focused())return c.track();
        return -1;
    }
    static boolean shape(Focused s){return shape(s,true);}
    static boolean shape(Focused s,boolean focused){
        if(s==null||s.window()==null||s.cells()==null||s.cells().size()!=3)return false;
        int known=0,selected=0,focus=0,below=-1;
        for(var c:s.cells()){
            if(c==null||c.identity()==null||c.track()<0||c.track()>2||
                  c.top()<0||c.bottom()<=c.top()||c.top()<below||(known&(1<<c.track()))!=0)return false;
            below=c.bottom();
            known|=1<<c.track();
            if(c.selected())selected++;
            if(c.focused())focus++;
        }
        return known==7&&selected==1&&(focused?focus==1:focus<=1);
    }
    static Decision plan(Focused a,Focused b,Focused immediately,int target){
        if(!shape(a)||!a.equals(b)||!a.equals(immediately))return Decision.DECLINE;
        if(target==-1||target==chosen(a))return Decision.READ_ONLY;
        int current=-1,want=-1;
        for(int i=0;i<a.cells().size();i++){
            var c=a.cells().get(i);
            if(c.focused())current=i;
            if(c.track()==target)want=i;
        }
        if(want<0||current<0)return Decision.DECLINE;
        return current==want?Decision.CENTER:current<want?Decision.DOWN:Decision.UP;
    }

    private record Window(int id,AccessibilityNodeInfo root,AccessibilityNodeInfo list,AccessibilityNodeInfo pane,Rect bounds) {}
    private static Rect box(AccessibilityNodeInfo n){
        var b=new Rect();n.getBoundsInScreen(b);return b;
    }
    private static boolean own(AccessibilityNodeInfo n,int window){
        return n!=null&&n.isVisibleToUser()&&n.getWindowId()==window&&n.getPackageName()!=null
               &&TARGET.contentEquals(n.getPackageName());
    }
    private static boolean under(AccessibilityNodeInfo node,AccessibilityNodeInfo root,int window){
        for(int i=0;own(node,window)&&i<9;i++,node=node.getParent())if(root.equals(node))return true;
        return false;
    }
    private static AccessibilityNodeInfo one(AccessibilityNodeInfo n,String kind,int w){
        if(!own(n,w))return null;
        AccessibilityNodeInfo only=null;
        for(var child:n.findAccessibilityNodeInfosByViewId(PREFIX+kind)){
            if(!under(child,n,w))continue;
            if(only!=null)return null;
            only=child;
        }
        return only;
    }
    // AppCompat/Material and the Android decor can add visible framework
    // wrappers when INCLUDE_NOT_IMPORTANT_VIEWS is set. Permit the longer
    // chain only for the stock modal pair; require its real binding layout for it.
    private record DialogRole(AccessibilityNodeInfo node,int depth,boolean duplicate) {}
    private static DialogRole dialogRole(AccessibilityNodeInfo root,String kind,int id){
        var found=root.findAccessibilityNodeInfosByViewId(PREFIX+kind);
        if(found==null||found.size()>16)return new DialogRole(null,-1,true);
        AccessibilityNodeInfo only=null; int d=-1;
        for(var node:found){
            int distance=depthToRoot(node,root,id);
            if(distance<0)continue;
            if(only!=null)return new DialogRole(null,-1,true);
            only=node;
            d=distance;
        }
        return new DialogRole(only,d,false);
    }
    private static int depthToRoot(AccessibilityNodeInfo node,AccessibilityNodeInfo root,int id){
        var seen=new java.util.HashSet<AccessibilityNodeInfo>();
        for(int i=0;own(node,id)&&i<=15&&seen.add(node);i++,node=node.getParent()){
            if(root.equals(node))return i;
        }
        return -1;
    }
    private record Owner(AccessibilityNodeInfo root,int id,Rect bounds,int layer,Fault fault) {}
    private static Owner denied(Fault fault){return new Owner(null,-1,null,-1,fault);}
    private static Owner owner(UiAutomation ui){
        // The active-root query and window-ID-root query are separate public API30
        // paths. A null active root is not evidence of a foreign/changed window.
        // Do not inspect content of any other window or use a different display.
        var active=ui.getRootInActiveWindow();
        if(active!=null&&(active.getWindowId()<0||!own(active,active.getWindowId())))
            return denied(Fault.ROOT_FOREIGN);
        var windows=ui.getWindows();
        if(windows==null||windows.isEmpty())return denied(Fault.WINDOW_EMPTY);
        if(windows.size()>20)return denied(Fault.WINDOW);
        AccessibilityWindowInfo focus=null;
        var ids=new java.util.HashSet<Integer>();
        for(var w:windows){
            if(w==null||w.getId()<0||w.getDisplayId()!=Display.DEFAULT_DISPLAY||!ids.add(w.getId()))
                return denied(Fault.WINDOW);
            if(w.isActive()||w.isFocused()){
                if(focus!=null||!w.isActive()||!w.isFocused()||
                     w.getType()!=AccessibilityWindowInfo.TYPE_APPLICATION)return denied(Fault.WINDOW_FOCUS);
                focus=w;
            }
        }
        if(focus==null)return denied(Fault.WINDOW_FOCUS);
        int id=focus.getId();
        if(active!=null&&active.getWindowId()!=id)return denied(Fault.ROOT_DISAGREES);
        Rect bounds=new Rect();focus.getBoundsInScreen(bounds);
        if(bounds.width()<140||bounds.height()<120||bounds.width()>4096||bounds.height()>4096)
            return denied(Fault.GEOMETRY);
        for(var w:windows)if(w.getId()!=id&&w.getLayer()>=focus.getLayer()){
            var r=new Rect();w.getBoundsInScreen(r);
            if(r.isEmpty()||Rect.intersects(bounds,r))return denied(Fault.WINDOW_OCCLUDER);
        }
        // Query precisely the one system-declared active AND input-focused
        // application window; check package/window/visibility before reading nodes.
        var scoped=focus.getRoot();
        if(scoped==null)return denied(active==null?Fault.ROOT_MISSING:Fault.ROOT_DISAGREES);
        if(!own(scoped,id))return denied(Fault.ROOT_FOREIGN);
        if(active!=null&&!active.equals(scoped))return denied(Fault.ROOT_DISAGREES);
        return new Owner(scoped,id,bounds,focus.getLayer(),null);
    }
    private static AccessibilityNodeInfo focusHandoffPane(AccessibilityNodeInfo root,
            AccessibilityNodeInfo title,AccessibilityNodeInfo list,int id,Rect window){
        // dialog_track.xml puts title in its header and recycler immediately
        // under the same content pane. TrackDialog temporarily requests focus
        // for that binding root before handing off to its selected row.
        var header=title.getParent();
        var pane=list.getParent();
        if(!own(header,id)||!own(pane,id)||header.equals(pane)||depthToRoot(pane,root,id)<0||
           !pane.equals(header.getParent())||pane.getChildCount()!=2||
           !header.equals(pane.getChild(0))||!list.equals(pane.getChild(1)))return null;
        var p=box(pane);var h=box(header);var l=box(list);
        return window.contains(p)&&p.contains(h)&&p.contains(l)&&h.contains(box(title))&&h.bottom<=l.top
            ?pane:null;
    }
    private static Probe read(UiAutomation ui){
        var at=owner(ui);
        if(at.fault()!=null)return no(at.fault());
        var root=at.root();
        int id=at.id();
        Rect limit=at.bounds();
        var header=dialogRole(root,"title",id);
        var recycler=dialogRole(root,"recycler",id);
        if(header.duplicate()||recycler.duplicate())return no(Fault.DIALOG_DUPLICATE);
        var title=header.node();
        var list=recycler.node();
        if(title==null)return no(Fault.DIALOG_TITLE);
        if(list==null)return no(Fault.DIALOG_LIST);
        if(title.getText()==null||!TITLES.contains(title.getText().toString())||
             depthToRoot(title,list,id)>=0)return no(Fault.DIALOG_TITLE);
        if(!limit.contains(box(title))||!limit.contains(box(list)))return no(Fault.GEOMETRY);
        if(list.getChildCount()!=3)return no(Fault.INVENTORY);
        var pane=focusHandoffPane(root,title,list,id,limit);
        if((header.depth()>=9||recycler.depth()>=9)&&pane==null)return no(Fault.DIALOG_LAYOUT);
        var click=root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
        boolean pending=click==null||((root.equals(click)||(pane!=null&&pane.equals(click)))&&
                own(click,id)&&click.isFocused());
        if(!pending&&(!under(click,list,id)||!click.isFocused()))return no(Fault.FOREIGN_FOCUS);
        var safe=new ArrayList<Cell>(3);
        var listBox=box(list);
        for(int i=0;i<3;i++){
            var row=list.getChild(i);
            if(!own(row,id)||!row.isFocusable()||!row.isClickable()||!row.isEnabled()||
                !list.equals(row.getParent()))return no(Fault.ROW);
            var label=one(row,"text",id);
            if(label==null||label.isClickable()||label.isFocusable()||!row.equals(label.getParent()))return no(Fault.ROW);
            var bounds=box(row); var labelBox=box(label);
            if(bounds.isEmpty()||labelBox.isEmpty()||!listBox.contains(bounds)||!bounds.contains(labelBox))return no(Fault.GEOMETRY);
            int k=Roles.from(label.getText()==null?null:label.getText().toString(),title.getText().toString());
            if(k<0)return no(Fault.LABEL);
            // Selection is the ROOT state (actual current Track), not the text highlight.
            safe.add(new Cell(row,k,bounds.top,bounds.bottom,row.isSelected(),row.equals(click)&&row.isFocused()));
        }
        var answer=new Focused(new Window(id,root,list,pane,limit),List.copyOf(safe));
        var end=owner(ui);
        if(end.fault()!=null)return no(end.fault()==Fault.WINDOW_EMPTY?Fault.UNSTABLE:end.fault());
        if(!at.equals(end))return no(Fault.UNSTABLE);
        if(!pending&&focused(answer)<0)return no(Fault.FOREIGN_FOCUS);
        return pending?waiting(answer):ready(answer);
    }
    private static boolean send(UiAutomation ui,int code) {
        long at=SystemClock.uptimeMillis();
        var down=new KeyEvent(at,at,KeyEvent.ACTION_DOWN,code,0,0,-1,0,0,InputDevice.SOURCE_DPAD);
        var up=KeyEvent.changeAction(down,KeyEvent.ACTION_UP);
        boolean first=ui.injectInputEvent(down,true),last=ui.injectInputEvent(up,true);
        return first&&last;
    }
    static String android(UiAutomation ui,String mode){
        int target=switch(mode){
            case READ->-1;
            case "P06_FORMAT_AAC"->0;
            case "P06_FORMAT_AC3"->1;
            case "P06_FORMAT_EAC3"->2;
            default->-2;
        };
        if(target==-2)return REFUSED;
        long end=SystemClock.elapsedRealtime()+2100;
        Probe observed=settled(()->read(ui),SystemClock::elapsedRealtime,()->SystemClock.sleep(170),end,target==-1);
        if(observed.fault()!=null)return refusal(observed.fault());
        Focused c=observed.panel();
        var what=plan(c,c,c,target);
        if(SystemClock.elapsedRealtime()>=end)return refusal(Fault.DEADLINE);
        if(what==Decision.DECLINE)return refusal(Fault.UNSTABLE);
        // The numeric readback is private local runner data, not a public receipt or sound claim.
        if(what==Decision.READ_ONLY)return WIRE+chosen(c)+";"+focused(c);
        int key=switch(what){
            case CENTER->KeyEvent.KEYCODE_DPAD_CENTER;
            case UP->KeyEvent.KEYCODE_DPAD_UP;
            case DOWN->KeyEvent.KEYCODE_DPAD_DOWN;
            default->-1;
        };
        Probe immediately=read(ui);
        if(immediately.fault()!=null)return refusal(immediately.fault());
        if(!c.equals(immediately.panel()))return refusal(Fault.UNSTABLE);
        if(SystemClock.elapsedRealtime()>=end)return refusal(Fault.DEADLINE);
        if(key<0||!send(ui,key))return refusal(Fault.INPUT);
        // ACK describes only the completed input pair; never claims that selection took effect.
        return switch(what){
            case CENTER->"P06_FORMAT_ENTER_ACK";
            case UP->"P06_FORMAT_NAV_UP";
            case DOWN->"P06_FORMAT_NAV_DOWN";
            default->REFUSED;
        };
    }
}
