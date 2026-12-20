package org.fingmi593.wholeproof;

import android.app.UiAutomation;
import android.graphics.Rect;
import android.os.SystemClock;
import android.view.InputDevice;
import android.view.KeyCharacterMap;
import android.view.KeyEvent;
import android.view.View;
import android.view.accessibility.AccessibilityNodeInfo;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.Map;

/** Test-only stock TV VOD TimeBar; ordinary Right plus at most one Back/Center. */
final class SeekPreviewAndroid {
    record Owned(Object root,int window,Rect view,Rect control,Rect seek,Rect timebar) {}
    static class Surface {
        private final Map<String,AccessibilityNodeInfo> found=new HashMap<>();
        private final ArrayList<AccessibilityNodeInfo> videos=new ArrayList<>(2);
        final OffsetUi.Picking owner;
        int n;
        boolean invalid;
        Surface(OffsetUi.Picking owner){this.owner=owner;}
        boolean local(AccessibilityNodeInfo a){
            return a!=null&&a.isVisibleToUser()&&a.getWindowId()==owner.window()&&
                OffsetUi.PKG.equals(String.valueOf(a.getPackageName()));
        }
        private void traverse(AccessibilityNodeInfo a,int depth){
            if(a==null||!a.isVisibleToUser())return;
            if(invalid||!local(a)||++n>1000||depth>37||a.getChildCount()>100){invalid=true;return;}
            String id=String.valueOf(a.getViewIdResourceName());
            if(id.startsWith(OffsetUi.PREFIX)){
                String role=id.substring(OffsetUi.PREFIX.length());
                switch(role){
                    case "video" -> {
                        // The real action rail separate from the fullscreen FrameLayout
                        // contains the ordinary video-track TextView with the same id.
                        if(videos.size()>=2){invalid=true;return;}
                        videos.add(a);
                    }
                    case "progressLayout","control","seek","exo_progress","exo_position","exo_duration" -> {
                        if(found.put(role,a)!=null){invalid=true;return;}
                    }
                    case "action" -> {if(found.put(role,a)!=null){invalid=true;return;}}
                    case "channel","scroll","episode","recycler","error" -> {invalid=true;return;}
                }
            }
            for(int i=0;i<a.getChildCount()&&!invalid;i++)traverse(a.getChild(i),depth+1);
        }
        private boolean under(AccessibilityNodeInfo node,AccessibilityNodeInfo parent){
            for(int i=0;i<9&&local(node);i++,node=node.getParent())if(node.equals(parent))return true;
            return false;
        }
        private static Rect box(AccessibilityNodeInfo node){
            var r=new Rect();node.getBoundsInScreen(r);return r;
        }
        private static int seconds(AccessibilityNodeInfo node){
            var text=node.getText();
            if(text==null||text.length()>5)return -1;
            String raw=text.toString();
            if(!raw.matches("[0-9]{1,2}:[0-5][0-9]"))return -1;
            int colon=raw.indexOf(':');
            int min=Integer.parseInt(raw.substring(0,colon));
            return min<=2?min*60+Integer.parseInt(raw.substring(colon+1)):-1;
        }

