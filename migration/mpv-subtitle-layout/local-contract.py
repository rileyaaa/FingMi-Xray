#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Fixed-source layout contract. No network or Android/native execution."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent


def require(ok, why):
    if not ok:
        raise RuntimeError(why)


def blob(raw):
    return hashlib.sha1(b'blob %d\0' % len(raw) + raw).hexdigest()


def project(raw, row):
    require(blob(raw) == row['base'], 'base drift ' + row['path'])
    for old, new in row['edits']:
        old, new = old.encode(), new.encode()
        require(old and raw.count(old) == 1, 'anchor drift ' + row['path'])
        raw = raw.replace(old, new, 1)
    require(blob(raw) == row['result'], 'result drift ' + row['path'])
    return raw


ANDROID = {
    'android/content/Context.java': 'package android.content; public class Context { public static final String CAPTIONING_SERVICE="captioning"; public Object getSystemService(String n){return null;} }',
    'android/graphics/Color.java': 'package android.graphics; public class Color { public static final int WHITE=0xffffffff,BLACK=0xff000000; public static int alpha(int c){return c>>>24;} public static int red(int c){return (c>>>16)&255;} public static int green(int c){return (c>>>8)&255;} public static int blue(int c){return c&255;} }',
    'android/view/accessibility/CaptioningManager.java': 'package android.view.accessibility; public class CaptioningManager { public CaptionStyle getUserStyle(){return null;} public static class CaptionStyle { public static final int EDGE_TYPE_NONE=0,EDGE_TYPE_OUTLINE=1,EDGE_TYPE_DROP_SHADOW=2; public int foregroundColor,backgroundColor,edgeType,edgeColor; public boolean hasForegroundColor(){return false;} public boolean hasBackgroundColor(){return false;} public boolean hasEdgeType(){return false;} public boolean hasEdgeColor(){return false;} } }',
}
LOCAL = {
    'androidx/annotation/Nullable.java': 'package androidx.annotation; public @interface Nullable {}',
    'androidx/annotation/RestrictTo.java': 'package androidx.annotation; public @interface RestrictTo { Scope value(); enum Scope { LIBRARY_GROUP } }',
    'com/google/errorprone/annotations/CanIgnoreReturnValue.java': 'package com.google.errorprone.annotations; public @interface CanIgnoreReturnValue {}',
    'com/google/common/base/Preconditions.java': 'package com.google.common.base; public class Preconditions { public static void checkArgument(boolean b){if(!b)throw new IllegalArgumentException();} public static void checkState(boolean b){if(!b)throw new IllegalStateException();} }',
    'androidx/media3/common/util/Util.java': 'package androidx.media3.common.util; public class Util { public static String formatInvariant(String f,Object... a){return String.format(java.util.Locale.ROOT,f,a);} }',
    'androidx/media3/mpvplayer/nativebridge/MpvConstants.java': 'package androidx.media3.mpvplayer.nativebridge; public class MpvConstants { public static final String VALUE_AUTO="auto",VALUE_NO="no",VALUE_YES="yes"; }',
    'androidx/media3/mpvplayer/MpvPlayerConfig.java': '''package androidx.media3.mpvplayer;
import java.util.*;
import java.util.function.BiConsumer;
public final class MpvPlayerConfig {
  private final Builder b;
  MpvPlayerConfig(Builder b){this.b=b;}
  public void applySubtitle(BiConsumer<String,String> s,BiConsumer<String,Double> d){
    for(Map.Entry<String,String> e:b.strings)s.accept(e.getKey(),e.getValue());
    for(Map.Entry<String,Double> e:b.doubles)d.accept(e.getKey(),e.getValue());
  }
  public static class Builder {
    final List<Map.Entry<String,String>> strings=new ArrayList<>();
    final List<Map.Entry<String,Double>> doubles=new ArrayList<>();
    public Builder addSubtitleStringOption(String k,String v){strings.add(new AbstractMap.SimpleImmutableEntry<>(k,v));return this;}
    public Builder addSubtitleDoubleOption(String k,double v){doubles.add(new AbstractMap.SimpleImmutableEntry<>(k,v));return this;}
    public MpvPlayerConfig build(){return new MpvPlayerConfig(this);}
  }
}''',
}


def write_stubs(root, inputs):
    result = []
    for name, source in inputs.items():
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(source + '\n', encoding='utf-8')
        result.append(target)
    return result


def cmd(args):
    return subprocess.run([str(x) for x in args], capture_output=True, text=True, timeout=60)


