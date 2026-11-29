#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Compile exact production attachment sources; isolated JNI/libmpv/Java dependencies."""
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
JNI = 'app/src/main/jni/'
MPV = 'androidx/media3/mpvplayer/'
NATIVE = {'request.cpp': 'd122d317f7c27a217506746655b4ec1c3c64354e',
          'request.h': 'fc796d398d9e2ee766dffce27537a1b0c9011bc1',
          'render.cpp': '407de15d5ba069f31a3a6599415c3bd7b35910a5'}
JAVA = {'nativebridge/MpvClient.java': 'dcf62c2e1daa9efe8779f66cbe3069ca67c634c2',
        'video/MpvNativeSurface.java': '190c5a585390214a8ad6bb4d2f76848ce8856d50'}


def require(ok, why):
    if not ok:
        raise RuntimeError(why)


def fixed(path, oid):
    raw = path.read_bytes()
    require(hashlib.sha1(b'blob %d\0' % len(raw) + raw).hexdigest() == oid,
            'source identity ' + str(path))
    return raw.decode('utf-8')


def put(root, name, source):
    p = root / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(source, encoding='utf-8')


def run(args, cwd):
    return subprocess.run([str(a) for a in args], cwd=cwd, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True, timeout=60)


def ok(result):
    require(result.returncode == 0, result.stdout)
    return result.stdout.strip()


NATIVE_STUBS = {
    JNI+'globals.h': '''#pragma once
#include <atomic>
#include <mutex>
extern JavaVM *g_vm;
extern std::atomic<mpv_handle *> g_mpv;
extern std::atomic<bool> g_event_thread_started;
extern std::atomic<bool> g_shutdown_requested;
extern std::atomic<bool> g_force_shutdown;
extern std::mutex g_mpv_mutex;
''',
    JNI+'jni_utils.h': '''#pragma once
#include <jni.h>
#include <stdint.h>
#define jni_func_name(name) Java_is_xyz_mpv_MPVLib_##name
#define jni_func(return_type, name, ...) JNIEXPORT return_type JNICALL jni_func_name(name) (JNIEnv *env, jobject obj, ##__VA_ARGS__)
void send_command_reply_to_java(JNIEnv *, uint64_t, int, int64_t);
''',
    JNI+'log.h': '''#pragma once
inline void fixture_log(const char *, ...) {}
#define ALOGE(...) fixture_log(__VA_ARGS__)
bool require_mpv_initialized(JNIEnv *);
void throw_java_exception(JNIEnv *, const char *);
''',
    'include/mpv/client.h': '''#pragma once
#include <stdint.h>
struct mpv_handle;
enum mpv_error { MPV_ERROR_SUCCESS=0, MPV_ERROR_NOMEM=-2, MPV_ERROR_UNINITIALIZED=-3, MPV_ERROR_INVALID_PARAMETER=-4, MPV_ERROR_PROPERTY_ERROR=-11, MPV_ERROR_COMMAND=-12 };
enum mpv_format { MPV_FORMAT_STRING=1, MPV_FORMAT_INT64=4, MPV_FORMAT_NODE_ARRAY=7, MPV_FORMAT_NODE_MAP=8 };
struct mpv_node_list;
struct mpv_node { union { char *string; int64_t int64; mpv_node_list *list; } u; mpv_format format; };
struct mpv_node_list { int num; mpv_node *values; char **keys; };
enum mpv_event_id { MPV_EVENT_SET_PROPERTY_REPLY=4, MPV_EVENT_COMMAND_REPLY=5 };
struct mpv_event { mpv_event_id event_id; int error; uint64_t reply_userdata; void *data; };
struct mpv_event_command { mpv_node result; };
extern "C" int mpv_set_property_async(mpv_handle *,uint64_t,const char *,mpv_format,void *);
extern "C" int mpv_command_async(mpv_handle *,uint64_t,const char **);
extern "C" int mpv_command_node_async(mpv_handle *,uint64_t,mpv_node *);
extern "C" void mpv_wakeup(mpv_handle *);
extern "C" const char *mpv_error_string(int);
''',
}

