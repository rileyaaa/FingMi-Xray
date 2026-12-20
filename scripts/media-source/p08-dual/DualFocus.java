package org.fingmi593.wholeproof;

import android.app.UiAutomation;
import android.graphics.Rect;
import android.view.accessibility.AccessibilityNodeInfo;
import android.view.View;
import java.util.ArrayList;
import java.util.EnumMap;
import java.util.List;

/** P08 optional stock Advanced route. Only observes actual input focus; never sends a key. */
final class DualFocus {
    enum Goal { SELECT, OFF }
    enum Role { TAB, DEFAULT, OFF, AUTO, SELECT, TRACK, UNKNOWN }
    enum Key {
        UP(View.FOCUS_UP), DOWN(View.FOCUS_DOWN), LEFT(View.FOCUS_LEFT), RIGHT(View.FOCUS_RIGHT),
        CENTER(-1);
        final int direction;
        Key(int direction){this.direction=direction;}
    }
    private record Anchor(int window, AccessibilityNodeInfo root) {}
    record Decision(Anchor anchor, DualModes.Mode mode, Role from, Role to, Key key, boolean namedTrack) {}
    private record Stable(OffsetUi.Picking owner, Decision decision) {}
    private final OffsetUi.Picking owner;
    private final EnumMap<Role,AccessibilityNodeInfo> known=new EnumMap<>(Role.class);
    private final List<AccessibilityNodeInfo> focus=new ArrayList<>();
    private boolean bad;
    private int checked;

