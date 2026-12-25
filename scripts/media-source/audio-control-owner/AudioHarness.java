import com.fongmi.android.tv.player.effect.audio.AudioEffectBands;
class AudioHarness{
 static int pass,total;
 static void yes(boolean ok,String msg){if(!ok)throw new AssertionError(msg);}
 static AudioEffectBands bands(int... fs){return new AudioEffectBands((short)-100,(short)100,fs);}
 static AudioProjection newPanel(){return new AudioProjection();}
 static void test(String n,Runnable r){total++;AudioProjection.AudioSetting.writes=0;try{r.run();pass++;System.out.println("PASS "+n);}catch(Throwable e){System.out.println("FAIL "+n+" "+e.getMessage());}}
 public static void main(String[] args){
  test("ordinary active band updates correct indexed value",()->{var p=newPanel();p.changeBands(bands(100,200,300));p.bandViews.get(2).slider.queued(40,true).run();yes(AudioProjection.AudioSetting.writes==1&&AudioProjection.AudioSetting.levels[2]==40,"active control lost");});
  test("retired high index cannot write or crash smaller layout",()->{var p=newPanel();p.changeBands(bands(100,200,300));var old=p.bandViews.get(2).slider.queued(40,true);p.changeBands(bands(100));old.run();yes(AudioProjection.AudioSetting.writes==0,"old event modified new layout");});
  test("retired same-index layout cannot change different frequencies",()->{var p=newPanel();p.changeBands(bands(100,200));var old=p.bandViews.get(1).slider.queued(40,true);p.changeBands(bands(500,1000));old.run();yes(AudioProjection.AudioSetting.writes==0,"wrong frequency modified");});
  test("same layout rebuilt after reset rejects old band callback",()->{var p=newPanel();var b=bands(100,200);p.changeBands(b);var old=p.bandViews.get(1).slider.queued(40,true);p.changeBands(b);old.run();yes(AudioProjection.AudioSetting.writes==0,"stale reset overridden");});
  test("released pane cannot write queued band",()->{var p=newPanel();p.changeBands(bands(100));var old=p.bandViews.get(0).slider.queued(40,true);p.release();old.run();yes(AudioProjection.AudioSetting.writes==0,"closed sheet wrote");});
  test("new engine rejects old band's queued click",()->{var p=newPanel();p.changeBands(bands(100));var old=p.bandViews.get(0).slider.queued(40,true);p.player.current=new AudioProjection.Player();old.run();yes(AudioProjection.AudioSetting.writes==0,"retired engine wrote");});
  test("rebound option ignores old queued value",()->{var p=newPanel();var item=new AudioProjection.ViewSettingSliderBinding();int[] seen={0};p.bindOption(item,x->seen[0]=x);var old=item.slider.queued(40,true);p.bindOption(item,x->seen[0]=x);old.run();yes(seen[0]==0,"old option changed new binding");item.slider.queued(60,true).run();yes(seen[0]==60,"normal option lost");});
  test("rebound offset ignores old queued value",()->{var p=newPanel();p.bindOffset();var old=p.binding.offset.slider.queued(200,true);p.bindOffset();old.run();yes(p.player.offsetWrites==0,"old offset override");p.binding.offset.slider.queued(400,true).run();yes(p.player.offset==400&&p.player.offsetWrites==1,"normal offset lost");});
  test("retired compare cleanup never touches replacement engine",()->{var p=newPanel();p.preview(true);yes(p.player.previewCalls==1,"normal preview");p.player.current=new AudioProjection.Player();p.release();yes(p.player.previewCalls==1,"retired compare reset replacement");});
  test("normal same-engine release restores audio comparison",()->{var p=newPanel();p.preview(true);p.release();yes(p.player.previewCalls==2&&!p.player.preview,"preview left enabled");});
  test("retired pane cannot change preset channel loudness reset passthrough",()->{var p=newPanel();p.player.current=new AudioProjection.Player();p.presets();p.channels();p.loudness();p.reset();p.resetLong();p.passthrough();yes(AudioProjection.AudioSetting.writes==0&&p.presetCalls==0&&p.channelCalls==0&&p.resetCalls==0&&p.player.passes==0,"old controls wrote");});
  test("current pane preserves preset channel loudness reset passthrough",()->{var p=newPanel();p.presets();p.channels();p.loudness();p.reset();p.resetLong();p.passthrough();yes(AudioProjection.AudioSetting.writes==1&&p.presetCalls==1&&p.channelCalls==1&&p.resetCalls==2&&p.player.passes==1,"normal controls lost");});
  test("non-user slider events remain read-only",()->{var p=newPanel();p.changeBands(bands(100));p.bandViews.get(0).slider.queued(40,false).run();yes(AudioProjection.AudioSetting.writes==0,"programmatic write");});
  test("ordinary pending output change cannot be queued twice",()->{var p=newPanel();p.passthrough();yes(p.player.passes==1,"initial change");p.player.pending=true;p.passthrough();yes(p.player.passes==1,"duplicate output write");});
  test("hidden or detached output switch cannot save",()->{var p=newPanel();p.binding.audioPassThrough.shown=false;p.passthrough();p.binding.audioPassThrough.shown=true;p.binding.audioPassThrough.attached=false;p.passthrough();yes(p.player.passes==0,"hidden/detached write");});
  test("pending readback enables no duplicate even if previous button still enabled",()->{var p=newPanel();p.player.pending=true;p.passthrough();yes(p.player.passes==0,"pending output write");});
  test("released manager rejects still-queued output controls",()->{var p=newPanel();p.player.released=true;p.passthrough();yes(p.player.passes==0,"released player write");});
  System.out.println("TV_AUDIO_CONTROL_OWNER "+pass+"/"+total);if(pass!=total)System.exit(1);
 }
}
