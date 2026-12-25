#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Ordinary TV time-bar focus tenure, exact TV projection and player/UI doubles.
Optional --stock-timebar selects the verified Media3 DefaultTimeBar source for
its published key, timeout and focus-loss method bodies. No device, network,
native execution, protected routes or screenshots.
"""
import argparse, hashlib, re, runpy, subprocess, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
parser=argparse.ArgumentParser()
parser.add_argument("--root", type=Path, default=ROOT)
parser.add_argument("--stock-timebar", type=Path)
parser.add_argument("--baseline", action="store_true")
args=parser.parse_args()
root=args.root.resolve()
work=tempfile.TemporaryDirectory(prefix="tv-control-window-scrub-")
out=Path(work.name)/"java"
classes=Path(work.name)/"classes"
classes.mkdir()
stock=args.stock_timebar
def put(path,text):
 p=out/path
 p.parent.mkdir(parents=True,exist_ok=True)
 p.write_text(text)
def stub(pkg,name,java):
 put(pkg.replace('.','/')+'/'+name+'.java','package '+pkg+';\n'+java)
def read(name):
 if name in ("PlayerSeekView","TvSeekWindow"):
  path=root/"open-media/src/main/java/androidx/media3/ui"/(name+".java")
 else:
  layer="main" if name=="PlaybackActivity" else "leanback"
  path=root/"app/src"/layer/"java/com/fongmi/android/tv/ui/activity"/(name+".java")
 return path.read_text()
def meth(text,name, signature=None):
 m=re.search(r'^ *(?:(?:@Override|@NonNull)\s+)?(?:public|private|protected)\s+(?:final\s+)?[\w<>.?]+\s+'+name+r'\s*\([^;{}]*\)\s*\{',text,re.M)
 if signature is not None:
  m=re.search(r'^ *'+signature+r'\s*'+name+r'\s*\([^;{}]*\)\s*\{',text,re.M)
 if not m: raise ValueError(name)
 i=m.end(); count=1
 while count:
  if text[i]=='{':count+=1
  if text[i]=='}':count-=1
  i+=1
 return text[m.start():i]
for name in ('PlayerSeekView','TvSeekWindow'):
 stub('androidx.media3.ui',name,read(name).split('package androidx.media3.ui;',1)[1])
if stock:
 st=stock.read_text()
 pin=hashlib.sha256(stock.read_bytes()).hexdigest()
 if pin!="e591e9be5d4526429388a25daaaad805e21327272e46385b4e8ce67f6e33efaa":
  raise ValueError("Unexpected Media3 DefaultTimeBar source")
 print("TV_WINDOW_TIMEBAR_STOCK_SOURCE_SHA256",pin)
 names=['onKeyDown','onFocusChanged','setEnabled','onTouchEvent','startScrubbing','stopScrubbing','scrubIncrementally','getPositionIncrement','getScrubberPosition','positionScrubber','resolveRelativeTouchPosition','updateScrubbing','update','isInSeekBar']
 methods=[]
 for name in names:
  try: methods.append(meth(st,name))
  except ValueError:
   if name not in {'positionScrubber'}: raise
else:
 # This small double deliberately reproduces the observable contract only:
 # direction previews, an explicit OK or stock timeout commits, focus loss
 # can also commit, and disabling cancels only if no prior focus-drop did.
 print("TV_WINDOW_TIMEBAR_PUBLIC_EVENT_DOUBLE")
 methods=["""
 @Override public boolean onKeyDown(int keyCode,KeyEvent event) {
  if(!isEnabled() || duration<=0)return false;
  if(keyCode==KeyEvent.KEYCODE_DPAD_CENTER||keyCode==KeyEvent.KEYCODE_ENTER){
   if(!scrubbing)return false;stopScrubbing(false);return true;
  }
  if(keyCode==KeyEvent.KEYCODE_DPAD_LEFT||keyCode==KeyEvent.KEYCODE_DPAD_RIGHT){
   long next=Util.constrainValue((scrubbing?scrubPosition:position)+(keyCode==KeyEvent.KEYCODE_DPAD_RIGHT?keyTimeIncrement:-keyTimeIncrement),0,duration);
   if(!scrubbing){scrubbing=true;scrubPosition=next;for(OnScrubListener l:listeners)l.onScrubStart(this,next);}
   else {scrubPosition=next;for(OnScrubListener l:listeners)l.onScrubMove(this,next);}
   removeCallbacks(stopScrubbingRunnable);postDelayed(stopScrubbingRunnable,STOP_SCRUBBING_TIMEOUT_MS);return true;
  }
  return false;
 }
 @Override protected void onFocusChanged(boolean gainFocus,int direction,Rect rect){super.onFocusChanged(gainFocus,direction,rect);if(!gainFocus&&scrubbing)stopScrubbing(false);}
 @Override public void setEnabled(boolean enabled){super.setEnabled(enabled);if(scrubbing&&!enabled)stopScrubbing(true);}
 private void stopScrubbing(boolean canceled){removeCallbacks(stopScrubbingRunnable);scrubbing=false;for(OnScrubListener l:listeners)l.onScrubStop(this,scrubPosition,canceled);}
 private void update(){}
 """]
stub('androidx.media3.ui','DefaultTimeBar',"""
import android.view.*;
import android.graphics.*;
import android.content.Context;
import androidx.annotation.*;
import androidx.media3.common.C;
import androidx.media3.common.util.Util;
import java.util.*;
import static androidx.media3.common.util.Util.*;
import static androidx.media3.common.util.Assertions.*;
public class DefaultTimeBar extends View implements TimeBar {
 private static final long STOP_SCRUBBING_TIMEOUT_MS=1000;
 private static final int FINE_SCRUB_RATIO=3;
 private static final int DEFAULT_INCREMENT_COUNT=20;
 private final List<OnScrubListener> listeners=new ArrayList<>();
 final Rect seekBounds=new Rect(0,0,100,100), progressBar=new Rect(0,0,100,30), scrubberBar=new Rect(0,0,25,30), bufferedBar=new Rect(0,0,25,30);
 final Point touchPosition=new Point();
 final int fineScrubYThreshold=-50;
 int lastCoarseScrubXPosition;
 int keyCountIncrement=DEFAULT_INCREMENT_COUNT;
 long keyTimeIncrement=10_000,duration=40_000,position=5_000,scrubPosition,bufferedPosition;
 boolean scrubbing, focused;
 final Runnable stopScrubbingRunnable=()->stopScrubbing(false);
 public int canceled,accepted;
 public DefaultTimeBar(Context c){super(c);listeners.add(new OnScrubListener(){
    public void onScrubStart(TimeBar v,long p){} public void onScrubMove(TimeBar v,long p){}
    public void onScrubStop(TimeBar v,long p,boolean c){if(c)canceled++; else accepted++;}
 });}
 public void setDuration(long d){duration=d;if(d==C.TIME_UNSET&&scrubbing)stopScrubbing(true);}
 public void setPosition(long p){position=p;update();}
 public void setBufferedPosition(long p){bufferedPosition=p;}
 public void addListener(OnScrubListener l){listeners.add(l);}
 protected void onMeasure(int a,int b){}
 private void updateScrubberState(){}
 public void key(int k){onKeyDown(k,new KeyEvent(k));}
 public void loseFocus(){clearFocus();}
 public boolean hasPendingCommit(){return callbacks.contains(stopScrubbingRunnable);}
 public boolean active(){return scrubbing;}
 """+'\n'.join(methods)+'\n}')
app=read("PlaybackActivity")
# Generate only the actual normal TV PlaybackActivity source transform, not an
# Android build, test or runtime operation. Common original remains immutable.
g=runpy.run_path(str(root/"scripts/media-source/tv-source.py"))
for convert in ("comments","tv_background_explicit_pause_activity","tv_direct_resume_content_owner","tv_catalog_playback_lifecycle"):
 app=g[convert](app)
if "tv_scrub_window_owner" in g:
 if "lambda s: tv_scrub_window_owner(tv_catalog_playback_lifecycle(" not in (root/"scripts/media-source/tv-source.py").read_text():
  raise ValueError("TV transform is not staged")
 app=g["tv_scrub_window_owner"](app)
want=['isScrubbing','addSeekListener','captureNativeScrub','resumeNativeScrub','beginScrub','onScrubStop','clearScrub','cancelControlScrub','setScrubbing']
appMethods=[]
for n in want:
 appMethods.append(meth(app,n,r"protected void" if n=="onScrubStop" else None).replace("PlaybackActivity.this","Harness.this"))
apps={}
for typ in ['Video','Live','Cast']:
 t=read(typ+'Activity')
 cancel={"Video":"cancelInputForPlaybackChange","Live":"cancelLiveInput","Cast":"cancelCastControls"}[typ]
 use=['hideControl','onBackInvoked','onWindowFocusChanged','onPause','setR1Callback',cancel]
 if "void onScrubbingChanged(boolean scrubbing)" in t:use.append("onScrubbingChanged")
 if typ=="Live":use.append("renderChannelSelection")
 projected="\n".join(meth(t,n,r"protected void" if n=="onPause" else None) for n in use)
 apps[typ]="  static class "+typ+" extends Harness {\n"+projected+"\nvoid hide(){hideControl();}\nvoid arm(){setR1Callback();}\nvoid retire(){"+cancel+"();}\n}\n"
h=(HERE/"Harness.java.in").read_text().replace('//%APP_METHODS%', '\n'.join(appMethods)).replace('//%TYPES%', '\n'.join(apps.values()))
stub('androidx.media3.ui','Harness',h)
stub('android.content','Context','public class Context { public String getPackageName(){return "synthetic";} }')
stub('android.content.res','Resources','public class Resources { public int getIdentifier(String a,String b,String c){return 1;} }')
stub('android.util','AttributeSet','public interface AttributeSet {}')
stub('android.graphics','Color','public class Color {public static final int WHITE=0;}')
stub('android.graphics','Point','public class Point { public int x,y; public void set(int xx,int yy){x=xx;y=yy;} }')
stub('android.graphics','Rect',"""public class Rect {
 public int left,right,top,bottom; public Rect(int a,int b,int c,int d){left=a;top=b;right=c;bottom=d;}
 public void set(Rect r){left=r.left;right=r.right;top=r.top;bottom=r.bottom;} public int width(){return right-left;} public boolean contains(int x,int y){return x>=left&&x<right&&y>=top&&y<bottom;}
}""")
stub('android.view','Gravity','public class Gravity {public static final int CENTER_VERTICAL=16;}')
stub('android.view','KeyEvent','public record KeyEvent(int code) {public static final int KEYCODE_DPAD_CENTER=23,KEYCODE_DPAD_LEFT=21,KEYCODE_DPAD_RIGHT=22,KEYCODE_ENTER=66;}')
stub('android.content','Intent','public class Intent {public static final int FLAG_ACTIVITY_NEW_TASK=1,FLAG_ACTIVITY_CLEAR_TOP=2,FLAG_ACTIVITY_SINGLE_TOP=4;public Intent(Object a,Class<?> b){} public Intent addFlags(int f){return this;} }')
stub('android.view','MotionEvent','''public record MotionEvent(int action,float getX,float getY) {
 public static final int ACTION_DOWN=0,ACTION_UP=1,ACTION_MOVE=2,ACTION_CANCEL=3; public int getAction(){return action;} public int getActionMasked(){return action;}
 public static MotionEvent obtain(long a,long b,int c,float x,float y,int f){return new MotionEvent(c,x,y);} public void recycle(){}
}''')
stub('android.os','SystemClock','public class SystemClock {public static long uptimeMillis(){return 0;}}')
stub('android.view','ViewParent','public interface ViewParent {void requestDisallowInterceptTouchEvent(boolean b); }')
stub('android.view','View',"""
import android.content.Context;
import android.content.res.Resources;
import android.graphics.Rect;
import java.util.*;
public class View implements ViewParent {
 public static final int GONE=8, VISIBLE=0;
 public final List<Runnable> callbacks=new ArrayList<>();
 public final Context context;
 private boolean enabled=true,focused=false,pressed=false;
 public boolean attached=true;
 public int visibility=VISIBLE,enabledChanges;
 public Runnable parentHide=()->{};
 public View(Context c){ context=c; }
 public Context getContext(){return context;} public Resources getResources(){return new Resources();}
 public void setId(int id){} public void setFocusable(boolean b){}
 public boolean isAttachedToWindow(){return attached;}
 public void setEnabled(boolean e){if(e==enabled)return;enabled=e;enabledChanges++;if(!enabled&&focused)clearFocus();}
 public boolean isEnabled(){return enabled;}
 public boolean isShown(){return visibility==VISIBLE&&attached;}
 public boolean requestFocus(){focused=true;return true;}
 public boolean isFocused(){return focused;}
 public void clearFocus(){if(!focused)return;focused=false;onFocusChanged(false,0,null);}
 public void setPressed(boolean p){pressed=p;}
 public boolean isPressed(){return pressed;}
 public void setVisibility(int v){visibility=v;if(v==GONE)parentHide.run();}
 protected void onAttachedToWindow(){} protected void onDetachedFromWindow(){}
 protected void onFocusChanged(boolean focused,int direction,Rect r){}
 public boolean onKeyDown(int key,KeyEvent event){return false;}
 public boolean onTouchEvent(MotionEvent event){return false;}
 public void invalidate(){} public void invalidate(Rect r){}
 public boolean postDelayed(Runnable r,long delay){callbacks.add(r);return true;}
 public boolean removeCallbacks(Runnable r){return callbacks.removeIf(t->t==r);}
 public View getParent(){return this;} public void requestDisallowInterceptTouchEvent(boolean b){}
 public void fire(){List<Runnable> pending=List.copyOf(callbacks);callbacks.clear();pending.forEach(Runnable::run);}
}
""")
stub('android.widget','LinearLayout',"""
import android.view.View; import android.content.Context; import android.util.AttributeSet;
public class LinearLayout extends View {
 public static final int HORIZONTAL=0;
 public LinearLayout(Context c,AttributeSet a){super(c);}
 public void setOrientation(int v){} public void setGravity(int g){}
 public void addView(View v,LayoutParams p){}
 public static class LayoutParams {
   public static final int WRAP_CONTENT=-2;
   public LayoutParams(int a,int b){} public LayoutParams(int a,int b,float c){}
 }
}
""")
stub('android.widget','TextView',"""
public class TextView extends android.view.View {
 public TextView(android.content.Context c){super(c);} public void setText(String s){}
 public void setSingleLine(){} public void setTextColor(int c){}
}
""")
stub('androidx.media3.common','C','public class C {public static final long TIME_UNSET=-9223372036854775807L;}')
stub('androidx.media3.common','Player',"""
public interface Player {
 int EVENT_MEDIA_ITEM_TRANSITION=1,COMMAND_GET_CURRENT_MEDIA_ITEM=2,COMMAND_SEEK_IN_CURRENT_MEDIA_ITEM=3,COMMAND_PLAY_PAUSE=4,STATE_BUFFERING=5;
 interface Listener {default void onEvents(Player source,Events events){}}
 interface Events {boolean contains(int e);}
 void addListener(Listener l); void removeListener(Listener l);
 boolean isCommandAvailable(int c); long getDuration(); boolean isCurrentMediaItemSeekable();boolean isPlayingAd();
 long getContentPosition();long getContentBufferedPosition();boolean isPlaying();int getPlaybackState();void seekTo(long x);void setPlayWhenReady(boolean b);
}
""")
stub('androidx.media3.common.util','Util',"""
public class Util {
 public static String getStringForTime(long p){return Long.toString(p);}
 public static long constrainValue(long v,long min,long max){return Math.max(min,Math.min(max,v));}
 public static int constrainValue(int v,int min,int max){return Math.max(min,Math.min(max,v));}
}
""")
stub('androidx.media3.common.util','Assertions','public class Assertions {public static <T>T checkNotNull(T t){return java.util.Objects.requireNonNull(t);} }')
stub('androidx.annotation','Nullable','public @interface Nullable {}')
stub('androidx.annotation','NonNull','public @interface NonNull {}')
stub('androidx.media3.ui','TimeBar',"""
public interface TimeBar {
 interface OnScrubListener {void onScrubStart(TimeBar t,long p);void onScrubMove(TimeBar t,long p);void onScrubStop(TimeBar t,long p,boolean c);}
 void addListener(OnScrubListener l);
}
""")

subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17","-Xlint:-options","-d",str(classes),*map(str,out.rglob("*.java"))],check=True,timeout=40)
assert int.from_bytes((classes/"androidx/media3/ui/Harness.class").read_bytes()[6:8],"big")==61
subprocess.run(["java","-cp",str(classes),"androidx.media3.ui.Harness","baseline" if args.baseline else "candidate"],check=True,timeout=20)
work.cleanup()
