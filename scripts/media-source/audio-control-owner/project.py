from pathlib import Path
import sys,re
phase=sys.argv[1];s=Path(phase+'/AudioSettingPanel.generated.java').read_text()
def method(n,optional=False):
 match=re.search(r'^    (?:private|public)?\s*(?:void|boolean|short\[\]|int) '+n+r'\(',s,re.M)
 if optional and not match:return ''
 assert match,n
 start=s.index('{',match.start());i=start+1;depth=1
 while depth:
  depth+=(s[i]=='{')-(s[i]=='}');i+=1
 return s[match.start():i]
fields='''private long bandRevision;
private final java.util.IdentityHashMap<Slider,Object> sliderOwners=new java.util.IdentityHashMap<>();''' if 'private long bandRevision;' in s else ''
Path('AudioProjection.java').write_text('''
import java.util.*;import java.util.function.IntConsumer;import java.util.concurrent.Executor;
import com.fongmi.android.tv.player.effect.audio.AudioEffectBands;
class AudioProjection {
 static class View{}
 static class R{static class string{static int audio_offset=1;}}
 static class Text {void setText(String s){}void setText(int s){} String getText(){return "control";}}
 interface LabelFormatter{String getFormattedValue(float v);}
 static class Slider {
   interface Listener{void changed(Slider s,float v,boolean f);}
   Listener listener;float value;
   void clearOnChangeListeners(){listener=null;}void addOnChangeListener(Listener l){listener=l;}
   void setContentDescription(String s){}void setValueFrom(float v){}void setValueTo(float v){}void setStepSize(float v){}
   void setLabelFormatter(LabelFormatter f){}void setEnabled(boolean b){}
   float getValue(){return value;}
   Runnable queued(float v,boolean from){Listener here=listener;return ()->{value=v;here.changed(this,v,from);};}
 }
 static class SliderUtil{static float snap(Slider s,float v){return v;}static void setValue(Slider s,float v){s.value=v;}}
 static class LayoutInflater{static LayoutInflater from(Object o){return new LayoutInflater();}}
 static class ViewSettingSliderBinding{Text title=new Text(),value=new Text();Slider slider=new Slider();
  static ViewSettingSliderBinding inflate(LayoutInflater i,Object p,boolean a){return new ViewSettingSliderBinding();}
  Object getRoot(){return this;}
 }
 static class BandsView{void removeAllViews(){}void addView(Object o){}Object getContext(){return this;}}
 static class Compare{boolean selected;void setSelected(boolean b){selected=b;}}
 static class Tabs{void clearOnButtonCheckedListeners(){}}
 static class CompoundButton{boolean enabled=true,shown=true,attached=true;void setEnabled(boolean b){enabled=b;}boolean isEnabled(){return enabled;}boolean isShown(){return shown;}boolean isAttachedToWindow(){return attached;}void setOnCheckedChangeListener(Object o){}}
 static class ChipGroup{}
 static class Binding{BandsView bands=new BandsView();Compare compare=new Compare();Tabs tabGroup=new Tabs();
  ViewSettingSliderBinding offset=new ViewSettingSliderBinding();CompoundButton audioPassThrough=new CompoundButton();}
 static class AudioSetting{
  static int writes;static short[] levels;static AudioEffectBands last;static boolean loudness;
  static boolean isEnabled(){return true;}static short[] getLevels(AudioEffectBands b){return new short[b.getCount()];}
  static void putCustomLevels(AudioEffectBands b,short[] x){last=b;levels=x.clone();writes++;}
  static void putLoudness(boolean b){loudness=b;writes++;}
 }
 static class AudioEffectPreset{static final int OFF=0;}
 static class AudioPresetLevels{static short[] of(int p,AudioEffectBands b){return new short[b.getCount()];}}
 static class Player{void removeListener(Object o){}}
 interface ListenableFuture<V>{}
 static class MoreExecutors {static Executor directExecutor(){return Runnable::run;}}
 static class Manager{
  Player current=new Player();boolean released,pending;int previewCalls;boolean preview;int offset,offsetWrites,passes;
  Player getPlayer(){return current;}
  boolean isReleased(){return released;}
  void previewAudioSetting(boolean b){preview=b;previewCalls++;}
  ListenableFuture<Void> setAudioPassThrough(Player p,boolean b){passes++;return null;}
 }
 final Binding binding=new Binding();final Manager player=new Manager();final Player eventSource=player.getPlayer();
 final List<ViewSettingSliderBinding> bandViews=new ArrayList<>();
 AudioEffectBands bands=AudioEffectBands.EMPTY;
 boolean released,previewOriginal;int currentTab,applyCalls,resetCalls,presetCalls,channelCalls,controlUpdates;
 Runnable stopComparing,stopObservingAudioOffset,stopObservingAudioOutput;
 static final int LEVEL_STEP=20,MIN_AUDIO_OFFSET_MS=-10000,MAX_AUDIO_OFFSET_MS=10000,AUDIO_OFFSET_STEP_MS=100;
 '''+fields+'''
 void changeBands(AudioEffectBands b){bands=b;bindBands();}
 void bindOption(ViewSettingSliderBinding item,IntConsumer setter){setupOptionSlider(item,1,-100,100,20,0,v->Float.toString(v),setter);}
 void bindOffset(){setupOffsetSlider();}void preview(boolean v){previewOriginal(v);}
 void presets(){onPresetChecked(new ChipGroup(),List.of(1));}void channels(){onChannelModeChecked(new ChipGroup(),List.of(1));}
 void loudness(){onLoudnessChanged(new CompoundButton(),true);}void reset(){onReset(new View());}void resetLong(){onResetLong(new View());}
 void passthrough(){onAudioPassThroughChanged(binding.audioPassThrough,true);}
 boolean isAudioPassThroughChanging(){return player.pending;}
 boolean isPlayerAvailable(){return !player.isReleased();}
 boolean canEditAudioOffset(){return ownsAudioOffsetView();}
 void setAudioOffsetMs(int offset){if(canEditAudioOffset()){player.offset=offset;player.offsetWrites++;}}
 void syncOffsetSlider(){}void observeAudioPassThrough(ListenableFuture<Void> f,Executor e){}
 void updateControls(){controlUpdates++;}
 void switchToCustom(){}void apply(){applyCalls++;}
 void updatePresetCheck(){}void applyPreset(ChipGroup c,int id){presetCalls++;}
 void bindChannelMode(){}int channelModeForChip(int id){return id;}void setChannelMode(int m){channelCalls++;}
 void resetAll(){resetCalls++;}void resetPreset(){resetCalls++;}void resetEqualizer(){resetCalls++;}
 void resetOffset(){resetCalls++;}void resetAdvanced(){resetCalls++;}
 String formatFrequency(int v){return ""+v;}String formatLevel(float f){return ""+f;}String formatOffset(float f){return ""+f;}
'''+ '\n'.join(method(n,optional=n=='ownsPanel') for n in ('ownsPanel','bindBands','addBandSlider','setupBandSlider','getCurrentLevels','getStepSize','setupOptionSlider','setupOffsetSlider','ownsAudioOffsetView','previewOriginal','release','onPresetChecked','onChannelModeChecked','onLoudnessChanged','onReset','onResetLong','onAudioPassThroughChanged'))+'\n}')
