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
    private static Frame read(UiAutomation ui){
        var root=ui.getRootInActiveWindow();
        if(root==null || root.getWindowId()<=0 || !owns(root,root.getWindowId()))return null;
        int w=root.getWindowId();
        AccessibilityWindowInfo host=null;
        var windows=ui.getWindows();
        for(var win:windows){
            if(win.getId()==w){
                if(host!=null || win.getType()!=AccessibilityWindowInfo.TYPE_APPLICATION || !win.isActive() ||
                        !win.isFocused() || !root.equals(win.getRoot()))return null;
                host=win;
            }else if(win.isActive() || win.isFocused())return null;
        }
        if(host==null)return null;
        var outer=new Rect();host.getBoundsInScreen(outer);
        if(outer.width()<320 || outer.height()<180)return null;
        for(var win:windows)if(win.getId()!=w&&win.getLayer()>=host.getLayer()&&
                win.getType()==AccessibilityWindowInfo.TYPE_APPLICATION){
            var box=new Rect();win.getBoundsInScreen(box);
            if(Rect.intersects(outer,box))return null;
        }
        var layouts=role(root,"progressLayout",w);
        if(layouts.size()!=1)return null;
        var body=layouts.get(0);
        if(!bounds(body).inside(area(outer))||!role(body,"control",w).isEmpty()||
                !role(body,"error",w).isEmpty())return null;
        var names=role(body,"name",w).stream().filter(n->FlagStrip.SHOW.equals(txt(n))).toList();
        var rows=role(body,"flag",w);
        if(names.size()!=1||rows.size()!=1||!under(names.get(0),body,w)||!bounds(names.get(0)).inside(bounds(body)))return null;
        var row=rows.get(0);
        if(!under(row,body,w)||!bounds(row).inside(bounds(body)))return null;
        var focus=root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
        if(focus==null||!owns(focus,w)||!focus.isFocused()||!under(focus,root,w))return null;
        var flat=role(row,"text",w);
        if(flat.size()!=4||flat.stream().anyMatch(n->!under(n,row,w)))return null;
        var boxes=flat.stream().map(n->new FlagStrip.Cell(txt(n),bounds(n),n.isSelected(),
                    n.equals(focus)&&n.isFocused(),n.isClickable()&&n.isFocusable()))
                    .sorted(Comparator.comparingInt(n->n.area().l())).toList();
        var shape=FlagStrip.accept(bounds(row),area(outer),boxes);
        if(shape==null||shape.focused()<0&&under(focus,row,w))return null;
        return new Frame(w,root,row,shape);
    }
    static String stable(UiAutomation ui){
        long started=SystemClock.uptimeMillis();
        var first=read(ui);
        if(first==null)return null;
        SystemClock.sleep(105);
        var after=read(ui);
        if(after==null||!first.equals(after)||SystemClock.uptimeMillis()-started>1700)return null;
        return after.shape().wire();
    }
    private FlagStripRead(){}
}
