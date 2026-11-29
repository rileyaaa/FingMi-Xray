#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Compile actual fixed and projected target against isolated Android/looper fixtures."""
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
BASE = 'fb9ecb0dbdec9c01bb3fd005e486fb2fec6f2578'
RESULT = '50fcd7ec28cc06f2c6daba0a313e97c32ae67601'
POSITIVE = ('holder-normal', 'texture-normal', 'release', 'failed-replace', 'independent', 'foreign-listener')
COUNTEREXAMPLES = {
    'holder-queued': 'stale registration mutated output or size',
    'holder-late': 'stale registration mutated output or size',
    'holder-wait': 'stale synchronous destroy detached new registration',
    'holder-remove-reentrant': 'stale registration mutated output or size',
    'texture-queued': 'stale registration mutated output or size',
    'texture-late': 'stale registration mutated output or size',
    'texture-wait': 'stale texture destroy detached new registration',
}
STUBS = {
    'androidx/annotation/NonNull.java': 'package androidx.annotation; public @interface NonNull {}',
    'androidx/annotation/Nullable.java': 'package androidx.annotation; public @interface Nullable {}',
    'android/graphics/Rect.java': 'package android.graphics; public class Rect { private final int w,h; public Rect(int w,int h){this.w=w;this.h=h;} public int width(){return w;} public int height(){return h;} }',
    'android/graphics/SurfaceTexture.java': 'package android.graphics; public class SurfaceTexture {}',
    'android/view/Surface.java': '''package android.view; import android.graphics.SurfaceTexture;
public class Surface { public static Surface lastConstructed; public int releases; public Surface(){lastConstructed=this;} public Surface(SurfaceTexture t){this();} public boolean isValid(){return releases==0;} public void release(){releases++;} }''',
    'android/view/SurfaceHolder.java': '''package android.view; import android.graphics.Rect;
public interface SurfaceHolder { Surface getSurface(); Rect getSurfaceFrame(); void addCallback(Callback c); void removeCallback(Callback c); interface Callback { void surfaceCreated(SurfaceHolder h); void surfaceChanged(SurfaceHolder h,int format,int w,int height); void surfaceDestroyed(SurfaceHolder h); } }''',
    'android/view/SurfaceView.java': 'package android.view; public class SurfaceView { private final SurfaceHolder h; public SurfaceView(SurfaceHolder h){this.h=h;} public SurfaceHolder getHolder(){return h;} }',
    'android/view/TextureView.java': '''package android.view; import android.graphics.SurfaceTexture;
public class TextureView { private final SurfaceTexture t; private SurfaceTextureListener listener; public TextureView(SurfaceTexture t){this.t=t;} public void setSurfaceTextureListener(SurfaceTextureListener l){listener=l;} public SurfaceTextureListener getSurfaceTextureListener(){return listener;} public boolean isAvailable(){return t!=null;} public SurfaceTexture getSurfaceTexture(){return t;} public int getWidth(){return 640;} public int getHeight(){return 360;} public interface SurfaceTextureListener { void onSurfaceTextureAvailable(SurfaceTexture t,int w,int h); void onSurfaceTextureSizeChanged(SurfaceTexture t,int w,int h); boolean onSurfaceTextureDestroyed(SurfaceTexture t); void onSurfaceTextureUpdated(SurfaceTexture t); } }''',
    'androidx/media3/common/util/Size.java': 'package androidx.media3.common.util; public class Size { public static final Size UNKNOWN=new Size(-1,-1); private final int w,h; public Size(int w,int h){this.w=w;this.h=h;} public int getWidth(){return w;} public int getHeight(){return h;} }',
}


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def fixed(path, oid):
    b = path.read_bytes()
    require(hashlib.sha1(b'blob %d\0' % len(b) + b).hexdigest() == oid, 'source identity ' + str(path))
    return b


def run(argv):
    return subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=30)


def suite(root, source, name):
    work = root / name
    work.mkdir()
    src = work / 'MpvSurfaceTarget.java'
    src.write_bytes(source)
    classes = work / 'classes'
    classes.mkdir()
    files = []
    for rel, body in STUBS.items():
        p = work / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(body, encoding='utf-8')
        files.append(p)
    result = run(['javac', '--release', '8', '-d', classes, src, HERE / 'SurfaceTargetContract.java', *files])
    require(result.returncode == 0, result.stdout)
    for case in POSITIVE + tuple(COUNTEREXAMPLES):
        result = run(['java', '-cp', classes, 'androidx.media3.mpvplayer.video.SurfaceTargetContract', case])
        if name == 'original' and case in COUNTEREXAMPLES:
            require(result.returncode != 0 and 'java.lang.AssertionError: ' + COUNTEREXAMPLES[case] in result.stdout,
                    'original counterexample not reproduced: ' + case + '\n' + result.stdout)
            print('PASS_SURFACE_TARGET_ORIGINAL_COUNTEREXAMPLE', case, COUNTEREXAMPLES[case])
        else:
            require(result.returncode == 0 and result.stdout.strip() == 'PASS_SURFACE_TARGET ' + case,
                    'unexpected result: ' + name + '/' + case + '\n' + result.stdout)
            print(name, result.stdout.strip())


def main():
    require(len(sys.argv) == 3, 'usage: local-contract.py original.java projected.java')
    original = fixed(Path(sys.argv[1]), BASE)
    projected = fixed(Path(sys.argv[2]), RESULT)
    with tempfile.TemporaryDirectory(prefix='mpv-surface-target-') as tmp:
        root = Path(tmp)
        suite(root, original, 'original')
        suite(root, projected, 'projected')
    print('PASS_MPV_SURFACE_TARGET_LOCAL original_positive=6 original_counterexamples=7 projected=13 NOT_ANDROID_OR_NATIVE')


if __name__ == '__main__':
    main()
