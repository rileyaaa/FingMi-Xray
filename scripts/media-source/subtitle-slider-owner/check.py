#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""TV subtitle offset controls: actual generated panel, arithmetic and reset scope.
Material sliders/player are ordinary local API doubles. No media/device/native work.
"""
import argparse,runpy,subprocess,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
ap=argparse.ArgumentParser();ap.add_argument("--root",type=Path,default=ROOT);ap.add_argument("--baseline",action="store_true")
args=ap.parse_args();root=args.root.resolve()
common=root/"app/src/main/java/com/fongmi/android/tv"

with tempfile.TemporaryDirectory(prefix="tv-subtitle-slider-owner-") as tmp:
 dst=Path(tmp);classes=dst/"classes";classes.mkdir()
 def put(pkg,name,src):
  p=dst/"src"/pkg.replace(".","/")/(name+".java");p.parent.mkdir(parents=True,exist_ok=True);p.write_text("package "+pkg+";\n"+src)
 def actual(path,pkg,name,transform=None):
  text=path.read_text()
  if transform:text=transform(text)
  put(pkg,name,text.split("package "+pkg+";",1)[1])
 g=runpy.run_path(str(root/"scripts/media-source/tv-source.py"))
 package="com.fongmi.android.tv.ui.dialog"
 actual(common/"ui/dialog/SubtitleOffsetPanel.java",package,"SubtitleOffsetPanel",g["subtitle_offset_panel"])
 actual(common/"utils/SubtitleOffsetUtil.java","com.fongmi.android.tv.utils","SubtitleOffsetUtil")
 actual(common/"utils/SliderUtil.java","com.fongmi.android.tv.utils","SliderUtil")
 actual(common/"player/SubtitleResetScope.java","com.fongmi.android.tv.player","SubtitleResetScope")
 actual(root/"open-media/src/main/java/androidx/media3/common/text/SubtitleOffsets.java","androidx.media3.common.text","SubtitleOffsets")
 put(package,"Harness",(HERE/"Harness.java.in").read_text())
 put("androidx.annotation","Nullable","public @interface Nullable {}")
 put("android.content","Context","public class Context {public String getString(int id){return Integer.toString(id);}}")
 put("android.view","View","""import android.content.Context;
public class View {
 public static final int VISIBLE=0,GONE=8;
 private int visibility=VISIBLE; public boolean attached=true,enabled=true,focused;
 public View parent;
 public Context getContext(){return new Context();}
 public void setVisibility(int v){visibility=v;}
 public boolean isShown(){return visibility==VISIBLE&&attached&&(parent==null||parent.isShown());}
 public boolean isAttachedToWindow(){return attached;}
 public boolean isEnabled(){return enabled;}public void setEnabled(boolean b){enabled=b;}
 public boolean hasFocus(){return focused;}public boolean requestFocus(){focused=true;return true;}
}""")
 put("android.widget","TextView","public class TextView extends android.view.View {public CharSequence text;public void setText(int id){text=Integer.toString(id);}public void setText(CharSequence t){text=t;}public CharSequence getText(){return text;}}")
 put("android.widget","CompoundButton","public class CompoundButton extends android.view.View {private boolean checked;public void setChecked(boolean b){checked=b;}public boolean isChecked(){return checked;}}")
 put("com.google.android.material.slider","Slider","""import android.view.View;import java.util.*;
public class Slider extends View {
 public interface OnChangeListener {void onValueChange(Slider slider,float value,boolean fromUser);}
 public interface LabelFormatter {String getFormattedValue(float v);}
 final List<OnChangeListener> listeners=new ArrayList<>();
 float from,to,step,value;public LabelFormatter formatter;
 public void clearOnChangeListeners(){listeners.clear();}
 public void addOnChangeListener(OnChangeListener l){listeners.add(l);}
 public OnChangeListener latest(){return listeners.get(listeners.size()-1);}
 public int count(){return listeners.size();}
 public void setValueFrom(float v){from=v;} public void setValueTo(float v){to=v;}
 public void setStepSize(float v){step=v;} public void setLabelFormatter(LabelFormatter f){formatter=f;}
 public void setContentDescription(CharSequence t){} public void postInvalidate(){}
 public float getValueFrom(){return from;}public float getValueTo(){return to;}public float getStepSize(){return step;}
 public float getValue(){return value;}
 public void setValue(float v){value=v;for(OnChangeListener l:List.copyOf(listeners))l.onValueChange(this,v,false);}
 public void user(float v){value=v;for(OnChangeListener l:List.copyOf(listeners))l.onValueChange(this,v,true);}
}""")
 put("androidx.appcompat.app","AlertDialog","""public class AlertDialog{
 public interface Choice{void choose(AlertDialog d,int which);}
 public interface Dismiss{void where(AlertDialog d);}
 public Choice choice;private Dismiss dismiss;
 public void setOnDismissListener(Dismiss d){dismiss=d;}
 public void show(){} public void dismiss(){if(dismiss!=null)dismiss.where(this);}
}""")
 put("com.google.android.material.dialog","MaterialAlertDialogBuilder","""import android.content.Context;import androidx.appcompat.app.AlertDialog;
