"""Replay TV audio-delay labels with production slider arithmetic and Exo output.
Material widgets are event stand-ins; this is not an Android rendering test.
"""
from pathlib import Path
import os
import re
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory

main = Path(__file__).resolve().parents[2] / "app/src/main/java/com/fongmi/android/tv"
panel = (main / "ui/dialog/AudioSettingPanel.java").read_text()
# Use the same public Media3 projection as the TV build, including its Exo/MPV offset adapter.
panel = runpy.run_path(str(main.parents[7] / "scripts/media-source/tv-source.py"))["panel"](panel)
slider = main / "utils/SliderUtil.java"
widget = """
package com.google.android.material.slider;
public class Slider {
    public interface Listener { void changed(Slider source, float value, boolean user); }
    public interface Format { String format(float value); }
    public Listener listener;
    public Format formatter;
    public float value, from, to, step;
    public boolean enabled=true;
    public void setEnabled(boolean value){enabled=value;}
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
    static class Player {
        static final int EVENT_TRACKS_CHANGED=1,EVENT_PLAYBACK_STATE_CHANGED=2,EVENT_AVAILABLE_COMMANDS_CHANGED=3;
        record Events(int event) {
            boolean contains(int expected){return event==expected;}
            boolean containsAny(int... expected){for(int item:expected)if(contains(item))return true;return false;}
        }
    }
    static class Manager {
        final TvAudioOutput real=new TvAudioOutput();
        Player current=new Player();
        boolean supported=true,reject,available=true;
        Long limit;
        int writes;
        Player getPlayer(){return current;}
        boolean supportsAudioOffset(){return supported;}
        long getAudioOffsetMs(){return real.getAudioOffsetMs();}
        void setAudioOffsetMs(long ms){
            writes++;
            if(!reject) real.setAudioOffsetMs(limit==null?ms:limit);
        }
    }
    final Manager player=new Manager();
    final Player eventSource;
    AudioDelay(){this(true);}
    AudioDelay(boolean ready) {
        if(!ready)player.current=null;
        eventSource=player.getPlayer();
    }
    boolean released;
    boolean isPlayerAvailable(){return player.available;}
    int previewCalls;
    void previewOriginal(boolean ignored){previewCalls++;}
    void updateAudioOutput(){}
    // Insert panel methods.
    boolean verify(int ms) {
        int thumb=Math.round((ms + 10000) / 100f) * 100 - 10000;
        if (player.getAudioOffsetMs()!=ms || slider.getValue()!=thumb)
            return false;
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
    static boolean check(String what, boolean ok){
        if(!ok)System.out.println("FAIL "+what);
        return ok;
    }
    static void receipt(){
        Locale.setDefault(Locale.US);Util.tv=true;
        int good=0,total=11;
        var working=new AudioDelay();working.setupOffsetSlider();working.slider.user(200);
        if(check("one accepted change",working.player.writes==1 && working.verify(200)))good++;
        var refused=new AudioDelay();refused.player.real.setAudioOffsetMs(137);refused.player.reject=true;
        refused.setupOffsetSlider();refused.slider.user(400);
        if(check("refused delay restores exact actual value",refused.player.writes==1 && refused.verify(137)))good++;
        refused.resetOffset();
        if(check("refused reset keeps actual delay and exact label",refused.player.writes==2 && refused.verify(137)))good++;
        var clipped=new AudioDelay();clipped.player.limit=-57L;
        clipped.setupOffsetSlider();clipped.slider.user(-400);
        if(check("backend adjustment shows accepted exact value",clipped.player.writes==1 && clipped.verify(-57)))good++;
        var unavailable=new AudioDelay();unavailable.player.supported=false;
        unavailable.player.real.setAudioOffsetMs(37);
        unavailable.setupOffsetSlider();
        unavailable.slider.user(300);unavailable.resetOffset();
        if(check("no capability disables offset and never writes",!unavailable.slider.enabled &&
             unavailable.player.writes==0 && unavailable.previewCalls==0 && unavailable.verify(37)))good++;
        unavailable.player.supported=true;
        unavailable.onEvents(unavailable.eventSource,new Player.Events(Player.EVENT_AVAILABLE_COMMANDS_CHANGED));
        unavailable.slider.user(300);
        if(check("recovered capability enables current output",unavailable.slider.enabled &&
             unavailable.player.writes==1 && unavailable.verify(300)))good++;
        var replaced=new AudioDelay();replaced.setupOffsetSlider();replaced.player.current=new Player();
        replaced.player.real.setAudioOffsetMs(115);
        replaced.slider.user(700);replaced.resetOffset();
        if(check("old core callback cannot mutate replacement",replaced.player.writes==0 &&
             replaced.player.getAudioOffsetMs()==115 && replaced.previewCalls==0))good++;
        var closed=new AudioDelay();closed.setupOffsetSlider();closed.released=true;
        closed.slider.user(400);closed.resetOffset();
        if(check("destroyed output panel cannot write",closed.player.writes==0 && closed.previewCalls==0))good++;
        var rebound=new AudioDelay();rebound.player.real.setAudioOffsetMs(137);
        rebound.setupOffsetSlider();
        Slider.Listener retired=rebound.slider.listener;
        rebound.setupOffsetSlider();
        retired.changed(rebound.slider,700,true);
        if(check("queued callback from an earlier slider binding is ignored",
                 rebound.player.writes==0 && rebound.previewCalls==0 && rebound.verify(137)))good++;
        rebound.slider.user(300);
        if(check("current slider binding still accepts normal change",
                 rebound.player.writes==1 && rebound.verify(300)))good++;
        var notReady=new AudioDelay(false);notReady.setupOffsetSlider();
        notReady.slider.user(400);notReady.resetOffset();
        if(check("missing engine remains disabled",!notReady.slider.enabled && notReady.player.writes==0 && notReady.previewCalls==0))good++;
        System.out.println("TV_AUDIO_OFFSET_RECEIPT "+good+"/"+total+" exact panel, Exo output and controlled backend; host");
        if(good!=total)throw new AssertionError("audio offset receipt");
    }
    public static void main(String[] args){new AudioDelay().run();receipt();}
}
"""
parts = re.findall(r"(?m)^    private static final int (?:MIN_AUDIO_OFFSET_MS|MAX_AUDIO_OFFSET_MS|AUDIO_OFFSET_STEP_MS) = .*?;$", panel)
# Project the production binding-owner field as well as the methods that use
# it. An independent map would let this regression diverge from the TV code.
owners, = re.findall(r"(?m)^    private final java\.util\.IdentityHashMap<Slider, Object> sliderOwners = .*?;$", panel)
parts.append(owners)
for name in ("setupOffsetSlider", "getAudioOffsetMs", "setAudioOffsetMs", "formatOffset", "resetOffset",
             "syncOffsetSlider", "canEditAudioOffset", "ownsAudioOffsetView", "supportsAudioOffset"):
    bodies = re.findall(r"(?ms)^    private \w+ " + name + r"\(.*?^    \}", panel)
    if bodies:
        body, = bodies
        parts.append(body)
events, = re.findall(r"(?ms)^    public void onEvents\(Player source, Player.Events events\) \{.*?^    \}", panel)
parts.append(events)
with TemporaryDirectory() as temp:
    root = Path(temp)
    (root / "Slider.java").write_text(widget)
    (root / "AudioDelay.java").write_text(probe.replace("// Insert panel methods.", "\n".join(parts)))
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-proc:none", "-encoding", "UTF-8",
                    "-cp", sys.argv[1], "-d", root, slider, root / "Slider.java", root / "AudioDelay.java"], check=True)
    subprocess.run(["java", "-cp", temp + os.pathsep + sys.argv[1], "AudioDelay"], check=True)
