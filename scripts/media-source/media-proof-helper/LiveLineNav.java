package org.fingmi593.wholeproof;

import java.util.List;
import java.util.Set;

/** Ordinary focus navigation on one owned live-control strip. Never chooses another chip. */
final class LiveLineNav {
    static final Set<String> ORDINARY=Set.of("config","home","playPause","line","player","decoder","speed","scale");
    enum Key { LEFT, RIGHT, CENTER, REFUSED }
    record Slot(String id, int lo, int hi, boolean focused, boolean active, boolean own) {}
    // If a correct control is already visible, do not wait for that same
    // control to disappear or press Menu and risk dismissing it. An owner
    // change never continues a pending navigation.
    static final class Entry {
        enum Step { WAIT, PANEL, MENU, WRONG_WINDOW }
        private int window=-1,clear=0;
        private boolean seenPanel,menuAttempted;
        Step next(int current,boolean exactPanel,boolean cleanPlayer) {
            if(current<0 || window>=0&&window!=current)return Step.WRONG_WINDOW;
            window=current;
            if(exactPanel){seenPanel=true;clear=0;return Step.PANEL;}
            if(seenPanel||menuAttempted)return Step.WAIT;
            if(!cleanPlayer){clear=0;return Step.WAIT;}
            if(++clear<2)return Step.WAIT;
            menuAttempted=true;
            return Step.MENU;
        }
        boolean entered(){return seenPanel||menuAttempted;}
    }
    static Key plan(List<Slot> ordered,int viewportL,int viewportR,boolean expectedLine) {
        if(!expectedLine||ordered==null||ordered.isEmpty()||ordered.size()>15||viewportL<0||viewportR<=viewportL)
            return Key.REFUSED;
        int focus=-1,goal=-1,prev=-1;
        for(int i=0;i<ordered.size();i++){
            var row=ordered.get(i);
            if(row==null||!row.own||row.lo<0||row.hi<=row.lo||row.lo<prev)return Key.REFUSED;
            prev=row.hi;
            if(row.focused){
                if(focus>=0||!row.active)return Key.REFUSED;
                focus=i;
            }
            if("line".equals(row.id)){
                if(goal>=0||!row.active||row.lo<viewportL||row.hi>viewportR)return Key.REFUSED;
                goal=i;
            }
        }
        if(goal<0||focus<0||!ORDINARY.contains(ordered.get(focus).id))return Key.REFUSED;
        if(focus==goal)return Key.CENTER;
        var next=ordered.get(focus+(focus<goal?1:-1));
        if(!next.active||!ORDINARY.contains(next.id)||next.lo<viewportL||next.hi>viewportR)return Key.REFUSED;
        return focus<goal?Key.RIGHT:Key.LEFT;
    }
}
