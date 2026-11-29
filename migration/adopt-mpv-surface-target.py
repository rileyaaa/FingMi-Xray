#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Exact production Surface registration ownership projection and AAR gate."""
import hashlib
import json
import os
from pathlib import Path
import runpy
import sys

DECODER = '756f2030ba0441b80446eaa1e9eb2793d840f50e'
OWNER = 'androidx/media3/mpvplayer/video/MpvSurfaceTarget'
OWNERS = {OWNER}
ADDED = {OWNER + '$HolderCallbacks.class', OWNER + '$TextureCallbacks.class'}
PATH = 'libraries/mpvplayer/src/main/java/' + OWNER + '.java'
BASE = 'fb9ecb0dbdec9c01bb3fd005e486fb2fec6f2578'
RESULT = '50fcd7ec28cc06f2c6daba0a313e97c32ae67601'
MARKER = 'PASS_MPV_SURFACE_TARGET_LOCAL original_positive=6 original_counterexamples=7 projected=13 NOT_ANDROID_OR_NATIVE'


def require(ok, why):
    if not ok:
        raise RuntimeError('MPV surface target: ' + why)


def blob(raw):
    return hashlib.sha1(b'blob %d\0' % len(raw) + raw).hexdigest()


def fixed(path, oid):
    require(path.is_file() and path.resolve() == path, 'invalid path ' + str(path))
    raw = path.read_bytes()
    require(blob(raw) == oid, 'blob drift ' + str(path))
    return raw


def preflight(src):
    fixtures = src / 'migration/mpv-surface-target'
    row = json.loads(fixed(fixtures / 'port.json', '25e84282a7a5ac7a4bd3ebe869d4ca38c3203b57'))
    require(set(row) == {'path', 'base', 'result', 'edits'} and
            row['path'] == PATH and row['base'] == BASE and row['result'] == RESULT and
            len(row['edits']) == 6, 'projection schema')
    fixed(fixtures / 'local-contract.py', '05bb50bdfd6bdb9a06db06f64cb00eb96fb21b69')
    fixed(fixtures / 'SurfaceTargetContract.java', '8d818a41c57b5c26eeca404ab5615464d2345f2f')
    fixed(fixtures / 'local-contract.txt', '6dd87efd2c50e414b7f52b7916aca8090bdba649')
    fixed(src / 'migration/adopt-mpv-decoder.py', DECODER)
    return row


def project(raw, row):
    require(blob(raw) == BASE, 'production input drift')
    for old, new in row['edits']:
        old, new = old.encode('utf-8'), new.encode('utf-8')
        require(old and raw.count(old) == 1, 'projection anchor drift')
        raw = raw.replace(old, new, 1)
    require(blob(raw) == RESULT, 'production result drift')
    return raw


def adopt(src, root, work, aars, env, deadline, producer, position, prior):
    row = preflight(src)
    sha = position['sha']
    require(prior['shas'] == {n: sha(p) for n, p in aars.items()},
            'same-run MPV GPU output AAR drift')
    decoder = runpy.run_path(str(src / 'migration/adopt-mpv-decoder.py'))
    font = position['font_helper'](src)
    ops = font['helper'](src, font['OPS'], font['OPS_BLOB'])
    aar = aars['lib-mpvplayer']
    before = ops['archive'](aar)
    require(ADDED.isdisjoint(before[1][0]) and OWNER + '.class' in before[1][0],
            'class baseline')
    others = {n: sha(p) for n, p in aars.items() if n != 'lib-mpvplayer'}
    scratch = work / 'mpv-surface-target-evidence'
    scratch.mkdir()
    proof = decoder['proof_for_mpv'](src, scratch)
    proof['intermediate_family'](root, aar, before[1][0], OWNERS, 'mpv-surface-target-before')
    original = scratch / 'original'
    original.mkdir()
    target = root / PATH
    saved = original / target.name
    raw = fixed(target, BASE)
    saved.write_bytes(raw)
    data = project(raw, row)
    target.write_bytes(data)
    old_sources, new_sources = [saved], [target]
    step = producer['run_step']
    fixtures = src / 'migration/mpv-surface-target'
    clean = dict(env, LC_ALL='C.UTF-8')
    for key in ('JAVA_TOOL_OPTIONS', '_JAVA_OPTIONS', 'JDK_JAVA_OPTIONS', 'CLASSPATH'):
        clean.pop(key, None)
    clean['PATH'] = str(Path(env['JAVA_HOME']) / 'bin') + os.pathsep + clean['PATH']
    step('mpv-surface-target-local-contract', [sys.executable, fixtures / 'local-contract.py',
        saved, target], scratch, clean, work / 'logs', deadline, 180)
    output = (work / 'logs/mpv-surface-target-local-contract.log').read_text(encoding='utf-8')
    require(output.splitlines().count(MARKER) == 1
            and sum(line.startswith('PASS_SURFACE_TARGET_ORIGINAL_COUNTEREXAMPLE ') for line in output.splitlines()) == 7,
            'local contract markers')
    script, capture = proof['capture_script'](root, scratch, modules=('lib-mpvplayer',))
    command = font['command'](env)
    if '--offline' not in command:
        command.append('--offline')
    step('mpv-surface-target-real-aar-assemble', command + ['--no-build-cache', '--init-script', script,
        ':lib-mpvplayer:assembleRelease'], root, env, work / 'logs', deadline, 600)
    after = ops['archive'](aar)
    config = proof['load_capture'](capture, 'lib-mpvplayer', root, Path(env['ANDROID_HOME']))
    require(all(str(p) in config['sources'] for p in new_sources), 'actual Javac inputs')

    def family(jar):
        classes = proof['class_bytes'](jar)
        return {n: classes[n] for n in proof['family'](classes, OWNERS)}

    replay_old = proof['source_replay']('mpv-surface-target-original', config, old_sources, before[0],
        OWNERS, scratch, env, step, work / 'logs', deadline, root, 'lib-mpvplayer')
    replay_new = proof['source_replay']('mpv-surface-target-projected', config, new_sources, before[0],
        OWNERS, scratch, env, step, work / 'logs', deadline, root, 'lib-mpvplayer')
    require(replay_old == family(before[0]) and replay_new == family(after[0]),
            'independent exact family bytes')
    require(set(replay_new) == set(replay_old) | ADDED and ADDED.isdisjoint(replay_old),
            'class inventory')
    changed = {n for n in replay_old if replay_old[n] != replay_new[n]}
    require(OWNER + '.class' in changed, 'projected production class unchanged')
    ops['delta'](before[1], after[1], ADDED, changed)
    proof['intermediate_family'](root, aar, after[1][0], OWNERS, 'mpv-surface-target-after')
    require(others == {n: sha(p) for n, p in aars.items() if n != 'lib-mpvplayer'},
            'other AAR drift')
    require(target.read_bytes() == data,
            'source drift during assembly')
    shas = {n: sha(p) for n, p in aars.items()}
    print('PASS_MPV_SURFACE_TARGET_REAL_AAR_EXACT_JAVAC', json.dumps(sorted(changed)),
          '6 7 13 NOT_LIBMPV_OR_DEVICE_RUNTIME', flush=True)
    return {'shas': shas, 'added': ADDED}
