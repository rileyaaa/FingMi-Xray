#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Compile complete projected consumers and bridge with test-only dependency stubs.
No Android, real libmpv, product playback state, or APK is executed.
"""
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
MPV = 'androidx/media3/mpvplayer/'
NB = MPV + 'nativebridge/'
INPUTS = {
    'nativebridge/MpvClient.java': 'a48e1f626549dff32d7da6185410922ce7c83f02',
    'nativebridge/MpvCommandDispatcher.java': 'b2db839d185a3a62c2786f28ae8e2dc16a97462f',
    'nativebridge/MpvEventAdapter.java': 'ef1cb28fd4ad9ba9762e8c125fab9fe79cb6d2ae',
    'media/MpvMediaLoader.java': '898777b864def102b1b00899211ec87443338a12',
}
BRIDGE = 'a560850dbb75aeda03941482d07defc184f91e5e'
OWNER = '52a52dc7bb0aded33f0fbac09dd78c48adfcb17c'
HEADER = '221f780ea36db77cd37607b73cbbfb6d0e8f681b'


def blob(b):
    return hashlib.sha1(b'blob %d\0' % len(b) + b).hexdigest()


def fixed(path, oid):
    b = path.read_bytes()
    if blob(b) != oid:
        raise RuntimeError('source identity drift: ' + str(path))
    return b.decode('utf-8')


def put(root, path, text):
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding='utf-8')


def stubs(root):
    sources = {
        'android/content/Context.java': 'public class Context {}',
        'android/view/Surface.java': 'public class Surface {}',
        'android/net/Uri.java': 'public class Uri { private final String s; private Uri(String s){this.s=s;} public static Uri parse(String s){return new Uri(s);} public String toString(){return s;} }',
        'android/text/TextUtils.java': 'public class TextUtils { public static boolean isEmpty(CharSequence s){return s==null||s.length()==0;} public static String join(CharSequence delimiter, Iterable<?> values){java.util.StringJoiner j=new java.util.StringJoiner(delimiter);for(Object x:values)j.add(x.toString());return j.toString();} }',
        'androidx/annotation/Nullable.java': 'public @interface Nullable {}',
        'androidx/annotation/RestrictTo.java': 'public @interface RestrictTo { Scope[] value(); enum Scope {LIBRARY_GROUP} }',
        'androidx/media3/common/C.java': 'public final class C {public @interface SelectionFlags {} public static final int SELECTION_FLAG_DEFAULT=1, SELECTION_FLAG_FORCED=2;}',
        'androidx/media3/common/MediaItem.java': 'public class MediaItem {public final android.net.Uri uri; public MediaItem(android.net.Uri uri){this.uri=uri;} public static class SubtitleConfiguration {public String label,language; public android.net.Uri uri; public int selectionFlags;}}',
        'androidx/media3/common/PlaybackException.java': 'public class PlaybackException extends Exception {private static final long serialVersionUID=1L;public static final int ERROR_CODE_BAD_VALUE=1;public PlaybackException(String s){super(s);}}',
        'androidx/media3/common/Tracks.java': 'public class Tracks {public final int id; public Tracks(int id){this.id=id;}}',
        'androidx/media3/common/MediaChapter.java': 'public class MediaChapter {}',
        'androidx/media3/common/MediaEdition.java': 'public class MediaEdition {}',
        'androidx/media3/common/util/Util.java': 'public class Util {public static byte[] getUtf8Bytes(String s){return s.getBytes(java.nio.charset.StandardCharsets.UTF_8);}}',
        'com/google/common/collect/ImmutableList.java': 'public class ImmutableList<T> {}',
        MPV+'audio/MpvAudioFilterCommand.java': 'public class MpvAudioFilterCommand { public String getLabel(){return "";} public String getCommand(){return "";} public String getArgument(){return "";} public String getTarget(){return "";} }',
        MPV+'audio/MpvAudioFocusManager.java': 'public class MpvAudioFocusManager {public boolean requestForPlayback(){return true;}}',
        MPV+'core/MpvPlaybackState.java': 'public class MpvPlaybackState {public void startLoading(long a,long b,long c){} public void clearPendingSeek(){}}',
        MPV+'media/MpvSubtitleController.java': 'public class MpvSubtitleController {public void resetFor(androidx.media3.common.MediaItem item){}}',
        MPV+'media/MpvMediaItems.java': 'final class MpvMediaItems {static android.net.Uri getUri(androidx.media3.common.MediaItem i){return i.uri;}}',
        MPV+'options/MpvPerFileOptions.java': 'public class MpvPerFileOptions {public final java.util.List<String> values=new java.util.ArrayList<>(); public void set(String name,String value){values.add(name+"="+value);}}',
        MPV+'media/MpvLoadOptions.java': 'final class MpvLoadOptions {final java.util.List<String> options; MpvLoadOptions(java.util.List<String> o){options=o;} java.util.List<String> perFileOptions(){return options;} long sourceStartPositionMs(){return 0;} long sourceEndPositionMs(){return -1;}}',
        MPV+'media/MpvLoadOptionsFactory.java': 'final class MpvLoadOptionsFactory {final MpvMediaLoader.PerFileOptionsProvider provider; MpvLoadOptionsFactory(MpvMediaLoader.PerFileOptionsProvider p){provider=p;} MpvLoadOptions create(androidx.media3.common.MediaItem i,android.net.Uri u,long p){androidx.media3.mpvplayer.options.MpvPerFileOptions o=new androidx.media3.mpvplayer.options.MpvPerFileOptions();provider.add(u,null,o);return new MpvLoadOptions(o.values);}}',
        NB+'MpvPlaybackErrorFactory.java': 'public class MpvPlaybackErrorFactory {final MpvClient client;public MpvPlaybackErrorFactory(MpvClient c){client=c;}public androidx.media3.common.PlaybackException createLoadFailure(android.net.Uri uri){return new androidx.media3.common.PlaybackException("load:"+client.getLastError());}public androidx.media3.common.PlaybackException create(String s,Throwable t,int e){return new androidx.media3.common.PlaybackException(s);}}',
        NB+'MpvNativeClient.java': 'interface MpvNativeClient {void clearPendingRequests(); boolean observeProperty(String s,int format);}',
        NB+'MpvNativePlayerEvent.java': 'final class MpvNativePlayerEvent {final int id;final Runnable r;MpvNativePlayerEvent(int i,Runnable r){id=i;this.r=r;}void dispatch(){r.run();}}',
    }
    names = 'PROP_CHAPTER PROP_CHAPTER_LIST PROP_CURRENT_EDITION PROP_CURRENT_VIDEO_ALBUMART PROP_DEMUXER_CACHE_DURATION PROP_DEMUXER_CACHE_TIME PROP_DURATION_FULL PROP_EDITION_LIST PROP_MEDIA_LIVE PROP_PAUSE PROP_PAUSED_FOR_CACHE PROP_SEEKABLE PROP_TIME_POS PROP_TRACK_LIST PROP_VIDEO_ASPECT PROP_VIDEO_HEIGHT PROP_VIDEO_ROTATION PROP_VIDEO_WIDTH CMD_AUDIO_FILTER CMD_AUDIO_FILTER_COMMAND CMD_LOAD_FILE CMD_SCRIPT_BINDING CMD_STOP CMD_SUB_ADD FILTER_OPERATION_ADD FILTER_OPERATION_REMOVE STATS_GENERAL_PAGE_TOGGLE VALUE_AUTO VALUE_CACHED VALUE_REPLACE'.split()
    vals = {'CMD_LOAD_FILE':'loadfile','CMD_STOP':'stop','CMD_AUDIO_FILTER':'af','CMD_AUDIO_FILTER_COMMAND':'af-command','CMD_SCRIPT_BINDING':'script-binding','CMD_SUB_ADD':'sub-add','VALUE_REPLACE':'replace','VALUE_AUTO':'auto','VALUE_CACHED':'cached','FILTER_OPERATION_ADD':'add','FILTER_OPERATION_REMOVE':'remove','PROP_TRACK_LIST':'track-list','PROP_TIME_POS':'time-pos'}
    sources[NB+'MpvConstants.java'] = 'final class MpvConstants {' + ''.join('static final String '+n+'="'+vals.get(n,n.lower())+'";' for n in names) + '}'
    sources[NB+'MpvObservedProperty.java'] = '''final class MpvObservedProperty {
      final String name; MpvObservedProperty(String n){name=n;}
      interface I {boolean call(MpvEventAdapter.PropertyEventHost h);}
      interface A {void call(MpvEventAdapter.PropertyEventHost h);}
      interface L {boolean call(MpvEventAdapter.PropertyEventHost h,long v);}
      interface LA {void call(MpvEventAdapter.PropertyEventHost h,long v);}
      interface D {boolean call(MpvEventAdapter.PropertyEventHost h,double v);}
      interface DA {void call(MpvEventAdapter.PropertyEventHost h,double v);}
      interface B {boolean call(MpvEventAdapter.PropertyEventHost h,boolean v);}
      interface BA {void call(MpvEventAdapter.PropertyEventHost h,boolean v);}
      static MpvObservedProperty invalidatedProperty(String n){return new MpvObservedProperty(n);}
      static MpvObservedProperty longProperty(String n,I i,L l){return new MpvObservedProperty(n);}
      static MpvObservedProperty invalidatingLongProperty(String n,A i,LA l){return new MpvObservedProperty(n);}
      static MpvObservedProperty doubleProperty(String n,D d){return new MpvObservedProperty(n);}
      static MpvObservedProperty doubleProperty(String n,I i,D d){return new MpvObservedProperty(n);}
      static MpvObservedProperty invalidatingDoubleProperty(String n,A i,DA d){return new MpvObservedProperty(n);}
      static MpvObservedProperty booleanProperty(String n,B b){return new MpvObservedProperty(n);}
      static MpvObservedProperty booleanProperty(String n,I i,B b){return new MpvObservedProperty(n);}
      static MpvObservedProperty invalidatingBooleanProperty(String n,BA b){return new MpvObservedProperty(n);}
      static MpvObservedProperty invalidatingBooleanProperty(String n,A a,BA b){return new MpvObservedProperty(n);}
      boolean observe(MpvNativeClient c){return true;}
      boolean onInvalidated(MpvEventAdapter.PropertyEventHost h){return false;}
      boolean onLong(MpvEventAdapter.PropertyEventHost h,long v){return false;}
      boolean onBoolean(MpvEventAdapter.PropertyEventHost h,boolean v){return false;}
      boolean onDouble(MpvEventAdapter.PropertyEventHost h,double v){return false;}
    }'''
    for path, body in sources.items():
        put(root, path, 'package '+path.rsplit('/',1)[0].replace('/','.')+';\n'+body+'\n')


def run(cmd, cwd):
    return subprocess.run([str(x) for x in cmd], cwd=cwd, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=90)


def require_success(result):
    if result.returncode:
        raise RuntimeError(result.stdout)
    return result.stdout


def main(media, header):
    java = media / 'libraries/mpvplayer/src/main/java'
    values = {MPV+n:fixed(java/MPV/n,oid) for n,oid in INPUTS.items()}
    values['is/xyz/mpv/MPVLib.java'] = fixed(java/'is/xyz/mpv/MPVLib.java',BRIDGE)
    values[NB+'MpvFileEventOwner.java'] = fixed(java/NB/'MpvFileEventOwner.java',OWNER)
    values[NB+'OwnerContract.java'] = (HERE/'OwnerContract.java').read_text()
    values[NB+'OrderContract.java'] = (HERE/'OrderContract.java').read_text()
    header_text = fixed(header,HEADER)
    javac = Path(shutil.which('javac')).resolve()
    home = javac.parent.parent
    cxx = shutil.which('c++')
    controls = [
        ('wrong_request', NB+'MpvClient.java', 'requestId == pendingLoadRequestId', 'pendingLoadRequestId != 0'),
        ('wrong_entry', NB+'MpvFileEventOwner.java', 'if (event.entryId != entryId) return false;', 'if (false) return false;'),
        ('no_redirect_range', NB+'MpvFileEventOwner.java', 'event.entryId >= redirectFirst && event.entryId - redirectFirst < redirectCount', 'event.entryId > 0'),
        ('no_reentry_guard', NB+'MpvClient.java', 'if (!fileEvents.isCurrentRequest(requestId)) return;', 'if (false) return;'),
        ('no_snapshot_guard', NB+'MpvEventAdapter.java', 'client.isLoadedEntry(entry)\n          && propertyEventHost', 'propertyEventHost'),
    ]
    print(require_success(run([javac,'-version'],HERE)).strip())
    print(require_success(run([cxx,'--version'],HERE)).splitlines()[0])
    with tempfile.TemporaryDirectory(prefix='mpv-owner-contract-') as temp:
        for control in [None,*controls]:
            name=control[0] if control else 'baseline'
            root=Path(temp)/name;root.mkdir();stubs(root)
            data=dict(values)
            if control:
                _,path,old,new=control
                if data[path].count(old)!=1: raise RuntimeError('mutant anchor '+name)
                data[path]=data[path].replace(old,new,1)
            for path,s in data.items(): put(root,path,s)
            put(root,'mpv_file_event.h',header_text)
            shutil.copyfile(HERE/'driver.cpp',root/'driver.cpp')
            classes=root/'classes';classes.mkdir()
            require_success(run([javac,'--release','8','-encoding','UTF-8','-Xlint:all,-options','-Werror','-d',classes,*sorted(root.rglob('*.java'))],root))
            lib=root/'libowner_contract.so'
            require_success(run([cxx,'-std=c++11','-Wall','-Wextra','-Werror','-fPIC','-shared','-I',home/'include','-I',home/'include/linux','driver.cpp','-o',lib],root))
            result=run([home/'bin/java','-Xcheck:jni','-cp',classes,NB.replace('/','.')+'OwnerContract',lib],root)
            if control:
                if result.returncode!=1 or 'java.lang.AssertionError:' not in result.stdout:
                    raise RuntimeError('negative control '+name+': '+result.stdout)
                print('PASS_NEGATIVE_CONTROL',name,next(x for x in result.stdout.splitlines() if 'AssertionError:' in x))
            else:
                print(require_success(result).strip())
                print(require_success(run([home/'bin/java','-Xcheck:jni','-cp',classes,NB.replace('/','.')+'OrderContract',lib],root)).strip())
                # A separately compiled mutant of the new ordering gate is checked below.
                for mutant_name, old, new in [
                    ('ungated_seek_restart', 'playerEventHost.runOnPlayerLooper(() -> client.onFileEvent(event));\n      return;', 'playerEventHost.runOnPlayerLooper(delivery);\n      return;'),
                    ('unknown_property_refresh', 'if (property == null) return;', 'if (property == null) { playerEventHost.runOnPlayerLooper(playerEventHost::invalidateState); return; }')]:
                    source = root/(NB+'MpvEventAdapter.java')
                    original = source.read_text()
                    if original.count(old)!=1: raise RuntimeError('mutant anchor '+mutant_name)
                    source.write_text(original.replace(old,new,1))
                    require_success(run([javac,'--release','8','-encoding','UTF-8','-Xlint:all,-options','-Werror','-cp',classes,'-d',classes,source],root))
                    neg=run([home/'bin/java','-Xcheck:jni','-cp',classes,NB.replace('/','.')+'OrderContract',lib],root)
                    if neg.returncode!=1 or 'java.lang.AssertionError:' not in neg.stdout: raise RuntimeError('ordering negative '+mutant_name+': '+neg.stdout)
                    print('PASS_ORDER_NEGATIVE_CONTROL',mutant_name,next(x for x in neg.stdout.splitlines() if 'AssertionError:' in x))
                    source.write_text(original)
                    require_success(run([javac,'--release','8','-encoding','UTF-8','-Xlint:all,-options','-Werror','-cp',classes,'-d',classes,source],root))

if __name__=='__main__':
    main(Path(sys.argv[1]).resolve(strict=True),Path(sys.argv[2]).resolve(strict=True))
