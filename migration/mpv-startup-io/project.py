# SPDX-License-Identifier: GPL-3.0-only
"""Exact ordinary stream and startup ownership projection, in the real MPV AAR lane."""
import hashlib
import json

DIR = 'migration/mpv-startup-io/'
PREFIX = 'libraries/mpvplayer/src/main/java/'
PACKAGE = 'androidx/media3/mpvplayer/media/'
HOST = 'app/src/main/java/com/fongmi/android/tv/player/mpv/'
FILES = {
    'native-rows.json': '863907f76ce101719e316b4e1e29e7502d8f8677',
    'java-host-rows.json': '015f6942cff28c4a080f3d0a1ec54bb4f5300478',
    'MpvStreamRegistration.java': '51f80c01f8e9f6692e1186ad2c6a6b47a9e1bf86',
    'MpvProgressiveStream.java': '9122b208ca6ec306ecb0eeeeb9212b1a14145b15',
}
ADDED = {PACKAGE + 'MpvStreamRegistration.class',
         PACKAGE + 'MpvProgressiveStream.class',
         PACKAGE + 'MpvProgressiveStream$Cursor.class',
         PACKAGE + 'MpvStreamRegistration$CancellableSource.class'}


def require(ok, reason):
    if not ok:
        raise RuntimeError('MPV startup/ordinary transport: ' + reason)


def blob(raw):
    return hashlib.sha1(b'blob %d\0' % len(raw) + raw).hexdigest()


def read(path):
    require(path.is_file() and not path.is_symlink() and path.resolve() == path,
            'non-owned input ' + str(path))
    return path.read_bytes()


def fixed(path, oid):
    raw = read(path)
    require(blob(raw) == oid, 'fixed identity ' + str(path))
    return raw


def inputs(src):
    data = {name: fixed(src / (DIR + name), oid) for name, oid in FILES.items()}
    native = json.loads(data['native-rows.json'])
    hostjava = json.loads(data['java-host-rows.json'])
    require(set(native['native']) == {'options/options.h', 'options/options.c',
                                     'player/core.h', 'player/scripting.c', 'player/command.c'}
            and set(native['jni']) == {'app/src/main/jni/stream.cpp'},
            'native scope')
    require(set(hostjava['java']) == {PREFIX + 'androidx/media3/mpvplayer/' + p for p in (
        'MpvPlayerConfig.java', 'MpvPlayer.java', 'nativebridge/MpvClient.java',
        'nativebridge/MpvNativeLifecycle.java',
        'nativebridge/MpvCommandDispatcher.java', 'media/MpvMediaLoader.java',
        'media/MpvDiscStream.java')} and set(hostjava['addedClasses']) == ADDED,
        'Java scope')
    require(set(hostjava['hosts']) == {HOST + p for p in (
        'MpvScripts.java', 'MpvScriptSession.java', 'MpvPlayerEngine.java', 'MpvUtil.java')}, 'host scope')
    return data, native, hostjava


def edit(raw, row, path):
    for old, new in row['edits']:
        old, new = old.encode('utf-8'), new.encode('utf-8')
        require(old and raw.count(old) == 1, 'unique anchor ' + path + ': ' + repr(old[:80]))
        raw = raw.replace(old, new, 1)
    return raw


def preflight(src):
    _, _, h = inputs(src)
    for path, row in h['hosts'].items():
        if path.endswith('/MpvScriptSession.java'):
            raw = fixed(src / path, '99046f37515aa5d159ed93f59f40497fad2d7491')
            prior = json.loads(fixed(src / 'migration/mpv-script-owner/host-row.json',
                                     '849f1ca3b74773a2e3cf3da34fdf78d0bb93fcbd'))
            raw = edit(raw, prior, path)
            require(blob(raw) == row['base'], 'script owner predecessor')
        else:
            raw = fixed(src / path, row['base'])
        require(edit(raw, row, path) != raw, 'unchanged host source ' + path)
    # The host factory continues to own the existing OkHttp and Exo cache.
    util = fixed(src / (HOST + 'MpvUtil.java'), '23a5812369a20c978b4cd7015af31c0cbb6a16f1')
    require(b'.setDataSourceFactory(createDataSourceFactory())' in util
            and b'new OkHttpDataSource.Factory(OkHttp.player())' in util
            and b'.setCacheWriteDataSinkFactory(null)' in util,
            'original ordinary source provider')
    print('PASS_MPV_STARTUP_IO_FIXED_HOST_PREFLIGHT', flush=True)


def project_native(src, root, group):
    _, n, _ = inputs(src)
    changes = {}
    for name, row in n[group].items():
        p = root / name
        raw = fixed(p, row['base'])
        revised = edit(raw, row, name)
        require(revised != raw, 'unchanged native input ' + name)
        changes[p] = revised
    for p, raw in changes.items():
        p.write_bytes(raw)
        require(p.read_bytes() == raw, 'native projection readback')
        print('MPV_STARTUP_IO_NATIVE_SOURCE', str(p.relative_to(root)), blob(raw), flush=True)
    return changes


