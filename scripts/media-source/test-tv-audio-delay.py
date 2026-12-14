"""Replay TV audio-delay labels with production slider arithmetic and Exo output.
Material widgets are event stand-ins; this is not an Android rendering test.
"""
from pathlib import Path
import os
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

main = Path(__file__).resolve().parents[2] / "app/src/main/java/com/fongmi/android/tv"
panel = (main / "ui/dialog/AudioSettingPanel.java").read_text()
slider = main / "utils/SliderUtil.java"
widget = """
package com.google.android.material.slider;
public class Slider {
    public interface Listener { void changed(Slider source, float value, boolean user); }
    public interface Format { String format(float value); }
    public Listener listener;
    public Format formatter;
    public float value, from, to, step;
    public void setValue(float v){value=v; if(listener!=null)listener.changed(this,v,false);}
    public void setValueFrom(float v){from=v;} public void setValueTo(float v){to=v;}
    public void setStepSize(float v){step=v;} public float getStepSize(){return step;}
    public float getValue(){return value;} public float getValueFrom(){return from;} public float getValueTo(){return to;}
    public void setLabelFormatter(Format f){formatter=f;} public void setContentDescription(String s){}
    public void postInvalidate(){} public void clearOnChangeListeners(){listener=null;}
    public void addOnChangeListener(Listener l){listener=l;}
    public void user(int ms){value=ms;listener.changed(this,ms,true);}
}
"""
probe = """
import com.fongmi.android.tv.utils.SliderUtil;
import com.google.android.material.slider.Slider;
import androidx.media3.exoplayer.audio.TvAudioOutput;
import java.util.Locale;
class AudioDelay {
    static class Util { static boolean tv; static boolean isLeanback(){return tv;} }
    static class R { static class string { static int audio_offset; } }
    static class Label { String text; void setText(Object s){text=s.toString();} String getText(){return text;} }
    final AudioDelay binding=this, offset=this;
    final Label title=new Label(), value=new Label();
    final Slider slider=new Slider();
    final TvAudioOutput player=new TvAudioOutput();
    boolean isPlayerAvailable(){return true;}
    void previewOriginal(boolean ignored){}
    // Insert panel methods.
    boolean verify(int ms) {
        int thumb=Math.round((ms + 10000) / 100f) * 100 - 10000;
        if (player.getAudioOffsetMs()!=ms || slider.getValue()!=thumb)
            throw new AssertionError("opening changed audio or grid");
        String wanted=Util.tv && thumb!=ms ? String.format("%+.3fs", ms/1000d) : String.format("%+.1fs",thumb/1000d);
        return wanted.equals(value.text) && wanted.equals(slider.formatter.format(slider.value));
    }
    void run() {
        int bad=0, count=0;
        for (Locale locale : new Locale[]{Locale.US,Locale.FRANCE}) {
            Locale.setDefault(locale);
            for (boolean tv : new boolean[]{true,false}) {
                Util.tv=tv;
                for (int ms : new int[]{-10000,-9999,-150,-115,-100,-50,-37,-1,0,1,37,49,50,100,115,9999,10000}) {
                    player.setAudioOffsetMs(ms);
                    setupOffsetSlider();
                    if (!verify(ms)) bad++;
                    int original=(int)slider.value;
                    int next=original<10000 ? original+100 : 9900;
                    slider.user(next); if (!verify(next)) bad++;
                    slider.user(original); if (!verify(original)) bad++;
                    resetOffset(); if (!verify(0)) bad++;
                    count+=4;
                }
            }
        }
        if (bad!=0) throw new AssertionError(bad+"/"+count+" label/tooltip mismatches");
        System.out.println("TV_AUDIO_OFFSET_PANEL "+count+"/"+count+" labels, tooltips, keys, reset; host");
    }
    public static void main(String[] args){new AudioDelay().run();}
}
"""
parts = re.findall(r"(?m)^    private static final int (?:MIN_AUDIO_OFFSET_MS|MAX_AUDIO_OFFSET_MS|AUDIO_OFFSET_STEP_MS) = .*?;$", panel)
for name in ("setupOffsetSlider", "getAudioOffsetMs", "setAudioOffsetMs", "formatOffset", "resetOffset"):
    body, = re.findall(r"(?ms)^    private \w+ " + name + r"\(.*?^    \}", panel)
    parts.append(body)
with TemporaryDirectory() as temp:
    root = Path(temp)
    (root / "Slider.java").write_text(widget)
    (root / "AudioDelay.java").write_text(probe.replace("// Insert panel methods.", "\n".join(parts)))
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-proc:none", "-encoding", "UTF-8",
                    "-cp", sys.argv[1], "-d", root, slider, root / "Slider.java", root / "AudioDelay.java"], check=True)
    subprocess.run(["java", "-cp", temp + os.pathsep + sys.argv[1], "AudioDelay"], check=True)
