package org.fingmi593.wholeproof;

import android.app.UiAutomation;
import android.graphics.Rect;
import android.os.SystemClock;
import android.view.InputDevice;
import android.view.KeyEvent;
import android.view.accessibility.AccessibilityNodeInfo;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import static org.fingmi593.wholeproof.RepeatAction.Role;
import static org.fingmi593.wholeproof.RepeatAction.Frame;

/** Re-uses the active window checks without calling or modifying the player. */
final class RepeatAndroid {
    private static final Map<Role,String> IDS=Map.of(
        Role.NEXT,"next",Role.PREV,"prev",Role.PARSE,"parse",Role.PLAYER,"player",
        Role.ROUTE,"fingmiXray",Role.DECODER,"decoder",Role.RESET,"reset",
        Role.REPLAY,"replay",Role.REPEAT,"repeat");
    private record Tile(Role role,int left,int top,int right,int bottom) {
        Tile(Role role,Rect r){this(role,r.left,r.top,r.right,r.bottom);}
    }
    private static Rect bounds(AccessibilityNodeInfo n) {
        var b=new Rect();n.getBoundsInScreen(b);return b;
    }
    private static boolean node(AccessibilityNodeInfo n,int window) {
        return WholeProof.own(n)&&n.getWindowId()==window&&n.isVisibleToUser()&&n.isEnabled();
    }
    private static int focusCount(AccessibilityNodeInfo n,int depth,int[] seen) {
        if(n==null||!n.isVisibleToUser())return 0;
        if(depth>40||++seen[0]>1200)return 2;
        int count=n.isFocused()?1:0;
        for(int i=0;i<n.getChildCount()&&count<2;i++)count+=focusCount(n.getChild(i),depth+1,seen);
        return count;
    }
    static Frame read(UiAutomation ui) {
        var p=OffsetUi.pick(ui);
        if(p==null)return null;
        var root=p.root();
        int window=p.window();
        if(!node(root,window))return null;
        var whole=bounds(root);
        if(!OffsetUi.acceptable(whole)||whole.width()<320||whole.height()<180)return null;
        var overlays=WholeProof.ids(root,"control");
        if(overlays.isEmpty()&&WholeProof.engineReadyFullscreen(ui,window))
            return new Frame(window,root,true,List.of(),null,null,new Tile(null,whole));
        if(overlays.size()!=1||!node(overlays.get(0),window))return null;
        var rails=WholeProof.ids(overlays.get(0),"action");
        if(rails.size()!=1||!node(rails.get(0),window))return null;
        var rail=rails.get(0);
        var rb=bounds(rail);
        if(!OffsetUi.acceptable(rb)||!whole.contains(rb)||rb.width()*100<whole.width()*70)return null;
        var playback=WholeProof.id(root,"progressLayout");
        if(!node(playback,window))return null;
        int full=0;
        for(var child:WholeProof.ids(playback,"video")){
            Rect r=bounds(child);
            if(node(child,window)&&whole.contains(r)&&r.width()*100>=whole.width()*96&&r.height()*100>=whole.height()*96&&!rb.contains(r)) full++;
        }
        if(full!=1)return null;
        var focus=root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
        if(!node(focus,window)||!focus.isFocused()||focusCount(root,0,new int[1])!=1)return null;
        Role focused=null;
        Boolean selection=null;
        var list=new ArrayList<Tile>();
        for(var role:Role.values()){
            var items=WholeProof.ids(rail,IDS.get(role));
            if(items.size()>1)return null;
            if(items.isEmpty())continue;
            var n=items.get(0);
            var b=bounds(n);
            if(!node(n,window)||!OffsetUi.acceptable(b)||!rb.contains(b))continue;
            if(!n.isFocusable()||!n.isClickable())return null;
            if(n.equals(focus)) {
                if(focused!=null||!n.isFocused())return null;
                focused=role;
            }
            list.add(new Tile(role,b));
            if(role==Role.REPEAT) selection=n.isSelected();
        }
        if(focused==null||list.isEmpty())return null;
        list.sort(Comparator.comparingInt(Tile::left));
        for(int i=1;i<list.size();i++){
            var a=list.get(i-1);var b=list.get(i);
            if(a.right()>b.left()||Math.min(a.bottom(),b.bottom())<=Math.max(a.top(),b.top()))return null;
        }
        var roles=new ArrayList<Role>(list.size());
        for(var tile:list)roles.add(tile.role());
        return new Frame(window,root,false,Collections.unmodifiableList(roles),focused,selection,
                List.of(new Tile(null,whole),new Tile(null,rb),List.copyOf(list)));
    }
    static RepeatAction.Result run(UiAutomation ui) throws InterruptedException {
        return RepeatAction.run(new RepeatAction.Wire(){
            public long time(){return SystemClock.uptimeMillis();}
            public Frame read(){return RepeatAndroid.read(ui);}
            public void waitRead(long delay)throws InterruptedException{Thread.sleep(delay);}
            public boolean input(RepeatAction.Key key){
                int code=switch(key){
                    case MENU -> KeyEvent.KEYCODE_MENU;
                    case RIGHT -> KeyEvent.KEYCODE_DPAD_RIGHT;
                    case CENTER -> KeyEvent.KEYCODE_DPAD_CENTER;
                };
                long when=SystemClock.uptimeMillis();
                var down=new KeyEvent(when,when,KeyEvent.ACTION_DOWN,code,0,0,-1,0,0,InputDevice.SOURCE_DPAD);
                boolean d=ui.injectInputEvent(down,true);
                boolean u=ui.injectInputEvent(KeyEvent.changeAction(down,KeyEvent.ACTION_UP),true);
                return d&&u;
            }
        },7800);
    }
}
