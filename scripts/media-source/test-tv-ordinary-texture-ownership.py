"""Ordinary TV renderer regression with the exact checked-out Java methods.

The Android and Media3 edge APIs below are small doubles; MpvTvOutput and
TvSurfaceBinding are the real TV Java sources. No emulator, APK or native
component is needed. Texture detach follows Android 9/11 TextureView's
public SurfaceTextureListener release contract.
"""
import hashlib
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[2]
UI=ROOT/"open-media/src/main/java/androidx/media3/ui"
APP=ROOT/"scripts/media-source"
BASELINE="4bb1daf54d74ffbd3339231e7889b12443cc2c80"
raw=(UI/"TvPlayerOutput.java").read_bytes()
renderer=raw.decode("utf-8")
binding=(UI/"TvSurfaceBinding.java").read_text(encoding="utf-8")
real=(APP/"MpvTvOutput.java").read_text(encoding="utf-8")
def methods(s):
    begin=s.index("    public void bind(Player next");end=s.index("    /** Navigation owns controls",begin)
    return s[begin:end]

STUB={
"android/graphics/SurfaceTexture.java":"""package android.graphics;
public class SurfaceTexture {
    public int releases;
    public void release(){if(++releases!=1)throw new AssertionError("texture double release");}
    private long timestamp;
    public void syntheticTimestamp(long t){timestamp=t;}
    public long getTimestamp(){return timestamp;}
}""",
"android/view/Surface.java":"""package android.view;
import android.graphics.SurfaceTexture;
public class Surface {
    public final SurfaceTexture texture;
    public int releases;
    public Surface(SurfaceTexture t){texture=t;}
    public boolean isValid(){return releases==0 && texture.releases==0;}
    public void release(){if(++releases!=1)throw new AssertionError("wrapper double release");}
}""",
"android/view/View.java":"""package android.view;
public class View {
    public Object parent;
    public Object getParent(){return parent;}
    public void setClickable(boolean b){}
    public void setFocusable(boolean b){}
}""",
"android/view/TextureView.java":"""package android.view;
import android.graphics.SurfaceTexture;
public class TextureView extends View {
    public interface SurfaceTextureListener {
        boolean onSurfaceTextureDestroyed(SurfaceTexture t);
        void onSurfaceTextureAvailable(SurfaceTexture t,int w,int h);
        void onSurfaceTextureSizeChanged(SurfaceTexture t,int w,int h);
        void onSurfaceTextureUpdated(SurfaceTexture t);
    }
    private SurfaceTextureListener l;
    private final SurfaceTexture t=new SurfaceTexture();
    public TextureView(Object ctx){}
    public boolean isAvailable(){return true;}
    public int getHeight(){return 720;}
    public int getWidth(){return 1280;}
    public SurfaceTexture getSurfaceTexture(){return t;}
    public SurfaceTextureListener getSurfaceTextureListener(){return l;}
    public void setSurfaceTextureListener(SurfaceTextureListener x){l=x;}
    public void syntheticVideoFrame(long t){
        this.t.syntheticTimestamp(t);
        if(l!=null)l.onSurfaceTextureUpdated(this.t);
    }
    public void frameworkDetach() {
        // Framework TextureView.releaseSurfaceTexture: absent listener
        // permits immediate release; false transfers the release.
        boolean shouldRelease = l == null || l.onSurfaceTextureDestroyed(t);
        if(shouldRelease)t.release();
    }
}""",
"android/view/SurfaceHolder.java":"""package android.view;
public interface SurfaceHolder {
 interface Callback {void surfaceCreated(SurfaceHolder owner);void surfaceChanged(SurfaceHolder owner,int f,int w,int h);void surfaceDestroyed(SurfaceHolder owner);}
 Surface getSurface();
 void addCallback(Callback c);
 void removeCallback(Callback c);
}""",
"android/view/SurfaceView.java":"""package android.view;
import android.graphics.SurfaceTexture;
public class SurfaceView extends View {
    public SurfaceView(Object ctx){}
    private final Surface s=new Surface(new SurfaceTexture());
    private final SurfaceHolder holder=new SurfaceHolder(){
      public Surface getSurface(){return s;}
      public void addCallback(Callback c){}
      public void removeCallback(Callback c){}
    };
    public SurfaceHolder getHolder(){return holder;}
}""",
"androidx/media3/common/VideoTransform.java":"""package androidx.media3.common;
public class VideoTransform{public static final VideoTransform DEFAULT=new VideoTransform();}""",
"androidx/media3/common/Timeline.java":"""package androidx.media3.common;
public class Timeline {
    private final Object item;
    public Timeline(Object x){item=x;}
    public static class Window {public Object uid;}
    public int getWindowCount(){return item==null?0:1;}
    public Window getWindow(int n,Window out){out.uid=item;return out;}
}""",
"androidx/media3/common/Player.java":"""package androidx.media3.common;
import android.view.*;
public interface Player {
   int COMMAND_SET_VIDEO_SURFACE=1,COMMAND_GET_TIMELINE=2,EVENT_MEDIA_ITEM_TRANSITION=3,
       EVENT_AVAILABLE_COMMANDS_CHANGED=4,EVENT_VIDEO_SIZE_CHANGED=5,EVENT_PLAYBACK_STATE_CHANGED=6;
   boolean isCommandAvailable(int c);
   default void addListener(Listener l){}
   default void removeListener(Listener l){}
   default Timeline getCurrentTimeline(){return new Timeline(null);}
   default int getCurrentMediaItemIndex(){return 0;}
   void setVideoTextureView(TextureView v);void clearVideoTextureView(TextureView v);
   void setVideoSurfaceView(SurfaceView v);void clearVideoSurfaceView(SurfaceView v);
   interface Listener {void onEvents(Player p,Events e);}
   class Events {public boolean contains(int x){return x==EVENT_MEDIA_ITEM_TRANSITION;}
     public boolean containsAny(int... x){for(int v:x)if(contains(v))return true;return false;}}
}""",
"com/fingmi593/tv/MpvPlaybackSlot.java":"""package com.fingmi593.tv;
import android.view.Surface;
import java.util.*;
final class MpvPlaybackSlot{
    private final Set<Surface> pinned=Collections.newSetFromMap(new IdentityHashMap<>());
    boolean retaining(Surface s){return pinned.contains(s);}
    void retain(Surface s){if(s!=null)pinned.add(s);}
    void finish(){pinned.clear();}
}""",
}
RENDER="""package androidx.media3.ui;
import android.view.*;
import androidx.media3.common.*;
public final class Render implements Player.Listener,TvSurfaceBinding.Link<Player,View> {
    private final Host host=new Host();
    private final TvSurfaceBinding<Player,View> binding=new TvSurfaceBinding<>(this);
    private Player player,backend;
    private View surface;
    private boolean OLD_FIELDS;
    private Object textureItem;
    static final class Host{void setPlayer(Player p){}}
    static final class FrameLayout{record LayoutParams(int w,int h){}}
    private void applyTransform(){} private void refresh(){}
    private void discMenu(Object p,Object q){}
    private Object getContext(){return this;}
    private void addView(View v,FrameLayout.LayoutParams p){if(v.parent!=null)throw new AssertionError();v.parent=this;}
    private void removeView(View v){
        if(v.parent!=this)throw new AssertionError("wrong detach");
        if(v instanceof TextureView t)t.frameworkDetach();
        v.parent=null;
    }
    public View surface(){return surface;}
    public void ordinary(Player p,boolean texture,boolean mpv,boolean video){ENTRY}
METHODS
}
"""
CASE="""package com.fingmi593.tv;
import androidx.media3.common.*;
import androidx.media3.ui.Render;
import android.view.*;
public class Check {
    private static final class M implements Player {
        Object occurrence=new Object(); Surface window; int observedFrames;
        final MpvPlaybackSlot hold=new MpvPlaybackSlot();
        final MpvTvOutput out=new MpvTvOutput(hold,s->{if(s!=null){hold.retain(s);window=s;}},s->observedFrames++);
        public boolean isCommandAvailable(int cmd){return true;}
        public Timeline getCurrentTimeline(){return new Timeline(occurrence);}
        public void setVideoTextureView(TextureView v){out.attach(v);}
        public void clearVideoTextureView(TextureView v){out.clear(v);}
        public void setVideoSurfaceView(SurfaceView v){out.attach(v);}
        public void clearVideoSurfaceView(SurfaceView v){out.clear(v);}
        void finish(){hold.finish();check(out.drain(),"unreleased ownership");}
    }
    private static final class E implements Player {
        Object target;
        public boolean isCommandAvailable(int cmd){return true;}
        public void setVideoTextureView(TextureView v){target=v;v.syntheticVideoFrame(80);}
        public void clearVideoTextureView(TextureView v){if(target==v)target=null;}
        public void setVideoSurfaceView(SurfaceView v){target=v;}
        public void clearVideoSurfaceView(SurfaceView v){if(target==v)target=null;}
    }
    static void check(boolean ok,String label){if(!ok)throw new AssertionError(label);}
    private static int regressions;
    static void contract(boolean condition,boolean old,String label){
        if(!condition){if(!old)throw new AssertionError(label);regressions++;System.out.println("ORIGINAL_REFUSED "+label);}
    }
    static void leave(boolean video,boolean old,String name){
        var r=new Render();var m=new M();r.ordinary(m,true,true,video);var original=m.window;
        check(original!=null&&original.isValid(),"start");
        r.unbind();
        contract(original.isValid()&&original.texture.releases==0&&original.releases==0,old,name+"_premature_texture_release");
        m.finish();
        check(original.releases==1&&original.texture.releases==1,"release exactly once");
    }
    static void castReopen(boolean old){
        var r=new Render();var abandoned=new M();r.ordinary(abandoned,true,true,false);
        var former=abandoned.window;var obsolete=r.surface();
        r.unbind();
        var current=new M();r.ordinary(current,true,true,false);
        check(current.window!=null && current.window.isValid() && r.surface()!=obsolete,"new ordinary Cast owner");
        contract(former.isValid()&&former.texture.releases==0,old,"cast_premature_texture_release");
        abandoned.finish();
        check(former.releases==1&&former.texture.releases==1&&current.window.isValid(),"old owner must not retire the new Cast surface");
        r.unbind(); current.finish();
    }
    static void handoff(boolean old){
        var r=new Render();var m=new M();var e=new E();r.ordinary(m,true,true,false);var oldTexture=r.surface();var prior=m.window;
        r.ordinary(e,true,false,false);
        contract(r.surface()!=oldTexture&&e.target==r.surface()&&prior.isValid(),old,"live_cross_engine_reused_texture");
        m.finish();
        if(!old)check(prior.texture.releases==1&&prior.releases==1,"retired sink released");
        r.unbind();check(e.target==null,"new sink clears");
    }
    static void episodes(boolean old){
        for(boolean vod:new boolean[]{false,true}) {
            var r=new Render();var m=new M();r.ordinary(m,true,true,vod);var previous=r.surface();var one=m.window;
            r.onEvents(m,new Player.Events());check(r.surface()==previous,"same occurrence no replacement");
            m.occurrence=new Object();r.onEvents(m,new Player.Events());
            check((r.surface()!=previous)==vod,"preserve branch item semantics");
            if(vod)check(one.isValid()&&one.texture.releases==0,"old Vod item retains until producer finishes");
            r.unbind();m.finish();
        }
    }
    static void receivingMpvFrame(boolean old){
        var r=new Render();var e=new E();var m=new M();
        r.ordinary(e,true,false,false);var previous=(TextureView)r.surface();
        check(previous.getSurfaceTexture().getTimestamp()>0,"actual old frame has a timestamp");
        r.ordinary(m,true,true,false);var fresh=(TextureView)r.surface();
        fresh.syntheticVideoFrame(195);
        contract(fresh!=previous && m.observedFrames==1,old,"live_exo_to_mpv_lost_first_frame_event");
        fresh.syntheticVideoFrame(200);
        check(m.observedFrames<2,"only one report per MPV registration");
        r.unbind();m.finish();
    }
    static void liveToggleRenderer(boolean old){
        var r=new Render();var m=new M();
        r.ordinary(m,true,true,false);var retired=m.window;var before=r.surface();
        r.ordinary(m,false,true,false);var borrowed=m.window;
        check(r.surface()!=before&&borrowed!=retired&&borrowed.isValid(),"fresh framework holder");
        contract(retired.isValid(),old,"live_texture_to_surface_retired_too_early");
        r.ordinary(m,true,true,false);var after=m.window;
        check(after!=retired&&after!=borrowed&&after.isValid(),"fresh live texture after public toggles");
        m.finish();
        check(retired.releases==1&&retired.texture.releases==1&&borrowed.releases==0&&after.isValid(),
              "only the retired owned texture may be released");
        r.unbind();m.finish();
        check(after.releases==1&&after.texture.releases==1,"final owned texture release exactly once");
    }
    static void borrowed(){
        var r=new Render();var m=new M();r.ordinary(m,false,true,false);var s=m.window;
        check(s.isValid(),"holder surface attaches");
        r.unbind();m.finish();check(s.releases==0,"borrowed holder neither detached as texture nor free");
    }
    public static void main(String[] flags){
        boolean old=flags[0].equals("old");
        leave(false,old,"live");castReopen(old);leave(true,false,"vod");
        handoff(old);episodes(old);receivingMpvFrame(old);liveToggleRenderer(old);borrowed();
        check(regressions==(old?5:0),"expected product difference");
        System.out.println("TV_TEXTURE_LIFETIME_ORDINARY "+flags[0]+" 8 groups; original defects="+regressions);
    }
}
"""
def run(version,s):
    fields=re.findall(r"(?m)^    private boolean ([A-Za-z0-9_, ]+, changingSurface);$",s)
    if len(fields)!=1:raise AssertionError("Review renderer owner declaration")
    extended="boolean mpvOwner, boolean vodItemRenewal)" in s
    projected=RENDER.replace("METHODS",methods(s)).replace("OLD_FIELDS",fields[0])
    projected=projected.replace("ENTRY","bind(p,texture,mpv,video);" if extended else "bind(p,texture,mpv && video);")
    with tempfile.TemporaryDirectory(prefix="atlas-tv-stock-render-") as tmp:
        root=Path(tmp); objects={
         **STUB,"androidx/media3/ui/Render.java":projected,"androidx/media3/ui/TvSurfaceBinding.java":binding,
         "com/fingmi593/tv/MpvTvOutput.java":real,"com/fingmi593/tv/Check.java":CASE}
        paths=[]
        for name,value in objects.items():
            f=root/name;f.parent.mkdir(parents=True,exist_ok=True);f.write_text(value,encoding="utf-8");paths.append(str(f))
        subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-encoding","UTF-8",
                        "-source","17","-target","17","-Xlint:-options","-d",str(root/"classes"),*paths],check=True)
        subprocess.run(["java","-cp",str(root/"classes"),"com.fingmi593.tv.Check",version],check=True)
if __name__=="__main__":
    old=sys.argv[1:]==["--exact-original-negative"]
    if sys.argv[1:] and not old:raise SystemExit("Only the pinned original may use --exact-original-negative.")
    if old and hashlib.sha1(b"blob "+str(len(raw)).encode()+bytes(1)+raw).hexdigest()!=BASELINE:
        raise SystemExit("Original TV renderer blob mismatch.")
    run("old" if old else "candidate",renderer)
