#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Adopt the owned native frame submission contract and exact Java consumers."""
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import sys

DECODER = '756f2030ba0441b80446eaa1e9eb2793d840f50e'
DIR = 'migration/mpv-owned-frame/'
JAVA = 'libraries/mpvplayer/src/main/java/'
MPV = 'androidx/media3/mpvplayer/'
OWNERS = {MPV+'nativebridge/MpvClient', MPV+'nativebridge/MpvEventAdapter',
          MPV+'video/MpvNativeSurface', MPV+'video/MpvSurfaceController', 'is/xyz/mpv/MPVLib'}
ADDED = {MPV+'nativebridge/MpvClient$VideoFrameRequest.class'}
FILES = {
    'core-port.json': 'ee57f00d0d579b0b54942cb0741062fc594202b8',
    'local-rows.json': 'e28ef163f913452ee6b8dfb3b95ae520904628e9',
    'java-extra-rows.json': '34186f723eea6d3715cd743ec6be158e5d4a7d59',
    'FrameCoreContract.c': '55a71967008952713b0b71086d92960baea08b77',
    'FrameQueueContract.cpp': '3f869520e41c3faeabbabe8ce6d05c3ada8a4846',
    'FrameOwnerContract.java': '1fc348036ebbf46adf131efa8976d6fb3d74baab',
    'FrameSurfaceContract.java': '76a1c55d51695b538db6ca804755acdf333d9be1',
    'local-contract.py': '6ac97312aed410a96b1094949e8eafa974eff62b',
    'local-contract.txt': '116bfa6a17d167a0a24a3030bdc0397636bf361b',
}
EXPECTED = (
    ('core', 'player/command.c', '7574bb1d3ab846940caee80f768d47027299ca84', '14d2391efd0036c435d29f66080b40acf0ad2b9b', 9),
    ('core', 'video/out/android_common.c', '6276cdb2c680aed3f9b20c3949b2bfd6adc51809', '250e95417870ca2bd59087f243be73c506b0fca7', 6),
    ('core', 'video/out/vo_mediacodec_embed.c', 'a7d800aac0d7a3765a5d9fa4aac30f9e6bf19478', 'cf9f087976bdc4da918b15bfd2979e32824b4120', 1),
    ('native', 'app/src/main/jni/request.cpp', 'd122d317f7c27a217506746655b4ec1c3c64354e', '8771cbbf9533f815a459b3b6fab02f1e8ac34217', 7),
    ('native', 'app/src/main/jni/request.h', 'fc796d398d9e2ee766dffce27537a1b0c9011bc1', '5ac5b0711b2f8c3261795bf1812756cf4380cf34', 1),
    ('native', 'app/src/main/jni/render.cpp', '407de15d5ba069f31a3a6599415c3bd7b35910a5', 'f5f83bc5eddd94bc4e5e4a5e04af51e6b95030cd', 2),
    ('java', MPV+'nativebridge/MpvClient.java', 'dcf62c2e1daa9efe8779f66cbe3069ca67c634c2', '90f6af9a99a6190ec2d2751e1b6b4647b9b8c680', 12),
    ('java', MPV+'video/MpvNativeSurface.java', '190c5a585390214a8ad6bb4d2f76848ce8856d50', 'b948788914a9153a25899a4298929badd3ae0382', 5),
    ('java', MPV+'nativebridge/MpvEventAdapter.java', 'ef1cb28fd4ad9ba9762e8c125fab9fe79cb6d2ae', 'c5224f3da08c46fa67a53d7f358f272b9db67d7e', 2),
    ('java', MPV+'video/MpvSurfaceController.java', '48e3f19910970601e5eaec9c80205798dee12335', 'ab048cc8c0c8752cbd0238336972f63f3865c627', 4),
    ('java', 'is/xyz/mpv/MPVLib.java', '13eb61d3d3a27fc7807bc019f8c222a7873c8c6c', '99fb660c38b64c1c66407ac5874f99e70a711de8', 2),
)


def require(ok, why):
    if not ok:
        raise RuntimeError('MPV owned frame: ' + why)


def blob(raw):
    return hashlib.sha1(b'blob %d\0' % len(raw) + raw).hexdigest()


