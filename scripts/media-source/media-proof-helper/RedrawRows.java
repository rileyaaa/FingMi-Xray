package org.fingmi593.wholeproof;

import android.app.UiAutomation;
import android.graphics.Rect;
import android.view.accessibility.AccessibilityNodeInfo;
import android.view.accessibility.AccessibilityWindowInfo;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.StringJoiner;

/** Read-only synthetic episode row; no key, click, tree dump, pixels or product changes. */
final class RedrawRows {
    static final String MODE = "V10_REDRAW_ROWS";
    static final String PREFIX = "V10_REDRAW_ROW_READY;";
    private static final String[] EP = {"Atlas Episode One","Atlas Episode Two","Atlas Episode Three"};

    private record Card(AccessibilityNodeInfo view, Rect rect, int number) {}
    private record Read(AccessibilityNodeInfo root, AccessibilityNodeInfo layout, AccessibilityNodeInfo title,
                        AccessibilityNodeInfo rail, AccessibilityNodeInfo video, AccessibilityNodeInfo flag,
                        AccessibilityNodeInfo focus,List<Card> cards,String wire) {}

    private static boolean under(AccessibilityNodeInfo node, AccessibilityNodeInfo wanted, int window) {
        for (int i=0; i<28 && WholeProof.own(node) && node.getWindowId()==window; i++, node=node.getParent())
            if (node.equals(wanted)) return true;
        return false;
    }
    private static Rect box(AccessibilityNodeInfo n, int window, Rect within) {
        if (!WholeProof.own(n) || !n.isEnabled() || n.getWindowId()!=window) return null;
        Rect r=new Rect();
        n.getBoundsInScreen(r);
        return r.isEmpty() || r.left<0 || r.top<0 || r.right>4096 || r.bottom>4096 ||
                within!=null && !within.contains(r) ? null : r;
    }
    private static boolean text(AccessibilityNodeInfo n, String value) {
        return n.getText()!=null && value.contentEquals(n.getText());
    }
    private static String wire(Rect r) { return r.left+","+r.top+","+r.right+","+r.bottom; }

    private static Read once(UiAutomation ui) {
        var root=ui.getRootInActiveWindow();
        if (!WholeProof.own(root) || root.getWindowId()<=0) return null;
        int window=root.getWindowId();
        var windows=ui.getWindows();
        AccessibilityWindowInfo active=null;
        for (var w:windows) {
            if (w.getId()==window) {
                if (active!=null || w.getType()!=AccessibilityWindowInfo.TYPE_APPLICATION || !w.isActive() || !w.isFocused()) return null;
                active=w;
            } else if (w.isActive() || w.isFocused()) return null;
        }
        if (active==null || !root.equals(active.getRoot())) return null;
        Rect viewport=new Rect();
        active.getBoundsInScreen(viewport);
        Rect frame=box(root,window,viewport);
        if (frame==null || frame.width()<320 || frame.height()<180) return null;
        for (var w:windows) if (w.getId()!=window && w.getLayer()>=active.getLayer() &&
                w.getType()==AccessibilityWindowInfo.TYPE_APPLICATION) {
            Rect other=new Rect(); w.getBoundsInScreen(other);
            if (Rect.intersects(frame,other)) return null;
        }

        var layout=WholeProof.id(root,"progressLayout");
        var area=box(layout,window,frame);
        if (area==null || !under(layout,root,window) || !WholeProof.ids(layout,"control").isEmpty() ||
                !WholeProof.ids(layout,"error").isEmpty()) return null;
        var rail=WholeProof.id(layout,"episode");
        var video=WholeProof.id(layout,"video");
        var flag=WholeProof.id(layout,"flag");
        Rect rr=box(rail,window,area), vr=box(video,window,area), fr=box(flag,window,area);
        if (rr==null || vr==null || fr==null || !video.isFocusable() ||
                fr.bottom>rr.top || vr.width()>=frame.width() ||
                !under(rail,layout,window) || !under(video,layout,window) || !under(flag,layout,window)) return null;
        AccessibilityNodeInfo title=null;
        for (var n:WholeProof.ids(layout,"name")) if (text(n,"Atlas Series 593")) {
            if (title!=null) return null;
            title=n;
        }
        if (box(title,window,area)==null || !under(title,layout,window)) return null;

        var items=new ArrayList<Card>();
        var known=WholeProof.ids(rail,"text");
        if (known.size()!=3) return null;
        int wanted=0, selected=0;
        for (var n:known) {
            Rect r=box(n,window,rr);
            if (r==null || !n.isFocusable() || !n.isClickable() || !under(n,rail,window)) return null;
            int choice=0;
            for (int i=0; i<EP.length; i++) if (text(n,EP[i])) choice=i+1;
            if (choice==0 || (wanted & (1<<choice))!=0) return null;
            wanted |= 1<<choice; items.add(new Card(n,r,choice));
            if (n.isSelected()) {
                if (selected!=0) return null;
                selected=choice;
            }
        }
        if (wanted!=14 || selected==0) return null;
        items.sort(Comparator.comparingInt(item->item.rect().left));
        for (int i=0; i<items.size(); i++) {
            var item=items.get(i);
            if (item.number()!=i+1) return null;
            if (i>0) {
                Rect prior=items.get(i-1).rect(), next=item.rect();
                if (prior.right>next.left || Math.max(prior.top,next.top)>=Math.min(prior.bottom,next.bottom)) return null;
            }
        }
        var focus=root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
        if (box(focus,window,frame)==null || !focus.isFocused() || !focus.isFocusable() || !under(focus,root,window)) return null;
        String focusWire=null;
        if (focus.equals(video)) focusWire="V";
        else if (under(focus,flag,window) && (WholeProof.PREFIX+"text").equals(focus.getViewIdResourceName()) &&
                text(focus,"AtlasFixture") && focus.isClickable() && box(focus,window,fr)!=null) focusWire="F";
        else for (var item:items) if (focus.equals(item.view())) focusWire="E"+item.number();
        if (focusWire==null) return null;

        var join=new StringJoiner("/");
        join.add(wire(frame)); join.add(wire(rr));
        for (var item:items) join.add(wire(item.rect()));
        return new Read(root,layout,title,rail,video,flag,focus,List.copyOf(items),
                PREFIX+window+";"+selected+";"+focusWire+";"+join);
    }

    static String read(UiAutomation ui) throws InterruptedException {
        Read one=null;
        for (int i=0; i<8; i++) {
            Thread.sleep(125);
            var next=once(ui);
            if (one!=null) return one.equals(next) ? next.wire() : "V10_REDRAW_ROW_CHANGED";
            one=next;
        }
        return "V10_REDRAW_ROW_NOT_READY";
    }
}
