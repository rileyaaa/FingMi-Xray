package org.fingmi593.wholeproof;

import android.app.UiAutomation;
import android.graphics.Rect;
import android.os.SystemClock;
import android.view.InputDevice;
import android.view.KeyEvent;
import android.view.accessibility.AccessibilityNodeInfo;
import android.view.accessibility.AccessibilityWindowInfo;
import java.util.ArrayList;
import java.util.List;
import java.util.Set;
import java.util.regex.Pattern;

/** Normal, single-key, independently scoped test adapter. Ordinary D-pad keys only; no file access or screenshot capture. */
final class AudioFormatPanel {
    private static final String TARGET="com.fongmi.android.tv";
    private static final String PREFIX=TARGET+":id/";
    static final String READ="P06_FORMAT_PANEL_READ";
    static final String REFUSED="P06_FORMAT_PANEL_UNWITNESSED";
    static final String WIRE="P06_FORMAT_PRIVATE;";
    private static final Set<String> TITLES=Set.of("Select audio track","選擇音軌","选择音轨");
    static final String[] LABELS={"Atlas AAC Stereo, Stereo","Atlas AC-3 5.1, 5.1 surround sound",
                                      "Atlas E-AC-3 5.1, 5.1 surround sound"};
    private static final String RATE="(?:, (?:0|[1-9][0-9]{0,3})\\.[0-9]{2} Mbps)?";

    private static final class Roles {
        static int from(String s) {
            if(s==null||s.length()>96)return -1;
            for(int i=0;i<LABELS.length;i++)if(s.matches(Pattern.quote(LABELS[i])+RATE))return i;
            return -1;
        }
    }
    record Cell(Object identity,int track,int top,int bottom,boolean selected,boolean focused) {}
    record Focused(Object window,List<Cell> cells) {}
    enum Decision { DECLINE, READ_ONLY, CENTER, UP, DOWN }
    static int role(String s){return Roles.from(s);}
    static int chosen(Focused playing){
        if(playing==null)return -1;
        for(var c:playing.cells())if(c.selected())return c.track();
        return -1;
    }
    static int focused(Focused playing){
        if(playing==null)return -1;
        for(var c:playing.cells())if(c.focused())return c.track();
        return -1;
    }
    static boolean shape(Focused s){
        if(s==null||s.window()==null||s.cells()==null||s.cells().size()!=3)return false;
        int known=0,selected=0,focus=0,below=-1;
        for(var c:s.cells()){
            if(c==null||c.identity()==null||c.track()<0||c.track()>2||
                  c.top()<0||c.bottom()<=c.top()||c.top()<below||(known&(1<<c.track()))!=0)return false;
            below=c.bottom();
            known|=1<<c.track();
            if(c.selected())selected++;
            if(c.focused())focus++;
        }
        return known==7&&selected==1&&focus==1;
    }
    static Decision plan(Focused a,Focused b,Focused immediately,int target){
        if(!shape(a)||!a.equals(b)||!a.equals(immediately))return Decision.DECLINE;
        if(target==-1||target==chosen(a))return Decision.READ_ONLY;
        int current=-1,want=-1;
        for(int i=0;i<a.cells().size();i++){
            var c=a.cells().get(i);
            if(c.focused())current=i;
            if(c.track()==target)want=i;
        }
        if(want<0||current<0)return Decision.DECLINE;
        return current==want?Decision.CENTER:current<want?Decision.DOWN:Decision.UP;
    }