def fixed(path, oid):
    require(path.is_file() and path.resolve() == path and not path.is_symlink(),
            'invalid source path ' + str(path))
    raw = path.read_bytes()
    require(blob(raw) == oid, 'blob drift ' + str(path))
    return raw


def preflight(src):
    data = {name: fixed(src / (DIR+name), oid) for name, oid in FILES.items()}
    plan = json.loads(data['core-port.json'])
    require(plan['schema'] == 1 and plan['repository'] == 'FongMi/mpv' and
            plan['commit'] == 'f964d1495355d5c6626df3de1d3eeb90ddee2aba', 'source plan drift')
    rows = [dict(row, root='core') for row in plan['rows']]
    rows += json.loads(data['local-rows.json']) + json.loads(data['java-extra-rows.json'])
    fixed(src / 'migration/mpv-surface-attachment/local-contract.py',
          'f6a6cd8ab3b9364f10f0105a0787f43781a91617')
    require(tuple((r['root'],r['path'],r['base'],r['result'],len(r['edits'])) for r in rows) == EXPECTED,
            'projection inventory drift')
    fixed(src / 'migration/adopt-mpv-decoder.py', DECODER)
    return rows


def plan_changes(src, root, kind):
    root = root.resolve(strict=True)
    require(kind in ('core', 'native', 'java'), 'projection kind')
    rows = preflight(src)
    changes = {}
    for row in rows:
        if row['root'] != kind:
            continue
        target = root / (JAVA if kind == 'java' else '') / row['path']
        require(target.is_relative_to(root) and target not in changes, 'projection path')
        raw = fixed(target, row['base'])
        for old, new in row['edits']:
            old, new = old.encode('utf-8'), new.encode('utf-8')
            require(old and raw.count(old) == 1, 'projection anchor drift ' + row['path'])
            raw = raw.replace(old, new, 1)
        require(blob(raw) == row['result'], 'projection result drift ' + row['path'])
        changes[target] = raw
    require(len(changes) == (5 if kind == 'java' else 3), 'source count')
    return changes


def apply(src, root, kind):
    require(kind in ('core', 'native'), 'producer projection kind')
    changes = plan_changes(src, root, kind)
    for path, data in changes.items():
        path.write_bytes(data)
        fixed(path, blob(data))
    print('MPV_OWNED_FRAME_PROJECTED', kind, ' '.join(blob(b) for b in changes.values()), flush=True)
    return changes


def verify_markers(output, kind):
    markers, prefix, labels = {
        'core': (('PASS_OWNED_FRAME_CORE checks=42',), 'PASS_OWNED_FRAME_CORE_NEGATIVE ',
                 {'wrong-entry', 'retained-direct', 'stale-draw'}),
        'native': (('PASS_OWNED_FRAME_QUEUE checks=28',), 'PASS_OWNED_FRAME_QUEUE_NEGATIVE ',
                   {'attachment-id', 'same-wid-aba'}),
        'java': (('PASS_OWNED_FRAME_JAVA checks=43', 'PASS_OWNED_FRAME_SURFACE actual_consumer_checks=7'),
                 'PASS_OWNED_FRAME_JAVA_NEGATIVE ', {'optimistic', 'no-ack', 'no-retire'}),
    }[kind]
    lines = output.splitlines()
    negatives = [line[len(prefix):].split()[0] for line in lines if line.startswith(prefix)]
    require(all(lines.count(marker) == 1 for marker in markers) and
            len(negatives) == len(labels) and set(negatives) == labels,
            'local contract markers ' + kind)


