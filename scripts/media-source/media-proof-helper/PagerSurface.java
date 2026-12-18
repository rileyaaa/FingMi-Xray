package org.fingmi593.wholeproof;

import android.graphics.Rect;
import android.app.UiAutomation;
import android.view.accessibility.AccessibilityNodeInfo;
import java.util.*;
import java.util.regex.*;

/** Scope-limited readback for the authored Atlas pageable catalog only. No input. */
final class PagerSurface {
    static final Pattern NAME=Pattern.compile("AtlasPage([12])Card([0-2][0-9]|3[0-5])");
    private static final String CATEGORY="Atlas Pagination";
    record Seen(int window, Object root, Object grid, Object focus,
                int first, int last, int itemPage, int itemNumber, boolean header, int pagerTop){}
    record Label(int page,int number) {}

    static Label identify(String value) {
        if(value==null||value.length()!=16)return null;
        Matcher m=NAME.matcher(value);
        return m.matches()?new Label(Integer.parseInt(m.group(1)),Integer.parseInt(m.group(2))):null;
    }
    static boolean stable(Seen first,Seen now){
        return first!=null&&first.equals(now)&&first.window()>=0&&first.first()>=1&&first.last()<=2&&
               first.itemPage()>=first.first()&&first.itemPage()<=first.last()&&
               first.itemNumber()>=0&&first.itemNumber()<36&&first.pagerTop()>=0&&first.pagerTop()<=4096;
    }
    private static boolean scope(AccessibilityNodeInfo n,int w){
        return WholeProof.own(n)&&n.getWindowId()==w&&n.isEnabled();
    }
    private static Rect box(AccessibilityNodeInfo node){
        Rect r=new Rect();node.getBoundsInScreen(r);return r;
    }
    private static boolean in(AccessibilityNodeInfo child, AccessibilityNodeInfo outer,int w){
        return scope(child,w)&&scope(outer,w)&&!box(child).isEmpty()&&box(outer).contains(box(child));
    }
    private static boolean ancestorOf(AccessibilityNodeInfo child, AccessibilityNodeInfo parent,int w){
        for(int i=0;i<13&&scope(child,w);i++,child=child.getParent())
            if(child.equals(parent))return true;
        return false;
    }
    private static boolean exact(AccessibilityNodeInfo n,int w,String text){
        return scope(n,w)&&n.getText()!=null&&text.contentEquals(n.getText());
    }
    static Seen read(UiAutomation ui){
        var front=WholeProof.foreground(ui);
        int w=front.id();var root=front.root();
        if(!scope(root,w)||!"ACTIVE_TARGET".equals(front.status()))return null;
        var pager=WholeProof.id(root,"pager");
        var grid=WholeProof.id(pager,"recycler");
        if(!in(pager,root,w)||!in(grid,pager,w)||!ancestorOf(grid,pager,w))return null;
        // The established TV catalog witness finds the header outside the
        // pager and its exact category text, not the card's "name" resource.
        AccessibilityNodeInfo header=null;
        for(var node:WholeProof.ids(root,"recycler"))
            if(!ancestorOf(node,pager,w)){
                if(header!=null||!in(node,root,w))return null;
                header=node;
            }
        int pagerTop=box(pager).top-box(root).top;
        if(pagerTop<0||pagerTop>4096)return null;
        if(header!=null){
            AccessibilityNodeInfo category=null;
            for(var node:WholeProof.ids(header,"text"))
                if(exact(node,w,CATEGORY)&&in(node,header,w)){
                    if(category!=null)return null;
                    category=node;
                }
            if(category==null)return null;
        }
        // The production downward row transition deliberately hides the
        // category header and moves the pager toward top. A no-header read
        // here is geometry only, never authorization to start a new test.
        var focus=root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
        if(!in(focus,grid,w)||!focus.isFocused()||!ancestorOf(focus,grid,w))return null;
        Label chosen=null;
        var hits=new HashSet<Label>();
        int first=3,last=0;
        for(var label:WholeProof.ids(grid,"name")){
            CharSequence text=label.getText();
            Label who=identify(text==null?null:text.toString());
            if(who==null)continue;
            // During normal scrolling a neighbouring label can be visible but
            // partly clipped by the grid. It is not page/focus evidence.
            // Still reject duplicate labels even across a clipped edge.
            if(!ancestorOf(label,grid,w)||!hits.add(who))return null;
            boolean inside=in(label,grid,w);
            Rect location=box(label);
            if(!inside&&(location.isEmpty()||!Rect.intersects(location,box(grid))))return null;
            var control=label;
            for(int i=0;i<6&&scope(control,w)&&!control.equals(grid);i++,control=control.getParent()){
                if(control.isClickable()&&control.isFocusable()&&ancestorOf(focus,control,w)){
                    if(!inside||!in(label,control,w)||chosen!=null)return null;
                    chosen=who;break;
                }
            }
            if(inside){
                first=Math.min(first,who.page());last=Math.max(last,who.page());
            }
        }
        return chosen==null?null:new Seen(w,root,grid,focus,first,last,chosen.page(),chosen.number(),header!=null,pagerTop);
    }
}