    private record Window(int id,AccessibilityNodeInfo root,AccessibilityNodeInfo list,Rect bounds) {}
    private static Rect box(AccessibilityNodeInfo n){
        var b=new Rect();n.getBoundsInScreen(b);return b;
    }
    private static boolean own(AccessibilityNodeInfo n,int window){
        return n!=null&&n.isVisibleToUser()&&n.getWindowId()==window&&n.getPackageName()!=null
               &&TARGET.contentEquals(n.getPackageName());
    }
    private static boolean under(AccessibilityNodeInfo node,AccessibilityNodeInfo root,int window){
        for(int i=0;own(node,window)&&i<9;i++,node=node.getParent())if(root.equals(node))return true;
        return false;
    }
    private static AccessibilityNodeInfo one(AccessibilityNodeInfo n,String kind,int w){
        if(!own(n,w))return null;
        AccessibilityNodeInfo only=null;
        for(var child:n.findAccessibilityNodeInfosByViewId(PREFIX+kind)){
            if(!under(child,n,w))continue;
            if(only!=null)return null;
            only=child;
        }
        return only;
    }
    private static Focused read(UiAutomation ui){
        var root=ui.getRootInActiveWindow();
        if(root==null)return null;
        int id=root.getWindowId();
        if(id<0||!own(root,id))return null;
        var windows=ui.getWindows();
        if(windows==null||windows.isEmpty()||windows.size()>20)return null;
        AccessibilityWindowInfo focusWindow=null;
        for(var w:windows){
            if(w.getId()==id){
                if(focusWindow!=null||!w.isActive()||!w.isFocused()||
                     w.getType()!=AccessibilityWindowInfo.TYPE_APPLICATION)return null;
                focusWindow=w;
            }else if(w.isActive()||w.isFocused())return null;
        }
        if(focusWindow==null||!root.equals(focusWindow.getRoot()))return null;
        Rect limit=new Rect();focusWindow.getBoundsInScreen(limit);
        if(limit.width()<140||limit.height()<120||limit.width()>4096||limit.height()>4096)return null;
        for(var w:windows)if(w.getId()!=id&&w.getLayer()>=focusWindow.getLayer()){
            var r=new Rect();w.getBoundsInScreen(r);
            if(r.isEmpty()||Rect.intersects(limit,r))return null;  // no cross-app content accessed
        }
        var title=one(root,"title",id);
        var list=one(root,"recycler",id);
        if(title==null||list==null||title.getText()==null||!TITLES.contains(title.getText().toString())||
             under(title,list,id)||!limit.contains(box(title))||!limit.contains(box(list))||
             list.getChildCount()!=3)return null;
        var click=root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
        if(!under(click,list,id)||!click.isFocused())return null;
        var safe=new ArrayList<Cell>(3);
        var listBox=box(list);
        for(int i=0;i<3;i++){
            var row=list.getChild(i);
            if(!own(row,id)||!row.isFocusable()||!row.isClickable()||!row.isEnabled()||
                !list.equals(row.getParent()))return null;
            var label=one(row,"text",id);
            if(label==null||label.isClickable()||label.isFocusable()||!row.equals(label.getParent()))return null;
            var bounds=box(row); var labelBox=box(label);
            if(bounds.isEmpty()||labelBox.isEmpty()||!listBox.contains(bounds)||!bounds.contains(labelBox))return null;
            int k=Roles.from(label.getText()==null?null:label.getText().toString());
            // Selection is the ROOT state (actual current Track), not the text highlight.
            safe.add(new Cell(row,k,bounds.top,bounds.bottom,row.isSelected(),row.equals(click)&&row.isFocused()));
        }
        var answer=new Focused(new Window(id,root,list,limit),List.copyOf(safe));
        if(!root.equals(ui.getRootInActiveWindow())||!shape(answer))return null;
        return answer;
    }
    private static boolean send(UiAutomation ui,int code) {
        long at=SystemClock.uptimeMillis();
        var down=new KeyEvent(at,at,KeyEvent.ACTION_DOWN,code,0,0,-1,0,0,InputDevice.SOURCE_DPAD);
        var up=KeyEvent.changeAction(down,KeyEvent.ACTION_UP);
        boolean first=ui.injectInputEvent(down,true),last=ui.injectInputEvent(up,true);
        return first&&last;
    }
    static String android(UiAutomation ui,String mode){
        int target=switch(mode){
            case READ->-1;
            case "P06_FORMAT_AAC"->0;
            case "P06_FORMAT_AC3"->1;
            case "P06_FORMAT_EAC3"->2;
            default->-2;
        };
        if(target==-2)return REFUSED;
        long end=SystemClock.elapsedRealtime()+2100;
        var a=read(ui);
        if(a==null)return REFUSED;
        SystemClock.sleep(170);
        var b=read(ui);
        var c=read(ui);
        var what=plan(a,b,c,target);
        if(SystemClock.elapsedRealtime()>=end||what==Decision.DECLINE)return REFUSED;
        // The numeric readback is private local runner data, not a public receipt or sound claim.
        if(what==Decision.READ_ONLY)return WIRE+chosen(c)+";"+focused(c);
        int key=switch(what){
            case CENTER->KeyEvent.KEYCODE_DPAD_CENTER;
            case UP->KeyEvent.KEYCODE_DPAD_UP;
            case DOWN->KeyEvent.KEYCODE_DPAD_DOWN;
            default->-1;
        };
        if(key<0||!send(ui,key))return REFUSED;
        // ACK describes only the completed input pair; never claims that selection took effect.
        return switch(what){
            case CENTER->"P06_FORMAT_ENTER_ACK";
            case UP->"P06_FORMAT_NAV_UP";
            case DOWN->"P06_FORMAT_NAV_DOWN";
            default->REFUSED;
        };
    }
}
