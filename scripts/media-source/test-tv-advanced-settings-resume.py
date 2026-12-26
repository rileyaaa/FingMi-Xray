# SPDX-License-Identifier: GPL-3.0-only
from pathlib import Path
import argparse,os,re,subprocess,tempfile
# Production settings use Math.clamp. Use the runner's installed JDK 21
# for both compilation and execution, keeping class-file target 17.
java = str(Path(os.environ["JAVA_HOME_21_X64"])/"bin/java") if "JAVA_HOME_21_X64" in os.environ else "java"
parser=argparse.ArgumentParser(description="Exercise ordinary TV playback settings readback without Android or network.")
parser.add_argument("--root",type=Path,default=Path(__file__).resolve().parents[2])
root=parser.parse_args().root.resolve()
lean=root/"app/src/leanback/java/com/fongmi/android/tv/ui/activity"
main=root/"app/src/main/java/com/fongmi/android/tv/setting"
names=["SettingPlayerActivity","SettingOutputActivity","SettingPreloadActivity","SettingDanmakuActivity"]
def nest(src,name):
    anchor="public class "+name
    return src[src.index(anchor):].replace(anchor,"static class "+name,1)
def method(src,name):
    pat=r"(?ms)^    public static [^\n]*\b"+name+r"\([^\n]*\) \{.*?^    \}"
    matches=re.findall(pat,src)
    assert len(matches)==1,(name,len(matches))
    return matches[0]
