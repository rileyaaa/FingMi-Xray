# SPDX-License-Identifier: GPL-3.0-only
"""Exercise actual settings panel callbacks with a TV view and player lifecycle double."""
from pathlib import Path
import subprocess
import tempfile

base = Path(__file__).resolve().parents[2] / "app/src/main/java/com/fongmi/android/tv"
panel = (base / "ui/dialog/SpeedSettingPanel.java").read_text(encoding="utf-8")
dialog = (base / "ui/dialog/SpeedSettingDialog.java").read_text(encoding="utf-8")
setting = (base / "setting/SpeedSetting.java").read_text(encoding="utf-8")
slider = (base / "utils/SliderUtil.java").read_text(encoding="utf-8")
factory = ""
if "private static SpeedSettingPanel createPanel(" in dialog:
    start = dialog.index("    private static SpeedSettingPanel createPanel(")
    factory = dialog[start:dialog.index("\n    }", start) + len("\n    }")]
source = r"""
import java.util.*;
import java.util.function.*;
import java.lang.reflect.*;
class SpeedControls {
    static class R { static class string { static final int speed_setting_current=1,speed_setting_long_press=2; } }
    static class Prefers {
        static float preferred=2f; static int writes;
        static float getFloat(String key,float def){return key.equals("speed_long_press")?preferred:def;}
        static void put(String key,float v){preferred=v;writes++;}
        static void put(String key,boolean v){}
        static boolean getBoolean(String key){return false;}
    }
    static class Util { static boolean tv=true; static boolean isLeanback(){return tv;} }
    static class View {
        Consumer<View> click;
        final List<Runnable> queued=new ArrayList<>();
        boolean post(Runnable work){queued.add(work);return true;}
        void removeCallbacks(Runnable work){queued.remove(work);}
        void drain(){var work=new ArrayList<>(queued);queued.clear();for(var item:work)item.run();}
        int getId(){return System.identityHashCode(this);}
        void setOnClickListener(Consumer<View> l){click=l;}
        void setEnabled(boolean yes){}
        void setAlpha(float alpha){}
    }
    static class TextView extends View {
        CharSequence text="";
        void setText(CharSequence s){text=s;}
        void setText(int res){text="Label";}
        CharSequence getText(){return text;}
    }
    interface Change{void set(Slider source,float value,boolean user);}
    static class Slider extends View {
        float from,to,step,value;
        Change listener;
        void setContentDescription(CharSequence s){}
        void clearOnChangeListeners(){listener=null;}
        void addOnChangeListener(Change c){listener=c;}
        void setValueFrom(float f){from=f;} float getValueFrom(){return from;}
        void setValueTo(float f){to=f;} float getValueTo(){return to;}
        void setStepSize(float f){step=f;} float getStepSize(){return step;}
        void setLabelFormatter(Function<Float,String> f){}
        void setNextFocusDownId(int id){}
        void setValue(float f){if(Math.abs(value-f)<0.00001)return;value=f;if(listener!=null)listener.set(this,f,false);}
        void user(float f){value=f;if(listener!=null)listener.set(this,f,true);}
    }
    static class Switch extends View {
        BiConsumer<View,Boolean> change; boolean checked;
        void setOnCheckedChangeListener(BiConsumer<View,Boolean> l){change=l;}
        void setChecked(boolean check){this.checked=check;if(change!=null)change.accept(this,check);}
        void user(boolean check){setChecked(check);}
    }
    static class ViewSettingSliderBinding {
        final Slider slider=new Slider();
        final TextView title=new TextView(),value=new TextView();
    }
    static class DialogSpeedSettingBinding {
        final ViewSettingSliderBinding speed=new ViewSettingSliderBinding(),longPressSpeed=new ViewSettingSliderBinding();
        final TextView preset01=new TextView(),preset02=new TextView(),preset03=new TextView(),preset04=new TextView(),
            preset05=new TextView(),preset06=new TextView(),preset07=new TextView(),preset08=new TextView();
        final View root=new View(),reset=new View(),skipSilenceRow=new View();
        final Switch skipSilenceSwitch=new Switch();
        View getRoot(){return root;}
    }
    static class PlaybackDialogFocus { static void request(View root, View view){} }
    static class MediaItem {final String mediaId;MediaItem(String id){mediaId=id;}}
    static class Player {
        static final int COMMAND_GET_CURRENT_MEDIA_ITEM=1;
        MediaItem item=new MediaItem("one");
        boolean mediaReadCommand=true;
        boolean isCommandAvailable(int command){return command==COMMAND_GET_CURRENT_MEDIA_ITEM && mediaReadCommand;}
        MediaItem getCurrentMediaItem(){if(!mediaReadCommand)throw new AssertionError("media command unavailable");return item;}
    }
    static class PlayerManager {
        Player nativePlayer=new Player();
        String playbackId="first";
        long playbackAttempt=1;
        boolean released,speedCommand=true,silence,skipSupport=true;
        float speed=1f,limit=5f;
        int speedWrites,skipWrites;
        boolean isReleased(){return released;}
        Player getPlayer(){return released?null:nativePlayer;}
        String getPlaybackId(){return playbackId;}
        long getPlaybackAttempt(){return playbackAttempt;}
        float getSpeed(){return speed;}
        float setSpeed(float v){if(speedCommand){speed=Math.min(limit,v);speedWrites++;}return speed;}
        boolean supportsSkipSilence(){return skipSupport;}
        boolean isSkipSilence(){return silence;}
        void setSkipSilenceEnabled(boolean b){silence=b;skipWrites++;}
    }
    static class PlaybackActivity {
        boolean owns=true;
        boolean ownsNativeTrackSelection(PlayerManager m){return owns;}
    }
    static class Fragment {
        View root;
        PlayerManager current;
        final PlaybackActivity activity=new PlaybackActivity();
        View getView(){return root;}
        PlaybackActivity requireActivity(){return activity;}
    }
    static class PlaybackDialog {
        static boolean isCurrentPlayer(Fragment f,PlayerManager m){return f.current==m;}
    }
""" + factory + "\n    static " + panel[panel.index("final class SpeedSettingPanel"):]
source += "\n    static " + setting[setting.index("public class SpeedSetting"):]
source += "\n    static " + slider[slider.index("public class SliderUtil"):]
source += r"""
    static final class Harness {
        final Fragment f=new Fragment();
        final DialogSpeedSettingBinding b=new DialogSpeedSettingBinding();
        final PlayerManager p=new PlayerManager();
        SpeedSettingPanel panel;
        int refreshed;
        Harness(boolean tv) {
            Util.tv=tv; Prefers.preferred=2f; Prefers.writes=0;
            f.root=b.getRoot();f.current=p; bind();
        }
        void bind() {
            if(panel!=null)detach();
            panel=create(this); panel.bind();
        }
        void detach() {
            try {SpeedSettingPanel.class.getDeclaredMethod("release").invoke(panel);}
            catch(NoSuchMethodException old){} catch(ReflectiveOperationException e){throw new AssertionError(e);}
        }
    }
"""
if factory:
    source += "    static SpeedSettingPanel create(Harness h){return createPanel(h.f,h.b,h.p,()->{h.refreshed++;h.bind();});}\n"
