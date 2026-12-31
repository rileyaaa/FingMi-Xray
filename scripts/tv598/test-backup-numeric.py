# Derived from readonly 593 8d501332 scripts/media-source/test-tv-ordinary-numeric-restore.py.
# Only source/input loading adapts; assertions exercise the current 598 code.
"""Restore ordinary numeric and paired Boolean TV preferences with the real Gson policy.
True restore/Prefers/value getter Java, synthetic backup JSON and typed memory
SharedPreferences/transaction doubles only; never restore user's data.
"""
import argparse, hashlib, re, subprocess, tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
root=ROOT
main=root/"app/src/main/java/com/fongmi/android/tv"
prefs=root/"catvod/src/main/java/com/github/catvod/utils/Prefers.java"
restore=root/"app/src/leanback/java/com/fingmi593/tv/TvRestorePreferences.java"
def current(path):
    overlay=ROOT/"tv/overrides"/path.relative_to(ROOT)
    return (overlay if overlay.is_file() else path).read_text()
import urllib.request,atexit
cache=tempfile.TemporaryDirectory(prefix="tv598-numeric-input-");atexit.register(cache.cleanup)
jar=Path(cache.name)/"gson.jar"
for line in (ROOT/"scripts/tv598/epg-jars.lock").read_text().splitlines():
    digest,size,origin,path=line.split()
    if "/gson/" not in path:continue
    assert origin=="central" and ".." not in path and not path.startswith("/")
    raw=urllib.request.urlopen("https://repo.maven.apache.org/maven2/"+path,timeout=30).read(int(size)+1)
    assert len(raw)==int(size) and hashlib.sha256(raw).hexdigest()==digest
    jar.write_bytes(raw)
assert jar.is_file()

def method(src,name):
    m=re.search(r"(?m)^    (?:public|private|protected) static [^\n{};]+?\b"+name+r"\([^\n{};]*\) \{",src)
    assert m,name
    d=1;i=m.end()
    while d:
        d+=(src[i]=="{")-(src[i]=="}");i+=1
    return src[m.start():i]

