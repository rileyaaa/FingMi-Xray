"""Ordinary preference rows only. No renderer, GPU, hardware diagnostic, Android or network.
Capabilities are fixed synthetic booleans, as in the ordinary prior settings fixture.
"""
from pathlib import Path
import argparse,re,subprocess,tempfile
from xml.etree import ElementTree
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument("--root",type=Path,default=Path(__file__).resolve().parents[2]);root=parser.parse_args().root
s=(root/"app/src/leanback/java/com/fongmi/android/tv/ui/activity/SettingOutputActivity.java").read_text()
o=(root/"app/src/main/java/com/fongmi/android/tv/setting/OutputSetting.java").read_text()
p=(root/"app/src/main/java/com/fongmi/android/tv/setting/PlayerSetting.java").read_text()
def method(t,a):
    i=t.index(a);b=t.index("{",i);j=b;d=1
    while d:j+=1;d+=(t[j]=="{")-(t[j]=="}")
    return t[i:j+1]
xml=ElementTree.parse(root/"app/src/leanback/res/layout/activity_setting_output.xml")
ns="{http://schemas.android.com/apk/res/android}"
for row in ("render","tunnel","audioPassThrough","motion","mpvGpuNext","aac"):
    records=[e for e in xml.iter() if e.get(ns+"id")=="@+id/"+row]
    assert len(records)==1 and records[0].get(ns+"focusable")=="true"
    assert "mBinding."+row+".setOnClickListener" in s
def nest(t,name):
    a="public class "+name
    return t[t.index(a):].replace(a,"static class "+name,1)
selected_methods=[]
for n in ("getEngine","getEngineCount","putEngine","isExo","isMpv"):
    a=re.search(r"public static [^\n]+ "+n+r"\(",p)
    assert a
    selected_methods.append(method(p,a.group()))
