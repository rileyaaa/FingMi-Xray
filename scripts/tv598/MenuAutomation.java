package org.fingmi.tv598uiautomation;

import android.app.Instrumentation;
import android.accessibilityservice.AccessibilityServiceInfo;
import android.app.UiAutomation;
import android.graphics.Rect;
import android.os.Bundle;
import android.os.SystemClock;
import android.view.KeyEvent;
import android.view.accessibility.AccessibilityNodeInfo;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/** Separate shell-started test runner. Reads live accessibility and injects
 * ordinary remote keys only. No product instrumentation, private fields,
 * networking, settings changes, reflection, or screenshot-security bypass. */
public final class MenuAutomation extends Instrumentation {
    private static final String PRODUCT="com.fongmi.android.tv.tv598test";
    private static final List<String> ACTIONS=Arrays.asList("next prev parse player fingmiXray decoder reset replay repeat speed scale text audio video danmaku edition chapter disc_menu opening ending Scripts Commands FixturePause".split(" "));
    private UiAutomation ui;
    private String target;
    @Override public void onCreate(Bundle args) {
        super.onCreate(args);target=args==null?null:args.getString("target");start();
    }
    private void key(int code) {
        long at=SystemClock.uptimeMillis();
        if(!ui.injectInputEvent(new KeyEvent(at,at,KeyEvent.ACTION_DOWN,code,0),true))throw new IllegalStateException();
        SystemClock.sleep(40);
        if(!ui.injectInputEvent(new KeyEvent(at,SystemClock.uptimeMillis(),KeyEvent.ACTION_UP,code,0),true))throw new IllegalStateException();
    }
    private AccessibilityNodeInfo root() {
        // A newly attached UiAutomation connection can precede its first
        // active-window snapshot. Wait read-only; never send keys to an
        // unknown package or treat a missing root as an invisible action.
        long deadline=SystemClock.uptimeMillis()+2000;
        do {
            AccessibilityNodeInfo n=ui.getRootInActiveWindow();
            if(n!=null&&PRODUCT.contentEquals(n.getPackageName()))return n;
            SystemClock.sleep(100);
        } while(SystemClock.uptimeMillis()<deadline);
        throw new IllegalStateException();
    }
    private String label(AccessibilityNodeInfo n) {
        String id=n.getViewIdResourceName();
        if(id!=null&&id.startsWith(PRODUCT+":id/")) {
            String name=id.substring((PRODUCT+":id/").length());
            if(ACTIONS.contains(name))return name;
        }
        String text=n.getText()==null?"":n.getText().toString();
        return ("Scripts".equals(text)||"Commands".equals(text)||"FixturePause".equals(text))&&"android.widget.TextView".contentEquals(n.getClassName())?text:null;
    }
    private void visit(AccessibilityNodeInfo n,List<AccessibilityNodeInfo> found) {
        if(n==null)return;
        if(n.isFocused()&&n.isEnabled()&&n.isClickable()&&n.isVisibleToUser()) {
            String id=n.getViewIdResourceName();Rect r=new Rect();n.getBoundsInScreen(r);
            if(label(n)!=null&&r.left>=0&&r.top>=0&&r.right<=1280&&r.bottom<=720&&r.width()>0&&r.width()<600&&r.height()>0&&r.height()<180)found.add(n);
        }
        for(int i=0;i<n.getChildCount();i++)visit(n.getChild(i),found);
    }
    private String action() {
        List<AccessibilityNodeInfo> found=new ArrayList<>();visit(root(),found);
        return found.size()==1?label(found.get(0)):null;
    }
    @Override public void onStart() {
        Bundle out=new Bundle();int code=1;String phase="SETUP";
        try {
            if(!"text".equals(target)&&!"speed".equals(target)&&!"audio".equals(target)&&!"Scripts".equals(target)&&!"Commands".equals(target)&&!"FixturePause".equals(target))throw new IllegalArgumentException();
            ui=getUiAutomation();AccessibilityServiceInfo service=ui.getServiceInfo();service.flags|=AccessibilityServiceInfo.FLAG_REPORT_VIEW_IDS;ui.setServiceInfo(service);
            phase="INITIAL_ROOT";root();
            long deadline=SystemClock.uptimeMillis()+10000;
            int moved=0,reopened=0;String prior=null;long sentAt=0,missingAt=0;
            // MENU is a toggle. A still-visible action strip must not be closed
            // just because the host requests the same ordinary menu again.
            phase="INITIAL_MENU";
            if(action()==null){key(KeyEvent.KEYCODE_MENU);reopened++;}
            while(SystemClock.uptimeMillis()<deadline) {
                phase="FOCUS_READ";String current=action();long now=SystemClock.uptimeMillis();
                if(current==null){
                    if(missingAt==0)missingAt=now;
                    if(now-missingAt>=600&&reopened<3){phase="REOPEN_MENU";key(KeyEvent.KEYCODE_MENU);reopened++;missingAt=0;prior=null;}
                    SystemClock.sleep(80);continue;
                }
                missingAt=0;
                if(current.equals(target)) {
                    if(!current.equals(action()))continue;
                    phase="TARGET_KEY";key(KeyEvent.KEYCODE_DPAD_CENTER);out.putString("TV598_MENU","ORDINARY_KEY_SENT");code=0;break;
                }
                // Acknowledge the live focus rather than assume the last key
                // moved it. Retry only a currently witnessed small action.
                if(current.equals(prior)&&now-sentAt<350){SystemClock.sleep(80);continue;}
                if(++moved>28)throw new IllegalStateException();
                prior=current;sentAt=now;phase="DIRECTION_KEY";
                key(ACTIONS.indexOf(current)<ACTIONS.indexOf(target)?KeyEvent.KEYCODE_DPAD_RIGHT:KeyEvent.KEYCODE_DPAD_LEFT);
            }
            out.putInt("reopened",reopened);
            out.putInt("moves",moved);
        } catch(Throwable failure) {out.putString("TV598_MENU","NOT_WITNESSED");}
        finally {out.putString("stage",phase);finish(code,out);}
    }
}
