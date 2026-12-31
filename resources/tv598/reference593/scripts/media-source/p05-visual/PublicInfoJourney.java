package org.fingmi593.wholeproof;

import android.app.UiAutomation;
import android.graphics.Rect;
import android.os.SystemClock;
import android.view.InputDevice;
import android.view.KeyEvent;
import android.view.accessibility.AccessibilityNodeInfo;
import java.util.List;
import java.util.function.Supplier;

/** Ordinary Player -> Info -> read -> Info off, for the disposable P05 fixture. */
final class PublicInfoJourney {
    static final String UNSEEN="P05_PUBLIC_INFO_NORMAL_NAVIGATION_UNWITNESSED";
    static final String RESET="P05_PUBLIC_INFO_NORMAL_RESTORE_UNWITNESSED";
    static final String TOKEN="P05_PUBLIC_INFO_TEXTURE_REPORTED_AND_CLOCK_ADVANCING";
    static final String FALLBACK="P05_PUBLIC_INFO_NON_TEXTURE_OR_PENDING_AND_CLOCK_ADVANCING";
    static final String OFF="P05_PUBLIC_INFO_ENTRIES_ABSENT";
    record Panel(Object root,int window,String focus) {}
    interface Device {
        long now();
        Object owner();
        Panel panel();
        boolean open() throws InterruptedException;
        boolean key(int code);
        String info(boolean off) throws InterruptedException;
        void pause() throws InterruptedException;
    }
    private static Panel stable(Device d,long cut){
        if(d.now()>=cut)return null;
        Panel a=d.panel(),b=d.panel();
        return a!=null&&a.equals(b)&&d.now()<cut?a:null;
    }
    private static Panel until(Device d,long end,String focus) throws InterruptedException {
        for(int tries=0;tries<13&&d.now()<end;tries++){
            var s=stable(d,end);
            if(s!=null&&focus.equals(s.focus()))return s;
            d.pause();
        }
        return null;
    }
    private static boolean land(Device d,Object owner,long end) throws InterruptedException {
        for(int tries=0;tries<12&&d.now()<end;tries++){
            if(owner.equals(d.owner())&&owner.equals(d.owner())&&d.now()<end)return true;
            d.pause();
        }
        return false;
    }
    private static boolean toggle(Device d,Object owner,long hard) throws InterruptedException {
        // Reuse the stock Player menu opener. It stops at the picker;
        // it does not click an engine or initiate the external chooser.
        if(hard-d.now()<7500||!owner.equals(d.owner())||!d.open()||hard-d.now()<3900)return false;
        long end=Math.min(hard,d.now()+2150);
        Panel initial=until(d,end,"mpv");
        if(initial==null||!initial.equals(d.panel())||d.now()>=end||!d.key(KeyEvent.KEYCODE_DPAD_UP))return false;
        Panel debug=until(d,end,"debug");
        if(debug==null||debug.window()!=initial.window()||!debug.root().equals(initial.root())||
                !debug.equals(d.panel())||d.now()>=end||!d.key(KeyEvent.KEYCODE_DPAD_CENTER))return false;
        return land(d,owner,Math.min(hard,d.now()+1800));
    }
    static String run(Device d) throws InterruptedException {
        final long start=d.now();
        if(start<0||start>Long.MAX_VALUE-26000)return UNSEEN;
        final long end=start+26000;
        var owner=d.owner();
        if(owner==null||!OFF.equals(d.info(true))||!owner.equals(d.owner()))return UNSEEN;
        if(!toggle(d,owner,end))return UNSEEN;
        String claim=d.info(false);
        if(!toggle(d,owner,end)||d.now()>=end||!OFF.equals(d.info(true))||!owner.equals(d.owner())||d.now()>=end)
            return RESET;
        return TOKEN.equals(claim)||FALLBACK.equals(claim)?claim:UNSEEN;
    }

    private static boolean local(AccessibilityNodeInfo n,int id) {
        return n!=null&&WholeProof.own(n)&&n.getWindowId()==id&&n.isVisibleToUser()&&n.isEnabled();
    }
    private static Rect box(AccessibilityNodeInfo n) {
        var b=new Rect();n.getBoundsInScreen(b);return b;
    }
    private static Panel picker(UiAutomation ui) {
        var f=WholeProof.foreground(ui);
        var root=f.root();int id=f.id();
        if(!"ACTIVE_TARGET".equals(f.status())||!local(root,id))return null;
        if(!WholeProof.ids(root,"control").isEmpty()||!WholeProof.ids(root,"progressLayout").isEmpty())return null;
        var title=WholeProof.id(root,"title");
        if(!local(title,id)||title.getText()==null||!List.of("Engine","播放引擎").contains(title.getText().toString()))return null;
        var exo=WholeProof.id(root,"exo");var mpv=WholeProof.id(root,"mpv");
        var other=WholeProof.id(root,"other");var debug=WholeProof.id(root,"debug");
        Rect frame=box(root);
        for(var n:new AccessibilityNodeInfo[]{exo,mpv,other,debug}) {
            if(!local(n,id)||!n.isFocusable()||!n.isClickable()||!frame.contains(box(n))||box(n).isEmpty())return null;
        }
        if(!mpv.isSelected()||exo.isSelected()||debug.isSelected()||other.isSelected()||
            box(exo).right>box(mpv).left+6||box(mpv).right>box(other).left+6||
            box(debug).bottom>=Math.min(box(exo).top,Math.min(box(mpv).top,box(other).top)))return null;
        var current=root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
        if(!local(current,id)||!current.isFocused())return null;
        String role=current.equals(mpv)?"mpv":current.equals(debug)?"debug":"";
        return role.isEmpty()?null:new Panel(root,id,role);
    }
    static String android(UiAutomation ui,Supplier<P05Optical.Region> current) throws InterruptedException {
        return run(new Device(){
            public long now(){return SystemClock.uptimeMillis();}
            public Object owner(){return current.get();}
            public Panel panel(){return picker(ui);}
            public boolean open() throws InterruptedException {
                return EngineRemote.P10_READY.equals(EngineRemote.openP10(ui));
            }
            public boolean key(int code){
                if(code!=KeyEvent.KEYCODE_DPAD_UP&&code!=KeyEvent.KEYCODE_DPAD_CENTER)return false;
                long time=SystemClock.uptimeMillis();
                var down=new KeyEvent(time,time,KeyEvent.ACTION_DOWN,code,0,0,-1,0,0,InputDevice.SOURCE_DPAD);
                boolean a=ui.injectInputEvent(down,true);
                boolean b=ui.injectInputEvent(KeyEvent.changeAction(down,KeyEvent.ACTION_UP),true);
                return a&&b;
            }
            public String info(boolean off) throws InterruptedException {return VisiblePlayerInfo.read(ui,current,off);}
            public void pause() throws InterruptedException {Thread.sleep(100);}
        });
    }
}
