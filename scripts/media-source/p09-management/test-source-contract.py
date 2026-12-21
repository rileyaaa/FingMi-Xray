"""Exact six TV Java classes with Canvas/clock/prefs doubles. Not Android."""
from pathlib import Path
import hashlib
import runpy
import subprocess
import sys
import tempfile
F=runpy.run_path(str(Path(__file__).with_name("fixture.py")))
FILES={
"DanmakuSetting.java":"86386dbd665b8eb92467c6302cfc96f1a52ca111",
"DanmakuConfig.java":"f600cc1dbecad260cd5b878084c77ebddbf0d426",
"DanmakuLanes.java":"a652e7b5b80495c4d9cd96afbdbb6c4a62b16163",
"DanmakuXml.java":"785462f9c9e395cc78a1f0dcfa7e08f7edc364d8",
"Danmaku.java":"fb726b16eeafa00f13f1a7756fa80d01058c4c5d",
"DanmakuOverlay.java":"b2724710b64a57520c7890a50a6dcd1441a29150",
}
STUB={
"android/graphics/Typeface.java":"public class Typeface {}",
"android/graphics/Shader.java":"public class Shader { public enum TileMode { CLAMP } }",
"android/graphics/LinearGradient.java":"public class LinearGradient extends Shader {public LinearGradient(float a,float b,float c,float d,int[] e,float[] f,TileMode g){} }",
"android/graphics/Color.java":"public class Color { public static final int BLACK=0xff000000; }",
"android/graphics/Paint.java":'''public class Paint {
 public static final int ANTI_ALIAS_FLAG=1;
 public enum Style {FILL,STROKE}
 public int color; public float size; public Style style;
 public Paint(int flags){} public void setTypeface(Typeface t){} public void setFakeBoldText(boolean x){}
 public void setTextSize(float s){size=s;} public float measureText(String s){return s.length()*size*.55f;}
 public float ascent(){return -size*.8f;}
 public void setColor(int c){color=c;} public void setAlpha(int a){}
 public void setStyle(Style s){style=s;} public void setShader(Shader s){}
 public void setStrokeWidth(float f){} public void setShadowLayer(float f,float a,float b,int c){} public void clearShadowLayer(){}
}''',
"android/graphics/Canvas.java":'''public class Canvas {
 public record Glyph(String text,int colour,float x,float y){}
 public final java.util.List<Glyph> visible=new java.util.ArrayList<>();
 private float x,y; public void save(){} public void restore(){x=y=0;}
 public void translate(float a,float b){x+=a;y+=b;}
 public void drawText(String s,float a,float b,Paint p){
   if (p.style==Paint.Style.FILL&&p.color!=Color.BLACK)visible.add(new Glyph(s,p.color,x+a,y+b));}
}''',
"android/view/View.java":'''public class View {
 public static final int VISIBLE=0,GONE=8,IMPORTANT_FOR_ACCESSIBILITY_NO=2;
 public int shown=0; public View(Object c){} public void setFocusable(boolean b){} public void setClickable(boolean b){}
 public void setVisibility(int i){shown=i;} public void setImportantForAccessibility(int i){}
 public int getWidth(){return 1280;} public int getHeight(){return 720;}
 public void invalidate(){} public void postInvalidateOnAnimation(){} public void postInvalidateDelayed(int delay){}
 protected void onDraw(android.graphics.Canvas c){} protected void onSizeChanged(int a,int b,int c,int d){}
}''',
"android/text/TextUtils.java":"public class TextUtils {public static boolean isEmpty(CharSequence s){return s==null||s.length()==0;} }",
"androidx/annotation/Nullable.java":"public @interface Nullable {}",
"androidx/media3/common/Player.java":'''public interface Player {
 int COMMAND_GET_CURRENT_MEDIA_ITEM=6;
 boolean isCommandAvailable(int cmd); long getContentPosition(); boolean isPlaying();
}''',
"androidx/media3/ui/PlayerView.java":'''public class PlayerView {
 public androidx.media3.common.Player current; public Object getContext(){return null;}
 public androidx.media3.common.Player getPlayer(){return current;}
}''',
"com/fongmi/android/tv/player/mpv/MpvConfigFile.java":"public class MpvConfigFile {public static Object getSubtitleFontsDirectory(){return null;}}",
"com/fongmi/android/tv/player/subtitle/ExternalFont.java":'''public class ExternalFont {
 public record Item(String storageKey){}
 public static Item find(String s,Object o){return null;}
 public static android.graphics.Typeface getTypeface(Item o){return null;}
}''',
"com/fongmi/android/tv/api/config/VodConfig.java":'''public class VodConfig {public static VodConfig get(){return new VodConfig();} public VodConfig getConfig(){return this;} public String getDanmaku(){return "";}}''',
"com/github/catvod/utils/Prefers.java":'''public class Prefers {
 private static final java.util.Map<String,Object> m=new java.util.HashMap<>();
 public static void put(String k,Object v){m.put(k,v);}
 private static Object get(String k,Object d){return m.getOrDefault(k,d);}
 public static boolean getBoolean(String k){return getBoolean(k,false);}
 public static boolean getBoolean(String k,boolean d){return (boolean)get(k,d);}
 public static int getInt(String k,int d){return (int)get(k,d);}
 public static long getLong(String k,long d){return (long)get(k,d);}
 public static float getFloat(String k,float d){return (float)get(k,d);}
 public static String getString(String k,String d){return (String)get(k,d);}
}''',
}
QA="""package androidx.media3.ui.danmaku;
import com.fongmi.android.tv.setting.DanmakuSetting;
import android.graphics.Canvas;
import androidx.media3.ui.PlayerView;
import androidx.media3.common.Player;
import java.util.*;import java.nio.file.*;
public class P09Source {
 static class Clock implements Player {
   long at;boolean allowed=true;
   public boolean isCommandAvailable(int cmd){return allowed;} public long getContentPosition(){return at;}
   public boolean isPlaying(){return true;}
 }
 static void demand(boolean a,String b){if(!a)throw new AssertionError(b);}
 static Canvas draw(DanmakuOverlay o,Clock clock,long at){
  clock.at=at;Canvas c=new Canvas();if(o.shown==0)o.onDraw(c);return c;
 }
 static List<String> text(Canvas c){return c.visible.stream().map(Canvas.Glyph::text).toList();}
 static DanmakuOverlay ready(PlayerView v,List<Danmaku> lines){
   var o=new DanmakuOverlay(v);o.setConfig(DanmakuSetting.getConfig());o.setVisible(DanmakuSetting.isShow());o.replace(lines,List.of());return o;
 }
 public static void main(String[] a)throws Exception{
   var lines=DanmakuXml.parse(Files.readString(Path.of(a[0])));
   var v=new PlayerView();var clock=new Clock();v.current=clock;
   var o=ready(v,lines);
   var all=List.of("ATLAS TOP GLOW","ATLAS TOP WAVE","ATLAS TOP TIDE","ATLAS BOTTOM BEAM");
   demand(text(draw(o,clock,4200)).isEmpty(),"before time");
   var base=draw(o,clock,6800);
   demand(text(base).equals(all)&&base.visible.get(0).y()<base.visible.get(1).y()&&
        base.visible.get(1).y()<base.visible.get(2).y()&&base.visible.get(3).y()>600,"four correctly separated");
   demand(text(draw(o,clock,11800)).equals(all)&&text(draw(o,clock,16800)).equals(all),
          "each new occurrence renders exactly four without duplicating expired captions");
   demand(text(draw(o,clock,20200)).isEmpty(),"after final ordinary expiry");
   demand(text(draw(o,clock,28000)).isEmpty(),"authored clear before the next burst");
   DanmakuSetting.putMaxTopLines(1);o.setConfig(DanmakuSetting.getConfig());
   demand(text(draw(o,clock,11600)).equals(List.of(all.get(0),all.get(3))),"one type only");
   DanmakuSetting.putShowTop(false);o.setConfig(DanmakuSetting.getConfig());
   demand(text(draw(o,clock,16600)).equals(List.of(all.get(3))),"top hidden bottom still works");
   o=ready(v,lines);
   demand(DanmakuSetting.getMaxTopLines()==1&&!DanmakuSetting.isShowTop()&&
        text(draw(o,clock,6800)).equals(List.of(all.get(3))),"new overlay finds saved values");
   DanmakuSetting.putShowTop(true);o.setConfig(DanmakuSetting.getConfig());
   demand(text(draw(o,clock,11600)).equals(List.of(all.get(0),all.get(3))),"re-enabled retains one");
   var other=ready(v,List.of());
   demand(text(draw(other,clock,6800)).isEmpty(),"preferences cannot bind another document");
   clock.allowed=false;
   demand(text(draw(o,clock,16300)).isEmpty(),"no current media item clock");
   clock.allowed=true;DanmakuSetting.putMaxTopLines(0);o.setConfig(DanmakuSetting.getConfig());
   demand(text(draw(o,clock,31200)).equals(all),"restore");
   System.out.println("P09_EXACT_PRODUCT 12/12; exact XML/config/lanes/overlay + JVM framework/preference doubles; no Android");
 }
}"""

def main(ref):
    with tempfile.TemporaryDirectory() as t:
        d=Path(t)
        def add(name,data):
            p=d/name;p.parent.mkdir(exist_ok=True,parents=True);p.write_text(data)
        for n,c in STUB.items():add(n,"package "+n.rsplit("/",1)[0].replace("/",".")+";\n"+c)
        for n,sha in FILES.items():
            raw=(ref/n).read_bytes()
            assert hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest()==sha,n
            add(n,raw.decode())
        add("P09Source.java",QA)
        (d/"synthetic.xml").write_bytes(F["xml"]())
        subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-d",str(d/"classes"),
                        *map(str,d.rglob("*.java"))],check=True,timeout=45)
        subprocess.run(["java","-cp",str(d/"classes"),"androidx.media3.ui.danmaku.P09Source",
                        str(d/"synthetic.xml")],check=True,timeout=12)
if __name__=="__main__":main(Path(sys.argv[1]))
