package org.fingmi593.wholeproof;

import android.app.UiAutomation;
import android.graphics.Rect;
import android.os.SystemClock;
import android.view.Display;
import android.view.InputDevice;
import android.view.KeyEvent;
import android.view.ViewConfiguration;
import android.view.accessibility.AccessibilityNodeInfo;
import android.view.accessibility.AccessibilityWindowInfo;
import java.util.HashSet;
import java.util.Set;
import java.util.regex.Pattern;

/** One ordinary held D-pad key, only after reading the focused synthetic VOD row. */
final class A05EditHold {
    private static final String PKG="com.fongmi.android.tv", PREFIX=PKG+":id/";
    private static final Pattern URL=Pattern.compile("http://127\\.0\\.0\\.1:([1-9][0-9]{3,4})/a05/known-a\\.json");
    private static final Set<String> EDIT=Set.of("Edit","修改");
    private static final Set<String> MODE=Set.of("A05_STAGE_VOD_EDIT");
    record Frame(boolean edit,int window,Object shape,String localSource) {}
    private record Shape(AccessibilityNodeInfo root,AccessibilityNodeInfo control,AccessibilityNodeInfo field,Rect bounds){}
    interface Device {
        long now();
        long threshold();
        Frame read();
        boolean down(long start);
        boolean release(long start,boolean cancel);
        void pause(long ms) throws InterruptedException;
    }
    static boolean local(String s){
        if(s==null||s.length()>88)return false;
        var m=URL.matcher(s);
        return m.matches()&&Integer.parseInt(m.group(1))>=1024&&Integer.parseInt(m.group(1))<=65535;
    }
    static String run(Device dev){
        long init=dev.now(), timeout=dev.threshold();
        Frame initial=dev.read();
        if(initial==null||initial.edit()||initial.window()<0||initial.shape()==null||
              !local(initial.localSource())||timeout<300||timeout>1200)return "PRECHECK_UNWITNESSED";
        Frame again=dev.read();
        if(!initial.equals(again)||dev.now()<init||dev.now()-init>235)return "PRECHECK_UNSTABLE";
        long previous=dev.now(), start=previous, end=start+timeout+820;
        boolean sent=false,ack=false;
        Frame opened=null;
        try {
            sent=dev.down(start);
            if(sent) for(int i=0;i<30&&dev.now()<end;i++){
                dev.pause(75);
                long now=dev.now();
                if(now<previous||now>=end)break;
                Frame current=dev.read();
                long after=dev.now();
                if(after<now||after>=end||current==null||current.shape()==null||
                   !initial.localSource().equals(current.localSource()))break;
                if(current.equals(initial)){previous=after;continue;}
                if(current.edit()&&current.window()>=0&&current.window()!=initial.window()&&after-start>=timeout)
                    opened=current;
                break; // no re-send, fallback, or another key when ownership changes
            }
        }catch(InterruptedException interrupted){
            Thread.currentThread().interrupt();
        }catch(RuntimeException refused){
            opened=null;
        }finally{
            // The requested long-click, if any, already occurred. Never let
            // the UP act as a short press on a different/newly focused window.
            try{ack=dev.release(start,true);}
            catch(RuntimeException refused){ack=false;}
        }
        if(!ack)return "RELEASE_UNWITNESSED";
        if(!sent)return "DOWN_UNWITNESSED";
        if(opened==null)return "EDIT_WINDOW_UNWITNESSED";
        if(dev.now()>=end)return "EDIT_WINDOW_LATE";
        Frame after=dev.read();
        if(dev.now()>=end||!opened.equals(after))return "EDIT_WINDOW_CHANGED_AFTER_RELEASE";
        try{dev.pause(70);}
        catch(InterruptedException e){Thread.currentThread().interrupt();return "EDIT_RECHECK_INTERRUPTED";}
        if(dev.now()>=end)return "EDIT_WINDOW_LATE";
        Frame confirm=dev.read();
        return dev.now()<end&&opened.equals(confirm)?"EDIT_AND_HELD_RELEASE":"EDIT_WINDOW_CHANGED_AFTER_RELEASE";
    }
    private static Rect bounds(AccessibilityNodeInfo n){
        var r=new Rect();n.getBoundsInScreen(r);return r;
    }
    private static boolean owns(AccessibilityNodeInfo n,int w){
        return n!=null&&n.getWindowId()==w&&n.getPackageName()!=null&&PKG.contentEquals(n.getPackageName())&&n.isVisibleToUser();
    }
    private static boolean under(AccessibilityNodeInfo n,AccessibilityNodeInfo ancestor,int w){
        for(int i=0;i<9&&owns(n,w);i++,n=n.getParent())if(ancestor.equals(n))return true;
        return false;
    }
    private static AccessibilityNodeInfo one(AccessibilityNodeInfo root,String id,int w){
        AccessibilityNodeInfo hit=null;
        for(var node:root.findAccessibilityNodeInfosByViewId(PREFIX+id)){
            if(!under(node,root,w))continue;
            if(hit!=null)return null;
            hit=node;
        }
        return hit;
    }
    private static boolean present(AccessibilityNodeInfo root,String id,int w){
        for(var node:root.findAccessibilityNodeInfosByViewId(PREFIX+id))if(under(node,root,w))return true;
        return false;
    }
    private static String named(AccessibilityNodeInfo n){
        return n==null||n.getText()==null?null:n.getText().toString();
    }
    static Frame read(UiAutomation ui){return read(ui,false);}
    private static Frame read(UiAutomation ui,boolean cold){
        var active=ui.getRootInActiveWindow();
        if(active==null||active.getWindowId()<0||!owns(active,active.getWindowId()))return null;
        int window=active.getWindowId();
        var windows=ui.getWindows();
        if(cold&&(windows==null||windows.isEmpty())){
            // Only before the first proposed DOWN. With no inventory, read
            // once more only if the same exact already-owned root returns.
            // No key, stale root, or fresh window identity is permitted here.
            SystemClock.sleep(90);
            var again=ui.getRootInActiveWindow();
            if(!owns(again,window)||!active.equals(again))return null;
            active=again;
            windows=ui.getWindows();
        }
        if(windows==null||windows.isEmpty()||windows.size()>20)return null;
        var ids=new HashSet<Integer>();
        AccessibilityWindowInfo unique=null;
        for(var w:windows){
            if(w==null||w.getDisplayId()!=Display.DEFAULT_DISPLAY||!ids.add(w.getId()))return null;
            if(w.isActive()||w.isFocused()){
                if(unique!=null||window!=w.getId()||!w.isActive()||!w.isFocused()||
                   w.getType()!=AccessibilityWindowInfo.TYPE_APPLICATION)return null;
                unique=w;
            }
        }
        if(unique==null||!active.equals(unique.getRoot()))return null;
        var area=new Rect();unique.getBoundsInScreen(area);
        if(area.width()<160||area.height()<110||area.width()>4096||area.height()>4096)return null;
        for(var w:windows)if(w.getId()!=window&&w.getLayer()>=unique.getLayer()){
            var r=new Rect();w.getBoundsInScreen(r);
            if(r.isEmpty()||Rect.intersects(area,r))return null;
        }
        var row=one(active,"vod",window);
        var address=one(active,"vodUrl",window);
        var confirm=one(active,"positive",window);
        var field=one(active,"text",window);
        AccessibilityNodeInfo control;
        boolean edited;
        String url;
        if(row!=null&&address!=null&&confirm==null&&under(address,row,window)&&row.isEnabled()
            &&row.isFocusable()&&row.isFocused()&&row.isClickable()&&row.isLongClickable()&&
              row.equals(active.findFocus(AccessibilityNodeInfo.FOCUS_INPUT))){
            edited=false;control=row;field=address;url=named(address);
        }else if(!present(active,"vod",window)&&!present(active,"vodUrl",window)&&confirm!=null&&field!=null
              &&EDIT.contains(String.valueOf(named(confirm)))
              &&confirm.isEnabled()&&confirm.isFocusable()&&confirm.isClickable()&&field.isEnabled()
              &&"android.widget.EditText".contentEquals(String.valueOf(field.getClassName()))){
            edited=true;control=confirm;url=named(field);
        }else return null;
        if(!local(url)||!area.contains(bounds(control))||!area.contains(bounds(field))||
           !active.equals(ui.getRootInActiveWindow()))return null;
        return new Frame(edited,window,new Shape(active,control,field,area),url);
    }
    static String android(UiAutomation ui,String mode){
        if(mode==null||!MODE.contains(mode))return "MODE_REFUSED";
        return run(new Device(){
            private boolean first=true;
            public long now(){return SystemClock.uptimeMillis();}
            public long threshold(){return ViewConfiguration.getLongPressTimeout();}
            public Frame read(){
                boolean opening=first;
                first=false;
                return A05EditHold.read(ui,opening);
            }
            public boolean down(long start){return key(KeyEvent.ACTION_DOWN,start,false);}
            public boolean release(long start,boolean cancel){return key(KeyEvent.ACTION_UP,start,cancel);}
            public void pause(long ms){SystemClock.sleep(ms);}
            private boolean key(int action,long start,boolean canceled){
                int flags=canceled?KeyEvent.FLAG_CANCELED:0;
                var event=new KeyEvent(start,now(),action,KeyEvent.KEYCODE_DPAD_CENTER,0,0,-1,0,flags,InputDevice.SOURCE_DPAD);
                return ui.injectInputEvent(event,true);
            }
        });
    }
}
