# SPDX-License-Identifier: GPL-3.0-only
from pathlib import Path
import argparse,os,re,subprocess,tempfile
# Production settings use Math.clamp. Use the runner's installed JDK 21
# for both compilation and execution, keeping class-file target 17.
java = str(Path(os.environ["JAVA_HOME_21_X64"])/"bin/java") if "JAVA_HOME_21_X64" in os.environ else "java"
parser=argparse.ArgumentParser(description="Exercise ordinary TV preload dialog owner with real preference methods.")
parser.add_argument("--root",type=Path,default=Path(__file__).resolve().parents[2])
root=parser.parse_args().root.resolve()
lean=root/"app/src/leanback/java/com/fongmi/android/tv/ui"
main=root/"app/src/main/java/com/fongmi/android/tv/setting"
header=(root/"scripts/media-source/preference-lifetime/Harness.java.in").read_text().split("  @@OWNER@@")[0]
# Only the preload dialog is included in this projection.
header=header[:header.index("  static class Prefers{")]+header[header.index("  static class PlayerSetting{"):]
header=header.replace("public class PreferenceLifetime","public class PreloadLifetime")
header=header.replace("static final int danmaku_api=1;","static final int danmaku_api=1,player_preload_threads_value=2,player_preload_time_value=3;")
before='static class Bundle {final Map<String,Boolean> values=new HashMap<>();boolean getBoolean(String k){return values.getOrDefault(k,false);}boolean getBoolean(String k,boolean d){return values.getOrDefault(k,d);}void putBoolean(String k,boolean b){values.put(k,b);}}'
assert before in header
header=header.replace(before,'static class Bundle {final Map<String,Integer> values=new HashMap<>();void putInt(String k,int v){values.put(k,v);}int getInt(String k){return values.getOrDefault(k,0);}}')
header=header.replace('Change change;float value;','Change change;float value,from,to,step;void setValueTo(float x){to=x;}void setValueFrom(float x){from=x;}void setStepSize(float x){step=x;}void setLabelFormatter(java.util.function.Function<Float,String> f){}')
header=header.replace('    FragmentActivity activity;Fragment parent;Dialog dialog;boolean saved;', '    FragmentActivity activity;Fragment parent;Dialog dialog;boolean saved;Bundle args;void setArguments(Bundle b){args=b;}Bundle requireArguments(){return args;}String getString(int i,Object... o){return Arrays.toString(o);}')
stub=r'''
  static class DialogSpeedBinding implements ViewBinding {
    final Slider slider=new Slider();public View getRoot(){return slider;}
    static DialogSpeedBinding inflate(LayoutInflater ignored){return new DialogSpeedBinding();}
  }
  static class Prefers {
    static final Map<String,Object> v=new HashMap<>();
    static int getInt(String k,int d){return (int)v.getOrDefault(k,d);}
    static boolean getBoolean(String k){return getBoolean(k,false);}
    static boolean getBoolean(String k,boolean d){return (boolean)v.getOrDefault(k,d);}
    static void put(String k,Object x){v.put(k,x);}
  }
  static class FileUtil {static String byteCountToDisplaySize(long x){return ""+x;}}
  static class ActivitySettingPreloadBinding {Text preloadThreadText=new Text(),preloadSizeText=new Text(),preloadTimeText=new Text();}
  static class SettingPreloadActivity extends FragmentActivity {
    final ActivitySettingPreloadBinding mBinding=new ActivitySettingPreloadBinding();
    String getString(int i,Object... o){return Arrays.toString(o);}
    @@SETTING_METHODS@@
  }
'''
def method(s,name):
    m=re.search(r"(?m)^    (?:private|public) void "+name+(r"\(int type, int value\)" if name=="setPreload" else r"\([^\n]*\)")+r" \{",s)
    assert m
    return s[m.start():s.index("\n    }",m.end())+6]
setting=(lean/"activity/SettingPreloadActivity.java").read_text()
stub=stub.replace("@@SETTING_METHODS@@","\n".join(method(setting,n) for n in ("setPreload","setPreloadThreadsText","setPreloadSizeText","setPreloadTimeText")))
def nested(s,anchor,replacement):
    return s[s.index(anchor):].replace(anchor,replacement,1)
