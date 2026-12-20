package org.fingmi593.l05proof;

import android.accessibilityservice.AccessibilityServiceInfo;
import android.app.Instrumentation;
import android.app.UiAutomation;
import android.graphics.Rect;
import android.os.Bundle;
import android.os.SystemClock;
import android.view.InputDevice;
import android.view.KeyEvent;
import android.view.ViewConfiguration;
import android.view.accessibility.AccessibilityNodeInfo;
import android.view.accessibility.AccessibilityWindowInfo;
import java.util.ArrayList;
import java.util.List;

/** Test-only sandbox; no App API, saved bytes, raw accessibility output or network calls. */
public final class L05Probe extends Instrumentation {
    private Bundle args;
    record Sample(AccessibilityNodeInfo root,int window,L05Facts.Observation seen) {}
    record Capture(Sample value,String refusal) {}
    private static final String EARLY_EMPTY="L05_ACTIVATION_WINDOWS_EMPTY";
    private static Capture refused(String why){return new Capture(null,why);}
    @Override public void onCreate(Bundle b){super.onCreate(b);args=b;start();}
    private static boolean own(AccessibilityNodeInfo n){
        return n!=null&&L05Facts.PKG.contentEquals(n.getPackageName()==null?"":n.getPackageName());
    }
    private static int ancestor(ArrayList<L05Facts.Node> out,int from,String id){
        for(int i=from,lim=0;i>=0&&i<out.size()&&lim++<24;i=out.get(i).row()){
            if(out.get(i).id().equals(id))return i;
            if(out.get(i).row()>=i)return -1;
        }
        return -1;
    }
    private static boolean fill(AccessibilityNodeInfo n,int parent,int win,ArrayList<L05Facts.Node> out,Rect screen,int deep){
        if(n==null||!n.isVisibleToUser())return true;
        if(!own(n)||n.getWindowId()!=win||out.size()>=240||deep>24)return false;
        var r=new Rect();n.getBoundsInScreen(r);
        if(r.isEmpty()||!Rect.intersects(screen,r))return true;
        int row=out.size();
        String id=L05Facts.finiteId(n.getViewIdResourceName());
        if(id.equals("video")){
            boolean fills=r.width()*100>=screen.width()*96&&r.height()*100>=screen.height()*96;
            int actions=ancestor(out,parent,"action");
            int controls=actions<0?-1:ancestor(out,out.get(actions).row(),"control");
            int picture=controls<0?-1:ancestor(out,out.get(controls).row(),"video");
            if(fills){
                if(ancestor(out,parent,"control")!=-1)return false;
            }else{
                // The real LiveActivity's video track chip repeats the frame's
                // resource ID, but is under this exact small action rail.
                if(picture<0||!n.isClickable()||!n.isFocusable()||!n.isEnabled())return false;
                id="track_video";
            }
        }
        String text=List.of("name","number","text").contains(id)&&n.getText()!=null?
                L05Facts.label(n.getText().toString()):"";
        int bits=(n.isClickable()?1:0)|(n.isFocused()?2:0)|(n.isFocusable()?4:0)|
                 (n.isSelected()?8:0)|(n.isEnabled()?16:0)|(n.isLongClickable()?32:0);
        out.add(new L05Facts.Node(id,text,parent,win,bits));
        for(int i=0;i<n.getChildCount();i++)if(!fill(n.getChild(i),row,win,out,screen,deep+1))return false;
        return true;
    }
    private static Capture capture(UiAutomation ui){
        AccessibilityWindowInfo chosen=null;
        List<AccessibilityWindowInfo> windows=ui.getWindows();
        if(windows==null||windows.size()>20)return refused("L05_ACTIVATION_WINDOW_LIST_REFUSED");
        if(windows.isEmpty())return refused(EARLY_EMPTY);
        for(var item:windows)if(item.isActive()||item.isFocused()){
            if(chosen!=null||item.getType()!=AccessibilityWindowInfo.TYPE_APPLICATION
                    ||!item.isActive()||!item.isFocused())return refused("L05_ACTIVATION_WINDOW_CONFLICT");
            chosen=item;
        }
        if(chosen==null)return refused("L05_ACTIVATION_WINDOW_NOT_FOCUSED");
        var root=chosen.getRoot();
        if(root==null)return refused("L05_ACTIVATION_WINDOW_ROOT_ABSENT");
        if(!own(root)||!root.isVisibleToUser()||root.getWindowId()!=chosen.getId())
            return refused("L05_ACTIVATION_WINDOW_ROOT_SCOPE");
        var screen=new Rect();chosen.getBoundsInScreen(screen);
        var all=new ArrayList<L05Facts.Node>();
        if(screen.isEmpty())return refused("L05_ACTIVATION_WINDOW_BAD_BOUNDS");
        if(!fill(root,-1,chosen.getId(),all,screen,0))return refused("L05_ACTIVATION_WINDOW_TREE_REFUSED");
        var seen=L05Facts.observe(new L05Facts.Frame(chosen.getId(),all));
        return new Capture(new Sample(root,chosen.getId(),seen),null);
    }
    private static Sample sample(UiAutomation ui){return capture(ui).value();}
    private static boolean sameRoot(Sample a,Sample b){
        return a!=null&&b!=null&&a.window()==b.window()&&a.root().equals(b.root());
    }
    private static boolean same(Sample a,Sample b){
        return sameRoot(a,b)&&a.seen()!=null&&a.seen().equals(b.seen());
    }
    private static boolean key(UiAutomation ui,long down,int kind,int flags){
        return ui.injectInputEvent(new KeyEvent(down,SystemClock.uptimeMillis(),kind,KeyEvent.KEYCODE_DPAD_CENTER,
            0,0,-1,0,flags,InputDevice.SOURCE_DPAD),true);
    }
    private static String activate(UiAutomation ui,Sample before,String wanted,boolean longPress,long until){
        String focus=before.seen().focus();
        if(!before.seen().state().equals("DRAWER")||!before.seen().wire().equals(wanted))return "L05_ACTIVATION_TARGET_CHANGED";
        if(longPress){
            if(!(focus.startsWith("T")||focus.equals("A12")))return "L05_ACTIVATION_ROLE_REFUSED";
        }else if(!List.of("T11","A12","T21","S22","T31","B32").contains(focus))return "L05_ACTIVATION_ROLE_REFUSED";
        if(!same(before,sample(ui)))return "L05_ACTIVATION_LAST_FRAME_CHANGED";
        if(SystemClock.uptimeMillis()>=until)return "L05_ACTIVATION_SETTLE_DEADLINE";
        long timeout=longPress?ViewConfiguration.getLongPressTimeout():0,down=SystemClock.uptimeMillis();
        if(longPress&&(timeout<250||timeout>1000))return "L05_ACTIVATION_LONG_TIMEOUT_RANGE";
        boolean accepted=false, released=false;
        try{
            accepted=key(ui,down,KeyEvent.ACTION_DOWN,0);
            if(accepted&&longPress)SystemClock.sleep(timeout+85);
        }finally{
            released=key(ui,down,KeyEvent.ACTION_UP,accepted?0:KeyEvent.FLAG_CANCELED);
        }
        if(!accepted||!released)return "L05_ACTIVATION_KEY_NOT_ACKNOWLEDGED";
        return longPress?"L05_LONG_DISPATCHED":"L05_SHORT_DISPATCHED";
    }
    private static String settledAction(UiAutomation ui,String wanted,boolean held){
        long until=SystemClock.uptimeMillis()+850L;
        // API30 may initially have no windows after enabling retrieval.
        // Only a genuinely empty list before *any* owner has been observed
        // can settle here. A conflicting/foreign/absent root is never retried.
        var first=capture(ui);
        for(int i=0;i<2&&EARLY_EMPTY.equals(first.refusal());i++){
            if(SystemClock.uptimeMillis()+125L>=until)return "L05_ACTIVATION_SETTLE_DEADLINE";
            SystemClock.sleep(125);first=capture(ui);
        }
        Sample root=first.value(),prev=null,next=root;
        if(root==null)return first.refusal();
        // No key to refresh the drawer. At most a few reads on its identical
        // active root; only an incomplete row projection can settle, never a
        // different observed target, root, focus owner or an unwitnessed window.
        for(int count=0;count<5;count++){
            if(next==null)return "L05_ACTIVATION_WINDOW_UNWITNESSED";
            if(!sameRoot(root,next))return "L05_ACTIVATION_ROOT_CHANGED";
            if(SystemClock.uptimeMillis()>=until)return "L05_ACTIVATION_SETTLE_DEADLINE";
            if(next.seen()!=null){
                if(!next.seen().state().equals("DRAWER")||!next.seen().wire().equals(wanted))
                    return "L05_ACTIVATION_TARGET_CHANGED";
                if(prev!=null)return activate(ui,next,wanted,held,until);
                prev=next;
            }else prev=null;
            if(count<4){
                SystemClock.sleep(120);
                var later=capture(ui);
                if(later.value()==null)return EARLY_EMPTY.equals(later.refusal())?
                    "L05_ACTIVATION_WINDOW_LOST":later.refusal();
                next=later.value();
            }
        }
        return "L05_ACTIVATION_SHAPE_INCOMPLETE";
    }
    @Override public void onStart(){
        String wire=null;
        try{
            if(args==null){finish(0,new Bundle());return;}
            String mode=args.getString("mode","");
            if(!mode.equals("READ")&&!mode.equals("LONG")&&!mode.equals("SELECT")){finish(0,new Bundle());return;}
            UiAutomation ui=getUiAutomation();
            if(ui!=null){
                var svc=ui.getServiceInfo();
                if(svc!=null){
                    svc.flags|=AccessibilityServiceInfo.FLAG_REPORT_VIEW_IDS|AccessibilityServiceInfo.FLAG_RETRIEVE_INTERACTIVE_WINDOWS;
                    ui.setServiceInfo(svc);
                    if(mode.equals("READ")){
                        Sample a=sample(ui);
                        SystemClock.sleep(120);
                        Sample b=sample(ui);
                        if(same(a,b))wire="L05_1;"+b.seen().wire();
                    }else wire=settledAction(ui,args.getString("expect",""),mode.equals("LONG"));
                }
            }
        }catch(RuntimeException e){wire=null;} // no raw framework exception or accessibility tree
        Bundle b=new Bundle();
        b.putString("l05",wire==null?"L05_UNWITNESSED":wire);
        finish(wire==null||wire.startsWith("L05_ACTIVATION_")?0:-1,b);
    }
}