        private AccessibilityNodeInfo mainVideo(AccessibilityNodeInfo root,AccessibilityNodeInfo control,
                                                AccessibilityNodeInfo action){
            if(!local(root)||!local(control)||videos.isEmpty())return null;
            var vp=box(root);
            if(!OffsetUi.acceptable(vp))return null;
            AccessibilityNodeInfo main=null,track=null;
            for(var node:videos){
                var r=box(node);
                var kind=String.valueOf(node.getClassName());
                if("android.widget.FrameLayout".equals(kind)&&under(node,root)&&under(control,node)&&
                   OffsetUi.acceptable(r)&&vp.contains(r)&&r.width()*100>=vp.width()*96&&r.height()*100>=vp.height()*96){
                    if(main!=null)return null;
                    main=node;
                }else if("android.widget.TextView".equals(kind)&&local(action)&&under(action,control)&&
                         !node.equals(action)&&under(node,action)&&
                         node.isClickable()&&node.isEnabled()&&node.isFocusable()&&OffsetUi.acceptable(r)&&
                         box(action).contains(r)&&r.height()*100<vp.height()*35){
                    if(track!=null)return null;
                    track=node;
                }else return null;
            }
            return main;
        }
        SeekPreviewCore.Mark read(){return shape(true);}
        private SeekPreviewCore.Mark shape(boolean requireFocus){
            traverse(owner.root(),0);
            if(invalid||found.size()!=(found.containsKey("action")?7:6))return null;
            var root=found.get("progressLayout");var control=found.get("control");
            var video=mainVideo(root,control,found.get("action"));
            if(video==null)return null;
            var seek=found.get("seek");var bar=found.get("exo_progress");
            var position=found.get("exo_position");var duration=found.get("exo_duration");
            if(!under(video,root)||!under(control,video)||!under(seek,control)||!under(bar,seek)||
               !under(position,seek)||!under(duration,seek)||!bar.isEnabled()||!bar.isFocusable()||
               !"android.widget.SeekBar".equals(String.valueOf(bar.getClassName())))return null;
            var hasBarFocus=bar.isFocused()&&bar.equals(owner.root().findFocus(AccessibilityNodeInfo.FOCUS_INPUT));
            if(requireFocus&&!hasBarFocus)return null;
            var viewport=box(root);var image=box(video);var dock=box(control);var ribbon=box(seek);var thumb=box(bar);
            var a=box(position);var b=box(duration);
            if(!OffsetUi.acceptable(viewport)||!OffsetUi.acceptable(image)||!OffsetUi.acceptable(dock)||
               !OffsetUi.acceptable(ribbon)||!OffsetUi.acceptable(thumb)||!OffsetUi.acceptable(a)||!OffsetUi.acceptable(b)||
               !viewport.contains(image)||!image.contains(dock)||!dock.contains(ribbon)||!ribbon.contains(thumb)||
               !ribbon.contains(a)||!ribbon.contains(b)||a.right>thumb.left||thumb.right>b.left||
               image.width()*100<viewport.width()*96||image.height()*100<viewport.height()*96||
               thumb.width()<150)return null;
            return new SeekPreviewCore.Mark(owner.window(),new Owned(owner.root(),owner.window(),image,dock,ribbon,thumb),
                                            bar,seconds(position),seconds(duration),hasBarFocus);
        }
        Aim aim(){
            var mark=shape(false);
            if(mark==null)return null;
            var from=owner.root().findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
            if(mark.focused())return new Aim(mark,from,false);
            var rail=found.get("action");
            var bar=found.get("exo_progress");
            if(!local(rail)||!under(rail,found.get("control"))||!local(from)||
               !from.isFocusable()||!from.isEnabled()||!from.isFocused()||!from.isClickable()||
               !under(from,rail)||!box(rail).contains(box(from))||box(from).top<box(bar).bottom)return null;
            var next=from.focusSearch(View.FOCUS_UP);
            return local(next)&&bar.equals(next)?new Aim(mark,from,true):null;
        }
    }
    record Aim(SeekPreviewCore.Mark mark,AccessibilityNodeInfo from,boolean up) {}
    static Aim aim(UiAutomation ui){
        var first=OffsetUi.pick(ui);
        if(first==null)return null;
        var result=new Surface(first).aim();
        var second=OffsetUi.pick(ui);
        return second!=null&&first.window()==second.window()&&first.root().equals(second.root())?result:null;
    }

    enum FocusResult { FOCUSED, STRUCTURE_OR_NEIGHBOR, SNAPSHOT_CHANGED, UP_DISPATCH, UP_NOT_OBSERVED }

