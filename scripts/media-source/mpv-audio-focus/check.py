"""Full real MPV TV session compiled against typed Media3/framework doubles;
the exact new AudioManager client is also compiled against an Android SDK reference."""
from pathlib import Path
import argparse,hashlib,runpy,subprocess,tempfile
D=Path(__file__).resolve().parent
p=argparse.ArgumentParser();p.add_argument('project',type=Path);p.add_argument('--expect-baseline-defect',action='store_true');p.add_argument('--android-reference',type=Path);a=p.parse_args()
root=a.project.resolve()
src=root/'scripts/media-source'
session=(src/'MpvTvSession.java').read_text()
outer=(root/'open-media/src/main/java/androidx/media3/mpvplayer/MpvPlayer.java').read_text()
gen=(src/'build-mpv.py').read_text()
old=a.expect_baseline_defect
if old:
 assert 'new MpvTvAudioFocus' not in session
 assert 'super(config.input, decoder, config.output);' in outer
else:
 assert 'super(context, config.input, decoder, config.output);' in outer
 assert 'new MpvPlayer(context, Objects.requireNonNull(config), decoder)' in outer
 assert 'MpvTvAudioFocus' in gen.split('owner_types = ',1)[1].split('\n',1)[0]
 assert '"MpvTvSession", "MpvTvAudioFocus", "MpvTvCaptions"))' in gen
base=runpy.run_path(str(D/'HostTypes.py'))['types']()
base['com/fingmi593/tv/MpvTvSession.java']=session
# Compile the actual public Builder and constructor/super edge in a narrow
# projection with the full actual parent session. The existing constructor's
# unrelated product listeners and the native loader are not executed here.
def block(s,label):
 i=s.index(label);j=s.index('{',i);level=1
 while level:
  j+=1;level+=(s[j]=='{')-(s[j]=='}')
 return s[i:j+1]
builder=block(outer,'public static final class Builder')
ctor=outer[outer.index('    private MpvPlayer('):outer.index('        this.config = config;')]
base['androidx/media3/mpvplayer/MpvPlayer.java']='package androidx.media3.mpvplayer; import android.content.Context; import java.util.Objects; import com.fingmi593.tv.MpvTvSession; public final class MpvPlayer extends MpvTvSession{'+builder+ctor+'}}'
base['androidx/media3/mpvplayer/MpvPlayerConfig.java']='package androidx.media3.mpvplayer; public class MpvPlayerConfig{public final androidx.media3.datasource.DataSource.Factory input=new androidx.media3.datasource.DataSource.Factory(){};public final MpvAndroidOptions output=new MpvAndroidOptions();}'
base['androidx/media3/mpvplayer/MpvLibrary.java']='package androidx.media3.mpvplayer; public class MpvLibrary{static void requireBundled(){}}'
base['com/fingmi593/tv/Cases.java']=(D/'Cases.java.in').read_text().replace('@NEW@','new MpvPlayer.Builder(ctx).setConfig(new MpvPlayerConfig()).setVideoDecoderMode(MpvDecoderMode.AUTO).build()')
if not old:base['com/fingmi593/tv/MpvTvAudioFocus.java']=(src/'MpvTvAudioFocus.java').read_text()
with tempfile.TemporaryDirectory(prefix='mpv-tv-focus-') as temp:
 d=Path(temp)
 for name,s in base.items():
  f=d/name;f.parent.mkdir(parents=True,exist_ok=True);f.write_text(s)
 javac=['java','-m','jdk.compiler/com.sun.tools.javac.Main','-source','17','-target','17','-Xlint:-options']
 subprocess.run(javac+['-d',temp,*map(str,d.rglob('*.java'))],check=True,timeout=30)
 trace=subprocess.check_output(['java','-cp',temp,'com.fingmi593.tv.Cases'],text=True,timeout=20)
 print(trace,end='')
 failures={s.split()[0] for s in trace.splitlines() if s.endswith(' FAIL')}
 baseline={'DELAYED_FOCUS','TRANSIENT_API28','DUCK_PAUSE','PERMANENT_REQUIRES_EXPLICIT','USER_PAUSE_RETIRES','NEW_ITEM_OLD_GRANT_IGNORED','STOP_ABANDONS','RELEASE_ABANDONS','FAILURE_EXPLICIT_RETRY','LEGACY_API24','PLATFORM_FAILURE_CLOSED','SURFACE_RECLAIM','REJECTED_PAUSE_RETIRES','NATURAL_END_ABANDONS','SAME_OWNER_NO_EXTRA_FOCUS','MUTED_STAYS_MUTED','REJECTED_TUNE_ABANDONS','OLD_ENGINE_CALLBACK_REJECTED','USER_PAUSE_REASON_NOT_FOCUS'}
 assert failures==(baseline if old else set()),failures
 if a.android_reference and not old:
  package=d/'real-framework';package.mkdir()
  subprocess.run(javac+['-cp',str(a.android_reference.resolve()),'-d',str(package),str(src/'MpvTvAudioFocus.java')],check=True,timeout=30)
  classes=sorted(str(x.relative_to(package)) for x in package.rglob('*.class'))
  assert len(classes)==3,classes
  print('MPV_TV_FOCUS_ANDROID_REFERENCE 3 compiled classes (not Android execution)')