def extend_specs(src, root, specs, project):
    data, _, h = inputs(src)
    result = []
    for name, prefix, rows, additions, added in specs:
        if name == 'lib-mpvplayer':
            merged = {r['path']: dict(r) for r in rows}
            require(len(merged) == len(rows), 'prior row inventory')
            for path, row in h['java'].items():
                if path in merged:
                    old = merged[path]
                    require(old['result'] == row['base'], 'predecessor ' + path)
                    raw = project(root, [old], {})[root / path]
                    old['checkpoints'] = list(old.get('checkpoints', [])) + [
                        [len(old['edits']), old['result']]]
                    old['edits'] = old['edits'] + row['edits']
                else:
                    require(path.endswith(('/MpvMediaLoader.java', '/MpvDiscStream.java', '/MpvNativeLifecycle.java')),
                            'unexpected fresh owner ' + path)
                    raw = fixed(root / path, row['base'])
                    old = dict(row, path=path)
                    merged[path] = old
                require(blob(raw) == row['base'], 'complete prior source ' + path)
                revised = edit(raw, row, path)
                old['result'] = blob(revised)
                require(revised != raw and project(root, [old], {})[root / path] == revised,
                        'exact complete replay ' + path)
                print('MPV_STARTUP_IO_JAVA_SOURCE', path, row['base'], old['result'], flush=True)
            rows = list(merged.values())
            additions = dict(additions)
            for name_in in ('MpvStreamRegistration.java', 'MpvProgressiveStream.java'):
                target = PREFIX + PACKAGE + name_in
                require(target not in additions, 'new source collision')
                additions[target] = data[name_in]
            require(ADDED.isdisjoint(added), 'new class collision')
            added = added | ADDED
        result.append((name, prefix, rows, additions, added))
    return result


def apply_host(src, root):
    preflight(src)
    _, _, h = inputs(src)
    changes = {}
    for name, row in h['hosts'].items():
        p = root / name
        raw = read(p)
        if name.endswith('/MpvScriptSession.java'):
            require(blob(raw) in (row['base'], '99046f37515aa5d159ed93f59f40497fad2d7491'),
                    'late startup host identity')
        elif name.endswith('/MpvScripts.java'):
            require(blob(raw) == row['base'], 'late wrapper host identity')
        # MpvPlayerEngine already has the separately verified ordinary output,
        # media routing and motion changes. Alter exactly its owned load call.
        revised = edit(raw, row, name)
        require(revised != raw, 'unchanged host source ' + name)
        changes[p] = revised
    for p, raw in changes.items():
        p.write_bytes(raw)
        require(p.read_bytes() == raw, 'late host readback')
        print('MPV_STARTUP_IO_HOST_SOURCE', str(p.relative_to(root)), blob(raw), flush=True)
    print('PASS_MPV_STARTUP_IO_HOST_PROJECTION', flush=True)