common=r'''
import java.util.*;
public class AdvancedSettingsResume {
 @interface NonNull{} @interface Nullable{}
 static final int RESIZE_MODE_FILL=1,RESIZE_MODE_FIT=0,RESIZE_MODE_ZOOM=2;
 static class C{static final int TRACK_TYPE_AUDIO=1,TRACK_TYPE_VIDEO=2;@interface TrackType{}}
 enum DecoderMode {AUTO,SOFTWARE,HARDWARE}
 static class RuntimeModule{static final RuntimeModule MPV=new RuntimeModule();boolean isInstalled(){return MpvUtil.installed;}}
 static class DolbyVisionOutputPolicy{static final int AUTO=0,ASSUME_UNSUPPORTED=2;@interface Mode{}}
 static class Build{static class VERSION{static int SDK_INT=30;}static class VERSION_CODES{static final int O=26;}}
 static class Prefers {
  static final Map<String,Object> m=new HashMap<>();static int writes;
  static int getInt(String k){return getInt(k,0);}static int getInt(String k,int d){return (int)m.getOrDefault(k,d);}
  static boolean getBoolean(String k){return getBoolean(k,false);}static boolean getBoolean(String k,boolean d){return (boolean)m.getOrDefault(k,d);}
  static String getString(String k){return getString(k,"");}static String getString(String k,String d){return (String)m.getOrDefault(k,d);}
  static void put(String k,Object v){writes++;m.put(k,v);}
 }
 static class FragmentActivity extends Activity{}
 static class Activity{void startActivity(Intent i){}}
 static class Intent{Intent(Activity a,Class<?> c){}}
 static class Bundle{final Map<String,Boolean> m=new HashMap<>();boolean getBoolean(String k){return m.getOrDefault(k,false);}void putBoolean(String k,boolean v){m.put(k,v);}}
 interface ViewBinding{}
 interface Click{void click(View v);}
 interface Focus{void change(View v,boolean b);}
 static class View {
  static final int VISIBLE=0,GONE=8;
  int visibility=VISIBLE,up,down;boolean focused;String text;Click click;Focus focus;
  void setVisibility(int v){visibility=v;}
  void setText(CharSequence t){text=t.toString();}
  void requestFocus(){focused=true;if(focus!=null)focus.change(this,true);}
  void setOnClickListener(Click c){click=c;}void setOnFocusChangeListener(Focus f){focus=f;}
  void setNextFocusDownId(int id){down=id;}void setNextFocusUpId(int id){up=id;}
  void performClick(){if(click!=null)click.click(this);}
 }
 static class LayoutInflater {}
 static abstract class BaseActivity extends FragmentActivity {
  abstract ViewBinding getBinding();
  protected void initView(Bundle b){}
  protected void initEvent(){}
  protected void onResume(){}
  protected void onSaveInstanceState(Bundle b){}
  LayoutInflater getLayoutInflater(){return new LayoutInflater();}
  String getString(int id,Object... a){return a.length==0?ResUtil.getString(id):Arrays.toString(a);}
 }
 static class R{static class array{static final int select_render=1,select_engine=2,select_dolby_vision_output=3,select_motion=4;}
 static class string{static final int setting_on=11,setting_off=12,none=13,yes=14,player_preload_time_value=15,player_preload_threads_value=16,player_motion_restart=17;}
 static class id{static final int output=21,mpvConf=22,buffer=23,background=24,adblock=25,ua=26;}}
 static class ResUtil{
   static String getString(int id){return switch(id){case 11->"ON";case 12->"OFF";case 13->"NONE";case 14->"YES";default->""+id;};}
   static String[] getStringArray(int id){return switch(id){case 1->new String[]{"SURFACE","TEXTURE"};case 2->new String[]{"EXO","MPV"};case 3->new String[]{"AUTO","SUPPORTED","UNSUPPORTED"};default->new String[]{"OFF","60","120"};};}
 }
 static class Mc{static int count;}
 static class MpvUtil{static boolean installed=true,vulkan=true,motion;
   static boolean checkInstalled(){return installed;}static boolean isVulkanSupported(){return vulkan;}static boolean isMotionEnabled(){return motion;}
 }
 static class FileUtil{static String byteCountToDisplaySize(long n){return String.valueOf(n);}}
 static class Notify{static void show(int n){}}
 static class TextUtils{static boolean isEmpty(String s){return s==null||s.isEmpty();}}
 static class VodConfig{static final VodConfig single=new VodConfig();static String api="";static VodConfig get(){return single;}VodConfig getConfig(){return this;}String getDanmaku(){return api;}}
 interface UaListener{void setUa(String s);}interface BufferListener{void setBuffer(int i);}interface DanmakuListener{void setDanmakuApi(String s);}
 static class MpvConfDialog{static void show(FragmentActivity a){}}
 static class UaDialog{static void show(FragmentActivity a){}}
 static class BufferDialog{static void show(FragmentActivity a){}}
 static class PreloadDialog{static final int THREADS=0,SIZE=1,TIME=2;static void show(FragmentActivity a,int i){}}
 static class DanmakuApiDialog{static void show(FragmentActivity a){}}
 static class SubtitleServicesActivity{static void start(Activity a){}}
 static class TranslationServicesActivity{static void start(Activity a){}}
'''
def defs(mode):
    out=common
    for n in names:
        s=(lean/(n+".java")).read_text()
        binding=re.search(r"private (ActivitySetting\w+Binding) mBinding;",s)[1]
        fields=sorted(set(re.findall(r"mBinding\.(\w+)",s)))
        out+="\nstatic class "+binding+" implements ViewBinding{\n"+"\n".join("final View "+x+"=new View();" for x in fields)+"\nstatic "+binding+" inflate(LayoutInflater ignored){return new "+binding+"();}}"
        out+="\n"+nest(s,n)
    for n in ("OutputSetting","PlayerSetting","PreloadSetting"):
        out+="\n"+nest((main/(n+".java")).read_text(),n)
    s=(main/"Setting.java").read_text()
    out+="\nstatic class Setting{\n"+"\n".join(method(s,n) for n in ("getSwitch","isAdblock","putAdblock","getUa","putUa"))+"\n}"
    s=(main/"DanmakuSetting.java").read_text()
    out+="\nstatic class DanmakuSetting{\n"+"\n".join(method(s,n) for n in ("isLoad","putLoad","isAuto","putAuto","isSpiderFirst","putSpiderFirst","getApiUrl","putApiUrl","isShow","putShow","getEffectiveApiUrl"))+"\n}"
    return out
