#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Actual projected Java consumers, with explicit dependency/property fixtures, not Android."""
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
MPV = 'androidx/media3/mpvplayer/'
NB = MPV+'nativebridge/'
INPUTS = {'nativebridge/MpvClient.java':'683cdfd8c82802d477053b6c699eb25947b4be41',
          'nativebridge/MpvCommandDispatcher.java':'5176e6359e9ffc0f85c9da6826ef1c08c1119537',
          'nativebridge/MpvFileEventOwner.java':'ca148ee3456ae13fe6ce3a3369b5446d70f65582',
          'options/MpvOptions.java':'215e249db88bcfc519f9495df930d1e75209a758',
          'nativebridge/MpvGpuOutput.java':'5fb8a8e37c6c5ae1a418517e35aa5f0fb74960be'}
BRIDGE='a560850dbb75aeda03941482d07defc184f91e5e'

def blob(b): return hashlib.sha1(b'blob %d\0'%len(b)+b).hexdigest()
def fixed(p,h):
    b=p.read_bytes()
    if blob(b)!=h: raise RuntimeError('source drift '+str(p))
    return b.decode()
def put(root,path,text):
    p=root/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(text)
def run(argv,cwd):
    return subprocess.run([str(x) for x in argv],cwd=cwd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,timeout=60)
def ok(r):
    if r.returncode: raise RuntimeError(r.stdout)
    return r.stdout

def stubs(root):
    s={'android/content/Context.java':'public class Context {}','android/view/Surface.java':'public class Surface {}','android/view/Display.java':'public class Display {}',
       'android/net/Uri.java':'public class Uri {private final String s; private Uri(String s){this.s=s;} public static Uri parse(String s){return new Uri(s);}public String toString(){return s;}}',
       'android/text/TextUtils.java':'public class TextUtils {public static boolean isEmpty(CharSequence s){return s==null||s.length()==0;}public static boolean equals(CharSequence a,CharSequence b){return java.util.Objects.equals(a,b);}public static String join(CharSequence d,Iterable<?> xs){java.util.StringJoiner j=new java.util.StringJoiner(d);for(Object x:xs)j.add(x.toString());return j.toString();}}',
       'androidx/annotation/Nullable.java':'public @interface Nullable {}','androidx/annotation/RestrictTo.java':'public @interface RestrictTo {Scope[] value();enum Scope {LIBRARY_GROUP}}',
       'com/google/common/annotations/VisibleForTesting.java':'public @interface VisibleForTesting {}',
       'androidx/media3/common/C.java':'public class C {public @interface SelectionFlags{} public static final int SELECTION_FLAG_DEFAULT=1,SELECTION_FLAG_FORCED=2;}',
       'androidx/media3/common/MediaItem.java':'public class MediaItem {public static class SubtitleConfiguration {public String label,language;public android.net.Uri uri;public int selectionFlags;}}',
       'androidx/media3/common/util/Util.java':'public class Util {public static byte[] getUtf8Bytes(String s){return s.getBytes(java.nio.charset.StandardCharsets.UTF_8);}}',
       'androidx/media3/common/DolbyVisionOutputPolicy.java':'public class DolbyVisionOutputPolicy {public static final int AUTO=0;public static boolean isNativeOutputAllowed(android.content.Context c,int p){return false;}public static boolean isNativeOutputAllowedOnDisplay(android.view.Display d,int p){return false;}}',
       NB+'MpvNativeClient.java':'interface MpvNativeClient {void clearPendingRequests();boolean observeProperty(String s,int f);}',
       MPV+'audio/MpvAudioFilterCommand.java':'public class MpvAudioFilterCommand {public String getLabel(){return "";}public String getCommand(){return "";}public String getArgument(){return "";}public String getTarget(){return "";}}',
       MPV+'audio/MpvAudioCapabilities.java':'public class MpvAudioCapabilities {public static String getSupportedPassthroughCodecs(android.content.Context c,String s){return s;}}',
       MPV+'MpvDecoderMode.java':'public class MpvDecoderMode {public String hardwareDecode(String s){return s;}public String softwareFallback(){return "yes";} public void apply(String a,String b,java.util.function.BiConsumer<String,String> w){}}',
       MPV+'MpvPlayerConfig.java':'''public class MpvPlayerConfig {
         public String getDefaultHardwareDecode(){return "mediacodec";}public String getRequestedPassthroughCodecs(){return null;}
         public boolean isDolbyVisionOutputPolicySet(){return false;}public int getDolbyVisionOutputPolicy(){return 0;}
         public boolean isVideoSharpnessSupported(){return true;}public String getDefaultUserAgent(){return "";}
         public void applyPreInit(androidx.media3.mpvplayer.options.MpvOptions.StringOptionWriter w){applyAppOwned(w);}
         public void applyAppOwned(androidx.media3.mpvplayer.options.MpvOptions.StringOptionWriter w){w.set("vo","gpu");w.set("gpu-api","opengl");w.set("gpu-context","android");w.set("other","keep");}
         public void applyNetworkOptions(android.net.Uri u,String t,androidx.media3.mpvplayer.options.MpvOptions.StringOptionWriter w){} }''',
       MPV+'options/MpvPerFileOptions.java':'''public class MpvPerFileOptions {public final java.util.Map<String,String> values=new java.util.LinkedHashMap<>();public void add(String k,String v){if(values.containsKey(k))throw new AssertionError("duplicate "+k);values.put(k,v);}public void set(String k,String v){values.put(k,v);}}''',
       'com/google/common/util/concurrent/ListenableFuture.java':'public interface ListenableFuture<V> extends java.util.concurrent.Future<V> {}',
       'com/google/common/util/concurrent/SettableFuture.java':'''public final class SettableFuture<V> extends java.util.concurrent.CompletableFuture<V> implements ListenableFuture<V> {public static <T> SettableFuture<T> create(){return new SettableFuture<>();}public boolean set(V v){return complete(v);}public boolean setException(Throwable t){return completeExceptionally(t);}}''',
       'com/google/common/util/concurrent/Futures.java':'''public class Futures {public static <T> ListenableFuture<T> immediateFailedFuture(Throwable t){SettableFuture<T> f=SettableFuture.create();f.setException(t);return f;}public static <T> ListenableFuture<T> immediateCancelledFuture(){SettableFuture<T> f=SettableFuture.create();f.cancel(false);return f;}}'''}
    vals={'CMD_AUDIO_FILTER':'af','CMD_AUDIO_FILTER_COMMAND':'af-command','CMD_LOAD_FILE':'loadfile','CMD_SCRIPT_BINDING':'script-binding','CMD_STOP':'stop','CMD_SUB_ADD':'sub-add','FILTER_OPERATION_ADD':'add','FILTER_OPERATION_REMOVE':'remove','PROP_TIME_POS':'time-pos','STATS_GENERAL_PAGE_TOGGLE':'stats','VALUE_AUTO':'auto','VALUE_CACHED':'cached','VALUE_REPLACE':'replace','OPT_USER_AGENT':'user-agent','OPT_VIDEO_OUTPUT':'vo','PROP_ANDROID_DOLBY_VISION_OUTPUT':'android-dolby-vision-output','PROP_HWDEC':'hwdec','VALUE_NO':'no'}
    s[NB+'MpvConstants.java']='public final class MpvConstants {'+''.join('public static final String '+k+'="'+v+'";' for k,v in vals.items())+'}'
    for p,b in s.items(): put(root,p,'package '+p.rsplit('/',1)[0].replace('/','.')+';\n'+b+'\n')