    static FocusResult focus(UiAutomation ui)throws InterruptedException{
        final long stop=SystemClock.uptimeMillis()+2100;
        var before=aim(ui);Thread.sleep(95);var again=aim(ui);
        if(before==null)return FocusResult.STRUCTURE_OR_NEIGHBOR;
        if(!before.equals(again)||SystemClock.uptimeMillis()>=stop)return FocusResult.SNAPSHOT_CHANGED;
        if(!before.up())return before.mark().ready()?FocusResult.FOCUSED:FocusResult.STRUCTURE_OR_NEIGHBOR;
        final long start=SystemClock.uptimeMillis();
        var down=new KeyEvent(start,start,KeyEvent.ACTION_DOWN,KeyEvent.KEYCODE_DPAD_UP,0,0,
                              KeyCharacterMap.VIRTUAL_KEYBOARD,0,0,InputDevice.SOURCE_DPAD);
        boolean pressed=false,up;
        try{pressed=ui.injectInputEvent(down,true);}
        finally{
            var release=new KeyEvent(start,SystemClock.uptimeMillis(),KeyEvent.ACTION_UP,KeyEvent.KEYCODE_DPAD_UP,0,0,
                                     KeyCharacterMap.VIRTUAL_KEYBOARD,0,pressed?0:KeyEvent.FLAG_CANCELED,InputDevice.SOURCE_DPAD);
            up=ui.injectInputEvent(release,true);
        }
        if(!pressed||!up)return FocusResult.UP_DISPATCH;
        Aim exact=null;
        for(int i=0;i<8&&SystemClock.uptimeMillis()<stop;i++){
            var after=aim(ui);
            if(after==null)return FocusResult.UP_NOT_OBSERVED;
            if(before.mark().samePath(after.mark())&&after.mark().ready()&&!after.up()){
                if(after.equals(exact)&&SystemClock.uptimeMillis()<stop)return FocusResult.FOCUSED;
                exact=after;
            }else exact=null;
            Thread.sleep(95);
        }
        return FocusResult.UP_NOT_OBSERVED;
    }
    static SeekPreviewCore.Result run(UiAutomation ui,SeekPreviewCore.Action op)throws InterruptedException{
        return SeekPreviewCore.check(new SeekPreviewCore.Remote(){
            @Override public SeekPreviewCore.Mark read(){
                var current=OffsetUi.pick(ui);
                if(current==null)return null;
                var out=new Surface(current).read();
                var again=OffsetUi.pick(ui);
                return again!=null&&again.window()==current.window()&&again.root().equals(current.root())?out:null;
            }
            @Override public long mono(){return SystemClock.uptimeMillis();}
            @Override public void sleep(long ms)throws InterruptedException{Thread.sleep(ms);}
            @Override public boolean key(SeekPreviewCore.Key key,SeekPreviewCore.Mark exact,long stopAt){
                if(!exact.equals(read())||SystemClock.uptimeMillis()>=stopAt)return false;
                int code=switch(key){
                    case DPAD_RIGHT->KeyEvent.KEYCODE_DPAD_RIGHT;
                    case DPAD_CENTER->KeyEvent.KEYCODE_DPAD_CENTER;
                    case BACK->KeyEvent.KEYCODE_BACK;
                };
                long now=SystemClock.uptimeMillis();
                KeyEvent down=new KeyEvent(now,now,KeyEvent.ACTION_DOWN,code,0,0,KeyCharacterMap.VIRTUAL_KEYBOARD,0,0,InputDevice.SOURCE_DPAD);
                if(now>=stopAt)return false;
                boolean pressed=false,release;
                try{pressed=ui.injectInputEvent(down,true);}
                finally{
                    KeyEvent up=new KeyEvent(now,SystemClock.uptimeMillis(),KeyEvent.ACTION_UP,code,0,0,
                                            KeyCharacterMap.VIRTUAL_KEYBOARD,0,pressed&&SystemClock.uptimeMillis()<stopAt?0:KeyEvent.FLAG_CANCELED,
                                            InputDevice.SOURCE_DPAD);
                    release=ui.injectInputEvent(up,true);
                }
                return pressed&&release&&SystemClock.uptimeMillis()<stopAt;
            }
        },op);
    }
}