    private DualFocus(OffsetUi.Picking owner){this.owner=owner;}
    private boolean local(AccessibilityNodeInfo n){
        return n!=null&&n.getWindowId()==owner.window()&&n.isVisibleToUser()&&
            OffsetUi.PKG.equals(String.valueOf(n.getPackageName()));
    }
    private static String id(AccessibilityNodeInfo n){
        return n==null?"":String.valueOf(n.getViewIdResourceName());
    }
    private static boolean id(AccessibilityNodeInfo n,String name){
        return (OffsetUi.PREFIX+name).equals(id(n));
    }
    private static Rect area(AccessibilityNodeInfo n){
        var rect=new Rect();n.getBoundsInScreen(rect);return rect;
    }
    private Role role(AccessibilityNodeInfo n){
        if(id(n,"tabAdvanced")&&id(n.getParent(),"tabGroup"))return Role.TAB;
        if(id(n.getParent(),"secondaryGroup")){
            if(id(n,"secondaryDefault"))return Role.DEFAULT;
            if(id(n,"secondaryOff"))return Role.OFF;
            if(id(n,"secondaryAuto"))return Role.AUTO;
            if(id(n,"secondarySelect"))return Role.SELECT;
        }
        if(id(n.getParent(),"secondaryTrackGroup")&&n.isChecked()){
            var title=n.getText();
            if("Atlas Secondary South".contentEquals(title==null?"":title)||
                "Spanish".contentEquals(title==null?"":title))return Role.TRACK;
        }
        return Role.UNKNOWN;
    }
    private void walk(AccessibilityNodeInfo n,int depth){
        if(n==null||!n.isVisibleToUser())return;
        if(bad||depth>40||++checked>900||!local(n)||n.getChildCount()>100){bad=true;return;}
        if(n.isFocused())focus.add(n);
        Role r=role(n);
        if(r!=Role.UNKNOWN){
            if(!n.isEnabled()||!n.isFocusable()||!n.isClickable()||!OffsetUi.acceptable(area(n))||
                known.put(r,n)!=null){bad=true;return;}
        }
        for(int i=0;i<n.getChildCount()&&!bad;i++)walk(n.getChild(i),depth+1);
    }
    private static boolean modeRole(Role r){return r.ordinal()>=Role.DEFAULT.ordinal()&&r.ordinal()<=Role.SELECT.ordinal();}
    private Decision plan(Goal goal){
        var shape=DualModes.read(owner);
        if(shape==null)return null;
        walk(owner.root(),0);
        if(bad||focus.size()!=1||!known.containsKey(Role.TAB)||
           !known.containsKey(Role.DEFAULT)||!known.containsKey(Role.OFF)||
           !known.containsKey(Role.AUTO)||!known.containsKey(Role.SELECT)||
           known.containsKey(Role.TRACK)!=shape.ownSelectedTrack())return null;
        Role from=role(focus.get(0));
        if(from==Role.UNKNOWN||!focus.get(0).equals(known.get(from)))return null;
        Role target=goal==Goal.SELECT?Role.SELECT:Role.OFF;
        // Don't press CENTER again merely to witness an already checked mode.
        if(shape.mode().name().equals(goal.name()))return null;
        if(goal==Goal.SELECT&&shape.mode()!=DualModes.Mode.DEFAULT)return null;
        if(goal==Goal.OFF&&shape.mode()!=DualModes.Mode.SELECT)return null;
        if(from==target)return new Decision(new Anchor(owner.window(),owner.root()),shape.mode(),from,target,Key.CENTER,shape.ownSelectedTrack());
        Key direction=from==Role.TAB?Key.DOWN:from==Role.TRACK?Key.UP:
            from.ordinal()<target.ordinal()?Key.RIGHT:Key.LEFT;
        var predicted=focus.get(0).focusSearch(direction.direction);
        if(!local(predicted))return null;
        Role to=role(predicted);
        if(!modeRole(to)||!predicted.equals(known.get(to))||predicted.isFocused())return null;
        if(modeRole(from)&&Math.abs(to.ordinal()-from.ordinal())!=1)return null;
        if(modeRole(from)&&Math.abs(target.ordinal()-to.ordinal())>=Math.abs(target.ordinal()-from.ordinal()))return null;
        return new Decision(new Anchor(owner.window(),owner.root()),shape.mode(),from,to,direction,shape.ownSelectedTrack());
    }
    static Decision read(OffsetUi.Picking owner,Goal goal){
        return owner==null||goal==null?null:new DualFocus(owner).plan(goal);
    }
    static Decision stable(UiAutomation ui,Goal goal) throws InterruptedException {
        Stable previous=null;
        for(int i=0;i<4;i++){
            var owner=OffsetUi.pick(ui);
            var seen=read(owner,goal);
            var end=OffsetUi.pick(ui);
            if(owner!=null&&owner.equals(end)&&seen!=null){
                var current=new Stable(owner,seen);
                if(current.equals(previous))return seen;
                previous=current;
            }else previous=null;
            Thread.sleep(120);
        }
        return null;
    }
    /** After exactly one external ordinary key, success still requires a fresh read. */
    static boolean confirms(Decision action,OffsetUi.Picking afterRoot){
        if(action==null||afterRoot==null||
            !action.anchor().equals(new Anchor(afterRoot.window(),afterRoot.root())))return false;
        var after=DualModes.read(afterRoot);
        var reader=new DualFocus(afterRoot);
        reader.walk(afterRoot.root(),0);
        if(after==null||reader.bad||reader.focus.size()!=1)return false;
        Role focus=reader.role(reader.focus.get(0));
        if(focus==Role.UNKNOWN||!reader.focus.get(0).equals(reader.known.get(focus)))return false;
        if(action.key()==Key.CENTER){
            return (action.from()==Role.SELECT&&action.mode()==DualModes.Mode.DEFAULT&&action.to()==Role.SELECT&&
                    after.mode()==DualModes.Mode.SELECT&&after.ownSelectedTrack()&&
                    (focus==Role.SELECT||focus==Role.TRACK))||
                   (action.from()==Role.OFF&&action.mode()==DualModes.Mode.SELECT&&action.to()==Role.OFF&&
                    after.mode()==DualModes.Mode.OFF&&!after.ownSelectedTrack()&&focus==Role.OFF);
        }
        return after.mode()==action.mode()&&after.ownSelectedTrack()==action.namedTrack()&&focus==action.to();
    }
}
