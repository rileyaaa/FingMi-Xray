#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Adopt the fixed MPV consumer owner after the subtitle offset AAR gate."""
import json
import os
from pathlib import Path
import runpy
import sys

PROJECT = 'e1537447a4de7b9fa6126229d7ad96ed844c4ae7'
DECODER = '756f2030ba0441b80446eaa1e9eb2793d840f50e'
MPV = 'androidx/media3/mpvplayer/'
NB = MPV + 'nativebridge/'
OLD = {MPV + n for n in ('nativebridge/MpvClient', 'nativebridge/MpvCommandDispatcher',
                         'media/MpvMediaLoader', 'nativebridge/MpvEventAdapter',
                         'MpvPlayerComponents', 'MpvPlayer')}
OWNERS = OLD | {NB + 'MpvFileEventOwner'}
ADDED = {NB + n + '.class' for n in ('MpvClient$NativeLongResultQueue',
                                     'MpvFileEventOwner', 'MpvFileEventOwner$Event')}


def require(ok, why):
    if not ok:
        raise RuntimeError('MPV load owner: ' + why)


def preflight(src):
    import hashlib
    helper = src / 'migration/mpv-load-owner/project.py'
    raw = helper.read_bytes()
    require(helper.is_file() and helper.resolve() == helper and
            hashlib.sha1(b'blob %d\0' % len(raw) + raw).hexdigest() == PROJECT,
            'projection helper identity')
    project = runpy.run_path(str(helper))
    project['preflight']()
    project['fixed'](src / 'migration/adopt-mpv-decoder.py', DECODER)
    return project


def adopt(src, root, work, aars, env, deadline, producer, position, prior):
    project = preflight(src)
    sha = position['sha']
    require(prior['shas'] == {n: sha(p) for n, p in aars.items()},
            'same-run MPV offset AAR drift')
    decoder = runpy.run_path(str(src / 'migration/adopt-mpv-decoder.py'))
    font = position['font_helper'](src)
    ops = font['helper'](src, font['OPS'], font['OPS_BLOB'])
    aar = aars['lib-mpvplayer']
    before = ops['archive'](aar)
    require(ADDED.isdisjoint(before[1][0]) and {n + '.class' for n in OLD} <= set(before[1][0]),
            'class baseline')
    others = {n: sha(p) for n, p in aars.items() if n != 'lib-mpvplayer'}
    scratch = work / 'mpv-owner-evidence'
    scratch.mkdir()
    proof = decoder['proof_for_mpv'](src, scratch)
    proof['intermediate_family'](root, aar, before[1][0], OLD, 'mpv-owner-before')
    original = scratch / 'original'
    original.mkdir()
    changes = project['plan_changes'](root, 'consumer')
    old_sources, new_sources = [], []
    for target in changes:
        if target.is_file():
            saved = original / target.name
            saved.write_bytes(target.read_bytes())
            old_sources.append(saved)
        new_sources.append(target)
    require(len(old_sources) == 6 and len(new_sources) == 7, 'source scope')
    for target, data in changes.items():
        target.write_bytes(data)
    # Compile the exact projected consumers again, with the isolated JDK JNI fixture.
    # This gate is explicitly not Android or libmpv runtime evidence.
    step = producer['run_step']
    fixtures = src / 'migration/mpv-load-owner'
    clean = dict(env, LC_ALL='C.UTF-8')
    for key in ('JAVA_TOOL_OPTIONS', '_JAVA_OPTIONS', 'JDK_JAVA_OPTIONS', 'CLASSPATH'):
        clean.pop(key, None)
    clean['PATH'] = str(Path(env['JAVA_HOME']) / 'bin') + os.pathsep + clean['PATH']
    step('mpv-owner-local-contract', [sys.executable, fixtures / 'local-contract.py',
        root, fixtures / 'mpv_file_event.h'], scratch, clean, work / 'logs', deadline, 180)
    output = (work / 'logs/mpv-owner-local-contract.log').read_text(encoding='utf-8')
    require(output.splitlines().count('PASS_MPV_OWNER_ACTUAL_CONSUMERS_SYNTHETIC_JNI checks=48') == 1
            and sum(line.startswith('PASS_NEGATIVE_CONTROL ') for line in output.splitlines()) == 5
            and output.splitlines().count('PASS_MPV_ORDERED_EVENT_CONTRACT checks=16') == 1
            and sum(line.startswith('PASS_ORDER_NEGATIVE_CONTROL ') for line in output.splitlines()) == 2,
            'local contract markers')
    script, capture = proof['capture_script'](root, scratch, modules=('lib-mpvplayer',))
    command = font['command'](env)
    if '--offline' not in command:
        command.append('--offline')
    step('mpv-owner-real-aar-assemble', command + ['--no-build-cache', '--init-script', script,
        ':lib-mpvplayer:assembleRelease'], root, env, work / 'logs', deadline, 600)
    after = ops['archive'](aar)
    config = proof['load_capture'](capture, 'lib-mpvplayer', root, Path(env['ANDROID_HOME']))
    require(all(str(p) in config['sources'] for p in new_sources), 'actual Javac inputs')

    def family(jar):
        classes = proof['class_bytes'](jar)
        return {n: classes[n] for n in proof['family'](classes, OWNERS)}

    replay_old = proof['source_replay']('mpv-owner-original', config, old_sources, before[0],
        OWNERS, scratch, env, step, work / 'logs', deadline, root, 'lib-mpvplayer')
    replay_new = proof['source_replay']('mpv-owner-projected', config, new_sources, before[0],
        OWNERS, scratch, env, step, work / 'logs', deadline, root, 'lib-mpvplayer')
    require(replay_old == family(before[0]) and replay_new == family(after[0]),
            'independent exact family bytes')
    require(set(replay_new) == set(replay_old) | ADDED and ADDED.isdisjoint(replay_old),
            'class inventory')
    changed = {n for n in replay_old if replay_old[n] != replay_new[n]}
    for owner in OLD:
        require(proof['family'](changed, {owner}), 'projected class unchanged ' + owner)
    ops['delta'](before[1], after[1], ADDED, changed)
    proof['intermediate_family'](root, aar, after[1][0], OWNERS, 'mpv-owner-after')
    require(others == {n: sha(p) for n, p in aars.items() if n != 'lib-mpvplayer'},
            'other AAR drift')
    require(all(target.read_bytes() == data for target, data in changes.items()),
            'source drift during assembly')
    shas = {n: sha(p) for n, p in aars.items()}
    print('PASS_MPV_OWNER_REAL_AAR_EXACT_JAVAC', json.dumps(sorted(changed)),
          '48 5 + 16 2 NOT_LIBMPV_OR_DEVICE_RUNTIME', flush=True)
    return {'shas': shas, 'added': ADDED}