def cursor_contract(src):
    """Compile actual cursor owner, with a native stub that deliberately never closes."""
    import os
    import subprocess
    import tempfile
    from pathlib import Path
    stubs = {
        'android/net/Uri.java': '''package android.net;
public class Uri {
 private final java.net.URI u;
 private Uri(String s) { u=java.net.URI.create(s); }
 public static Uri parse(String s) { return new Uri(s); }
 public String getScheme(){return u.getScheme();}
 public boolean isHierarchical(){return !u.isOpaque();}
 public String getHost(){return u.getHost();}
 public String getUserInfo(){return u.getUserInfo();}
 public String getLastPathSegment(){String p=u.getPath();return p.substring(p.lastIndexOf('/')+1);}
}''',
        'android/os/Bundle.java': '''package android.os;
public class Bundle {
 public java.util.Set<String> keySet(){return java.util.Collections.emptySet();}
 public String getString(String k){return null;}
}''',
        'androidx/annotation/Nullable.java': 'package androidx.annotation; public @interface Nullable {}',
        'androidx/media3/common/C.java': '''package androidx.media3.common;
public class C { public static final int CONTENT_TYPE_OTHER=4, LENGTH_UNSET=-1, RESULT_END_OF_INPUT=-1; }''',
        'androidx/media3/common/MediaItem.java': '''package androidx.media3.common;
public class MediaItem {
 public final LocalConfiguration localConfiguration=new LocalConfiguration();
 public final RequestMetadata requestMetadata=new RequestMetadata();
 public static class LocalConfiguration { public Object drmConfiguration; public String mimeType; }
 public static class RequestMetadata { public android.os.Bundle extras; }
}''',
        'androidx/media3/common/util/Util.java': '''package androidx.media3.common.util;
public class Util { public static int inferContentTypeForUriAndMimeType(android.net.Uri u,String m){return 4;} }''',
        'androidx/media3/datasource/DataSpec.java': '''package androidx.media3.datasource;
public class DataSpec {
 public static class Builder {
  public Builder setUri(android.net.Uri u){return this;}
  public Builder setPosition(long p){return this;}
  public Builder setHttpRequestHeaders(java.util.Map<String,String> h){return this;}
  public DataSpec build(){return new DataSpec();}
 }
}''',
        'androidx/media3/datasource/DataSource.java': '''package androidx.media3.datasource;
public interface DataSource {
 interface Factory { DataSource createDataSource(); }
 long open(DataSpec s) throws java.io.IOException;
 int read(byte[] b,int o,int n) throws java.io.IOException;
 void close() throws java.io.IOException;
 java.util.Map<String,java.util.List<String>> getResponseHeaders();
}''',
        'is/xyz/mpv/MPVLib.java': '''package is.xyz.mpv;
public class MPVLib {
 public interface Stream {
  int read(java.nio.ByteBuffer b); long seek(long o); long size(); void cancel(); void close();
 }
 public static java.util.function.Supplier<Stream> callback;
 public static int unregisters;
 public static void registerStream(String k,java.util.function.Supplier<Stream> c){callback=c;}
 public static void unregisterStream(String k){unregisters++;}
}''',
        PACKAGE + 'CursorContract.java': '''package androidx.media3.mpvplayer.media;
import android.net.Uri;
import androidx.media3.common.MediaItem;
import androidx.media3.datasource.DataSpec;
import is.xyz.mpv.MPVLib;
import java.nio.ByteBuffer;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
public class CursorContract {
 static void require(boolean b,String why){if(!b)throw new AssertionError(why);}
 static class Source implements MpvStreamRegistration.CancellableSource {
  final AtomicInteger closes=new AtomicInteger(), cancels=new AtomicInteger();
  final CountDownLatch entered=new CountDownLatch(1), leave=new CountDownLatch(1);
  final boolean block;
  Source(boolean block){this.block=block;}
  public long open(DataSpec s){return 64;}
  public java.util.Map<String,java.util.List<String>> getResponseHeaders(){return java.util.Collections.emptyMap();}
  public int read(byte[] b,int o,int n) throws java.io.IOException {
   entered.countDown();
   try {if(block&&!leave.await(5,TimeUnit.SECONDS))throw new java.io.IOException("read timeout");}
   catch(InterruptedException e){throw new java.io.IOException(e);}
   require(closes.get()==0,"close during read");
   b[o]=7;return 1;
  }
  public void cancelRequest(){cancels.incrementAndGet();}
  public void close(){closes.incrementAndGet();}
 }
 static MpvProgressiveStream register(Source source) {
  MpvProgressiveStream registration=MpvProgressiveStream.register(()->source,Uri.parse("https://example.invalid/a.mp4"),new MediaItem());
  require(registration!=null,"registration");return registration;
 }
 public static void main(String[] args)throws Exception {
  Source idle=new Source(false);
  MpvProgressiveStream r=register(idle);MPVLib.Stream c=MPVLib.callback.get();
  require(c!=null&&c.size()==64,"idle open");
  r.close();
  require(idle.closes.get()==1&&MPVLib.unregisters==1,"idle retirement must close before delayed native callback");
  require(MPVLib.callback.get()==null&&c.read(ByteBuffer.allocate(1))==-1,"retired entry");
  c.close();r.close();
  require(idle.closes.get()==1&&MPVLib.unregisters==1,"idle duplicate close");
  Source active=new Source(true);
  MpvProgressiveStream a=register(active);MPVLib.Stream live=MPVLib.callback.get();
  require(live!=null,"active open");
  AtomicInteger read=new AtomicInteger(99);
  Thread thread=new Thread(()->read.set(live.read(ByteBuffer.allocate(1))));
  thread.start();
  require(active.entered.await(5,TimeUnit.SECONDS),"read not entered");
  try{
   a.close();live.close();a.close();
   require(active.cancels.get()==1&&active.closes.get()==0&&MPVLib.unregisters==2,"cancel without closing busy source");
  }finally{active.leave.countDown();thread.join(5000);}
  require(!thread.isAlive()&&read.get()==-1&&active.closes.get()==1,"read owner final close");
  live.close();
  require(active.closes.get()==1,"active duplicate close");
  System.out.println("PASS_MPV_CURSOR_RETIREMENT_IDLE_AND_BUSY_NATIVE_STUB");
 }
}''',
    }
    data, _, _ = inputs(src)
    with tempfile.TemporaryDirectory(prefix='mpv-cursor-contract-') as td:
        root = Path(td)
        for name, body in stubs.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body, encoding='utf-8')
        for name in ('MpvProgressiveStream.java', 'MpvStreamRegistration.java'):
            (root / PACKAGE / name).write_bytes(data[name])
        java = Path(os.environ['JAVA_HOME']) / 'bin' if os.environ.get('JAVA_HOME') else None
        javac = str(java / 'javac') if java else 'javac'
        runtime = str(java / 'java') if java else 'java'
        classes = root / 'classes'
        classes.mkdir()
        subprocess.run([javac, '--release', '8', '-d', str(classes),
                        *map(str, sorted(root.rglob('*.java')))], check=True, timeout=60)
        subprocess.run([runtime, '-cp', str(classes),
                        'androidx.media3.mpvplayer.media.CursorContract'], check=True, timeout=30)