JAVA_STUBS = {
    'android/content/Context.java': 'public class Context {}',
    'android/view/Surface.java': 'public class Surface {public boolean isValid(){return true;}}',
    'android/text/TextUtils.java': 'public class TextUtils {public static boolean isEmpty(CharSequence s){return s==null||s.length()==0;}}',
    'androidx/annotation/Nullable.java': 'public @interface Nullable {}',
    'androidx/media3/common/util/Size.java': '''public class Size {public static final Size UNKNOWN=new Size(-1,-1);private final int w,h;public Size(int w,int h){this.w=w;this.h=h;}public int getWidth(){return w;}public int getHeight(){return h;}public String toString(){return w+"x"+h;}}''',
    MPV+'video/MpvSurfaceController.java': 'public class MpvSurfaceController {public interface Host {boolean isInitialized();}}',
    MPV+'options/MpvPerFileOptions.java': 'public class MpvPerFileOptions {public void add(String a,String b){}}',
    MPV+'nativebridge/MpvNativeClient.java': 'interface MpvNativeClient {void clearPendingRequests();}',
    MPV+'nativebridge/MpvConstants.java': 'public final class MpvConstants {public static final String OPT_FORCE_WINDOW="force-window",PROP_ANDROID_SURFACE_SIZE="android-surface-size",VALUE_YES="yes";}',
    MPV+'nativebridge/MpvFileEventOwner.java': '''class MpvFileEventOwner {long id;static class Event{void deliver(){}} void begin(long id){this.id=id;}void invalidate(){id=0;}boolean hasActiveRequest(){return id!=0;}long loadedEntryId(){return 0;}long currentRequest(){return id;}boolean isCurrentRequest(long n){return n==id&&id!=0;}boolean isLoadedEntry(long n){return false;}boolean isAwaiting(long n){return isCurrentRequest(n);}java.util.List<Event> event(Event e){return java.util.Collections.emptyList();}java.util.List<Event> acknowledge(long id,int error,long result){return java.util.Collections.emptyList();}}''',
    MPV+'nativebridge/MpvGpuOutput.java': 'public class MpvGpuOutput {boolean gpuNext,vulkan;boolean matches(String a,String b){return false;}MpvGpuOutput change(boolean a,boolean b){return this;}}',
    'com/google/common/util/concurrent/ListenableFuture.java': 'public interface ListenableFuture<V> extends java.util.concurrent.Future<V> {}',
    'com/google/common/util/concurrent/SettableFuture.java': 'public final class SettableFuture<V> extends java.util.concurrent.CompletableFuture<V> implements ListenableFuture<V>{public static <T> SettableFuture<T> create(){return new SettableFuture<>();}public boolean set(V v){return complete(v);}public boolean setException(Throwable t){return completeExceptionally(t);}}',
    'com/google/common/util/concurrent/Futures.java': 'public class Futures {public static <T> ListenableFuture<T> immediateFailedFuture(Throwable t){SettableFuture<T> f=SettableFuture.create();f.setException(t);return f;}public static <T> ListenableFuture<T> immediateCancelledFuture(){SettableFuture<T> f=SettableFuture.create();f.cancel(false);return f;}}',
    'is/xyz/mpv/MPVLib.java': '''import android.content.Context; import android.view.Surface;
public class MPVLib {
 public static long surfaceId,commandId; public static Surface surface,osd; public static boolean wait;public static int nextError;
 public static int enqueueVideoSurface(long id,Surface s,boolean w){surfaceId=id;surface=s;wait=w;int err=nextError;nextError=0;return err;}
 public static int enqueueCommand(long id,String[] cmd){commandId=id;return 0;}public static int enqueueCommandLongResult(long id,String key,String[] cmd){commandId=id;return 0;}
 public static void create(Context c){}public static void init(){}public static int destroy(){return 0;}
 public static void detachSurface(){}public static void attachOsdSurface(Surface s){osd=s;}public static void replaceOsdSurface(Surface s){osd=s;}public static void detachOsdSurface(){osd=null;}
 public static int setOptionString(String n,String v){return 0;}public static Integer getPropertyInt(String p){return null;}public static Boolean getPropertyBoolean(String p){return null;}public static String getPropertyString(String p){return null;}public static byte[] getPropertyByteArray(String p){return null;}public static Double getPropertyDouble(String p){return null;}
 public static int observeProperty(String p,int f){return 0;}public interface LogObserver{void logMessage(String a,int b,String c);}public interface EventObserver{}public static void addObserver(EventObserver o){}public static void removeObserver(EventObserver o){}public static void addLogObserver(LogObserver o){}public static void removeLogObserver(LogObserver o){}
 public static final class MpvError{public static final int MPV_ERROR_SUCCESS=0,MPV_ERROR_GENERIC=-20,MPV_ERROR_COMMAND=-12,MPV_ERROR_EVENT_QUEUE_FULL=-1;}
}''',
}


