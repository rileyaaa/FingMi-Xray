#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Adopt the actual JNI attachment receipt and its fixed Java consumers."""
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import sys

DECODER = '756f2030ba0441b80446eaa1e9eb2793d840f50e'
DIR = 'migration/mpv-surface-attachment/'
JAVA = 'libraries/mpvplayer/src/main/java/'
MPV = 'androidx/media3/mpvplayer/'
OWNERS = {MPV+'nativebridge/MpvClient', MPV+'video/MpvNativeSurface', 'is/xyz/mpv/MPVLib'}
ADDED = set()
FILES = {
    'port.json': '574b7deed8d3d0cbd3fd9e69c3d83487514ca4ef',
    'NativeAttachmentContract.cpp': '75966c14908f42c32cf5326b6c2d1a9582f08f2a',
    'AttachmentContract.java': 'ee7e8660346d529161032f140e787f696dc8b484',
    'local-contract.py': 'f6a6cd8ab3b9364f10f0105a0787f43781a91617',
    'native-local.txt': '4e61850fef7a874425ec7283a87226d13981742b',
    'java-local.txt': 'efd3b63e7e84214b87b19cd5d5f6dd523b3ca29f',
}
EXPECTED = (
    ('native', 'app/src/main/jni/request.cpp', '56d0d1cef76b582f472e21557cfee8a3d600c60b', 'd122d317f7c27a217506746655b4ec1c3c64354e', 4),
    ('native', 'app/src/main/jni/request.h', '066273c02a44b71a18215b7cd47e00c120d60196', 'fc796d398d9e2ee766dffce27537a1b0c9011bc1', 1),
    ('native', 'app/src/main/jni/render.cpp', '9ddee412d1860da16902f615eecc31a02672acf9', '407de15d5ba069f31a3a6599415c3bd7b35910a5', 2),
    ('consumer', JAVA+MPV+'nativebridge/MpvClient.java', '683cdfd8c82802d477053b6c699eb25947b4be41', 'dcf62c2e1daa9efe8779f66cbe3069ca67c634c2', 6),
    ('consumer', JAVA+MPV+'video/MpvNativeSurface.java', 'd472d3dee23e6ecda28e9eeda525ea22127d9585', '190c5a585390214a8ad6bb4d2f76848ce8856d50', 1),
    ('consumer', JAVA+'is/xyz/mpv/MPVLib.java', 'a560850dbb75aeda03941482d07defc184f91e5e', '13eb61d3d3a27fc7807bc019f8c222a7873c8c6c', 1),
)


def require(ok, why):
    if not ok:
        raise RuntimeError('MPV surface attachment: ' + why)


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
    plan = json.loads(data['port.json'])
    require(plan['schema'] == 1 and plan['native'] == {
        'repository': 'FongMi/mpv-android', 'commit': '1bf892e3271e73d8649f2d209027f1fb17515d15',
        'license': '81d2ff31ab3e434d6f67fa5ac1e15e345f175db6'}
        and plan['media'] == {'repository':'FongMi/media','commit':'3c2cbe8ac742c2fe15eff52f03eeb3b1b648848d'},
        'source plan drift')
    rows = plan['rows']
    require(tuple((r['root'],r['path'],r['base'],r['result'],len(r['edits'])) for r in rows) == EXPECTED,
            'projection inventory drift')
    fixed(src / 'migration/adopt-mpv-decoder.py', DECODER)
    return rows


def plan_changes(src, root, kind):
    root = root.resolve(strict=True)
    require(kind in ('native', 'consumer'), 'projection kind')
    rows = preflight(src)
    changes = {}
    for row in rows:
        if row['root'] != kind:
            continue
        target = root / row['path']
        require(target.is_relative_to(root) and target not in changes, 'projection path')
        raw = fixed(target, row['base'])
        for old, new in row['edits']:
            old, new = old.encode('utf-8'), new.encode('utf-8')
            require(old and raw.count(old) == 1, 'projection anchor drift ' + row['path'])
            raw = raw.replace(old, new, 1)
        require(blob(raw) == row['result'], 'projection result drift ' + row['path'])
        changes[target] = raw
    require(len(changes) == 3, 'source count')
    return changes