else:
    source += "    static SpeedSettingPanel create(Harness h){return new SpeedSettingPanel(h.b,h.p);}\n"
source += r"""
    static int passed,total;
    static boolean close(float a,float b){return Math.abs(a-b)<0.001f;}
    static void check(String description,boolean ok){total++;if(ok)passed++;else System.out.println("FAIL "+description);}
    public static void main(String[] args) {
        var h=new Harness(true);
        check("initial speed and skip state",close(h.b.speed.slider.value,1) && !h.b.skipSilenceSwitch.checked);
        h.b.speed.slider.user(1.3f);
        check("one current speed action",close(h.p.speed,1.3f) && h.p.speedWrites==1);
        h.b.speed.slider.setValue(1.5f);
        check("programmatic move is not a write",h.p.speedWrites==1);
        h.p.speedCommand=false;
        h.b.speed.slider.user(3.0f);
        check("unavailable command keeps actual slider",close(h.b.speed.slider.value,1.3f) &&
            "1.3x".contentEquals(h.b.speed.value.text) && h.p.speedWrites==1);
        h.p.speedCommand=true;h.p.limit=1.5f;
        h.b.speed.slider.user(3f);
        check("engine limit reflected",close(h.b.speed.slider.value,1.5f) && close(h.p.speed,1.5f) && h.p.speedWrites==2);
        h.b.longPressSpeed.slider.user(3.5f);
        h.b.skipSilenceSwitch.user(true);
        check("current global and skip controls",close(Prefers.preferred,3.5f) && h.p.silence && h.p.skipWrites==1);
        h.b.reset.click.accept(h.b.reset);
        check("current reset performs one of each",close(h.p.speed,1f) && !h.p.silence &&
            close(Prefers.preferred,2f) && h.p.speedWrites==3 && h.p.skipWrites==2 && Prefers.writes==2);
        for(String event:List.of("playback","attempt","engine","media","owner","manager","view","release")){
            var r=new Harness(true);
            var old=r.b.preset06.click;
            var reset=r.b.reset.click;
            var oldSlider=r.b.speed.slider.listener;
            var oldSkip=r.b.skipSilenceSwitch.change;
            Prefers.preferred=3.5f;
            boolean canRebind=List.of("playback","attempt","engine","media").contains(event);
            switch(event){
                case "playback" -> r.p.playbackId="second";
                case "attempt" -> r.p.playbackAttempt++;
                case "engine" -> r.p.nativePlayer=new Player();
                case "media" -> r.p.nativePlayer.item=new MediaItem("two");
                case "owner" -> r.f.activity.owns=false;
                case "manager" -> r.f.current=new PlayerManager();
                case "view" -> r.f.root=new View();
                case "release" -> r.detach();
            }
            old.accept(r.b.preset06); reset.accept(r.b.reset);
            oldSlider.set(r.b.speed.slider,2.5f,true); oldSkip.accept(r.b.skipSilenceSwitch,true);
            if(canRebind)check("one deferred rebind "+event,r.refreshed==0 && r.b.root.queued.size()==1);
            r.b.root.drain();
            check("stale callbacks "+event,r.p.speedWrites==0 && r.p.skipWrites==0 && Prefers.writes==0 &&
                close(Prefers.preferred,3.5f) && r.refreshed==(canRebind?1:0));
            if(canRebind){
                r.b.preset06.click.accept(r.b.preset06);
                check("new disposition "+event,r.p.speedWrites==1 && close(r.p.speed,2f));
            }
        }
        var lost=new Harness(true);
        lost.p.playbackAttempt++;
        lost.b.speed.slider.user(2f);
        lost.f.activity.owns=false;
        lost.b.root.drain();
        check("queued refresh will not reclaim lost playback",lost.refreshed==0 && lost.p.speedWrites==0);
        lost.f.activity.owns=true;
        lost.b.speed.slider.user(2f);
        lost.b.root.drain();
        lost.b.preset06.click.accept(lost.b.preset06);
        check("a new active action can recover after stale owner",lost.refreshed==1 && lost.p.speedWrites==1);
        var retired=new Harness(true);
        retired.p.playbackId="next";
        retired.b.longPressSpeed.slider.user(4f);
        retired.detach();
        retired.b.root.drain();
        check("release cancels a refresh queued during slider dispatch",retired.refreshed==0 && Prefers.writes==0);
        var metadata=new Harness(true);
        metadata.p.nativePlayer.item=new MediaItem("one");
        metadata.b.preset06.click.accept(metadata.b.preset06);
        check("same-item metadata does not retire speed controls",metadata.p.speedWrites==1 && metadata.refreshed==0);
        var opaque=new Harness(true);opaque.p.nativePlayer.mediaReadCommand=false;opaque.bind();
        opaque.b.preset06.click.accept(opaque.b.preset06);
        check("speed remains available without a media lookup command",opaque.p.speedWrites==1 && close(opaque.p.speed,2f));
        var notReady=new Harness(true);notReady.p.playbackId=null;notReady.bind();
        notReady.b.preset06.click.accept(notReady.b.preset06);
        check("no current playback id",notReady.p.speedWrites==0);
        var phone=new Harness(false);
        phone.p.playbackId="second";phone.p.playbackAttempt++;phone.p.nativePlayer=new Player();
        phone.b.preset06.click.accept(phone.b.preset06);
        check("phone keeps old controls",phone.p.speedWrites==1 && close(phone.p.speed,2f));
        System.out.printf("TV_SPEED_CONTROL %d/%d real panel callbacks, no Android device%n",passed,total);
        if(passed!=total)System.exit(1);
    }
}
"""
with tempfile.TemporaryDirectory() as tmp:
    file = Path(tmp) / "SpeedControls.java"
    file.write_text(source, encoding="utf-8")
    subprocess.run(["java", "-Dfile.encoding=UTF-8", str(file)], check=True)
