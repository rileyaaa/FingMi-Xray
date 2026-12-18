package org.fingmi593.wholeproof;

import android.app.UiAutomation;
import android.graphics.Rect;
import android.os.SystemClock;
import android.view.InputDevice;
import android.view.KeyEvent;
import android.view.accessibility.AccessibilityNodeInfo;
import java.util.ArrayList;
import java.util.List;
import java.util.Set;
import java.util.function.Predicate;

/** Fixed, finite stock-TV D-pad fixture. No taps, system media keys or arbitrary arguments. */
final class EngineRemote {
    static final Set<String> MODES=Set.of("ENGINE_SWITCH_MPV","ENGINE_SWITCH_EXO","ENGINE_CHECK_MPV","ENGINE_CHECK_EXO");
    static final String WITNESS="ENGINE_REMOTE_WITNESSED";
    private static final List<String> LEFT_CHIPS=List.of("next","prev","parse","player");
    private static final String EXO="EXO", MPV="MPV";
    private static final Set<String> TITLES=Set.of("Engine","播放引擎");
    enum Surface { FULL, STRIP, PICKER, PICKER_NO_MPV }
    record Read(Surface surface,int window,Object owner,List<String> chips,String focus,String engine) {}
    interface Device {
        Read read();
        void delay() throws InterruptedException;
        boolean key(int code);
    }

    private static Read await(Device d,Predicate<Read> expected) throws InterruptedException {
        Read first=null;
        for(int i=0;i<18;i++){
            Read view=d.read();
            if(view!=null&&expected.test(view)){
                if(view.equals(first))return view;
                first=view;
            }else first=null;
            d.delay();
        }
        return null;
    }

    private static boolean same(Read a, Read b) {
        return a!=null&&b!=null&&a.window()==b.window()&&a.owner().equals(b.owner());
    }
    private static boolean key(Device d,Read before,int code) {
        return before.equals(d.read())&&d.key(code);
    }

    static String run(Device d,String mode) throws InterruptedException {
        if(!MODES.contains(mode))return "ENGINE_MODE_REFUSED";
        boolean apply=mode.startsWith("ENGINE_SWITCH_");
        String target=mode.endsWith(MPV)?MPV:EXO;
        String from=apply?(target.equals(MPV)?EXO:MPV):target;
        var full=await(d,r->r.surface()==Surface.FULL);
        if(full==null)return "ENGINE_FULLSCREEN_UNWITNESSED";
        if(!key(d,full,KeyEvent.KEYCODE_MENU))return "ENGINE_MENU_KEY_REFUSED";
        var strip=await(d,r->r.surface()==Surface.STRIP&&r.window()==full.window()&&from.equals(r.engine()));
        if(strip==null)return "ENGINE_CURRENT_CHIP_UNWITNESSED";
        for(int i=0;!strip.focus().equals("player")&&i<LEFT_CHIPS.size()-1;i++){
            int f=strip.chips().indexOf(strip.focus()), to=strip.chips().indexOf("player");
            if(f<0||f>=to||f+1>=strip.chips().size())return "ENGINE_STRIP_FOCUS_REFUSED";
            var previous=strip;
            String next=previous.chips().get(f+1);
            if(!key(d,previous,KeyEvent.KEYCODE_DPAD_RIGHT))return "ENGINE_STRIP_KEY_REFUSED";
            strip=await(d,r->r.surface()==Surface.STRIP&&same(previous,r)&&from.equals(r.engine())
                    &&previous.chips().equals(r.chips())&&next.equals(r.focus()));
            if(strip==null)return "ENGINE_STRIP_MOVE_UNWITNESSED";
        }
        if(!strip.focus().equals("player"))return "ENGINE_STRIP_FOCUS_REFUSED";
        if(!key(d,strip,KeyEvent.KEYCODE_DPAD_CENTER))return "ENGINE_PICKER_OPEN_KEY_REFUSED";
        var picker=await(d,r->r.window()!=full.window()&&(r.surface()==Surface.PICKER||r.surface()==Surface.PICKER_NO_MPV)
                &&from.equals(r.engine())&&from.equals(r.focus()));
        if(picker==null)return "ENGINE_PICKER_UNWITNESSED";
        if(picker.surface()==Surface.PICKER_NO_MPV)return "ENGINE_MPV_OPTION_UNWITNESSED";
        if(apply){
            int arrow=MPV.equals(target)?KeyEvent.KEYCODE_DPAD_RIGHT:KeyEvent.KEYCODE_DPAD_LEFT;
            if(!key(d,picker,arrow))return "ENGINE_PICKER_MOVE_KEY_REFUSED";
            var chosen=await(d,r->r.surface()==Surface.PICKER&&same(picker,r)&&from.equals(r.engine())&&target.equals(r.focus()));
            if(chosen==null)return "ENGINE_TARGET_FOCUS_UNWITNESSED";
            if(!key(d,chosen,KeyEvent.KEYCODE_DPAD_CENTER))return "ENGINE_APPLY_KEY_REFUSED";
        }else if(!key(d,picker,KeyEvent.KEYCODE_BACK))return "ENGINE_READBACK_CLOSE_KEY_REFUSED";
        var ended=await(d,r->r.surface()==Surface.FULL&&same(full,r));
        return ended==null?"ENGINE_RETURN_UNWITNESSED":WITNESS;
    }

