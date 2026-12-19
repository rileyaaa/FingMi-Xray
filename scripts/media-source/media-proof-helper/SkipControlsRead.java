package org.fingmi593.wholeproof;

import android.app.UiAutomation;
import android.graphics.Rect;
import android.view.accessibility.AccessibilityNodeInfo;
import java.util.ArrayList;
import java.util.EnumSet;
import java.util.List;

/** Private read-only projection for one ordinary V10 control journey.
 * The outer caller still owns the exact WMS VideoActivity, pid and episode.
 * Node identity is never exported and is valid only inside the UiAutomation session.
 */
final class SkipControlsRead {
    private static final String PKG="com.fongmi.android.tv", PREFIX=PKG+":id/";
    enum Role { NEXT, OP, ED }
    enum Label { NONE, AUTO, OFF, ONE }
    record Box(int l,int t,int r,int b) { }
    record Chip(Role role, Label label, Box area, boolean focused) { }
    record View(boolean fullscreen, Box rail, List<Chip> controls) { }
    record Owned(int window, AccessibilityNodeInfo root, View view) { }

    static Label typed(Role role, CharSequence text) {
        if (role == Role.NEXT) return Label.NONE;
        if (text == null || text.length()>24) return null;
        String s=text.toString();
        if (s.equals("00:01")) return Label.ONE;
        if (role==Role.OP) {
            if (s.equals("OP · Auto")||s.equals("片頭 · 自動")||s.equals("片头 · 自动")) return Label.AUTO;
            if (s.equals("OP · Off")||s.equals("片頭 · 關")||s.equals("片头 · 关")) return Label.OFF;
        } else {
            if (s.equals("ED · Auto")||s.equals("片尾 · 自動")||s.equals("片尾 · 自动")) return Label.AUTO;
            if (s.equals("ED · Off")||s.equals("片尾 · 關")||s.equals("片尾 · 关")) return Label.OFF;
        }
        return null;
    }

    private static Box box(AccessibilityNodeInfo n) {
        var r=new Rect();
        n.getBoundsInScreen(r);
        return OffsetUi.acceptable(r)?new Box(r.left,r.top,r.right,r.bottom):null;
    }

    private static boolean inside(Box scope, Box child) {
        return scope!=null&&child!=null&&scope.l()<=child.l()&&scope.t()<=child.t()&&
            child.r()<=scope.r()&&child.b()<=scope.b();
    }

    private static boolean horizontallyClipped(Box rail, Box child) {
        return rail!=null && child!=null && rail.t()<=child.t() && child.b()<=rail.b()
                && child.l()<rail.r() && rail.l()<child.r() && !inside(rail,child);
    }

    private static final class Scan {
        final int window;
        int count,controls,actions,allFocus;
        boolean bad;
        Box rail;
        List<Chip> items=new ArrayList<>();
        EnumSet<Role> roles=EnumSet.noneOf(Role.class);

        Scan(int window){this.window=window;}

        void visit(AccessibilityNodeInfo n,int depth,boolean inControl,boolean inRail) {
            if (bad||n==null||!n.isVisibleToUser())return;
            if (++count>1200||depth>40||n.getWindowId()!=window||!PKG.equals(String.valueOf(n.getPackageName()))) {
                bad=true;return;
            }
            String id=n.getViewIdResourceName();
            if (n.isFocused())allFocus++;
            if ((PREFIX+"control").equals(id)){
                if (++controls!=1){ bad=true;return; }
                inControl=true;
            }
            if ((PREFIX+"action").equals(id)){
                if (++actions!=1||!inControl||box(n)==null){ bad=true;return; }
                rail=box(n);inRail=true;
            }
            Role role=(PREFIX+"next").equals(id)?Role.NEXT:(PREFIX+"opening").equals(id)?Role.OP:
                      (PREFIX+"ending").equals(id)?Role.ED:null;
            if (inRail&&role!=null){
                var region=box(n);
                if (!n.isEnabled()||!n.isFocusable()||!n.isClickable()||!roles.add(role)){
                    bad=true;return;
                }
                // The action strip scrolls horizontally. An unfocused
                // recognised chip clipped at its edge is not a candidate
                // for input, but does not erase a fully visible focus.
                // Even clipped copies count for duplicate-role rejection.
                if (!inside(rail,region)){
                    if(n.isFocused()||!horizontallyClipped(rail,region)){bad=true;return;}
                }else{
                    var label=typed(role,n.getText());
                    if(label==null){bad=true;return;}
                    items.add(new Chip(role,label,region,n.isFocused()));
                }
            }
            for (int i=0;i<n.getChildCount()&&!bad;i++){
                var child=n.getChild(i);
                if (child==null){bad=true;return;}
                visit(child,depth+1,inControl,inRail);
            }
        }
    }

    // Only a successfully witnessed active window/root may carry an
    // unready view. No role or focus is authorized by that partial result.
    static Owned sample(UiAutomation ui, boolean checkedFullscreen) {
        var base=OffsetUi.pick(ui); // existing exact active-app, overlay and root guards
        if (base==null) return null;
        var s=new Scan(base.window());
        s.visit(base.root(),0,false,false);
        if (s.bad) return new Owned(base.window(),base.root(),null);
        if (s.controls==0&&s.actions==0&&checkedFullscreen)
            return new Owned(base.window(),base.root(),new View(true,null,List.of()));
        if (s.controls!=1||s.actions!=1||s.rail==null||s.allFocus!=1||
            s.items.stream().filter(Chip::focused).count()!=1)return new Owned(base.window(),base.root(),null);
        return new Owned(base.window(),base.root(),new View(false,s.rail,List.copyOf(s.items)));
    }

    static Owned read(UiAutomation ui,boolean checkedFullscreen) {
        var seen=sample(ui,checkedFullscreen);
        return seen!=null&&seen.view()!=null?seen:null;
    }
    static View pair(Owned a,Owned b) {
        if (a==null||b==null||a.window()!=b.window()||!a.root().equals(b.root())||a.view()==null||!a.view().equals(b.view()))return null;
        return b.view();
    }
}