def apply_native(src, root):
    changes = plan_changes(src, root, 'native')
    for path, data in changes.items():
        path.write_bytes(data)
        fixed(path, blob(data))
    print('MPV_SURFACE_ATTACHMENT_NATIVE_PROJECTED', ' '.join(blob(b) for b in changes.values()), flush=True)
    return changes


def verify_markers(output, kind):
    marker, prefix, count = (
        ('PASS_MPV_VIDEO_ATTACHMENT_NATIVE_FIXTURE cases=7', 'PASS_NATIVE_ATTACHMENT_NEGATIVE ', 2)
        if kind == 'native' else
        ('PASS_MPV_VIDEO_ATTACHMENT_JAVA_FIXTURE checks=34', 'PASS_JAVA_ATTACHMENT_NEGATIVE ', 3))
    require(output.splitlines().count(marker) == 1
            and sum(line.startswith(prefix) for line in output.splitlines()) == count,
            'local contract markers ' + kind)


def adopt(src, root, work, aars, env, deadline, producer, position, prior):
    sha = position['sha']
    require(prior['shas'] == {n: sha(p) for n, p in aars.items()},
            'same-run MPV surface target AAR drift')
    decoder = runpy.run_path(str(src / 'migration/adopt-mpv-decoder.py'))
    font = position['font_helper'](src)
    ops = font['helper'](src, font['OPS'], font['OPS_BLOB'])
    aar = aars['lib-mpvplayer']
    before = ops['archive'](aar)
    require({owner+'.class' for owner in OWNERS} <= set(before[1][0]), 'class baseline')
    others = {n: sha(p) for n, p in aars.items() if n != 'lib-mpvplayer'}
    scratch = work / 'mpv-surface-attachment-evidence'
    scratch.mkdir()
    proof = decoder['proof_for_mpv'](src, scratch)
    proof['intermediate_family'](root, aar, before[1][0], OWNERS, 'mpv-surface-attachment-before')
    original = scratch / 'original'
    original.mkdir()
    changes = plan_changes(src, root, 'consumer')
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
    step('mpv-surface-attachment-local-contract',
         [sys.executable, src / (DIR+'local-contract.py'), 'java', root / JAVA],
         scratch, clean, work / 'logs', deadline, 180)
    verify_markers((work / 'logs/mpv-surface-attachment-local-contract.log').read_text(encoding='utf-8'), 'java')
    script, capture = proof['capture_script'](root, scratch, modules=('lib-mpvplayer',))
    command = font['command'](env)
    if '--offline' not in command:
        command.append('--offline')
    step('mpv-surface-attachment-real-aar-assemble', command + ['--no-build-cache', '--init-script', script,
        ':lib-mpvplayer:assembleRelease'], root, env, work / 'logs', deadline, 600)
    after = ops['archive'](aar)
    config = proof['load_capture'](capture, 'lib-mpvplayer', root, Path(env['ANDROID_HOME']))
    require(all(str(p) in config['sources'] for p in new_sources), 'actual Javac inputs')

    def family(jar):
        classes = proof['class_bytes'](jar)
        return {n: classes[n] for n in proof['family'](classes, OWNERS)}

    replay_old = proof['source_replay']('mpv-surface-attachment-original', config, old_sources, before[0],
        OWNERS, scratch, env, step, work / 'logs', deadline, root, 'lib-mpvplayer')
    replay_new = proof['source_replay']('mpv-surface-attachment-projected', config, new_sources, before[0],
        OWNERS, scratch, env, step, work / 'logs', deadline, root, 'lib-mpvplayer')
    require(replay_old == family(before[0]) and replay_new == family(after[0]),
            'independent exact family bytes')
    require(set(replay_new) == set(replay_old) | ADDED and ADDED.isdisjoint(replay_old),
            'class inventory')
    changed = {n for n in replay_old if replay_old[n] != replay_new[n]}
    require({owner+'.class' for owner in OWNERS} <= changed, 'projected production class unchanged')
    ops['delta'](before[1], after[1], ADDED, changed)
    proof['intermediate_family'](root, aar, after[1][0], OWNERS, 'mpv-surface-attachment-after')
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
    shas = {n: sha(p) for n, p in aars.items()}
    print('PASS_MPV_SURFACE_ATTACHMENT_REAL_AAR_EXACT_JAVAC', json.dumps(sorted(changed)),
          '34 3 NOT_LIBMPV_OR_DEVICE_RUNTIME', flush=True)
    return {'shas': shas, 'added': ADDED}
