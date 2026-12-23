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
    private enum Miss {
        ROOT, SETTLE_ROOT_CHANGED, WINDOW_LIST, WINDOW_FOCUS, WINDOW_ROOT, WINDOW_BOUNDS,
        OCCLUDER, ROW_ROLE, ROW_INPUT_FOCUS, EDIT_ROLE, SOURCE_VALUE, SOURCE_BOUNDS, ROOT_CHANGED,
        ROW_TREE_BOUND, ROW_TREE_UNAVAILABLE, ROW_TREE_FOREIGN, ROW_TREE_EDIT_PRESENT,
        ROW_TREE_DUPLICATE, ROW_TREE_ANCESTRY, ROW_TREE_MISSING, ROW_TREE_BOUNDS
    }
    private record Shape(AccessibilityNodeInfo root,AccessibilityNodeInfo control,AccessibilityNodeInfo field,Rect bounds){}
    interface Device {
        long now();
        long threshold();
        Frame read();
        default String blockedBeforeDown(){return "PRECHECK_UNWITNESSED";}
        default boolean unsettledWindowRead(){return false;}
        default boolean emptyWindowPublication(){return false;}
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
        if(initial==null)return dev.blockedBeforeDown();
        if(initial.edit()||initial.window()<0||initial.shape()==null||
              !local(initial.localSource())||timeout<300||timeout>1200)return "PRECHECK_UNWITNESSED";
        Frame again=dev.read();
        if(!initial.equals(again)||dev.now()<init||dev.now()-init>235)return "PRECHECK_UNSTABLE";
        long previous=dev.now(), start=previous, end=start+timeout+820;
        boolean sent=false,ack=false,checkReleasedWindow=false,safeWindowPending=false;
        Frame opened=null;
        try {
            sent=dev.down(start);
            if(sent) for(int i=0;i<30&&dev.now()<end;i++){
                dev.pause(75);
                long now=dev.now();
                if(now<previous||now>=end)break;
                Frame current=dev.read();
                long after=dev.now();
                if(after<now||after>=end)break;
                if(current==null){
                    // Stop holding immediately. When the original valid key
                    // already reached Android's long-press threshold, a
                    // transient window registry read may be followed solely
                    // by observation after the cancelled UP.
                    checkReleasedWindow=after-start>=timeout&&dev.unsettledWindowRead();
                    safeWindowPending=checkReleasedWindow&&dev.emptyWindowPublication();
                    break;
                }
                if(current.shape()==null||!initial.localSource().equals(current.localSource()))break;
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
        if(opened==null&&checkReleasedWindow){
            long begin=dev.now(),cut=Math.min(end,begin+240);
            int observed=0;
            boolean safe=safeWindowPending;
            try{
                for(int i=0;i<4&&dev.now()<cut;i++){
                    var seen=dev.read();
                    long t=dev.now();
                    if(t<begin||t>=cut){safe=false;break;}
                    observed++;
                    if(seen!=null){
                        if(seen.edit()&&seen.window()>=0&&seen.window()!=initial.window()&&seen.shape()!=null&&
                           initial.localSource().equals(seen.localSource())){
                            opened=seen;
                            break;
                        }
                        // One final publication of the exact original owned Settings frame
                        // can straddle the window handoff. Only observe: UP is already sent.
                        // Never follow a different Settings frame, source, or unrelated window.
                        if(!initial.equals(seen)){safe=false;break;}
                    }else{
                        if(!dev.unsettledWindowRead()){safe=false;break;}
                        if(!dev.emptyWindowPublication())safe=false;
                    }
                    dev.pause(55);
                }
            }catch(InterruptedException e){
                safe=false;
                Thread.currentThread().interrupt();
            }catch(RuntimeException refused){
                safe=false;
                opened=null;
            }
            if(opened==null){
                // Only an acknowledged, cancelled UP after the long-press
                // threshold, and absence/same-original reads, may hand off
                // to a separate ordinary host observation. This is NO_MATCH,
                // not proof the dialog opened or permission to send a key.
                if(safe&&observed>0&&dev.now()<end)return "EDIT_RELEASED_SAFE_UI_PENDING";
                return "EDIT_POST_RELEASE_WINDOW_UNWITNESSED";
            }
        }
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
    private record EditPair(AccessibilityNodeInfo positive,AccessibilityNodeInfo field){}
    private record DialogBranch(AccessibilityNodeInfo node,int depth){}
    private static EditPair ownedDialogPair(AccessibilityNodeInfo root,int window){
        var work=new java.util.ArrayDeque<DialogBranch>();
        var seen=new HashSet<AccessibilityNodeInfo>();
        work.add(new DialogBranch(root,0));
        AccessibilityNodeInfo positive=null,field=null;
        while(!work.isEmpty()){
            var part=work.removeLast();
            var node=part.node();
            if(!owns(node,window)||!seen.add(node)||seen.size()>280||part.depth()>14)return null;
            String role=node.getViewIdResourceName();
            if((PREFIX+"vod").equals(role)||(PREFIX+"vodUrl").equals(role))return null;
            if((PREFIX+"positive").equals(role)){
                if(positive!=null)return null;
                positive=node;
            }
            if((PREFIX+"text").equals(role)){
                if(field!=null)return null;
                field=node;
            }
            int count=node.getChildCount();
            if(count<0||count>96||count+seen.size()+work.size()>280)return null;
            for(int i=0;i<count;i++){
                var child=node.getChild(i);
                if(child==null)return null;
                if(child.isVisibleToUser()){
                    if(!owns(child,window))return null;
                    work.add(new DialogBranch(child,part.depth()+1));
                }
            }
        }
        return positive==null||field==null?null:new EditPair(positive,field);
    }

    private static boolean present(AccessibilityNodeInfo root,String id,int w){
        for(var node:root.findAccessibilityNodeInfosByViewId(PREFIX+id))if(under(node,root,w))return true;
        return false;
    }
    private static String named(AccessibilityNodeInfo n){
        return n==null||n.getText()==null?null:n.getText().toString();
    }
    private record Branch(AccessibilityNodeInfo node, AccessibilityNodeInfo parentVod, int depth) {}
    private record SettingsPair(AccessibilityNodeInfo vod, AccessibilityNodeInfo url, Miss miss) {
        static SettingsPair refuse(Miss miss){return new SettingsPair(null,null,miss);}
    }

    // Record the relationship from Android's visible child edges on one
    // already-attested active app window. This does not relax a missing
    // parent check into a screen-position guess, or inspect another app.
    private static SettingsPair ownedSettingsPair(AccessibilityNodeInfo root,int w) {
        var todo=new java.util.ArrayDeque<Branch>();
        var walked=new java.util.HashSet<AccessibilityNodeInfo>();
        todo.add(new Branch(root,null,0));
        AccessibilityNodeInfo row=null,address=null,addressRow=null;
        while(!todo.isEmpty()) {
            var entry=todo.removeLast();
            var n=entry.node();
            if(!owns(n,w))return SettingsPair.refuse(Miss.ROW_TREE_FOREIGN);
            if(!walked.add(n))return SettingsPair.refuse(Miss.ROW_TREE_DUPLICATE);
            if(walked.size()>360||entry.depth()>16)return SettingsPair.refuse(Miss.ROW_TREE_BOUND);
            String role=n.getViewIdResourceName();
            if((PREFIX+"positive").equals(role))return SettingsPair.refuse(Miss.ROW_TREE_EDIT_PRESENT);
            var parent=entry.parentVod();
            if((PREFIX+"vod").equals(role)){
                if(row!=null)return SettingsPair.refuse(Miss.ROW_TREE_DUPLICATE);
                row=n;parent=n;
            }
            if((PREFIX+"vodUrl").equals(role)){
                if(address!=null)return SettingsPair.refuse(Miss.ROW_TREE_DUPLICATE);
                if(parent==null)return SettingsPair.refuse(Miss.ROW_TREE_ANCESTRY);
                address=n;addressRow=parent;
            }
            int count=n.getChildCount();
            if(count<0||count>96||walked.size()+todo.size()+count>360)return SettingsPair.refuse(Miss.ROW_TREE_BOUND);
            for(int i=0;i<count;i++){
                var child=n.getChild(i);
                if(child==null)return SettingsPair.refuse(Miss.ROW_TREE_UNAVAILABLE);
                if(!child.isVisibleToUser())continue;
                if(!owns(child,w))return SettingsPair.refuse(Miss.ROW_TREE_FOREIGN);
                todo.add(new Branch(child,parent,entry.depth()+1));
            }
        }
        if(row==null||address==null)return SettingsPair.refuse(Miss.ROW_TREE_MISSING);
        if(!row.equals(addressRow))return SettingsPair.refuse(Miss.ROW_TREE_ANCESTRY);
        var box=bounds(address);
        if(box.isEmpty()||!bounds(row).contains(box))return SettingsPair.refuse(Miss.ROW_TREE_BOUNDS);
        return new SettingsPair(row,address,null);
    }

    static Frame read(UiAutomation ui){return read(ui,false,ignore->{},ignore->{});}
    private static Frame no(java.util.function.Consumer<Miss> retain,Miss cause){
        retain.accept(cause);
        return null;
    }
    private static Frame read(UiAutomation ui,boolean cold,java.util.function.Consumer<Miss> retain,
                              java.util.function.Consumer<Boolean> empty){
        var active=ui.getRootInActiveWindow();
        if(active==null){empty.accept(true);return no(retain,Miss.ROOT);}
        if(active.getWindowId()<0||!owns(active,active.getWindowId()))return no(retain,Miss.ROOT);
        int window=active.getWindowId();
        var windows=ui.getWindows();
        // Registration can expose the exact active Settings root before
        // publishing the window inventory. Poll only for that same root
        // and only while the inventory is absent, before any held key.
        // Three 55ms waits are covered by the original 235ms precheck.
        for(int tries=0;cold&&(windows==null||windows.isEmpty())&&tries<3;tries++){
            SystemClock.sleep(55);
            var again=ui.getRootInActiveWindow();
            if(!owns(again,window)||!active.equals(again))return no(retain,Miss.SETTLE_ROOT_CHANGED);
            active=again;
            windows=ui.getWindows();
        }
        if(windows==null||windows.isEmpty()){empty.accept(true);return no(retain,Miss.WINDOW_LIST);}
        if(windows.size()>20)return no(retain,Miss.WINDOW_LIST);
        var ids=new HashSet<Integer>();
        AccessibilityWindowInfo unique=null;
        for(var w:windows){
            if(w==null||w.getDisplayId()!=Display.DEFAULT_DISPLAY||!ids.add(w.getId()))return no(retain,Miss.WINDOW_LIST);
            if(w.isActive()||w.isFocused()){
                if(unique!=null||window!=w.getId()||!w.isActive()||!w.isFocused()||
                   w.getType()!=AccessibilityWindowInfo.TYPE_APPLICATION)return no(retain,Miss.WINDOW_FOCUS);
                unique=w;
            }
        }
        if(unique==null)return no(retain,Miss.WINDOW_FOCUS);
        var registeredRoot=unique.getRoot();
        if(registeredRoot==null){empty.accept(true);return no(retain,Miss.WINDOW_ROOT);}
        if(!active.equals(registeredRoot))return no(retain,Miss.WINDOW_ROOT);
        var area=new Rect();unique.getBoundsInScreen(area);
        if(area.width()<160||area.height()<110||area.width()>4096||area.height()>4096)return no(retain,Miss.WINDOW_BOUNDS);
        for(var w:windows)if(w.getId()!=window&&w.getLayer()>=unique.getLayer()){
            var r=new Rect();w.getBoundsInScreen(r);
            if(r.isEmpty()||Rect.intersects(area,r))return no(retain,Miss.OCCLUDER);
        }
        var row=one(active,"vod",window);
        var address=one(active,"vodUrl",window);
        var confirm=one(active,"positive",window);
        var field=one(active,"text",window);
        AccessibilityNodeInfo control;
        boolean edited;
        String url;
        boolean settingsPair=row!=null&&address!=null&&confirm==null&&under(address,row,window);
        Miss missingRole=Miss.ROW_ROLE;
        if(!settingsPair&&confirm==null){
            var branch=ownedSettingsPair(active,window);
            if(branch.miss()==null){
                row=branch.vod();address=branch.url();settingsPair=true;
            }else missingRole=branch.miss();
        }
        if(settingsPair&&row.isEnabled()
            &&row.isFocusable()&&row.isFocused()&&row.isClickable()&&row.isLongClickable()&&
              row.equals(active.findFocus(AccessibilityNodeInfo.FOCUS_INPUT))){
            edited=false;control=row;field=address;url=named(address);
        }else {
            if(settingsPair)return no(retain,Miss.ROW_INPUT_FOCUS);
            // The platform can expose both dialog child edges while the reverse
            // parent of a node is unavailable. Only the owned, visible dialog
            // with no settings row and two uniquely typed controls may qualify.
            if(confirm==null||field==null){
                var owned=ownedDialogPair(active,window);
                if(owned!=null){confirm=owned.positive();field=owned.field();}
            }
            if(present(active,"vod",window)||present(active,"vodUrl",window)||confirm==null||field==null
                  ||!EDIT.contains(String.valueOf(named(confirm)))
                  ||!confirm.isEnabled()||!confirm.isFocusable()||!confirm.isClickable()||!field.isEnabled()
                  ||!"android.widget.EditText".contentEquals(String.valueOf(field.getClassName())))
                return no(retain,confirm==null?missingRole:Miss.EDIT_ROLE);
            edited=true;control=confirm;url=named(field);
        }
        if(!local(url))return no(retain,Miss.SOURCE_VALUE);
        if(!area.contains(bounds(control))||!area.contains(bounds(field)))return no(retain,Miss.SOURCE_BOUNDS);
        var finalRoot=ui.getRootInActiveWindow();
        if(finalRoot==null){empty.accept(true);return no(retain,Miss.ROOT_CHANGED);}
        if(!active.equals(finalRoot))return no(retain,Miss.ROOT_CHANGED);
        return new Frame(edited,window,new Shape(active,control,field,area),url);
    }
    static String android(UiAutomation ui,String mode){
        if(mode==null||!MODE.contains(mode))return "MODE_REFUSED";
        return run(new Device(){
            private boolean first=true,lastEmpty;
            private Miss firstMiss,lastMiss;
            public long now(){return SystemClock.uptimeMillis();}
            public long threshold(){return ViewConfiguration.getLongPressTimeout();}
            public Frame read(){
                boolean opening=first;
                first=false;
                lastMiss=null;lastEmpty=false;
                return A05EditHold.read(ui,opening,note->{lastMiss=note;if(opening)firstMiss=note;},empty->lastEmpty=empty);
            }
            public boolean unsettledWindowRead(){
                return lastMiss==Miss.ROOT||lastMiss==Miss.WINDOW_LIST||lastMiss==Miss.WINDOW_FOCUS||
                       lastMiss==Miss.WINDOW_ROOT||lastMiss==Miss.ROOT_CHANGED;
            }
            public boolean emptyWindowPublication(){return lastEmpty;}
            public String blockedBeforeDown(){
                return firstMiss==null?"PRECHECK_UNWITNESSED":"PRECHECK_"+firstMiss.name();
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