tests=r'''
  static <T extends BaseActivity>T open(T a){a.getBinding();a.initView(new Bundle());a.initEvent();a.onResume();return a;}
  static boolean shown(View v){return v.visibility==View.VISIBLE;}
  static int total,pass;static List<String> failures=new ArrayList<>();
  interface Test{boolean run();}
  static void test(String name,Test work){total++;Prefers.m.clear();Prefers.writes=0;MpvUtil.installed=true;MpvUtil.vulkan=true;MpvUtil.motion=false;VodConfig.api="";try{if(work.run()){pass++;return;}}catch(RuntimeException e){}failures.add(name);}
  static void bool(boolean v){if(!v)throw new AssertionError();}
  public static void main(String[] args){
    test("player_initial_values",()->{PlayerSetting.putBackground(0);var a=open(new SettingPlayerActivity());return "EXO".equals(a.mBinding.engineText.text)&&"OFF".equals(a.mBinding.backgroundText.text)&&"ON".equals(a.mBinding.adblockText.text)&&"1".equals(a.mBinding.bufferText.text);});
    test("player_resume_all_three_effective_labels",()->{PlayerSetting.putBackground(0);var a=open(new SettingPlayerActivity());PlayerSetting.putBuffer(6);PlayerSetting.putBackground(1);Setting.putAdblock(false);int writes=Prefers.writes;a.onResume();return "6".equals(a.mBinding.bufferText.text)&&"ON".equals(a.mBinding.backgroundText.text)&&"OFF".equals(a.mBinding.adblockText.text)&&writes==Prefers.writes;});
    test("player_engine_change_preserves_existing_visibility_and_pref",()->{PlayerSetting.putBackground(0);var a=open(new SettingPlayerActivity());PlayerSetting.putEngine(1);int writes=Prefers.writes;a.onResume();return "MPV".equals(a.mBinding.engineText.text)&&shown(a.mBinding.mpvConf)&&!shown(a.mBinding.buffer)&&writes==Prefers.writes;});
    test("output_initial_exo_effective_controls",()->{var a=open(new SettingOutputActivity());return "SURFACE".equals(a.mBinding.renderText.text)&&"OFF".equals(a.mBinding.tunnelText.text)&&shown(a.mBinding.tunnel)&&!shown(a.mBinding.mpvVulkan);});
    test("output_resume_engine_and_values",()->{var a=open(new SettingOutputActivity());PlayerSetting.putEngine(1);OutputSetting.putRender(1);OutputSetting.putAudioPassThrough(false);OutputSetting.putPreferAAC(true);OutputSetting.putMpvGpuNext(true);int writes=Prefers.writes;a.onResume();return !shown(a.mBinding.tunnel)&&shown(a.mBinding.mpvGpuNext)&&shown(a.mBinding.mpvVulkan)&&"TEXTURE".equals(a.mBinding.renderText.text)&&"OFF".equals(a.mBinding.audioPassThroughText.text)&&"ON".equals(a.mBinding.aacText.text)&&"ON".equals(a.mBinding.mpvGpuNextText.text)&&writes==Prefers.writes;});
    test("output_resume_effective_tunnel_after_engine_changes",()->{PlayerSetting.putEngine(1);OutputSetting.putRender(1);var a=open(new SettingOutputActivity());PlayerSetting.putEngine(0);OutputSetting.putTunnel(true);int writes=Prefers.writes;a.onResume();return shown(a.mBinding.tunnel)&&!shown(a.mBinding.mpvGpuNext)&&"SURFACE".equals(a.mBinding.renderText.text)&&"ON".equals(a.mBinding.tunnelText.text)&&writes==Prefers.writes;});
    test("output_motion_capability_return",()->{PlayerSetting.putEngine(1);var a=open(new SettingOutputActivity());MpvUtil.motion=true;OutputSetting.putMotion(1);int writes=Prefers.writes;a.onResume();return shown(a.mBinding.motion)&&!shown(a.mBinding.mpvGpuNext)&&!shown(a.mBinding.mpvVulkan)&&"60".equals(a.mBinding.motionText.text)&&writes==Prefers.writes;});
    test("preload_initial_off",()->{var a=open(new SettingPreloadActivity());return "OFF".equals(a.mBinding.preloadText.text)&&!shown(a.mBinding.preloadTime)&&!shown(a.mBinding.preloadNext);});
    test("preload_resume_enabled_and_exact_values",()->{var a=open(new SettingPreloadActivity());PreloadSetting.putEnabled(true);PreloadSetting.putNextEpisodeEnabled(true);PreloadSetting.putDecoderPrewarmingEnabled(false);PreloadSetting.putSizeMb(512);PreloadSetting.putTimeSeconds(70);PreloadSetting.putThreads(5);int writes=Prefers.writes;a.onResume();return "ON".equals(a.mBinding.preloadText.text)&&"ON".equals(a.mBinding.preloadNextText.text)&&"OFF".equals(a.mBinding.preloadDecoderText.text)&&shown(a.mBinding.preloadDecoder)&&shown(a.mBinding.preloadSize)&&"536870912".equals(a.mBinding.preloadSizeText.text)&&"[70]".equals(a.mBinding.preloadTimeText.text)&&"[5]".equals(a.mBinding.preloadThreadText.text)&&writes==Prefers.writes;});
    test("preload_resume_engine_specific_visibility",()->{PreloadSetting.putEnabled(true);PreloadSetting.putNextEpisodeEnabled(true);var a=open(new SettingPreloadActivity());PlayerSetting.putEngine(1);int writes=Prefers.writes;a.onResume();return shown(a.mBinding.preloadTime)&&!shown(a.mBinding.preloadNext)&&!shown(a.mBinding.preloadDecoder)&&!shown(a.mBinding.preloadSize)&&!shown(a.mBinding.preloadThread)&&PreloadSetting.isNextEpisodeEnabled()&&writes==Prefers.writes;});
    test("danmaku_initial_disabled",()->{var a=open(new SettingDanmakuActivity());return "OFF".equals(a.mBinding.danmakuLoadText.text)&&!shown(a.mBinding.danmakuApi)&&!shown(a.mBinding.danmakuAuto)&&!shown(a.mBinding.danmakuSpider);});
    test("danmaku_resume_all_current_options",()->{var a=open(new SettingDanmakuActivity());DanmakuSetting.putLoad(true);DanmakuSetting.putAuto(true);DanmakuSetting.putSpiderFirst(true);DanmakuSetting.putApiUrl("https://synthetic.invalid");int writes=Prefers.writes;a.onResume();return "ON".equals(a.mBinding.danmakuLoadText.text)&&"ON".equals(a.mBinding.danmakuAutoText.text)&&"ON".equals(a.mBinding.danmakuSpiderText.text)&&"YES".equals(a.mBinding.danmakuApiText.text)&&shown(a.mBinding.danmakuApi)&&shown(a.mBinding.danmakuAuto)&&shown(a.mBinding.danmakuSpider)&&writes==Prefers.writes;});
    test("danmaku_catalog_effective_api_changes_while_away",()->{DanmakuSetting.putLoad(true);DanmakuSetting.putAuto(true);VodConfig.api="https://synthetic.invalid";var a=open(new SettingDanmakuActivity());VodConfig.api="";int writes=Prefers.writes;a.onResume();return "NONE".equals(a.mBinding.danmakuApiText.text)&&shown(a.mBinding.danmakuApi)&&!shown(a.mBinding.danmakuAuto)&&!shown(a.mBinding.danmakuSpider)&&writes==Prefers.writes;});
    test("normal_preload_toggle_still_writes",()->{var a=open(new SettingPreloadActivity());a.mBinding.preload.performClick();return PreloadSetting.isEnabled()&&"ON".equals(a.mBinding.preloadText.text)&&shown(a.mBinding.preloadTime);});
    test("normal_output_render_toggle_preserves_tunnel_contract",()->{OutputSetting.putTunnel(true);var a=open(new SettingOutputActivity());a.mBinding.render.performClick();return OutputSetting.getRender()==1&&!OutputSetting.isTunnelingEnabled()&&"TEXTURE".equals(a.mBinding.renderText.text);});
    test("normal_danmaku_toggle_preserves_visibility",()->{var a=open(new SettingDanmakuActivity());a.mBinding.danmakuLoad.performClick();return DanmakuSetting.isLoad()&&"ON".equals(a.mBinding.danmakuLoadText.text)&&shown(a.mBinding.danmakuApi);});
    System.out.println("TV_ADVANCED_SETTINGS_RESUME "+pass+"/"+total+" FAILURES "+String.join(",",failures));if(pass!=total)System.exit(2);
  }
}
'''
def run(mode):
    with tempfile.TemporaryDirectory(prefix="tv-advanced-settings-") as td:
        p=Path(td)/"AdvancedSettingsResume.java";p.write_text(defs(mode)+"\n"+tests)
        subprocess.run([java,"-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17","-Xlint:-options","-d",td,str(p)],check=True,timeout=30)
        r=subprocess.run([java,"-cp",td,"AdvancedSettingsResume"],capture_output=True,text=True,timeout=10)
        print(mode+" "+r.stdout,end="");return r.returncode
raise SystemExit(run("CURRENT"))
