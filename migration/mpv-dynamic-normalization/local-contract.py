#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Offline source contract; accepts only the two exact fixed Media3 source blobs.
System FFmpeg is a deliberately separate, optional non-Android comparison.
"""
import argparse
import array
import hashlib
import math
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
BASE = '96c7f38d8dfd9bec27de5fc8c905af08d11dc806'
RESULT = '60f582a16618926b85e50ac2b43180738ca8195f'
COMMAND = '228fdcb08af60928837f861616bb9aad4b29fe53'

def blob(data):
    return hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()

def require(ok, message):
    if not ok:
        raise RuntimeError(message)

def fixed(path, sha):
    data = path.read_bytes()
    require(blob(data) == sha, 'source drift: ' + str(path))
    return data

def run(args):
    return subprocess.run(args, capture_output=True, check=True, text=True).stdout

STUBS = {
    'androidx/annotation/Nullable.java': 'package androidx.annotation; public @interface Nullable {}',
    'com/google/errorprone/annotations/CanIgnoreReturnValue.java': 'package com.google.errorprone.annotations; public @interface CanIgnoreReturnValue {}',
    'androidx/media3/common/util/Util.java': 'package androidx.media3.common.util; public final class Util { public static String formatInvariant(String f,Object... a){return String.format(java.util.Locale.ROOT,f,a);} }',
    'com/google/common/base/Preconditions.java': 'package com.google.common.base; public final class Preconditions { public static void checkArgument(boolean x){if(!x)throw new IllegalArgumentException();} public static void checkState(boolean x){if(!x)throw new IllegalStateException();} public static <T> T checkNotNull(T x){return java.util.Objects.requireNonNull(x);} }',
    'com/google/common/collect/ImmutableList.java': '''package com.google.common.collect;
import java.util.*;
public final class ImmutableList<T> extends AbstractList<T> {
 private final List<T> items;
 private ImmutableList(Collection<? extends T> x){items=Collections.unmodifiableList(new ArrayList<>(x));}
 public static <T> ImmutableList<T> of(){return new ImmutableList<>(Collections.emptyList());}
 public static <T> ImmutableList<T> copyOf(Collection<? extends T> x){return new ImmutableList<>(x);}
 public T get(int i){return items.get(i);} public int size(){return items.size();}
}''',
}

def java_contract(source, command):
    raw = fixed(source, BASE)
    method = fixed(HERE / 'method.txt', '6a079619fe69408a55e296aed04e39a83f3d87a1')
    contract = fixed(HERE / 'Contract.java', '005d0f80d8cf470f94607ef6478a44c3cd702b81')
    require(raw.endswith(b'  }\n}\n'), 'source anchor')
    projected = raw[:-6] + b'\n' + method + raw[-6:]
    require(blob(projected) == RESULT, 'projection drift')
    with tempfile.TemporaryDirectory(prefix='mpv-dynamic-') as tmp:
        root = Path(tmp)
        stubs = []
        for name, code in STUBS.items():
            p = root / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(code + '\n', encoding='utf-8')
            stubs.append(p)
        builder = root / 'MpvAudioFilter.java'
        cmd = root / 'MpvAudioFilterCommand.java'
        test = root / 'Contract.java'
        cmd.write_bytes(fixed(command, COMMAND))
        test.write_bytes(contract)
        old, new = root / 'old', root / 'new'
        for data, output in ((raw, old), (projected, new)):
            builder.write_bytes(data)
            run(['javac', '--release', '8', '-encoding', 'UTF-8', '-d', output, builder, cmd, *stubs])
        def classes(folder):
            return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob('*.class')}
        a, b = classes(old), classes(new)
        require(a.keys() == b.keys(), 'class inventory drift')
        require({n for n in a if a[n] != b[n]} == {'androidx/media3/mpvplayer/audio/MpvAudioFilter$Builder.class'}, 'class delta')
        negative = subprocess.run(['javac', '--release', '8', '-classpath', old, '-d', root / 'negative', test], capture_output=True, text=True)
        require(negative.returncode != 0 and 'addDynamicNormalization' in negative.stderr, 'old source must reject consumer')
        run(['javac', '--release', '8', '-classpath', new, '-d', new, test])
        lines = run(['java', '-cp', new, 'Contract']).splitlines()
        require(lines == ['PASS_DYNAMIC_NORMALIZATION_CONTRACT 27', 'dynaudnorm@loudness=targetrms=0.125:maxgain=4.0'], 'contract result')
        print(lines[0])
        print('PASS_EXACT_SOURCE_LOCAL_CLASS_DELTA_AND_OLD_COMPILE_NEGATIVE; TEST_STUBS_ONLY')
        return lines[1]

def ffmpeg_contract(graph):
    def pcm(filter):
        p = subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-f', 'lavfi', '-i', 'aevalsrc=0.01*sin(2*PI*440*t):s=8000:d=40', '-af', filter, '-f', 'f32le', '-acodec', 'pcm_f32le', '-'], capture_output=True, check=True)
        a = array.array('f', p.stdout)
        import sys
        if sys.byteorder != 'little':
            a.byteswap()
        require(len(a) == 320000, 'PCM length')
        return math.sqrt(sum(x*x for x in a[120000:200000])/80000)
    base, gain, limited = pcm('anull'), pcm(graph), pcm(graph.replace('maxgain=4.0', 'maxgain=2.0'))
    require(base < limited < gain < base*4.01, 'RMS gain limits')
    for bad in (graph.replace('targetrms=0.125', 'targetrms=1.1'), graph.replace('maxgain=4.0', 'maxgain=0.5')):
        p = subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'anullsrc=d=1', '-af', bad, '-f', 'null', '-'], capture_output=True)
        require(p.returncode != 0, 'FFmpeg accepted out-of-range value')
    print(run(['ffmpeg', '-version']).splitlines()[0])
    print('SYSTEM_FFMPEG_RMS', base, gain, limited)
    print('PASS_SYSTEM_FFMPEG_3_POSITIVE_2_NEGATIVE; NOT_FIXED_ANDROID_PRODUCER')

if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('builder', type=Path)
    p.add_argument('command', type=Path)
    p.add_argument('--system-ffmpeg', action='store_true')
    args = p.parse_args()
    graph = java_contract(args.builder, args.command)
    if args.system_ffmpeg:
        ffmpeg_contract(graph)