def adopt(src, root, work, aars, env, deadline, producer, position, prior):
    sha = position['sha']
    require(prior['shas'] == {n: sha(p) for n, p in aars.items()},
            'same-run MPV surface attachment AAR drift')
    decoder = runpy.run_path(str(src / 'migration/adopt-mpv-decoder.py'))
    font = position['font_helper'](src)
    ops = font['helper'](src, font['OPS'], font['OPS_BLOB'])
    aar = aars['lib-mpvplayer']
    before = ops['archive'](aar)
    require({owner+'.class' for owner in OWNERS} <= set(before[1][0]), 'class baseline')
    others = {n: sha(p) for n, p in aars.items() if n != 'lib-mpvplayer'}
    scratch = work / 'mpv-owned-frame-evidence'
    scratch.mkdir()
    proof = decoder['proof_for_mpv'](src, scratch)
    proof['intermediate_family'](root, aar, before[1][0], OWNERS, 'mpv-owned-frame-before')
    original = scratch / 'original'
    original.mkdir()
    changes = plan_changes(src, root, 'java')
    old_sources, new_sources = [], []
    for target, data in changes.items():
        saved = original / target.name
        require(not saved.exists(), 'source name collision')
        saved.write_bytes(target.read_bytes())
        old_sources.append(saved)
        new_sources.append(target)
        target.write_bytes(data)
    step = producer['run_step']
    clean = dict(env, LC_ALL='C.UTF-8')
    for key in ('JAVA_TOOL_OPTIONS', '_JAVA_OPTIONS', 'JDK_JAVA_OPTIONS', 'CLASSPATH'):
        clean.pop(key, None)
    clean['PATH'] = str(Path(env['JAVA_HOME']) / 'bin') + os.pathsep + clean['PATH']
    step('mpv-owned-frame-local-contract',
         [sys.executable, src / (DIR+'local-contract.py'), 'java', root / JAVA],
         scratch, clean, work / 'logs', deadline, 180)
    verify_markers((work / 'logs/mpv-owned-frame-local-contract.log').read_text(encoding='utf-8'), 'java')
    script, capture = proof['capture_script'](root, scratch, modules=('lib-mpvplayer',))
    command = font['command'](env)
    if '--offline' not in command:
        command.append('--offline')
    step('mpv-owned-frame-real-aar-assemble', command + ['--no-build-cache', '--init-script', script,
        ':lib-mpvplayer:assembleRelease'], root, env, work / 'logs', deadline, 600)
    after = ops['archive'](aar)
    config = proof['load_capture'](capture, 'lib-mpvplayer', root, Path(env['ANDROID_HOME']))
    require(all(str(p) in config['sources'] for p in new_sources), 'actual Javac inputs')

    def family(jar):
        classes = proof['class_bytes'](jar)
        return {n: classes[n] for n in proof['family'](classes, OWNERS)}

    replay_old = proof['source_replay']('mpv-owned-frame-original', config, old_sources, before[0],
        OWNERS, scratch, env, step, work / 'logs', deadline, root, 'lib-mpvplayer')
    replay_new = proof['source_replay']('mpv-owned-frame-projected', config, new_sources, before[0],
        OWNERS, scratch, env, step, work / 'logs', deadline, root, 'lib-mpvplayer')
    require(replay_old == family(before[0]) and replay_new == family(after[0]),
            'independent exact family bytes')
    require(set(replay_new) == set(replay_old) | ADDED and ADDED.isdisjoint(replay_old),
            'class inventory')
    changed = {n for n in replay_old if replay_old[n] != replay_new[n]}
    require({owner+'.class' for owner in OWNERS} <= changed, 'projected production class unchanged')
    ops['delta'](before[1], after[1], ADDED, changed)
    proof['intermediate_family'](root, aar, after[1][0], OWNERS, 'mpv-owned-frame-after')
    require(others == {n: sha(p) for n, p in aars.items() if n != 'lib-mpvplayer'},
            'other AAR drift')
    require(all(target.read_bytes() == data for target, data in changes.items()),
            'source drift during assembly')
    jar = scratch / 'actual-mpv-classes.jar'
    jar.write_bytes(after[0])
    api = producer['output']([Path(env['JAVA_HOME']) / 'bin/javap', '-classpath', jar, '-p', '-s',
                              'is.xyz.mpv.MPVLib'], scratch, clean)
    require(re.search(r'\benqueueVideoSurface\([^;\n]*\);\s*descriptor: \(JLandroid/view/Surface;Z\)I', api),
            'actual attachment JNI Java descriptor absent')
    require(re.search(r'\benqueueVideoFrame\([^;\n]*\);\s*descriptor: \(JJJJJII\)I', api),
            'actual owned frame JNI Java descriptor absent')
    shas = {n: sha(p) for n, p in aars.items()}
    print('PASS_MPV_OWNED_FRAME_REAL_AAR_EXACT_JAVAC', json.dumps(sorted(changed)),
          '43 7 3 NOT_LIBMPV_OR_DEVICE_RUNTIME', flush=True)
    return {'shas': shas, 'added': ADDED}
