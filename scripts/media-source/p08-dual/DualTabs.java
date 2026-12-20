package org.fingmi593.wholeproof;

import android.graphics.Rect;
import android.view.View;
import android.view.accessibility.AccessibilityNodeInfo;
import java.util.ArrayList;
import java.util.List;

/** A separate read-only transit for two-track fixtures; never relaxes the single-track value proof. */
final class DualTabs {
    private static final String[] TABS={"tabAppearance","tabAdjust","tabOffset","tabAdvanced"};
    private static final String[] PANES={"appearance","adjust","offset","advanced"};
    private static final String[] RESET={"reset","subtitleResetAdjust","subtitleResetOffset","subtitleResetAdvanced"};
    private static final List<String> TITLES=List.of("Subtitle settings","字幕設定","字幕设置");
    private static final class Reader {
        final OffsetUi.Picking owner;
        final List<AccessibilityNodeInfo> nodes=new ArrayList<>();
        boolean bad;
        Reader(OffsetUi.Picking owner){this.owner=owner;}
        boolean local(AccessibilityNodeInfo n){
            return n!=null&&n.getWindowId()==owner.window()&&n.isVisibleToUser()&&
                OffsetUi.PKG.equals(String.valueOf(n.getPackageName()));
        }
        void walk(AccessibilityNodeInfo n,int depth){
            if(n==null||!n.isVisibleToUser())return;
            if(bad||nodes.size()>=900||depth>40||!local(n)||n.getChildCount()>100){bad=true;return;}
            nodes.add(n);
            for(int i=0;i<n.getChildCount()&&!bad;i++)walk(n.getChild(i),depth+1);
        }
        AccessibilityNodeInfo one(String id){
            AccessibilityNodeInfo result=null;
            for(var n:nodes)if((OffsetUi.PREFIX+id).equals(n.getViewIdResourceName())){
                if(result!=null){bad=true;return null;}
                result=n;
            }
            return result;
        }
        Stage setup(){
            walk(owner.root(),0);
            if(bad)return null;
            int captions=0;AccessibilityNodeInfo focus=null;
            for(var n:nodes){
                if(n.getText()!=null&&TITLES.contains(String.valueOf(n.getText())))captions++;
                if(n.isFocused()){
                    if(focus!=null)return null;
                    focus=n;
                }
            }
            var group=one("tabGroup");
            if(captions!=1||focus==null||group==null)return null;
            var frame=new Rect();group.getBoundsInScreen(frame);
            if(!OffsetUi.acceptable(frame))return null;
            List<AccessibilityNodeInfo> tabs=new ArrayList<>();
            int active=-1,visible=-1,reset=-1,focused=-1;
            Rect left=null;
            for(int i=0;i<4;i++){
                var tab=one(TABS[i]);var content=one(PANES[i]);var header=one(RESET[i]);
                if(bad||!local(tab)||!tab.isEnabled()||!tab.isFocusable()||!tab.isCheckable()||!tab.isClickable()||
                   !group.equals(tab.getParent()))return null;
                var box=new Rect();tab.getBoundsInScreen(box);
                if(!OffsetUi.acceptable(box)||!frame.contains(box)||box.width()<24||box.height()<20)return null;
                if(left!=null&&(left.top!=box.top||left.bottom!=box.bottom||left.left>=box.left||
                   left.right>=box.right||left.right-box.left>6||
                   Math.max(0,left.right-box.left)*4>=Math.min(left.width(),box.width())))return null;
                left=box;tabs.add(tab);
                if(tab.isChecked()){if(active!=-1)return null;active=i;}
                if(content!=null){if(visible!=-1)return null;visible=i;}
                if(header!=null){if(reset!=-1)return null;reset=i;}
                if(tab.equals(focus))focused=i;
                if(header!=null&&header.equals(focus)){
                    var area=new Rect();header.getBoundsInScreen(area);
                    if(!header.isEnabled()||!header.isFocusable()||!header.isClickable()||
                       !OffsetUi.acceptable(area)||area.bottom>frame.top)return null;
                    focused=i+4;
                }
            }
            if(active<0||active!=visible||active!=reset||
                (focused!=active&&focused!=active+4))return null;
            return new Stage(owner.window(),owner.root(),active,focused>=4,focus,List.copyOf(tabs));
        }
    }
    private record Stage(int window,AccessibilityNodeInfo root,int checked,boolean header,
                         AccessibilityNodeInfo focus,List<AccessibilityNodeInfo> tabs) {}
    record Move(int window,AccessibilityNodeInfo root,int from,int expected,DualFocus.Key key) {}
    static Move next(OffsetUi.Picking owner) {
        var stage=owner==null?null:new Reader(owner).setup();
        if(stage==null||stage.checked()==3&&!stage.header())return null;
        var key=stage.header()?DualFocus.Key.DOWN:DualFocus.Key.RIGHT;
        int expected=stage.header()?stage.checked():stage.checked()+1;
        var candidate=stage.focus().focusSearch(key==DualFocus.Key.DOWN?View.FOCUS_DOWN:View.FOCUS_RIGHT);
        if(candidate==null||candidate.isFocused()||!candidate.equals(stage.tabs().get(expected)))return null;
        return new Move(stage.window(),stage.root(),stage.checked(),expected,key);
    }
    static boolean arrive(Move move,OffsetUi.Picking owner){
        var observed=owner==null?null:new Reader(owner).setup();
        if(move==null||observed==null||observed.window()!=move.window()||!observed.root().equals(move.root())||
           observed.checked()!=move.expected())return false;
        return move.key()==DualFocus.Key.RIGHT&&move.expected()==move.from()+1||
               move.key()==DualFocus.Key.DOWN&&move.expected()==move.from()&&!observed.header();
    }
    static boolean advanced(OffsetUi.Picking owner){
        var observed=owner==null?null:new Reader(owner).setup();
        return observed!=null&&observed.checked()==3&&!observed.header();
    }
}