    // The token is only a receipt for one fixed visible key, never playback.
    static String queue(Device d,String mode) throws InterruptedException {
        if(mode==null)return "QUEUE_MODE_REFUSED";
        String target=switch(mode){
            case "QUEUE_NEXT"->"next";
            case "QUEUE_PREV"->"prev";
            default->"";
        };
        if(target.isEmpty())return "QUEUE_MODE_REFUSED";
        var full=await(d,r->r.surface()==Surface.FULL);
        if(full==null)return "QUEUE_FULLSCREEN_UNWITNESSED";
        if(!key(d,full,KeyEvent.KEYCODE_MENU))return "QUEUE_MENU_KEY_REFUSED";
        var row=await(d,r->r.window()==full.window()&&queueRow(r));
        if(row==null)return "QUEUE_ACTIONS_UNWITNESSED";
        for(int n=0;n<LEFT_CHIPS.size()-1&&!target.equals(row.focus());n++){
            var prior=row;
            int here=prior.chips().indexOf(prior.focus()),there=prior.chips().indexOf(target);
            if(here<0||there<0||here==there)return "QUEUE_FOCUS_UNWITNESSED";
            int delta=there>here?1:-1;
            String expected=prior.chips().get(here+delta);
            if(!key(d,prior,delta>0?KeyEvent.KEYCODE_DPAD_RIGHT:KeyEvent.KEYCODE_DPAD_LEFT))
                return "QUEUE_ARROW_REFUSED";
            row=await(d,r->same(prior,r)&&queueRow(r)&&prior.chips().equals(r.chips())
                    &&prior.engine().equals(r.engine())&&expected.equals(r.focus()));
            if(row==null)return "QUEUE_MOVE_UNWITNESSED";
        }
        if(!target.equals(row.focus()))return "QUEUE_FOCUS_UNWITNESSED";
        return key(d,row,KeyEvent.KEYCODE_DPAD_CENTER)?"QUEUE_KEY_SENT":"QUEUE_CENTER_REFUSED";
    }

    static boolean queueRow(Read row) {
        if(row.surface()!=Surface.STRIP||row.owner()==null||
                !List.of("next","prev","player").stream().allMatch(row.chips()::contains)||
                !row.chips().contains(row.focus())||!(EXO.equals(row.engine())||MPV.equals(row.engine())))return false;
        int prev=-1;
        for(var chip:row.chips()){
            int here=LEFT_CHIPS.indexOf(chip);
            if(here<=prev)return false;
            prev=here;
        }
        return true;
    }

    private static boolean owned(AccessibilityNodeInfo n,int window) {
        return WholeProof.own(n)&&n.isEnabled()&&n.getWindowId()==window;
    }

    private static boolean focused(AccessibilityNodeInfo n,AccessibilityNodeInfo f,int window) {
        return owned(n,window)&&owned(f,window)&&f.isFocused()&&n.equals(f);
    }

    private static Rect box(AccessibilityNodeInfo n) {
        var r=new Rect();n.getBoundsInScreen(r);return r;
    }

    private static String text(AccessibilityNodeInfo n) {
        return n.getText()==null?"":n.getText().toString();
    }

    private static boolean inside(AccessibilityNodeInfo home,AccessibilityNodeInfo n) {
        Rect outer=box(home),inner=box(n);
        return !inner.isEmpty()&&!outer.isEmpty()&&outer.contains(inner);
    }

    private static boolean wideVideo(AccessibilityNodeInfo root,AccessibilityNodeInfo strip,int window) {
        Rect viewport=box(root);
        if(viewport.isEmpty()||viewport.width()<320||viewport.height()<180)return false;
        int count=0;
        var layout=WholeProof.id(root,"progressLayout");
        if(!owned(layout,window))return false;
        for(var child:WholeProof.ids(layout,"video")) {
            Rect r=box(child);
            if(owned(child,window)&&viewport.contains(r)&&r.width()*100>=viewport.width()*96
                    &&r.height()*100>=viewport.height()*96&&!inside(strip,child))count++;
        }
        return count==1;
    }

