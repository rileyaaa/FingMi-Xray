package org.fingmi593.wholeproof;

import android.app.UiAutomation;
import android.graphics.Rect;
import android.os.SystemClock;
import android.view.InputDevice;
import android.view.KeyCharacterMap;
import android.view.KeyEvent;
import android.view.ViewConfiguration;
import android.view.accessibility.AccessibilityNodeInfo;
import java.util.ArrayList;
import java.util.List;
import static org.fingmi593.wholeproof.A04HeldGesture.Loss.*;

/** Exact seeded TV Home cards only; never a tap, another activity or a second press. */
final class A04OwnedHistoryHold {
    static final String MODE="A04_HISTORY_HELD_OK";
    static final String SITE="Atlas Home Focus 593", NORTH="Atlas Watched North", SOUTH="Atlas Watched South";
    private record Owner(int window, AccessibilityNodeInfo root, AccessibilityNodeInfo row,
                         AccessibilityNodeInfo north, AccessibilityNodeInfo south, boolean northFocused) {}
    private record Card(AccessibilityNodeInfo view,AccessibilityNodeInfo row, boolean badge) {}
    private static boolean belongs(AccessibilityNodeInfo n,int window) {
        return WholeProof.own(n)&&n.getWindowId()==window;
    }
    private static boolean text(AccessibilityNodeInfo n,String value) {
        return n!=null&&n.getText()!=null&&value.contentEquals(n.getText());
    }
    private static boolean contains(AccessibilityNodeInfo outer,AccessibilityNodeInfo inner) {
        Rect a=new Rect(),b=new Rect();
        outer.getBoundsInScreen(a);inner.getBoundsInScreen(b);
        return !a.isEmpty()&&!b.isEmpty()&&a.contains(b);
    }
    private static Card card(AccessibilityNodeInfo grid,String show,int window) {
        // Avoid newer Stream methods on the actual Android 11 runtime.
        var names=new ArrayList<AccessibilityNodeInfo>();
        for (var n:WholeProof.ids(grid,"name")) if(text(n,show)) names.add(n);
        if(names.size()!=1||!belongs(names.get(0),window))return null;
        var label=names.get(0);
        AccessibilityNodeInfo node=label,view=null,row=null;
        for(int i=0;i<10&&belongs(node,window)&&!node.equals(grid);i++,node=node.getParent()){
            if(view==null&&node.isClickable())view=node;
            if((WholeProof.PREFIX+"row_content").equals(node.getViewIdResourceName())){row=node;break;}
        }
        if(view==null||row==null||view.equals(row)||!view.isEnabled()||!view.isFocusable()||!view.isLongClickable()
              ||!contains(grid,view)||!contains(view,label))return null;
        var site=WholeProof.id(view,"site");
        if(!belongs(site,window)||!text(site,SITE)||!contains(view,site))return null;
        List<AccessibilityNodeInfo> marked=WholeProof.ids(view,"delete");
        if(marked.size()>1||!marked.isEmpty()&&(!belongs(marked.get(0),window)||!contains(view,marked.get(0))))return null;
        return new Card(view,row,!marked.isEmpty());
    }
    private record Observation(A04HeldGesture.View<Owner> view,A04HeldGesture.Loss loss) {}
    private static Observation unavailable(A04HeldGesture.Loss loss){return new Observation(null,loss);}
    private static Observation observe(UiAutomation ui) {
        var front=WholeProof.foreground(ui);
        var root=front.root();
        int id=front.id();
        if(!"ACTIVE_TARGET".equals(front.status())||id<0||!belongs(root,id))
            return unavailable(HOLD_FOREGROUND_NOT_WITNESSED);
        if(!WholeProof.ids(root,"toolbar").isEmpty())return unavailable(HOLD_TOOLBAR_RETURNED);
        var grid=WholeProof.id(root,"recycler");
        if(!belongs(grid,id))return unavailable(HOLD_GRID_NOT_WITNESSED);
        var a=card(grid,NORTH,id); var b=card(grid,SOUTH,id);
        if(a==null||b==null||a.view().equals(b.view())||!a.row().equals(b.row()))
            return unavailable(HOLD_CARD_ROLES_NOT_WITNESSED);
        int badgeCount=(a.badge()?1:0)+(b.badge()?1:0);
        if(WholeProof.ids(grid,"delete").size()!=badgeCount)return unavailable(HOLD_BADGES_NOT_WITNESSED);
        var focus=root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
        if(!belongs(focus,id)||!focus.isFocused()||!focus.equals(a.view())&&!focus.equals(b.view()))
            return unavailable(HOLD_INPUT_FOCUS_NOT_WITNESSED);
        if(!root.equals(ui.getRootInActiveWindow()))return unavailable(HOLD_ROOT_CHANGED);
        var sight=new A04HeldGesture.View<>(new Owner(id,root,a.row(),a.view(),b.view(),focus.equals(a.view())),
               switch(badgeCount){
                   case 0->A04HeldGesture.Stage.NORMAL;
                   case 1->A04HeldGesture.Stage.PARTIAL_EDIT;
                   case 2->A04HeldGesture.Stage.EDITING;
                   default->A04HeldGesture.Stage.UNWITNESSED;
               });
        return new Observation(sight,null);
    }
    private static A04HeldGesture.View<Owner> read(UiAutomation ui){return observe(ui).view();}
    private static A04HeldGesture.Loss ownerLoss(Owner before,Owner after){
        if(before.window()!=after.window())return HOLD_WINDOW_CHANGED;
        if(!before.root().equals(after.root()))return HOLD_ROOT_CHANGED;
        if(!before.row().equals(after.row()))return HOLD_ROW_CHANGED;
        if(!before.north().equals(after.north())||!before.south().equals(after.south()))return HOLD_CARD_INSTANCES_CHANGED;
        if(before.northFocused()!=after.northFocused())return HOLD_CARD_FOCUS_CHANGED;
        return HOLD_OWNER_NOT_WITNESSED;
    }
    static String run(UiAutomation ui) {
        return A04HeldGesture.run(new A04HeldGesture.Device<Owner>() {
            public long now(){return SystemClock.uptimeMillis();}
            public long longPressTimeout(){return ViewConfiguration.getLongPressTimeout();}
            private Observation last;
            public A04HeldGesture.View<Owner> read(){last=observe(ui);return last.view();}
            public A04HeldGesture.Loss explainLoss(A04HeldGesture.View<Owner> before,A04HeldGesture.View<Owner> after){
                if(after==null) return last==null?HOLD_OWNER_NOT_WITNESSED:last.loss();
                if(after.owner()==null) return HOLD_OWNER_NOT_WITNESSED;
                return ownerLoss(before.owner(),after.owner());
            }
            private boolean event(long start,int action,int flags){
                var event=new KeyEvent(start,now(),action,KeyEvent.KEYCODE_DPAD_CENTER,0,0,
                    KeyCharacterMap.VIRTUAL_KEYBOARD,0,flags,InputDevice.SOURCE_DPAD);
                return ui.injectInputEvent(event,true);
            }
            public boolean down(long t){return event(t,KeyEvent.ACTION_DOWN,0);}
            public boolean up(long t,boolean canceled){return event(t,KeyEvent.ACTION_UP,canceled?KeyEvent.FLAG_CANCELED:0);}
            public void pause(long millis)throws InterruptedException{Thread.sleep(millis);}
        });
    }
}