def variants(data, controls):
    yield 'baseline', data
    for label, path, old, new in controls:
        changed = dict(data)
        require(changed[path].count(old) == 1, 'mutant anchor ' + label)
        changed[path] = changed[path].replace(old, new, 1)
        yield label, changed


def native(root):
    data = {JNI+n: fixed(root / (JNI+n), oid) for n, oid in NATIVE.items()}
    controls = [('missing-wid', JNI+'request.cpp',
                 'reply_result = reinterpret_cast<intptr_t>(request->surface);', 'reply_result = 0;'),
                ('internal-id', JNI+'request.cpp', 'request_id ? request_id : INTERNAL_REQUEST_ID', 'INTERNAL_REQUEST_ID')]
    home = Path(shutil.which('javac')).resolve().parent.parent
    with tempfile.TemporaryDirectory(prefix='mpv-native-attachment-') as tmp:
        for label, sources in variants(data, controls):
            folder = Path(tmp) / label
            folder.mkdir()
            for p, s in {**NATIVE_STUBS, **sources}.items():
                put(folder, p, s)
            executable = folder / 'test'
            ok(run(['c++', '-std=c++11', '-Wall', '-Wextra', '-Werror', '-Wno-unused-parameter', '-O1',
                    '-I', folder, '-I', folder/'include', '-I', home/'include', '-I', home/'include/linux',
                    HERE/'NativeAttachmentContract.cpp', '-pthread', '-o', executable], folder))
            result = run([executable], folder)
            if label == 'baseline':
                print(ok(result))
            else:
                expected = 'wrong confirmed wid' if label == 'missing-wid' else 'request identity lost'
                require(result.returncode != 0 and expected in result.stdout, label + ' negative not rejected: ' + result.stdout)
                print('PASS_NATIVE_ATTACHMENT_NEGATIVE', label, expected)


def java(root):
    data = {MPV+n: fixed(root / (MPV+n), oid) for n, oid in JAVA.items()}
    client = MPV+'nativebridge/MpvClient.java'
    controls = [('optimistic', client, 'pendingVideoSurfaceId = id;\n    if (runResult',
                 'pendingVideoSurfaceId = id; confirmedVideoSurfaceId = id; confirmedVideoSurfaceWid = 123;\n    if (runResult'),
                ('old-id', client, 'if (id == 0 || pendingVideoSurfaceId != id) return false;',
                 'if (id == 0 || pendingVideoSurfaceId == 0) return false;'),
                ('no-retry', MPV+'video/MpvNativeSurface.java',
                 'previousSurface == nextSurface && (nextSurface == null || !host.isInitialized()\n        || client.hasVideoSurfaceRequest(nextSurface))', 'previousSurface == nextSurface')]
    with tempfile.TemporaryDirectory(prefix='mpv-java-attachment-') as tmp:
        for label, sources in variants(data, controls):
            folder = Path(tmp) / label
            folder.mkdir()
            for p, s in JAVA_STUBS.items():
                put(folder, p, 'package '+p.rsplit('/',1)[0].replace('/','.')+';\n'+s+'\n')
            for p, s in sources.items():
                put(folder,p,s)
            classes = folder/'classes'
            classes.mkdir()
            ok(run(['javac','--release','8','-Xlint:all,-options','-Werror','-d',classes,
                    HERE/'AttachmentContract.java',*sorted(folder.rglob('*.java'))], folder))
            result = run(['java','-cp',classes,'androidx.media3.mpvplayer.video.AttachmentContract'], folder)
            if label == 'baseline':
                print(ok(result))
            else:
                expected = {'optimistic':'admission is not confirmation','old-id':'wrong receipt accepted','no-retry':'same surface must retry after actual failure'}[label]
                require(result.returncode != 0 and 'AssertionError: '+expected in result.stdout, label+' negative not rejected: '+result.stdout)
                print('PASS_JAVA_ATTACHMENT_NEGATIVE',label,expected)


if __name__ == '__main__':
    require(len(sys.argv)==3 and sys.argv[1] in ('native','java'),'usage: local-contract.py native|java root')
    {'native':native,'java':java}[sys.argv[1]](Path(sys.argv[2]).resolve(strict=True))