def main(source,bridge):
    data={MPV+p:fixed(source/p,h) for p,h in INPUTS.items()}
    data['is/xyz/mpv/MPVLib.java']=fixed(bridge,BRIDGE)
    data[NB+'GpuOutputContract.java']=(HERE/'GpuOutputContract.java').read_text()
    javac=Path(shutil.which('javac')).resolve();home=javac.parent.parent
    print(ok(run([javac,'-version'],HERE)).strip())
    controls=[('optimistic_receipt',NB+'MpvClient.java','gpuOutputChange = change;','gpuOutputChange = change; commit.accept(target);'),
              ('old_config',MPV+'options/MpvOptions.java','appliedGpuOutput = output;','appliedGpuOutput = null;'),
              ('direct_allowed',NB+'MpvClient.java','current.matches(getPropertyString("current-vo"), getPropertyString("current-gpu-context"))','true')]
    with tempfile.TemporaryDirectory(prefix='gpu-output-') as tmp:
        for variant in [None,*controls]:
            root=Path(tmp)/(variant[0] if variant else 'baseline');root.mkdir();stubs(root)
            files=dict(data)
            if variant:
                _,p,a,b=variant
                if files[p].count(a)!=1: raise RuntimeError('mutant anchor')
                files[p]=files[p].replace(a,b,1)
            for p,b in files.items():put(root,p,b)
            classes=root/'classes';classes.mkdir()
            ok(run([javac,'--release','8','-Xlint:all,-options','-Werror','-d',classes,*sorted(root.rglob('*.java'))],root))
            lib=root/'libgpu_properties.so'
            ok(run(['c++','-std=c++11','-Wall','-Wextra','-Werror','-fPIC','-shared','-I',home/'include','-I',home/'include/linux',HERE/'gpu-properties.cpp','-o',lib],root))
            r=run([home/'bin/java','-Xcheck:jni','-cp',classes,NB.replace('/','.')+'GpuOutputContract',lib],root)
            if not variant: print(ok(r).strip())
            else:
                if r.returncode!=1 or 'AssertionError:' not in r.stdout:raise RuntimeError(r.stdout)
                print('PASS_GPU_JAVA_NEGATIVE',variant[0],next(x for x in r.stdout.splitlines() if 'AssertionError:' in x))

if __name__=='__main__':main(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve())
