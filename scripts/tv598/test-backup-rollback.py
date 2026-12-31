# Derived from readonly 593 8d501332 test-tv-ordinary-restore-rollback.py.
# No old source generator runs; current TV sources and writers are inspected directly.
#!/usr/bin/env python3
"""Exact ordinary TV preference rollback, size click and paired flags, typed synthetic store.
No Android, real databases, user backup, permission/state changes or network.
Deterministic latches model a normal Room commit failure or disk commit failure
after a preference has been published and a later ordinary UI click completes.
"""
import argparse,ast,re,subprocess,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
root=ROOT
shared=root/"app/src/main/java/com/fongmi/android/tv/setting"
def current(path):
    overlay=ROOT/"tv/overrides"/path.relative_to(ROOT)
    return (overlay if overlay.is_file() else path).read_text()
restore=current(root/"app/src/leanback/java/com/fingmi593/tv/TvRestorePreferences.java")
prefers=current(root/"catvod/src/main/java/com/github/catvod/utils/Prefers.java")
player=current(shared/"PlayerSetting.java")
setting=current(root/"app/src/leanback/java/com/fongmi/android/tv/ui/activity/SettingActivity.java")
assert "mBinding.size.setOnClickListener(this::setSize);" in setting
expected=set()
for group in ("ORDINARY_FLOAT_KEYS","ORDINARY_INT_KEYS","ORDINARY_LONG_KEYS","ORDINARY_COMPOUND_FLAG_KEYS"):
    expected.update(re.findall(r'"([^"]+)"',re.search(group+r" = Set.of\((.*?)\);",restore,re.S)[1]))
observed=set()
for name in ("PlayerSetting","SubtitleSetting","DanmakuSetting","SpeedSetting","VideoSetting","AudioSetting","Setting","PreloadSetting","LiveSetting"):
    raw=current(shared/(name+".java"))
    for token in re.findall(r'com\.fingmi593\.tv\.TvRestorePreferences\.putOrdinaryControl\(("[^"]+"|KEY_BACKGROUND),',raw):
        observed.add("background" if token=="KEY_BACKGROUND" else token[1:-1])
assert observed==expected-{"speed"},(observed-expected,expected-observed)
def method(src,name):
    m=re.search(r"(?m)^    (?:public|private|protected) (?:static )?[^\n{};]+?\b"+name+r"\([^\n{};]*\) \{",src)
    assert m,name
    d=1;i=m.end()
    while d:
        d+=(src[i]=="{")-(src[i]=="}");i+=1
    return src[m.start():i]
preset_sources=[]
for kind,sha,enum_sha in (("Video","8016849c993adfa261a4181da7487411075f0009","171da03f3b444e2e7c55da7a1613b331eeb4217e"),("Audio","abfa35a88fdd40f00454fea8abfdad5daba7635c","5bf2eca6b9a19ec2d3866be68b00010554328e3e")):
    sp=shared/(kind+"Setting.java")
    ep=shared.parent/"player/effect"/kind.lower()/(kind+"EffectPreset.java")
    raw=current(sp);en=current(ep)
    actual=raw
    names=["isEnabled","getPreset","putPreset"]
    constants=[]
    if kind=="Audio":
        names += ["getStability","putStability","getDialogue","putDialogue","getBoost","putBoost","getPreamp","putPreamp","isLoudnessEnabled","putLoudness","putCenterGain","putBalance","putChannelMode","resetAdvanced"]
        constants=re.findall(r"(?m)^    public static final int (?:MIN|MAX)_\w+ = -?[0-9]+;",raw)
    preset_sources.append("static class "+kind+"Setting{\n"+"\n".join(constants+[method(actual,n) for n in names])+"\n}")
    preset_sources.append("static class "+kind+"EffectPreset{\n"+"\n".join(re.findall(r"(?m)^    public static final int \w+ = [0-9]+;",en)+[method(en,"clamp")])+"\n}")