engines="\n".join(re.findall(r"public static final int ENGINE_\w+ = \d+;",p))
fields=sorted(set(re.findall(r"mBinding\.(\w+)",s)))
binding="static class ActivitySettingOutputBinding implements ViewBinding{\n"+"\n".join("final View "+f+"=new View();" for f in fields)+"\nstatic ActivitySettingOutputBinding inflate(Object ignored){return new ActivitySettingOutputBinding();}}"
code=r'''
import java.util.*;import java.util.function.*;
class OutputPeer{
  interface ViewBinding{}
  static class Bundle{}
  static class Activity{boolean focused=true,finishing,destroyed;void startActivity(Intent i){}boolean hasWindowFocus(){return focused;}boolean isFinishing(){return finishing;}boolean isDestroyed(){return destroyed;}}
  static class Intent{Intent(Activity a,java.lang.Class<?> t){}}
  static class BaseActivity extends Activity{
    protected ViewBinding getBinding(){return null;}protected void initView(Bundle b){}protected void initEvent(){}protected void onResume(){}protected void onPause(){}
    public void onWindowFocusChanged(boolean hasFocus){focused=hasFocus;}
    Object getLayoutInflater(){return this;}
  }
  static class Build{static class VERSION{static int SDK_INT=30;}static class VERSION_CODES{static final int O=26;}}
  static class DolbyVisionOutputPolicy{static final int AUTO=0,ASSUME_UNSUPPORTED=2;@interface Mode{}}
  static class R{static class array{static final int select_render=1,select_motion=2,select_dolby_vision_output=3;}static class string{static final int player_motion_restart=9;}}
  static class ResUtil{static String[] getStringArray(int id){return switch(id){case 1->new String[]{"SURFACE","TEXTURE"};case 2->new String[]{"OFF","60","120"};default->new String[]{"AUTO","SUPPORTED","UNSUPPORTED"};};}}
  static class Notify{static void show(int id){}}
  static class Setting{static String getSwitch(boolean b){return b?"ON":"OFF";}}
  static class RuntimeModule{static final RuntimeModule MPV=new RuntimeModule();boolean isInstalled(){return true;}}
  // Represent abstract capability inputs only; never invoke any native API.
  static class MpvUtil{static boolean hardware,motion;static boolean isVulkanSupported(){return hardware;}static boolean isMotionEnabled(){return motion;}}
  static class TvMpvOutputCapability{static boolean supportsVulkan(boolean ignored){return false;}} // Not a test of Vulkan.
  static class Prefers{
    static final Map<String,Object> data=new HashMap<>();static int writes;
    static int getInt(String k){return getInt(k,0);}static int getInt(String k,int fallback){return data.get(k) instanceof Integer n?n:fallback;}
    static boolean getBoolean(String k){return getBoolean(k,false);}static boolean getBoolean(String k,boolean fallback){return data.get(k) instanceof Boolean n?n:fallback;}
    static void put(String k,Object v){data.put(k,v);writes++;}
  }
  static class View{
    static final int VISIBLE=0,GONE=8;int visibility=VISIBLE;boolean attached=true,enabled=true;String text;
    Consumer<View> click;ArrayDeque<Runnable> queue=new ArrayDeque<>();
    void requestFocus(){}void setVisibility(int v){visibility=v;}int getVisibility(){return visibility;}void setText(String s){text=s;}
    boolean isAttachedToWindow(){return attached;}boolean isShown(){return visibility==VISIBLE;}boolean isEnabled(){return enabled;}
    void setOnClickListener(Consumer<View> c){click=c;}void performClick(){if(click!=null)click.accept(this);}
    void queueClick(){if(attached&&enabled&&isShown())queue.add(this::performClick);}
    void drain(){while(!queue.isEmpty())queue.remove().run();}
    void cancelPendingInputEvents(){queue.clear();}void setPressed(boolean b){}
  }
  static class PlayerSetting{@@ENGINES@@ @@PLAYER@@}
  @@BINDING@@
  @@OUTPUT@@
  @@ACTIVITY@@
  static SettingOutputActivity open(int engine,boolean hw,boolean motion){
    Prefers.data.clear();Prefers.writes=0;Build.VERSION.SDK_INT=30;
    MpvUtil.hardware=hw;MpvUtil.motion=motion;PlayerSetting.putEngine(engine);
    var a=new SettingOutputActivity();a.getBinding();a.initView(null);a.initEvent();a.onResume();return a;
  }
  static int total,pass;static List<String> fail=new ArrayList<>();
  static void check(String n,BooleanSupplier t){total++;try{if(t.getAsBoolean()){pass++;return;}}catch(RuntimeException e){}fail.add(n);}
  public static void main(String[] args){
    check("ordinary_render_toggle_and_tunnel_contract",()->{var a=open(0,false,false);OutputSetting.putTunnel(true);a.onResume();a.mBinding.render.performClick();return OutputSetting.getRender()==1&&!OutputSetting.isTunnelingEnabled();});
    check("ordinary_audio_pref_and_aac_toggle",()->{var a=open(0,false,false);a.mBinding.audioPassThrough.performClick();a.mBinding.aac.performClick();return !OutputSetting.isAudioPassThrough()&&OutputSetting.isPreferAAC();});
    check("ordinary_mpv_option_pref_write",()->{var a=open(1,false,false);a.mBinding.mpvGpuNext.performClick();return OutputSetting.isMpvGpuNext()&&a.mBinding.mpvGpuNext.isShown();});
    check("ordinary_engine_switch_retains_hidden_preference",()->{var a=open(1,false,false);a.mBinding.mpvGpuNext.performClick();PlayerSetting.putEngine(0);int w=Prefers.writes;a.onResume();return OutputSetting.isMpvGpuNext()&&!a.mBinding.mpvGpuNext.isShown()&&w==Prefers.writes;});
    check("late_mpv_option_after_engine_change",()->{var a=open(1,false,false);a.mBinding.mpvGpuNext.queueClick();PlayerSetting.putEngine(0);a.onResume();int w=Prefers.writes;a.mBinding.mpvGpuNext.drain();return !OutputSetting.isMpvGpuNext()&&!a.mBinding.mpvGpuNext.isShown()&&w==Prefers.writes;});
    check("late_mpv_option_after_motion_hides_preference",()->{var a=open(1,true,false);a.mBinding.mpvGpuNext.queueClick();MpvUtil.motion=true;OutputSetting.putMotion(1);a.onResume();int w=Prefers.writes;a.mBinding.mpvGpuNext.drain();return !OutputSetting.isMpvGpuNext()&&!a.mBinding.mpvGpuNext.isShown()&&w==Prefers.writes;});
    check("late_motion_after_engine_changes_to_inapplicable",()->{var a=open(0,false,false);a.mBinding.motion.queueClick();PlayerSetting.putEngine(1);a.onResume();int w=Prefers.writes;a.mBinding.motion.drain();return OutputSetting.getMotion()==0&&!a.mBinding.motion.isShown()&&w==Prefers.writes;});
    check("late_render_after_retired_window_preserves_tunnel",()->{var a=open(0,false,false);OutputSetting.putTunnel(true);a.onResume();a.mBinding.render.queueClick();a.focused=false;int w=Prefers.writes;a.mBinding.render.drain();return OutputSetting.getRender()==0&&OutputSetting.isTunnelingEnabled()&&w==Prefers.writes;});
    check("late_aac_after_detached_view_preserves_pref",()->{var a=open(0,false,false);a.mBinding.aac.queueClick();a.mBinding.aac.attached=false;int w=Prefers.writes;a.mBinding.aac.drain();return !OutputSetting.isPreferAAC()&&w==Prefers.writes;});
    check("ordinary_tunnel_old_click_rejected_by_existing_engine_guard",()->{var a=open(0,false,false);a.mBinding.tunnel.queueClick();PlayerSetting.putEngine(1);a.onResume();int w=Prefers.writes;a.mBinding.tunnel.drain();return !OutputSetting.isTunnel()&&w==Prefers.writes;});
    check("hidden_then_shown_gpu_option_retires_old_click",()->{var a=open(1,false,false);a.mBinding.mpvGpuNext.queueClick();PlayerSetting.putEngine(0);a.onResume();PlayerSetting.putEngine(1);a.onResume();int w=Prefers.writes;a.mBinding.mpvGpuNext.drain();return !OutputSetting.isMpvGpuNext()&&a.mBinding.mpvGpuNext.isShown()&&w==Prefers.writes;});
    check("ordinary_engine_change_before_redraw_refuses_gpu_option",()->{var a=open(1,false,false);PlayerSetting.putEngine(0);int w=Prefers.writes;a.mBinding.mpvGpuNext.performClick();return !OutputSetting.isMpvGpuNext()&&!a.mBinding.mpvGpuNext.isShown()&&w==Prefers.writes;});
    check("ordinary_inapplicable_motion_before_redraw_refused",()->{var a=open(0,false,false);PlayerSetting.putEngine(1);int w=Prefers.writes;a.mBinding.motion.performClick();return OutputSetting.getMotion()==0&&!a.mBinding.motion.isShown()&&w==Prefers.writes;});
    check("queued_render_after_window_return_cannot_change_tunnel",()->{var a=open(0,false,false);OutputSetting.putTunnel(true);a.onResume();a.mBinding.render.queueClick();a.onWindowFocusChanged(false);a.onWindowFocusChanged(true);int w=Prefers.writes;a.mBinding.render.drain();return OutputSetting.getRender()==0&&OutputSetting.isTunnelingEnabled()&&w==Prefers.writes;});
    check("queued_audio_after_pause_resume_retired",()->{var a=open(0,false,false);a.mBinding.aac.queueClick();a.onPause();a.onResume();int w=Prefers.writes;a.mBinding.aac.drain();return !OutputSetting.isPreferAAC()&&w==Prefers.writes;});
    check("normal_new_gpu_click_after_visibility_returns",()->{var a=open(1,false,false);PlayerSetting.putEngine(0);a.onResume();PlayerSetting.putEngine(1);a.onResume();a.mBinding.mpvGpuNext.performClick();return OutputSetting.isMpvGpuNext();});
    System.out.println("TV_OUTPUT_PREFERENCE_LOCAL "+pass+"/"+total+" FAILURES "+String.join(",",fail));if(pass!=total)System.exit(2);
  }
}
'''
code=code.replace("@@ENGINES@@",engines).replace("@@PLAYER@@","\n".join(selected_methods)).replace("@@BINDING@@",binding).replace("@@OUTPUT@@",nest(o,"OutputSetting")).replace("@@ACTIVITY@@",nest(s,"SettingOutputActivity"))
with tempfile.TemporaryDirectory(prefix="tv593-output-prefs-") as d:
    f=Path(d)/"OutputPeer.java";f.write_text(code)
    subprocess.run(["java","-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17","-Xlint:-options","-d",d,str(f)],check=True,timeout=30)
    raise SystemExit(subprocess.run(["java","-cp",d,"OutputPeer"],timeout=10).returncode)