def compile_sources(root, files, stub, cp=None):
    root.mkdir()
    args = ['javac', '--release', '8', '-encoding', 'UTF-8', '-Xlint:all,-options', '-Werror', '-proc:none', '-sourcepath', '', '-d', root]
    if cp:
        args += ['-classpath', cp]
    p = cmd([*args, *stub, *files])
    require(p.returncode == 0, p.stderr)


def run_contract(classes, cp=None):
    return cmd(['java', '-cp', str(classes) + (os.pathsep + cp if cp else ''),
                'androidx.media3.mpvplayer.options.LayoutContract'])


def actual_aar(cp):
    # Real AAR classes, real writer/config. Only Android API shims are supplied
    # to make this option-projection test runnable in a plain JVM.
    with tempfile.TemporaryDirectory(prefix='subtitle-layout-aar-') as tmp:
        root = Path(tmp)
        stubs = write_stubs(root / 'stubs', ANDROID)
        compile_sources(root / 'classes', [HERE / 'LayoutContract.java'], stubs, cp)
        p = run_contract(root / 'classes', cp)
        require(p.returncode == 0 and p.stdout.startswith('PASS_MPV_SUBTITLE_LAYOUT_CONTRACT '), p.stderr + p.stdout)
        print(p.stdout.strip())
        print('PASS_ACTUAL_AAR_CONFIG_WRITER_WITH_ANDROID_TEST_SHIMS')


def source_contract(args):
    rows = json.loads((HERE / 'rows.json').read_bytes())
    require(len(rows) == len(args) == 2, 'source count')
    original = [Path(p).read_bytes() for p in args]
    projected = [project(raw, row) for raw, row in zip(original, rows)]
    with tempfile.TemporaryDirectory(prefix='subtitle-layout-') as tmp:
        root = Path(tmp)
        stubs = write_stubs(root / 'stubs', {**ANDROID, **LOCAL})
        names = [Path(r['path']).name for r in rows]
        files = [root / n for n in names]
        for path, data in zip(files, original):
            path.write_bytes(data)
        compile_sources(root / 'old', files, stubs)
        negative = cmd(['javac', '--release', '8', '-proc:none', '-classpath', root/'old', '-d', root/'negative', HERE/'LayoutContract.java'])
        require(negative.returncode != 0 and 'setVerticalOffset' in negative.stderr, 'old consumer accepted')
        for path, data in zip(files, projected):
            path.write_bytes(data)
        compile_sources(root / 'new', [*files, HERE/'LayoutContract.java'], stubs)
        p = run_contract(root / 'new')
        require(p.returncode == 0 and p.stdout.startswith('PASS_MPV_SUBTITLE_LAYOUT_CONTRACT '), p.stderr + p.stdout)
        print(p.stdout.strip())
        print('PASS_FIXED_OLD_SOURCE_COMPILE_NEGATIVE')
        mutants = [
            (1, 'if (legacy) {', 'if (true) {', 'old unset defaults'),
            (1, '"sub-offset-y", options.getVerticalOffset()', '"sub-offset-y", -options.getVerticalOffset()', 'sub-offset-y'),
            (1, '"secondary-sub-offset-y", options.getSecondaryVerticalOffset()', '"secondary-sub-offset-y", options.getVerticalOffset()', 'secondary-sub-offset-y'),
            (1, '"image-subs-brightness", options.getBitmapSubtitleBrightness()', '"image-subs-brightness", 1.0', 'image-subs-brightness'),
            (1, 'addStyleOptions(builder, options);\n    }\n    if (options.isPositionSet())', 'addCustomStyleOptions(builder, options);\n    }\n    if (options.isPositionSet())', 'sub-ass-override'),
            (1, 'options.isSecondaryPositionSet() || (legacy && track != SECONDARY_TRACK_OFF)', 'options.isSecondaryPositionSet() || legacy', 'secondary-sub-pos'),
            (0, 'Double.isFinite(value) && value >= 0.5 && value <= 2.0', 'Double.isFinite(value)', 'brightness invalid'),
        ]
        for i, (index, old, new, marker) in enumerate(mutants):
            source = projected[index].decode()
            require(source.count(old) == 1, 'mutant anchor drift')
            files[index].write_text(source.replace(old, new, 1), encoding='utf-8')
            out = root / ('mutant-' + str(i))
            compile_sources(out, [*files, HERE/'LayoutContract.java'], stubs)
            p = run_contract(out)
            require(p.returncode == 1 and 'AssertionError' in p.stderr and marker in p.stderr, 'wrong negative ' + str(i) + ': ' + p.stderr)
            files[index].write_bytes(projected[index])
        print('PASS_MPV_SUBTITLE_LAYOUT_MUTANTS 7')


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--actual-aar':
        actual_aar(sys.argv[2])
    else:
        source_contract(sys.argv[1:])