owner=nested((lean/"dialog/TvPreferenceDialogOwner.java").read_text(),"final class TvPreferenceDialogOwner","static final class TvPreferenceDialogOwner")
actual=nested((main/"PreloadSetting.java").read_text(),"public class PreloadSetting","static class PreloadSetting")
tests=r'''
  static PreloadDialog show(SettingPreloadActivity h,int type){
    PreloadDialog d=new PreloadDialog();Bundle b=new Bundle();b.putInt("type",type);d.setArguments(b);d.activity=h;d.onCreateDialog(null);d.onStart();return d;
  }
  static void rebuild(PreloadDialog d,int type){Bundle b=new Bundle();b.putInt("type",type);d.setArguments(b);d.onCreateDialog(null);d.onStart();}
  static int total,passed;static List<String> failures=new ArrayList<>();
  interface Check{boolean ok();}
  static void verify(String label,Check test){Prefers.v.clear();total++;try{if(test.ok()){passed++;return;}}catch(RuntimeException e){}failures.add(label);}
  public static void main(String[] args){
    verify("threads_live_exact_setting",()->{var h=new SettingPreloadActivity();var d=show(h,0);d.binding.slider.submit(5,true);return PreloadSetting.getThreads()==5&&"[5]".equals(h.mBinding.preloadThreadText.text);});
    verify("size_live_exact_setting",()->{var h=new SettingPreloadActivity();var d=show(h,1);d.binding.slider.submit(512,true);return PreloadSetting.getSizeMb()==512&&"536870912".equals(h.mBinding.preloadSizeText.text);});
    verify("time_live_exact_setting",()->{var h=new SettingPreloadActivity();var d=show(h,2);d.binding.slider.submit(70,true);return PreloadSetting.getTimeSeconds()==70&&"[70]".equals(h.mBinding.preloadTimeText.text);});
    verify("programmatic_slider_does_not_write",()->{var h=new SettingPreloadActivity();var d=show(h,0);d.binding.slider.submit(8,false);return Prefers.v.isEmpty();});
    verify("dismissed_slider_does_not_write",()->{var h=new SettingPreloadActivity();var d=show(h,0);var old=d.binding.slider;d.dismiss();old.submit(8,true);return Prefers.v.isEmpty();});
    verify("rebound_previous_slider_cannot_write_new_option",()->{var h=new SettingPreloadActivity();var d=show(h,0);var old=d.binding.slider;rebuild(d,2);old.submit(4,true);return Prefers.v.isEmpty();});
    verify("stopped_dialog_pending_slider_cancelled_before_resume",()->{var h=new SettingPreloadActivity();var d=show(h,1);d.binding.slider.postChange(512);d.onStop();d.onStart();d.binding.slider.flush();return Prefers.v.isEmpty();});
    verify("retired_activity_does_not_throw_or_write",()->{var h=new SettingPreloadActivity();var d=show(h,0);d.activity=null;d.binding.slider.submit(8,true);return Prefers.v.isEmpty();});
    verify("destroyed_activity_cannot_write",()->{var h=new SettingPreloadActivity();var d=show(h,0);h.destroyed=true;d.binding.slider.submit(8,true);return Prefers.v.isEmpty();});
    verify("saved_window_cannot_write",()->{var h=new SettingPreloadActivity();var d=show(h,2);d.saved=true;d.binding.slider.submit(40,true);return Prefers.v.isEmpty();});
    verify("cancelled_window_cannot_write",()->{var h=new SettingPreloadActivity();var d=show(h,0);d.onCancel(d.dialog);d.binding.slider.submit(8,true);return Prefers.v.isEmpty();});
    verify("hidden_disabled_slider_cannot_write",()->{var h=new SettingPreloadActivity();var d=show(h,0);d.binding.slider.shown=false;d.binding.slider.submit(8,true);d.binding.slider.shown=true;d.binding.slider.enabled=false;d.binding.slider.submit(7,true);return Prefers.v.isEmpty();});
    verify("old_enter_does_not_close_rebound_option",()->{var h=new SettingPreloadActivity();var d=show(h,0);var old=d.binding.slider;rebuild(d,2);old.key.onKey(old,0,new Event(true));return d.dialog.showing&&Prefers.v.isEmpty();});
    verify("current_enter_closes_without_extra_write",()->{var h=new SettingPreloadActivity();var d=show(h,0);d.binding.slider.submit(4,true);d.binding.slider.key.onKey(d.binding.slider,0,new Event(true));return !d.dialog.showing&&PreloadSetting.getThreads()==4;});
    verify("old_dialog_dismiss_does_not_retire_new_control",()->{var h=new SettingPreloadActivity();var d=show(h,0);Dialog old=d.dialog;rebuild(d,2);d.onDismiss(old);d.binding.slider.submit(50,true);return PreloadSetting.getTimeSeconds()==50;});
    verify("fresh_ordinary_window_still_writes_and_persists",()->{var h=new SettingPreloadActivity();var d=show(h,0);d.binding.slider.submit(4,true);d.onStop();var n=show(h,0);return n.binding.slider.value==4&&PreloadSetting.getThreads()==4;});
    System.out.println("TV_PRELOAD_LIFETIME "+passed+"/"+total+" FAILURES "+String.join(",",failures));if(passed!=total)System.exit(2);
  }
}
'''
def run(mode):
    d=nested((lean/"dialog/PreloadDialog.java").read_text(),"public class PreloadDialog","static class PreloadDialog")
    code=header+"\n"+stub+"\n"+owner+"\n"+actual+"\n"+d+"\n"+tests
    with tempfile.TemporaryDirectory(prefix="tv-preload-owner-") as td:
        f=Path(td)/"PreloadLifetime.java";f.write_text(code)
        subprocess.run([java,"-m","jdk.compiler/com.sun.tools.javac.Main","-source","17","-target","17","-Xlint:-options","-d",td,str(f)],check=True,timeout=30)
        r=subprocess.run([java,"-cp",td,"PreloadLifetime"],capture_output=True,text=True,timeout=10)
        print(mode+" "+r.stdout,end="");return r.returncode
raise SystemExit(run("CURRENT"))