    static Read screen(UiAutomation ui) {
        var foreground=WholeProof.foreground(ui);
        var root=foreground.root();
        int window=foreground.id();
        if(!owned(root,window)||!"ACTIVE_TARGET".equals(foreground.status()))return null;
        var windows=ui.getWindows();
        android.view.accessibility.AccessibilityWindowInfo focused=null;
        for(var w:windows)if(w.getId()==window&&w.isFocused()&&w.isActive()){
            if(focused!=null)return null;
            focused=w;
        }
        if(focused==null)return null;
        Rect viewport=box(root);
        for(var w:windows)if(w.getId()!=window&&w.getLayer()>=focused.getLayer()
                &&w.getType()==android.view.accessibility.AccessibilityWindowInfo.TYPE_APPLICATION){
            Rect overlay=new Rect();w.getBoundsInScreen(overlay);
            if(Rect.intersects(viewport,overlay))return null;
        }
        var f=root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
        var title=WholeProof.id(root,"title");
        if(owned(title,window)&&TITLES.contains(text(title))){
            if(!WholeProof.ids(root,"control").isEmpty()||!WholeProof.ids(root,"progressLayout").isEmpty())return null;
            var exo=WholeProof.id(root,"exo");
            var alternatives=WholeProof.ids(root,"mpv");
            if(!owned(exo,window)||!exo.isClickable()||!inside(root,exo)||!EXO.equals(text(exo)))return null;
            if(alternatives.isEmpty()&&exo.isSelected()&&focused(exo,f,window))
                return new Read(Surface.PICKER_NO_MPV,window,title,List.of(),EXO,EXO);
            if(alternatives.size()!=1)return null;
            var mpv=alternatives.get(0);
            if(!owned(mpv,window)||!mpv.isClickable()||!inside(root,mpv)||!MPV.equals(text(mpv))
                    ||exo.isSelected()==mpv.isSelected())return null;
            var a=box(exo);var b=box(mpv);
            if(a.right>b.left||Math.min(a.bottom,b.bottom)<=Math.max(a.top,b.top))return null;
            String selected=exo.isSelected()?EXO:MPV;
            String focus=focused(exo,f,window)?EXO:focused(mpv,f,window)?MPV:"";
            return new Read(Surface.PICKER,window,title,List.of(),focus,selected);
        }
        var panel=WholeProof.id(root,"control");var row=WholeProof.id(panel,"action");
        if(owned(panel,window)&&owned(row,window)&&inside(panel,row)&&wideVideo(root,row,window)){
            var roles=new ArrayList<String>();
            String focus="",engine="";
            Rect prior=null;
            for(String name:LEFT_CHIPS){
                var nodes=WholeProof.ids(row,name);
                if(nodes.isEmpty())continue;
                if(nodes.size()!=1)return null;
                var chip=nodes.get(0);
                if(!owned(chip,window)||!chip.isClickable()||!inside(row,chip))return null;
                var bounds=box(chip);
                if(prior!=null&&(prior.right>bounds.left||
                        Math.min(prior.bottom,bounds.bottom)<=Math.max(prior.top,bounds.top)))return null;
                if(focused(chip,f,window))focus=name;
                if("player".equals(name))engine=text(chip);
                roles.add(name);
                prior=bounds;
            }
            if(!roles.contains("player")||!(EXO.equals(engine)||MPV.equals(engine))||focus.isEmpty())return null;
            return new Read(Surface.STRIP,window,row,List.copyOf(roles),focus,engine);
        }
        if(WholeProof.engineReadyFullscreen(ui,window))
            return new Read(Surface.FULL,window,root,List.of(),"","");
        return null;
    }

    static String android(UiAutomation ui,String mode) throws InterruptedException {
        return run(androidDevice(ui),mode);
    }

    static String androidQueue(UiAutomation ui,String mode) throws InterruptedException {
        return queue(androidDevice(ui),mode);
    }

    private static Device androidDevice(UiAutomation ui){
        return new Device(){
            public Read read(){return screen(ui);}
            public void delay() throws InterruptedException {Thread.sleep(90);}
            public boolean key(int code){
                long t=SystemClock.uptimeMillis();
                var down=new KeyEvent(t,t,KeyEvent.ACTION_DOWN,code,0,0,-1,0,0,InputDevice.SOURCE_DPAD);
                boolean d=ui.injectInputEvent(down,true), u=ui.injectInputEvent(KeyEvent.changeAction(down,KeyEvent.ACTION_UP),true);
                return d&&u;
            }
        };
    }
}