constants=re.findall(r"(?m)^    (?:private|public) static final int (?:MIN|MAX)_(?:SIZE|SCALE) = [0-9]+;",player)
assert len(constants)==4
files={
"com/github/catvod/utils/Prefers.java":prefers,
"com/fingmi593/tv/TvRestorePreferences.java":restore,
"android/content/SharedPreferences.java":r'''
package android.content;
import java.util.*;
public interface SharedPreferences{
 Map<String,?> getAll();String getString(String k,String d);int getInt(String k,int d);long getLong(String k,long d);float getFloat(String k,float d);boolean getBoolean(String k,boolean d);Editor edit();
 interface Editor{Editor putString(String k,String v);Editor putInt(String k,int v);Editor putLong(String k,long v);Editor putFloat(String k,float v);Editor putBoolean(String k,boolean v);Editor putStringSet(String k,Set<String> v);Editor remove(String k);boolean commit();void apply();}
}''',
"com/github/catvod/Runtime.java":"package com.github.catvod;public class Runtime{public static Object context(){return null;}}",
"androidx/preference/PreferenceManager.java":r'''
package androidx.preference;
import android.content.SharedPreferences;
import java.util.*;
public class PreferenceManager{
 public static final Store STORE=new Store();
 public static SharedPreferences getDefaultSharedPreferences(Object context){return STORE;}
 public static class Store implements SharedPreferences {
  public final Map<String,Object> values=new HashMap<>();
  public volatile Runnable afterRestorePublish,beforeRollbackPublish,afterRollbackPublish;
  public int restoreCommits;
  public synchronized void reset(){values.clear();afterRestorePublish=beforeRollbackPublish=afterRollbackPublish=null;restoreCommits=0;}
  public synchronized Map<String,?> getAll(){return new HashMap<>(values);}
  private synchronized <T>T get(String k,T d,Class<T> type){Object v=values.get(k);return v==null?d:type.cast(v);}
  public String getString(String k,String d){return get(k,d,String.class);}public int getInt(String k,int d){return get(k,d,Integer.class);}public long getLong(String k,long d){return get(k,d,Long.class);}public float getFloat(String k,float d){return get(k,d,Float.class);}public boolean getBoolean(String k,boolean d){return get(k,d,Boolean.class);}
  public Editor edit(){return new Edit();}
  class Edit implements Editor{
   final Map<String,Object> changes=new HashMap<>();
   public Editor putString(String k,String v){changes.put(k,v);return this;}public Editor putInt(String k,int v){changes.put(k,v);return this;}public Editor putLong(String k,long v){changes.put(k,v);return this;}public Editor putFloat(String k,float v){changes.put(k,v);return this;}public Editor putBoolean(String k,boolean v){changes.put(k,v);return this;}public Editor putStringSet(String k,Set<String> v){changes.put(k,new HashSet<>(v));return this;}public Editor remove(String k){changes.put(k,null);return this;}
   // Match SharedPreferences' publication-before-disk-completion contract.
   private void publish(){synchronized(Store.this){changes.forEach((k,v)->{if(v==null)values.remove(k);else values.put(k,v);});}}
   public boolean commit(){
    boolean worker=Thread.currentThread().getName().equals("restore-worker");
    int attempt=worker?++restoreCommits:0;
    if(worker&&attempt==2&&beforeRollbackPublish!=null){Runnable hook=beforeRollbackPublish;beforeRollbackPublish=null;hook.run();}
    publish();
    if(worker&&attempt==1&&afterRestorePublish!=null){Runnable hook=afterRestorePublish;afterRestorePublish=null;hook.run();return false;}
    if(worker&&attempt==2&&afterRollbackPublish!=null){Runnable hook=afterRollbackPublish;afterRollbackPublish=null;hook.run();return false;}
    return true;
   }
   public void apply(){publish();}
  }
 }
}'''}
files["Harness.java"]=r'''
import com.fingmi593.tv.TvRestorePreferences;
import com.github.catvod.utils.Prefers;
import androidx.preference.PreferenceManager;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicReference;
public class Harness{
 static final PreferenceManager.Store S=PreferenceManager.STORE;
 static class PlayerSetting{
 @@PLAYER@@
 }
 static class View{}
 static class Label{String text;void setText(String n){text=n;}}
 static class Binding{Label sizeText=new Label();}
 static class RefreshEvent{static int calls;static void size(){calls++;}}
 static class ActualSettingsButton{
 String[] size={"0","1","2","3"};
 Binding mBinding=new Binding();
 @@CLICK@@
 void click(){setSize(new View());}
 }
 @@PRESETS@@
 static class AudioChannelMode{static final int AUTO=0;static int clamp(int mode){if(mode!=AUTO)throw new AssertionError("Unexpected non-AUTO value");return mode;}}
 enum Failure{NONE,BEFORE_PREFS,AFTER_PREFS,DISK}
 static int total,passed;
 static void await(CountDownLatch latch){
  try{if(!latch.await(5,TimeUnit.SECONDS))throw new AssertionError("latch timeout");}
  catch(InterruptedException err){throw new AssertionError(err);}
 }
 static void check(String name,boolean yes,String detail){total++;if(yes)passed++;System.out.println((yes?"PASS ":"FAIL ")+name+" "+detail);}
 static Map<String,Object> values(){return Map.of("size",1,"scale",2);}
 static void reset(){S.reset();PlayerSetting.putSize(0);PlayerSetting.putScale(0);Prefers.put("danmaku_show",true);RefreshEvent.calls=0;}
 static void control(String name,Failure failure,int expectedSize,int expectedScale){
  reset();boolean failed=false;
  try{TvRestorePreferences.run(values(),r->{if(failure==Failure.BEFORE_PREFS)throw new IllegalStateException("Room precommit failure");r.run();if(failure==Failure.AFTER_PREFS)throw new IllegalStateException("Room commit refused");});}
  catch(IllegalStateException e){failed=true;}
  check(name,failed==(failure!=Failure.NONE)&&PlayerSetting.getSize()==expectedSize&&PlayerSetting.getScale()==expectedScale,"size="+PlayerSetting.getSize()+" scale="+PlayerSetting.getScale()+" refused="+failed);
 }
 static void lateEdit(String name,Failure failure,boolean sizeClick,boolean unrelatedEdit){
  lateEdit(name,failure,sizeClick?1:0,unrelatedEdit);
 }
 static void lateEdit(String name,Failure failure,int clicks,boolean unrelatedEdit){
  reset();boolean sizeClick=clicks>0;
  var published=new CountDownLatch(1);var newerEditCompleted=new CountDownLatch(1);
  Runnable afterPublish=()->{published.countDown();await(newerEditCompleted);};
  if(failure==Failure.DISK)S.afterRestorePublish=afterPublish;
  var thrown=new AtomicReference<Throwable>();
  Thread worker=new Thread(()->{
   try{TvRestorePreferences.run(values(),r->{r.run();if(failure!=Failure.DISK){afterPublish.run();if(failure==Failure.AFTER_PREFS)throw new IllegalStateException("Room commit refused");}});}
   catch(Throwable e){thrown.set(e);}
  },"restore-worker");worker.start();
  await(published);
  boolean restorationWasVisible=PlayerSetting.getSize()==1&&PlayerSetting.getScale()==2;
  ActualSettingsButton button=new ActualSettingsButton();
  for(int i=0;i<clicks;i++)button.click();
  if(unrelatedEdit)Prefers.put("danmaku_show",false);
  int chosen=(1+clicks)%4;boolean editObserved=!sizeClick||(PlayerSetting.getSize()==chosen&&Integer.toString(chosen).equals(button.mBinding.sizeText.text)&&RefreshEvent.calls==clicks);
  newerEditCompleted.countDown();
  try{worker.join(5000);}catch(InterruptedException e){throw new AssertionError(e);}
  if(worker.isAlive())throw new AssertionError("worker did not finish");
  int size=PlayerSetting.getSize(),scale=PlayerSetting.getScale();
  boolean expectedRefusal=failure!=Failure.NONE,refused=thrown.get() instanceof IllegalStateException;
  int expectedSize=sizeClick?chosen:expectedRefusal?0:1,expectedScale=expectedRefusal?0:2;
  boolean okay=restorationWasVisible&&editObserved&&refused==expectedRefusal
   &&size==expectedSize&&scale==expectedScale&&Prefers.getBoolean("danmaku_show",true)!=unrelatedEdit;
  check(name,okay,"restoration_visible="+restorationWasVisible+" newer_click_observed="+editObserved+" refused="+refused+" size="+size+" scale="+scale+" unrelated="+Prefers.getBoolean("danmaku_show",true));
 }
 static void duringRollback(String name,boolean afterPublish,boolean failRollback,int clicks,boolean secondKey){
  reset();var atRollback=new CountDownLatch(1);var edited=new CountDownLatch(1);
  Runnable hook=()->{atRollback.countDown();await(edited);};
  if(afterPublish)S.afterRollbackPublish=hook;else S.beforeRollbackPublish=hook;
  var thrown=new AtomicReference<Throwable>();
  Thread worker=new Thread(()->{
    try{TvRestorePreferences.run(values(),r->{r.run();throw new IllegalStateException("synthetic Room commit refusal");});}
    catch(Throwable error){thrown.set(error);}
  },"restore-worker");
  worker.start();await(atRollback);
  int initial=PlayerSetting.getSize();ActualSettingsButton button=new ActualSettingsButton();
  for(int i=0;i<clicks;i++)button.click();
  int chosen=(initial+clicks)%4;
  if(secondKey)PlayerSetting.putScale(1);
  boolean completed=PlayerSetting.getSize()==chosen&&RefreshEvent.calls==clicks;
  edited.countDown();try{worker.join(5000);}catch(InterruptedException e){throw new AssertionError(e);}
  if(worker.isAlive())throw new AssertionError("worker hung");
  boolean refused=thrown.get() instanceof IllegalStateException;
  boolean rollbackRefused=thrown.get()!=null&&thrown.get().getSuppressed().length>0;
  check(name,completed&&refused&&rollbackRefused==failRollback&&PlayerSetting.getSize()==chosen&&PlayerSetting.getScale()==(secondKey?1:0),"chosen="+chosen+" size="+PlayerSetting.getSize()+" scale="+PlayerSetting.getScale()+" rollbackRefused="+rollbackRefused);
 }
 static void sequentialNoNewEdit(){
  reset();PlayerSetting.putSize(3);
  try{TvRestorePreferences.run(values(),r->{r.run();throw new IllegalStateException("first");});}catch(IllegalStateException ignored){}
  boolean first=PlayerSetting.getSize()==3;
  try{TvRestorePreferences.run(values(),r->{r.run();throw new IllegalStateException("second");});}catch(IllegalStateException ignored){}
  check("ordinary_two_serial_failures_without_new_edit_restore_previous",first&&PlayerSetting.getSize()==3&&PlayerSetting.getScale()==0,"size="+PlayerSetting.getSize()+" scale="+PlayerSetting.getScale());
 }
 static void preset(boolean video,int value){if(video)VideoSetting.putPreset(value);else AudioSetting.putPreset(value);}
 static boolean enabled(boolean video){return video?VideoSetting.isEnabled():AudioSetting.isEnabled();}
 static int selectedPreset(boolean video){return video?VideoSetting.getPreset():AudioSetting.getPreset();}
 static void compound(String name,boolean video,boolean initiallyEnabled,int later,Failure failure){
  reset();preset(video,1);if(!initiallyEnabled)preset(video,0);
  String prefix=video?"video":"audio";Map<String,Object> restored=Map.of(prefix+"_enabled",true,prefix+"_preset",2,"scale",2);
  var published=new CountDownLatch(1);var userCompleted=new CountDownLatch(1);
  Runnable hook=()->{published.countDown();await(userCompleted);};
  if(failure==Failure.DISK)S.afterRestorePublish=hook;
  var thrown=new AtomicReference<Throwable>();
  Thread worker=new Thread(()->{
   try{TvRestorePreferences.run(restored,r->{r.run();if(failure!=Failure.DISK){hook.run();if(failure==Failure.AFTER_PREFS)throw new IllegalStateException("Room refusal");}});}
   catch(Throwable e){thrown.set(e);}
  },"restore-worker");worker.start();await(published);
  boolean restoredVisible=enabled(video)&&selectedPreset(video)==2&&PlayerSetting.getScale()==2;
  preset(video,later);boolean userVisible=enabled(video)==(later!=0)&&(later==0||selectedPreset(video)==later);
  userCompleted.countDown();try{worker.join(5000);}catch(InterruptedException e){throw new AssertionError(e);}
  if(worker.isAlive())throw new AssertionError("worker hung");
  boolean refused=thrown.get() instanceof IllegalStateException;
  boolean kept=enabled(video)==(later!=0)&&(later==0||selectedPreset(video)==later);
  check(name,restoredVisible&&userVisible&&kept&&refused==(failure!=Failure.NONE)&&PlayerSetting.getScale()==(failure!=Failure.NONE?0:2),"restored="+restoredVisible+" newer_preset_observed="+userVisible+" enabled_after="+enabled(video)+" preset_after="+selectedPreset(video)+" expected_enabled="+(later!=0)+" refused="+refused+" scale="+PlayerSetting.getScale());
 }
 static void compoundDuringRollback(String name,boolean video,int later){
  reset();preset(video,1);
  String prefix=video?"video":"audio";Map<String,Object> restored=Map.of(prefix+"_enabled",true,prefix+"_preset",2,"scale",2);
  var atRollback=new CountDownLatch(1);var edited=new CountDownLatch(1);
  S.beforeRollbackPublish=()->{atRollback.countDown();await(edited);};
  var thrown=new AtomicReference<Throwable>();Thread worker=new Thread(()->{
   try{TvRestorePreferences.run(restored,r->{r.run();throw new IllegalStateException("synthetic Room refusal");});}
   catch(Throwable e){thrown.set(e);}
  },"restore-worker");
  worker.start();await(atRollback);preset(video,later);
  boolean observed=enabled(video)==(later!=0)&&(later==0||selectedPreset(video)==later);
  edited.countDown();try{worker.join(5000);}catch(InterruptedException e){throw new AssertionError(e);}
  if(worker.isAlive())throw new AssertionError("worker hung");
  check(name,observed&&enabled(video)==(later!=0)&&(later==0||selectedPreset(video)==later)&&PlayerSetting.getScale()==0&&thrown.get() instanceof IllegalStateException,"enabled="+enabled(video)+" preset="+selectedPreset(video)+" scale="+PlayerSetting.getScale());
 }
 static void resetAdvancedCase(String name,boolean refused,boolean userReset){
  reset();AudioSetting.putLoudness(true);AudioSetting.putStability(50);
  var ready=new CountDownLatch(1);var done=new CountDownLatch(1);
  var thrown=new AtomicReference<Throwable>();
  Thread worker=new Thread(()->{try{TvRestorePreferences.run(Map.of("audio_loudness",true,"audio_stability",20,"scale",2),r->{r.run();ready.countDown();await(done);if(refused)throw new IllegalStateException("synthetic Room refusal");});}catch(Throwable e){thrown.set(e);}},"restore-worker");
  worker.start();await(ready);
  boolean restored=AudioSetting.isLoudnessEnabled()&&AudioSetting.getStability()==20&&PlayerSetting.getScale()==2;
  if(userReset)AudioSetting.resetAdvanced();
  boolean selected=!userReset||!AudioSetting.isLoudnessEnabled()&&AudioSetting.getStability()==0;
  done.countDown();try{worker.join(5000);}catch(InterruptedException e){throw new AssertionError(e);}
  if(worker.isAlive())throw new AssertionError("worker hung");
  int expectedStability=userReset?0:refused?50:20;
  boolean expectedLoudness=!userReset;
  check(name,restored&&selected&&(thrown.get() instanceof IllegalStateException)==refused&&AudioSetting.getStability()==expectedStability&&AudioSetting.isLoudnessEnabled()==expectedLoudness&&PlayerSetting.getScale()==(refused?0:2),"restored="+restored+" newer_reset_observed="+selected+" stability="+AudioSetting.getStability()+" loudness_after="+AudioSetting.isLoudnessEnabled()+" expected_loudness="+expectedLoudness);
 }
 static record Flag(String key,java.util.function.BooleanSupplier read){}
 static List<Flag> flags(){return List.of(
  new Flag("audio_enabled",AudioSetting::isEnabled),
  new Flag("video_enabled",VideoSetting::isEnabled),
  new Flag("audio_loudness",AudioSetting::isLoudnessEnabled));}
 static boolean typedFlag(Flag f,boolean expected){
  Object stored=S.getAll().get(f.key());
  return stored instanceof Boolean b&&b==expected&&f.read().getAsBoolean()==expected;
 }
 static Map<String,Object> flagValues(Flag f,Object value){
  Map<String,Object> result=new HashMap<>();result.put(f.key(),value);result.put("scale",2);return result;
 }
 static void restoreFlag(Flag f,String name,Boolean previous,Object value,Boolean expected){
  reset();if(previous!=null)Prefers.put(f.key(),previous);
  TvRestorePreferences.run(flagValues(f,value),Runnable::run);
  boolean okay=expected==null?!S.getAll().containsKey(f.key())&&!f.read().getAsBoolean():typedFlag(f,expected);
  check(f.key()+"_"+name,okay&&PlayerSetting.getScale()==2,
   "stored="+(S.getAll().get(f.key())==null?"ABSENT":S.getAll().get(f.key()).getClass().getSimpleName())+
   " read="+f.read().getAsBoolean()+" scale="+PlayerSetting.getScale());
 }
 static void rollbackFlag(Flag f,boolean malformed){
  reset();Prefers.put(f.key(),true);
  boolean[] published={false};boolean refused=false;
  try{TvRestorePreferences.run(flagValues(f,malformed?"true":false),r->{
   r.run();published[0]=typedFlag(f,malformed)&&PlayerSetting.getScale()==2;
   throw new IllegalStateException("synthetic Room refusal");
  });}catch(IllegalStateException expected){refused=true;}
  check(f.key()+(malformed?"_invalid_not_published_on_failure":"_valid_boolean_rollback"),
   published[0]&&refused&&typedFlag(f,true)&&PlayerSetting.getScale()==0,
   "published_expected_type="+published[0]+" refused="+refused+" restored="+f.read().getAsBoolean()+" scale="+PlayerSetting.getScale());
 }
 static void typedCompanionRestore(){
  for(Flag f:flags()){
   restoreFlag(f,"valid_true",false,true,true);
   restoreFlag(f,"valid_false",true,false,false);
   restoreFlag(f,"null_preserves",true,null,true);
   restoreFlag(f,"invalid_string_preserves",true,"true",true);
   restoreFlag(f,"invalid_number_preserves",true,new java.math.BigDecimal("1"),true);
   restoreFlag(f,"invalid_absent_preserves",null,new java.math.BigDecimal("0.0"),null);
   rollbackFlag(f,true);rollbackFlag(f,false);
  }
 }
 public static void main(String[] args){
  control("accepted_restore",Failure.NONE,1,2);
  control("early_room_failure_no_writes",Failure.BEFORE_PREFS,0,0);
  control("late_room_failure_no_new_edit",Failure.AFTER_PREFS,0,0);
  lateEdit("successful_restore_then_actual_click",Failure.NONE,true,false);
  lateEdit("late_room_failure_unrelated_edit_preserved",Failure.AFTER_PREFS,false,true);
  lateEdit("late_room_failure_must_not_undo_actual_size_click",Failure.AFTER_PREFS,true,true);
  lateEdit("disk_failure_must_not_undo_actual_size_click",Failure.DISK,true,true);
  lateEdit("disk_failure_no_new_size_edit",Failure.DISK,false,false);
  lateEdit("late_room_failure_same_value_completed_four_clicks",Failure.AFTER_PREFS,4,false);
  lateEdit("disk_failure_same_value_completed_four_clicks",Failure.DISK,4,false);
  duringRollback("ordinary_new_click_during_rollback_before_publish",false,false,1,false);
  duringRollback("ordinary_same_value_click_during_rollback_before_publish",false,false,4,false);
  duringRollback("ordinary_two_numeric_controls_during_rollback",false,false,1,true);
  duringRollback("ordinary_click_after_rollback_publish_even_if_disk_refused",true,true,1,true);
  sequentialNoNewEdit();
  compound("ordinary_video_enable_after_restore_must_not_be_disabled_by_rollback",true,false,3,Failure.AFTER_PREFS);
  compound("ordinary_video_explicit_off_after_restore_must_not_be_reenabled_by_rollback",true,true,0,Failure.AFTER_PREFS);
  compound("ordinary_audio_enable_after_restore_must_not_be_disabled_by_rollback",false,false,3,Failure.DISK);
  compound("ordinary_audio_explicit_off_after_restore_must_not_be_reenabled_by_rollback",false,true,0,Failure.DISK);
  compound("normal_video_new_preset_after_success",true,false,3,Failure.NONE);
  compound("normal_audio_off_after_success",false,true,0,Failure.NONE);
  compoundDuringRollback("ordinary_audio_preset_during_rollback",false,3);
  compoundDuringRollback("ordinary_video_off_during_rollback",true,0);
  resetAdvancedCase("ordinary_reset_advanced_success",false,true);
  resetAdvancedCase("ordinary_failed_restore_no_reset",true,false);
  resetAdvancedCase("ordinary_new_reset_advanced_during_failed_restore",true,true);
  typedCompanionRestore();
  System.out.println("ORDINARY_ROLLBACK_LOCAL="+passed+"/"+total+" not_android=true");
  if(passed!=total)System.exit(2);
 }
}
'''.replace("@@PLAYER@@","\n".join(constants+[method(player,n) for n in ("getSize","putSize","getScale","putScale")])).replace("@@CLICK@@",method(setting,"setSize")).replace("@@PRESETS@@","\n".join(preset_sources))
with tempfile.TemporaryDirectory(prefix="tv593-rollback-host-") as d:
    stage=Path(d)
    for name,src in files.items():
        p=stage/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(src)
    out=stage/"build";out.mkdir()
    compile_cmd=["java","-XX:-UsePerfData","-m","jdk.compiler/com.sun.tools.javac.Main","-d",str(out),*[str(stage/n) for n in files]]
    subprocess.run(compile_cmd,check=True,timeout=30)
    result=subprocess.run(["java","-XX:-UsePerfData","-cp",str(out),"Harness"],timeout=60)
    raise SystemExit(result.returncode)
