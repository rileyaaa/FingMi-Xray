package org.fingmi593.wholeproof;

import android.app.UiAutomation;
import android.graphics.Rect;
import android.os.SystemClock;
import android.view.accessibility.AccessibilityNodeInfo;
import android.view.accessibility.AccessibilityWindowInfo;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;

// Read-only; actuator remains the already verified stock normal TV key path.
final class FlagStripRead {
    private static final String APP="com.fongmi.android.tv";
    private static final class Unwitnessed extends RuntimeException {
        final String reason;
        Unwitnessed(String reason){this.reason=reason;}
    }
    private static Unwitnessed refuse(String name){return new Unwitnessed("V04_FLAG_READ_"+name);}
    record Frame(int window,AccessibilityNodeInfo root, AccessibilityNodeInfo row,FlagStrip.Shape shape) {}
    private static boolean owns(AccessibilityNodeInfo n,int window){
        return n!=null && n.getWindowId()==window && APP.contentEquals(n.getPackageName()==null?"":n.getPackageName())
                && n.isVisibleToUser() && n.isEnabled();
    }
    private static String txt(AccessibilityNodeInfo n){return n.getText()==null?"":n.getText().toString();}
    private static List<AccessibilityNodeInfo> role(AccessibilityNodeInfo n,String id,int window) {
        var result=new ArrayList<AccessibilityNodeInfo>();
        for(var item:n.findAccessibilityNodeInfosByViewId(APP+":id/"+id))if(owns(item,window))result.add(item);
        return result;
    }
    private static FlagStrip.Area area(Rect r){return new FlagStrip.Area(r.left,r.top,r.right,r.bottom);}
    private static FlagStrip.Area bounds(AccessibilityNodeInfo n){
        Rect r=new Rect();n.getBoundsInScreen(r);return area(r);
    }
    private static boolean under(AccessibilityNodeInfo n,AccessibilityNodeInfo parent,int window) {
        for(int i=0;i<18 && owns(n,window);i++,n=n.getParent())if(n.equals(parent))return true;
        return false;
    }
    private static Frame read(UiAutomation ui,AccessibilityNodeInfo root,boolean initial){
        if(root==null)throw refuse(initial?"ROOT_NOT_RETURNED":"ROOT_LOST_ON_READBACK");
        int w=root.getWindowId();
        if(w<=0)throw refuse("ROOT_WINDOW_ID");
        if(!APP.contentEquals(root.getPackageName()==null?"":root.getPackageName()))throw refuse("ROOT_PACKAGE");
        if(!root.isVisibleToUser())throw refuse("ROOT_NOT_VISIBLE");
        if(!root.isEnabled())throw refuse("ROOT_DISABLED");
        AccessibilityWindowInfo host=null;
        var windows=ui.getWindows();
        for(var win:windows){
            if(win.getId()==w){
                if(host!=null || win.getType()!=AccessibilityWindowInfo.TYPE_APPLICATION || !win.isActive() ||
                        !win.isFocused() || !root.equals(win.getRoot()))throw refuse("WINDOW");
                host=win;
            }else if(win.isActive() || win.isFocused())throw refuse("WINDOW");
        }
        if(host==null)throw refuse("WINDOW");
        var outer=new Rect();host.getBoundsInScreen(outer);
        if(outer.width()<320 || outer.height()<180)throw refuse("OUTER_BOUNDS");
        for(var win:windows)if(win.getId()!=w&&win.getLayer()>=host.getLayer()&&
                win.getType()==AccessibilityWindowInfo.TYPE_APPLICATION){
            var box=new Rect();win.getBoundsInScreen(box);
            if(Rect.intersects(outer,box))throw refuse("OCCLUDED");
        }
        var layouts=role(root,"progressLayout",w);
        if(layouts.size()!=1)throw refuse("BODY");
        var body=layouts.get(0);
        if(!bounds(body).inside(area(outer))||!role(body,"control",w).isEmpty()||
                !role(body,"error",w).isEmpty())throw refuse("BODY");
        // Stream.toList() requires API 34; this directly dexed helper runs on API 30.
        var names=new ArrayList<AccessibilityNodeInfo>();
        for(var name:role(body,"name",w))if(FlagStrip.SHOW.equals(txt(name)))names.add(name);
        var rows=role(body,"flag",w);
        if(names.size()!=1||rows.size()!=1||!under(names.get(0),body,w)||!bounds(names.get(0)).inside(bounds(body)))throw refuse("TITLE_OR_ROW");
        var row=rows.get(0);
        if(!under(row,body,w)||!bounds(row).inside(bounds(body)))throw refuse("ROW_BOUNDS");
        var focus=root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
        if(focus==null||!owns(focus,w)||!focus.isFocused()||!under(focus,root,w))throw refuse("INPUT_FOCUS");
        var flat=role(row,"text",w);
        if(flat.size()!=4)throw refuse("CELL_SET");
        for(var cell:flat)if(!under(cell,row,w))throw refuse("CELL_SET");
        var boxes=new ArrayList<FlagStrip.Cell>(4);
        for(var n:flat)boxes.add(new FlagStrip.Cell(txt(n),bounds(n),n.isSelected(),
                n.equals(focus)&&n.isFocused(),n.isClickable()&&n.isFocusable()));
        boxes.sort(Comparator.comparingInt(n->n.area().l()));
        var shape=FlagStrip.accept(bounds(row),area(outer),boxes);
        if(shape==null)throw refuse("CELL_EVIDENCE");
        if(shape.focused()<0&&under(focus,row,w))throw refuse("ROW_FOCUS");
        return new Frame(w,root,row,shape);
    }
    static String stable(UiAutomation ui){
        long started=SystemClock.uptimeMillis();
        try {
            // A newly connected UiAutomation can briefly have no active root.
            // Wait only for absence, never for an unrelated or disabled window.
            // The WMS owner and two exact accessibility roots still have to agree.
            var root=ui.getRootInActiveWindow();
            for(int attempt=0;root==null&&attempt<4;attempt++){
                SystemClock.sleep(125);
                root=ui.getRootInActiveWindow();
            }
            var first=read(ui,root,true);
            SystemClock.sleep(105);
            var after=read(ui,ui.getRootInActiveWindow(),false);
            if(!first.equals(after)||SystemClock.uptimeMillis()-started>1700)return "V04_FLAG_READ_UNSTABLE";
            return after.shape().wire();
        } catch (Unwitnessed failure) {
            return failure.reason;
        }
    }
    private FlagStripRead(){}
}