public class MaterialAlertDialogBuilder {
 private final AlertDialog d=new AlertDialog();
 public MaterialAlertDialogBuilder(Context c){}
 public MaterialAlertDialogBuilder setTitle(int r){return this;}
 public MaterialAlertDialogBuilder setNegativeButton(int r,AlertDialog.Choice c){return this;}
 public MaterialAlertDialogBuilder setItems(String[] s,AlertDialog.Choice c){d.choice=c;return this;}
 public AlertDialog create(){return d;}
}""")
 put("androidx.media3.common","C","public class C {public static final long TIME_UNSET=-9223372036854775807L;}")
 put("androidx.media3.common","MediaItem","public class MediaItem {}")
 put("androidx.media3.common","Player","public interface Player{int STATE_IDLE=1,COMMAND_GET_CURRENT_MEDIA_ITEM=2;int getPlaybackState();boolean isCommandAvailable(int c);MediaItem getCurrentMediaItem();}")
 put("androidx.media3.mpvplayer","MpvPlayer","public abstract class MpvPlayer implements androidx.media3.common.Player{public Runnable observeSubtitleOffsets(Runnable observer){return ()->{};}}")
 put("com.fongmi.android.tv","R","public final class R{public static final class string{public static final int subtitle_offset_primary=1,subtitle_offset_secondary=2,subtitle_offset=3,subtitle_offset_limit=4,subtitle_offset_both=5,subtitle_offset_reset=6,dialog_negative=7;}}")
 put("com.fongmi.android.tv.utils","Notify","public class Notify{public static int notices;public static void show(int id){notices++;}}")
 put("com.fongmi.android.tv.utils","Util","public class Util{public static boolean isLeanback(){return true;}}")
 put("com.fongmi.android.tv.player","PlayerManager","""import androidx.media3.common.*;import androidx.media3.common.text.SubtitleOffsets;
public class PlayerManager {
 public final MediaItem item=new MediaItem();
 public final Player player=new Player(){public int getPlaybackState(){return 3;}public boolean isCommandAvailable(int c){return true;}public MediaItem getCurrentMediaItem(){return item;}};
 public boolean released,secondary=true,supported=true;public int writes;
 public SubtitleOffsets offsets=SubtitleOffsets.ZERO;
 public record Selection(Object activeSecondarySelection0){public Object activeSecondarySelection(){return activeSecondarySelection0;}}
 public static class Selected {public Object activeSecondarySelection;}
 private final Selected selection=new Selected();
 public Selected getSubtitleSelectionState(){selection.activeSecondarySelection=secondary?this:null;return selection;}
 public Player getPlayer(){return player;}public boolean isReleased(){return released;}public boolean supportsSubtitleOffsets(){return supported;}
 public String getPlaybackId(){return "fixture-item";}public long getPlaybackAttempt(){return 1;}
 public long getSubtitleSelectionRevision(){return 1;}public boolean isEmpty(){return false;}
 public MediaItem getCurrentMediaItem(){return item;}
 public SubtitleOffsets getSubtitleOffsets(){return offsets;}public void setSubtitleOffsets(SubtitleOffsets o){offsets=o;writes++;}
}""")
 put("com.fongmi.android.tv.databinding","ViewSettingSliderBinding","""import android.view.View;import android.widget.TextView;import com.google.android.material.slider.Slider;
public class ViewSettingSliderBinding{
 public final View root=new View();public final Slider slider=new Slider();public final TextView title=new TextView(),value=new TextView();
 public ViewSettingSliderBinding(){slider.parent=root;}
 public View getRoot(){return root;}
}""")
 put("com.fongmi.android.tv.databinding","ViewSubtitleOffsetBinding","""import android.view.View;import android.widget.CompoundButton;
public class ViewSubtitleOffsetBinding{
 public final View root=new View(),linkOffsetsRow=new View();public final CompoundButton linkOffsets=new CompoundButton();
 public final ViewSettingSliderBinding timeOffset=new ViewSettingSliderBinding(),secondaryOffset=new ViewSettingSliderBinding();
 public ViewSubtitleOffsetBinding(){timeOffset.root.parent=root;secondaryOffset.root.parent=root;linkOffsetsRow.parent=root;linkOffsets.parent=linkOffsetsRow;}
 public View getRoot(){return root;}
}""")
 subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17","-Xlint:-options","-d",str(classes),*map(str,(dst/"src").rglob("*.java"))],check=True,timeout=30)
 assert int.from_bytes((classes/"com/fongmi/android/tv/ui/dialog/Harness.class").read_bytes()[6:8],"big")==61
 subprocess.run(["java","-cp",str(classes),package+".Harness","baseline" if args.baseline else "candidate"],check=True,timeout=10)