# Match the actual ordinary preference consumers, not storage key prefixes.
groups={
"SubtitleSetting":{
 "subtitle_scale":"getScale","subtitle_bitmap_brightness":"getBitmapBrightness","subtitle_position":"getPosition","subtitle_edge_width":"getEdgeWidth","subtitle_shadow":"getShadow","subtitle_secondary_position":"getSecondaryPosition","subtitle_foreground_opacity":"getTextOpacity","subtitle_background_opacity":"getBackgroundOpacity","subtitle_edge_opacity":"getEdgeOpacity"},
"DanmakuSetting":{
 "danmaku_text_scale":"getTextScale","danmaku_transparency":"getTransparency","danmaku_shadow_transparency":"getShadowTransparency","danmaku_stroke_width_multiplier":"getStrokeWidthMultiplier","danmaku_projection_offset_x":"getProjectionOffsetX","danmaku_projection_offset_y":"getProjectionOffsetY","danmaku_projection_transparency":"getProjectionTransparency","danmaku_scroll_area_ratio":"getScrollAreaRatio","danmaku_line_spacing":"getLineSpacing","danmaku_scroll_gap_ratio":"getScrollGapRatio"},
"SpeedSetting":{"speed_long_press":"getLongPress","speed":"getLongPress"},
"VideoSetting":{"video_saturation":"getSaturation","video_contrast":"getContrast","video_brightness":"getBrightness","video_sharpness":"getSharpness","video_shadow":"getShadow","video_gamma":"getGamma","video_hue":"getHue","video_temperature":"getTemperature"},
}
int_groups={
"SubtitleSetting":{"subtitle_style":"getStyleMode","subtitle_foreground_color":"getTextBaseColor","subtitle_background_color":"getBackgroundBaseColor","subtitle_edge_type":"getEdgeType","subtitle_edge_color":"getEdgeBaseColor","subtitle_secondary_track":"getSecondaryMode"},
"DanmakuSetting":{"danmaku_style_mode":"getStyleMode","danmaku_color_mode":"getColorMode","danmaku_max_on_screen":"getMaxOnScreen","danmaku_max_scroll_lines":"getMaxScrollLines","danmaku_max_top_lines":"getMaxTopLines","danmaku_max_bottom_lines":"getMaxBottomLines"},
"VideoSetting":{"video_preset":"getPreset"},
"AudioSetting":{"audio_preset":"getPreset","audio_stability":"getStability","audio_dialogue":"getDialogue","audio_boost":"getBoost","audio_preamp":"getPreamp","audio_center_gain":"getCenterGain","audio_balance":"getBalance","audio_channel_mode":"getChannelMode"},
"PlayerSetting":{"size":"getSize","scale":"getScale","background":"getBackground","buffer":"getBuffer"},
"Setting":{"wall":"getWall","wall_type":"getWallType","theme_color":"getThemeColor","wall_color":"getWallColor"},
"PreloadSetting":{"preload_threads":"getThreads","preload_size":"getSizeMb","preload_time":"getTimeSeconds"},
"LiveSetting":{"scale_live":"getScale"},
}
long_groups={"DanmakuSetting":{"danmaku_duration":"getDurationMs","danmaku_fixed_duration":"getFixedDurationMs"}}
boolean_groups={"VideoSetting":{"video_enabled":"isEnabled"},"AudioSetting":{"audio_enabled":"isEnabled","audio_loudness":"isLoudnessEnabled"}}
projected=[];getter_rows=[];int_rows=[];long_rows=[];flag_rows=[]
for name in dict.fromkeys([*groups,*int_groups,*long_groups,*boolean_groups]):
    keys=groups.get(name,{})
    ints=int_groups.get(name,{})
    longs=long_groups.get(name,{})
    flags=boolean_groups.get(name,{})
    s=current(main/"setting"/(name+".java"))
    seen=set(re.findall(r'Prefers\.getFloat\("([^"]+)"',s))|set(re.findall(r'getOpacity\("([^"]+)"',s))
    assert seen==set(keys),name
    constants=re.findall(r"(?m)^    (?:private|public) static final float \w+ = [-0-9.]+f;",s)
    constants+=re.findall(r"(?m)^    (?:private|public) static final (?:int|long) \w+ = -?[0-9]+L?;",s)
    methods=list(dict.fromkeys([*keys.values(),*ints.values(),*longs.values(),*flags.values()]))
    for key,getter in {**ints,**longs,**flags}.items():
        body=method(s,getter)
        if key=="background":
            assert 'public static final String KEY_BACKGROUND = "background";' in s and 'Prefers.getInt(KEY_BACKGROUND,' in body
            constants.append('public static final String KEY_BACKGROUND = "background";')
        else:assert f'"{key}"' in body,(name,key)
    if name=="SubtitleSetting":
        constants+=re.findall(r"(?m)^    (?:private|public) static final int (?:DEFAULT_TEXT_COLOR|DEFAULT_BACKGROUND_COLOR|DEFAULT_EDGE_TYPE|DEFAULT_EDGE_COLOR|DEFAULT_SECONDARY_MODE|SUBTITLE_COLOR_WHITE|SUBTITLE_COLOR_BLACK) = [^;]+;",s)
    if name=="SubtitleSetting":
        methods+=["clampBitmapBrightness","getOpacity","clampOpacity"]
        constants+=re.findall(r"(?m)^    private static final float (?:DEFAULT_EDGE_WIDTH|DEFAULT_SHADOW) = CaptionStyleCompat\.\w+;",s)
    if name=="SpeedSetting":methods+=["clampLongPress"]
    projected.append("static class "+name+" {\n"+"\n".join(constants+list(map(lambda m:method(s,m),methods)))+"\n}")
    getter_rows.extend('new Control("'+k+'",'+name+'::'+getter+')' for k,getter in keys.items())
    int_rows.extend('new Integral("'+k+'",'+name+'::'+getter+')' for k,getter in ints.items())
    long_rows.extend('new Integral("'+k+'",'+name+'::'+getter+')' for k,getter in longs.items())
    flag_rows.extend('new Flag("'+k+'",'+name+'::'+getter+')' for k,getter in flags.items())
for name,rel in [("AudioEffectPreset","audio"),("VideoEffectPreset","video")]:
    source=current(main/"player/effect"/rel/(name+".java"))
    constants=re.findall(r"(?m)^    public static final int \w+ = [0-9]+;",source)
    projected.append("static class "+name+" {\n"+"\n".join(constants+[method(source,"clamp")])+"\n}")


backup=current(main/"bean/Backup.java")
backup_methods=method(backup,"objectFrom")
assert "ToNumberPolicy.LAZILY_PARSED_NUMBER" in backup_methods
assert "Map<String, ?> prefers;" in backup
files={}
def add(path,text):files[path]=text
add("com/github/catvod/utils/Prefers.java",current(prefs))
add("com/fingmi593/tv/TvRestorePreferences.java",current(restore))
add("android/content/SharedPreferences.java",'''
package android.content;
import java.util.*;
public interface SharedPreferences{
 Map<String,?> getAll();String getString(String k,String d);int getInt(String k,int d);long getLong(String k,long d);float getFloat(String k,float d);boolean getBoolean(String k,boolean d);Editor edit();
 interface Editor{Editor putString(String k,String v);Editor putInt(String k,int v);Editor putLong(String k,long v);Editor putFloat(String k,float v);Editor putBoolean(String k,boolean v);Editor putStringSet(String k,Set<String> v);Editor remove(String k);boolean commit();void apply();}
}
''')
add("com/github/catvod/Runtime.java","package com.github.catvod;public class Runtime{public static Object context(){return null;}}")
add("androidx/preference/PreferenceManager.java",'''
package androidx.preference;
import android.content.SharedPreferences;import java.util.*;
public class PreferenceManager{
 public static final Store STORE=new Store();
 public static SharedPreferences getDefaultSharedPreferences(Object context){return STORE;}
 public static class Store implements SharedPreferences{
  public final Map<String,Object> values=new HashMap<>();public int refuse;
  public Map<String,?> getAll(){return new HashMap<>(values);}
  private <T>T get(String k,T d,Class<T> type){Object v=values.get(k);return v==null?d:type.cast(v);}
  public String getString(String k,String d){return get(k,d,String.class);}public int getInt(String k,int d){return get(k,d,Integer.class);}public long getLong(String k,long d){return get(k,d,Long.class);}public float getFloat(String k,float d){return get(k,d,Float.class);}public boolean getBoolean(String k,boolean d){return get(k,d,Boolean.class);}
  public Editor edit(){return new Edit();}
  class Edit implements Editor{
   final Map<String,Object> changes=new HashMap<>();
   public Editor putString(String k,String v){changes.put(k,v);return this;}public Editor putInt(String k,int v){changes.put(k,v);return this;}public Editor putLong(String k,long v){changes.put(k,v);return this;}public Editor putFloat(String k,float v){changes.put(k,v);return this;}public Editor putBoolean(String k,boolean v){changes.put(k,v);return this;}public Editor putStringSet(String k,Set<String> v){changes.put(k,new HashSet<>(v));return this;}public Editor remove(String k){changes.put(k,null);return this;}
   public boolean commit(){changes.forEach((k,v)->{if(v==null)values.remove(k);else values.put(k,v);});if(refuse>0){refuse--;return false;}return true;}
   public void apply(){commit();}
  }
 }
}
''')
code=r'''
import com.fingmi593.tv.TvRestorePreferences;import com.github.catvod.utils.Prefers;
import androidx.preference.PreferenceManager;import com.google.gson.*;import java.util.*;import java.util.function.*;
public class FloatRestore{
 static final PreferenceManager.Store S=PreferenceManager.STORE;
 static class Backup {
   private Map<String,?> prefers;
   @@BACKUP@@
 }
 // CaptionStyleCompat is not used for rendering here. Explicit typed
 // values are set before the getters; these inert default symbols only link.
 static class CaptionStyleCompat{static final float DEFAULT_EDGE_WIDTH=1f,DEFAULT_SHADOW_OFFSET=1f;static final int EDGE_TYPE_NONE=0,EDGE_TYPE_OUTLINE=1,EDGE_TYPE_DROP_SHADOW=2;}
 static class Color{static final int WHITE=-1,BLACK=0xff000000,TRANSPARENT=0;}
 // Inert API default/control symbols; no audio channel or danmaku engine.
 static class DanmakuConfig{static final int STYLE_STROKE=0,COLOR_MODE_DEFAULT=0;}
 static class AudioChannelMode{static final int AUTO=0;static int clamp(int v){return v;}}
 @@SETTINGS@@
 record Control(String key,DoubleSupplier getter){}
 static final List<Control> CONTROLS=List.of(@@CONTROLS@@);
 record Integral(String key,LongSupplier getter){}
 static final List<Integral> INTS=List.of(@@INTS@@);
 static final List<Integral> LONGS=List.of(@@LONGS@@);
 record Flag(String key,BooleanSupplier getter){}
 static final List<Flag> FLAGS=List.of(@@FLAGS@@);
 static void clean(){S.values.clear();S.refuse=0;}
 static Map<String,?> prefs(String fields){
   var b=Backup.objectFrom("{\"prefers\":{"+fields+"}}");if(b.prefers==null)throw new AssertionError("synthetic JSON did not parse");return b.prefers;
 }
 static void restore(String contents){TvRestorePreferences.run(prefs(contents),Runnable::run);}
 static String key(String s){return "\""+s+"\"";}
 static int passed,total;static final List<String> failed=new ArrayList<>();
 static void check(String label,BooleanSupplier test){total++;try{if(test.getAsBoolean()){passed++;return;}}catch(RuntimeException e){}failed.add(label);}
 static boolean exactFloat(String name,float expected){return S.values.get(name) instanceof Float f&&Float.floatToIntBits(f)==Float.floatToIntBits(expected);}
 static boolean exactInt(String name,int expected){return S.values.get(name) instanceof Integer i&&i==expected;}
 static boolean exactLong(String name,long expected){return S.values.get(name) instanceof Long l&&l==expected;}
 static boolean normalInt(Integral c,String lexical,int value){
  clean();Prefers.put(c.key(),value);long expected=c.getter().getAsLong();clean();Prefers.put(c.key(),7);
  restore(key(c.key())+":"+lexical);return exactInt(c.key(),value)&&c.getter().getAsLong()==expected;
 }
 static boolean normalLong(Integral c,String lexical,long value){
  clean();Prefers.put(c.key(),value);long expected=c.getter().getAsLong();clean();Prefers.put(c.key(),7000L);
  restore(key(c.key())+":"+lexical);return exactLong(c.key(),value)&&c.getter().getAsLong()==expected;
 }
 static boolean unchangedInt(Integral c,String lexical){
  clean();Prefers.put(c.key(),7);long expected=c.getter().getAsLong();restore(key(c.key())+":"+lexical);return exactInt(c.key(),7)&&c.getter().getAsLong()==expected;
 }
 static boolean unchangedLong(Integral c,String lexical){
  clean();Prefers.put(c.key(),7000L);long expected=c.getter().getAsLong();restore(key(c.key())+":"+lexical);return exactLong(c.key(),7000L)&&c.getter().getAsLong()==expected;
 }
 static boolean normal(Control c,String lexical,float value){
  clean();Prefers.put(c.key(),value);double expected=c.getter().getAsDouble();clean();Prefers.put(c.key(),.75f);
  restore(key(c.key())+":"+lexical);return exactFloat(c.key(),value)&&c.getter().getAsDouble()==expected;
 }
 static boolean unchanged(Control c,String lexical){
  clean();Prefers.put(c.key(),.75f);double expected=c.getter().getAsDouble();restore(key(c.key())+":"+lexical);return exactFloat(c.key(),.75f)&&c.getter().getAsDouble()==expected;
 }
 static boolean exactFlag(Flag f,boolean expected){return S.values.get(f.key()) instanceof Boolean b&&b==expected&&f.getter().getAsBoolean()==expected;}
 static String flagFields(Flag f,String lexical){return key(f.key())+":"+lexical+",\"size\":2.0";}
 static boolean flagValue(Flag f,String lexical){return prefs(key(f.key())+":"+lexical).get(f.key()) instanceof Boolean;}
 static boolean parserShape(Flag f){
  Object integer=prefs(key(f.key())+":1").get(f.key()),decimal=prefs(key(f.key())+":0.0").get(f.key());
  return flagValue(f,"true")&&flagValue(f,"false")
   &&prefs(key(f.key())+":\"true\"").get(f.key()) instanceof String
   &&integer instanceof Number&&integer.toString().equals("1")
   &&decimal instanceof Number&&decimal.toString().equals("0.0")
   &&prefs(key(f.key())+":null").get(f.key())==null
   &&prefs(key(f.key())+":[true]").get(f.key()) instanceof List<?>
   &&prefs(key(f.key())+":{\"value\":true}").get(f.key()) instanceof Map<?,?>;
 }
 static boolean restoreFlag(Flag f,String lexical,Boolean initial,Boolean expected){
  clean();if(initial!=null)Prefers.put(f.key(),initial);
  restore(flagFields(f,lexical));
  return exactInt("size",2)&&(expected==null?!S.values.containsKey(f.key())&&!f.getter().getAsBoolean():exactFlag(f,expected));
 }
 static boolean roundtripFlag(Flag f){
  for(boolean v:new boolean[]{true,false}){
   clean();Prefers.put(f.key(),v);Prefers.put("size",2);
   String json=new Gson().toJson(Map.of("prefers",S.getAll()));clean();Prefers.put(f.key(),!v);
   TvRestorePreferences.run(Backup.objectFrom(json).prefers,Runnable::run);
   if(!exactFlag(f,v)||!exactInt("size",2))return false;
  }
  return true;
 }
 static boolean rollbackFlag(Flag f,boolean malformed,boolean disk){
  clean();Prefers.put(f.key(),true);Prefers.put("size",0);
  boolean[] published={false};boolean refused=false;
  if(disk)S.refuse=1;
  try{TvRestorePreferences.run(prefs(flagFields(f,malformed?"\"true\"":"false")),r->{
   r.run();published[0]=exactFlag(f,malformed)&&exactInt("size",2);
   if(!disk)throw new IllegalStateException("synthetic Room refusal");
  });}catch(IllegalStateException expected){refused=true;}
  return refused&&(disk||published[0])&&exactFlag(f,true)&&exactInt("size",0);
 }
 static void checkPairedFlags(){
  for(Flag f:FLAGS){
   check(f.key()+"_json_shape",()->parserShape(f));
   check(f.key()+"_json_true",()->restoreFlag(f,"true",false,true));
   check(f.key()+"_json_false",()->restoreFlag(f,"false",true,false));
   check(f.key()+"_json_null",()->restoreFlag(f,"null",true,true));
   check(f.key()+"_json_string_rejected",()->restoreFlag(f,"\"true\"",true,true));
   check(f.key()+"_json_integer_rejected",()->restoreFlag(f,"1",true,true));
   check(f.key()+"_json_decimal_absent_rejected",()->restoreFlag(f,"0.0",null,null));
   check(f.key()+"_json_array_rejected",()->restoreFlag(f,"[true]",true,true));
   check(f.key()+"_json_object_rejected",()->restoreFlag(f,"{\"value\":true}",true,true));
   check(f.key()+"_json_roundtrip",()->roundtripFlag(f));
   check(f.key()+"_json_malformed_not_published_on_room_refusal",()->rollbackFlag(f,true,false));
   check(f.key()+"_json_valid_room_rollback",()->rollbackFlag(f,false,false));
   check(f.key()+"_json_valid_disk_rollback",()->rollbackFlag(f,false,true));
  }
 }
 public static void main(String[] args){
  for(var c:CONTROLS){
   check(c.key()+"_ordinary_decimal",()->normal(c,"0.5",.5f));
   check(c.key()+"_integer_notation",()->normal(c,"2",2f));
   check(c.key()+"_scientific_notation",()->normal(c,"2e0",2f));
   check(c.key()+"_ordinary_small_exponent",()->normal(c,"5e-1",.5f));
   check(c.key()+"_overflow_not_persisted",()->unchanged(c,"1.0e100"));
   check(c.key()+"_wrong_type_not_persisted",()->unchanged(c,"\"2.5\""));
   check(c.key()+"_unknown_boolean_not_persisted",()->unchanged(c,"true"));
  }
  for(var c:INTS){
   check(c.key()+"_direct_integer",()->normalInt(c,"2",2));
   check(c.key()+"_equivalent_decimal",()->normalInt(c,"2.0",2));
   check(c.key()+"_equivalent_exponent",()->normalInt(c,"2e0",2));
   check(c.key()+"_signed_exact",()->normalInt(c,"-16777216.0",-16777216));
   check(c.key()+"_fraction_rejected",()->unchangedInt(c,"1.5"));
   check(c.key()+"_exponent_fraction_rejected",()->unchangedInt(c,"15e-1"));
   check(c.key()+"_overflow_rejected",()->unchangedInt(c,"4294967298"));
   check(c.key()+"_exponent_overflow_rejected",()->unchangedInt(c,"1e100"));
   check(c.key()+"_wrong_type_rejected",()->unchangedInt(c,"\"2\""));
   check(c.key()+"_boolean_rejected",()->unchangedInt(c,"true"));
  }
  for(var c:LONGS){
   check(c.key()+"_direct_long",()->normalLong(c,"9000",9000L));
   check(c.key()+"_equivalent_decimal_long",()->normalLong(c,"9000.0",9000L));
   check(c.key()+"_equivalent_exponent_long",()->normalLong(c,"9e3",9000L));
   check(c.key()+"_equivalent_fractional_mantissa_long",()->normalLong(c,"4.5e3",4500L));
   check(c.key()+"_fraction_long_rejected",()->unchangedLong(c,"9000.5"));
   check(c.key()+"_overflow_long_rejected",()->unchangedLong(c,"9223372036854775808"));
   check(c.key()+"_wrong_type_long_rejected",()->unchangedLong(c,"\"9000\""));
   check(c.key()+"_exact_long_width",()->normalLong(c,"9223372036854775807",Long.MAX_VALUE));
  }
  check("ordinary_int_range_clamp_remains_getter_contract",()->{clean();restore("\"danmaku_max_on_screen\":999.0");return exactInt("danmaku_max_on_screen",999)&&DanmakuSetting.getMaxOnScreen()==500;});
  check("signed_argb_is_not_wrapped_from_unsigned_overflow",()->{clean();Prefers.put("subtitle_foreground_color",-16777216);restore("\"subtitle_foreground_color\":4294967295");return exactInt("subtitle_foreground_color",-16777216)&&SubtitleSetting.getTextBaseColor()==-16777216;});
  check("valid_secondary_subtitle_disabled_value_is_exact",()->{clean();restore("\"subtitle_secondary_track\":-2.0");return exactInt("subtitle_secondary_track",-2)&&SubtitleSetting.getSecondaryMode()==-2;});
  check("signed_color_exact_java_int_width",()->{clean();restore("\"subtitle_foreground_color\":-2147483648.0,\"subtitle_background_color\":2147483647.0");return exactInt("subtitle_foreground_color",Integer.MIN_VALUE)&&exactInt("subtitle_background_color",Integer.MAX_VALUE);});
  check("ordinary_null_optional_keeps_previous_and_valid_sibling_updates",()->{clean();Prefers.put("subtitle_scale",1.5f);Prefers.put("subtitle_style",1);Prefers.put("danmaku_duration",7000L);restore("\"subtitle_scale\":null,\"subtitle_style\":null,\"danmaku_duration\":null,\"video_gamma\":2e0");return exactFloat("subtitle_scale",1.5f)&&exactInt("subtitle_style",1)&&exactLong("danmaku_duration",7000L)&&exactFloat("video_gamma",2f);});
  check("unlisted_ordinary_number_legacy_conversion_is_unchanged",()->{clean();restore("\"synthetic_unknown_integer\":4,\"synthetic_unknown_decimal\":4.25");return exactInt("synthetic_unknown_integer",4)&&exactFloat("synthetic_unknown_decimal",4.25f);});
  check("ordinary_integral_room_rollback_restores_exact_types",()->{clean();Prefers.put("subtitle_style",1);Prefers.put("danmaku_duration",7000L);try{TvRestorePreferences.run(prefs("\"subtitle_style\":2.0,\"danmaku_duration\":9e3"),r->{r.run();throw new IllegalStateException("synthetic room rollback");});return false;}catch(IllegalStateException e){return exactInt("subtitle_style",1)&&exactLong("danmaku_duration",7000L);}});
  check("normal_current_backup_roundtrip_keeps_float_integer_long_boolean_and_string",()->{
   clean();Prefers.put("video_gamma",1.6f);Prefers.put("subtitle_style",2);Prefers.put("danmaku_duration",9500L);Prefers.put("incognito",true);Prefers.put("ordinary_note","synthetic");
   String full=new Gson().toJson(Map.of("prefers",S.getAll()));clean();
   TvRestorePreferences.run(Backup.objectFrom(full).prefers,Runnable::run);
   return exactFloat("video_gamma",1.6f)&&Prefers.getInt("subtitle_style")==2&&Prefers.getLong("danmaku_duration")==9500L&&Prefers.getBoolean("incognito")&&Prefers.getString("ordinary_note").equals("synthetic");
  });
  check("explicit_partial_ordinary_restore_keeps_other_prefs",()->{clean();Prefers.put("video_gamma",1.5f);Prefers.put("incognito",true);restore("\"video_gamma\":2");return exactFloat("video_gamma",2f)&&Prefers.getBoolean("incognito");});
  check("long_duration_and_integer_ordinary_keys_unchanged",()->{clean();restore("\"danmaku_duration\":9000,\"danmaku_fixed_duration\":4500,\"subtitle_style\":2,\"size\":3");return Prefers.getLong("danmaku_duration")==9000L&&Prefers.getLong("danmaku_fixed_duration")==4500L&&Prefers.getInt("subtitle_style")==2&&Prefers.getInt("size")==3;});
  check("legacy_speed_fallback_reads_real_preference",()->{clean();restore("\"speed\":3e0");return exactFloat("speed",3f)&&SpeedSetting.getLongPress()==3f;});
  check("modern_speed_takes_priority_over_legacy",()->{clean();restore("\"speed\":3,\"speed_long_press\":4");return SpeedSetting.getLongPress()==4f;});
  check("ordinary_room_failure_before_commit_preserves_all",()->{clean();Prefers.put("subtitle_scale",1.5f);try{TvRestorePreferences.run(prefs("\"subtitle_scale\":2"),r->{throw new IllegalStateException("synthetic room before commit");});return false;}catch(IllegalStateException e){return exactFloat("subtitle_scale",1.5f);}});
  check("ordinary_room_failure_after_commit_rolls_back_values_and_absent_keys",()->{clean();Prefers.put("subtitle_scale",1.5f);try{TvRestorePreferences.run(prefs("\"subtitle_scale\":2,\"video_gamma\":2"),r->{r.run();throw new IllegalStateException("synthetic room rollback");});return false;}catch(IllegalStateException e){return exactFloat("subtitle_scale",1.5f)&&!S.values.containsKey("video_gamma");}});
  check("ordinary_pref_commit_failure_restores_memory",()->{clean();Prefers.put("subtitle_scale",1.5f);S.refuse=1;try{restore("\"subtitle_scale\":2,\"video_gamma\":2");return false;}catch(IllegalStateException e){return exactFloat("subtitle_scale",1.5f)&&!S.values.containsKey("video_gamma");}});
  checkPairedFlags();
  System.out.println("TV_ORDINARY_NUMERIC_RESTORE "+passed+"/"+total+" ordinary_float_keys="+CONTROLS.size()+" ordinary_int_keys="+INTS.size()+" ordinary_long_keys="+LONGS.size()+" ordinary_paired_boolean_keys="+FLAGS.size()+" failures="+String.join(",",failed));if(passed!=total)System.exit(2);
 }
}
'''
code=code.replace("@@BACKUP@@",backup_methods).replace("@@SETTINGS@@","\n".join(projected)).replace("@@CONTROLS@@",",\n".join(getter_rows)).replace("@@INTS@@",",\n".join(int_rows)).replace("@@LONGS@@",",\n".join(long_rows)).replace("@@FLAGS@@",",\n".join(flag_rows))
add("FloatRestore.java",code)
with tempfile.TemporaryDirectory(prefix="tv-ordinary-floats-") as tmp:
    tmp=Path(tmp)
    for path,src in files.items():
        f=tmp/path;f.parent.mkdir(parents=True,exist_ok=True);f.write_text(src)
    subprocess.run(["java","-XX:-UsePerfData","-m","jdk.compiler/com.sun.tools.javac.Main","-source","21","-target","21","-cp",str(jar.resolve()),"-d",str(tmp),*map(str,tmp.rglob("*.java"))],check=True,timeout=30)
    raise SystemExit(subprocess.run(["java","-XX:-UsePerfData","-cp",str(tmp)+":"+str(jar.resolve()),"FloatRestore"],timeout=15).returncode)
