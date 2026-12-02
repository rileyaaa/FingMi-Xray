#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Attach the raw Exo image output to the fixed TV logical PlayerView binding."""
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile

BASE = 'migration/backend-image/'
UI = 'androidx/media3/ui/'
TARGET = 'libraries/ui/src/main/java/' + UI + 'PlayerView.java'
PLAN = 'fef446cbd31590862248f3371b13a914bc50a9e0'
ROUTE = 'e18b3ab72d6e81c01bbc874a9c3e31a7780cb295'
SOURCE = 'BackendImageBinding.java'
TEST = 'BackendImageBindingContract.java'
SOURCES = {SOURCE: '5b4dd88014e4a65d408b77dd806a4f53da9d04e7',
           TEST: 'f6b6f2166ee859933fb1495da1f1b270b865c74c'}
OLD = {UI + 'PlayerView'}
OWNERS = OLD | {UI + 'BackendImageBinding'}
ADDED = {UI + name + '.class' for name in
         ('BackendImageBinding', 'BackendImageBinding$Writer', 'BackendImageBinding$Registration')}
MARKER = 'PASS_BACKEND_IMAGE_BINDING 25'
CLASS = UI.replace('/', '.') + TEST.removesuffix('.java')


def require(ok, why):
    if not ok:
        raise RuntimeError('backend image adoption: ' + why)


def blob(raw):
    return hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()


def fixed(root, path, oid):
    p = root / path
    require(p.is_file() and p.resolve() == p and blob(p.read_bytes()) == oid, 'fixed source ' + path)
    return p


def files(src):
    return {name: fixed(src, BASE + name, oid) for name, oid in SOURCES.items()}


def plan(src):
    q = json.loads(fixed(src, BASE + 'port.json', PLAN).read_bytes())
    require(q['schema'] == 1 and q['media'] == '3c2cbe8ac742c2fe15eff52f03eeb3b1b648848d'
            and len(q['files']) == 1, 'plan identity')
    row = q['files'][0]
    require(row['path'] == TARGET and row['base'] == '512f8fc21efb05f41efa9c549167626c1efe59ee'
            and row['result'] == '9cac5b55fa4e9576761a5f27274a35c3d3d32cf7'
            and len(row['edits']) == 9, 'exact PlayerView projection')
    return q['files']


def preflight(src):
    files(src)
    rows = plan(src)
    fixed(src, 'migration/adopt-libass-route.py', ROUTE)
    host = 'app/src/main/java/com/fongmi/android/tv/'
    engine = fixed(src, host + 'player/exo/ExoPlayerEngine.java',
        '968e64bc90344a0053b2b1783ac5d42d5ac06489').read_text(encoding='utf-8')
    activity = fixed(src, host + 'ui/activity/PlaybackActivity.java',
        'c7a3a03290da7f28bf65cdb6ef7aae9bcbabe850').read_text(encoding='utf-8')
    require('playerView.setBackendPlayer(player);' in engine and 'return navigation.getPlayer();' in engine
            and 'bindPlayerOutput(playerView, player, OutputSetting.getRender());' in activity
            and 'player().bindPlayerView(playerView);' in activity
            and 'playerView.setPlayer(player);' in activity, 'fixed host logical/raw call edge')
    print('PASS_BACKEND_IMAGE_FIXED_HOST_CONSUMER_NOT_ANDROID', flush=True)
    return rows


def contract(src, scratch, java_home, env, step, jar=None):
    source = files(src)
    home = Path(java_home).resolve()
    clean = dict(env, LC_ALL='C.UTF-8')
    for key in ('JAVA_TOOL_OPTIONS', '_JAVA_OPTIONS', 'JDK_JAVA_OPTIONS', 'CLASSPATH'):
        clean.pop(key, None)
    classes = scratch / 'backend-image-contract-classes'
    classes.mkdir()
    command = [home / 'bin/javac', '--release', '8', '-encoding', 'UTF-8',
               '-Xlint:all,-options', '-Werror', '-d', classes]
    if jar is None:
        command.append(source[SOURCE])
    else:
        command += ['-classpath', jar]
    step('backend-image-contract-javac', command + [source[TEST]], scratch, clean)
    cp = str(classes) if jar is None else os.pathsep.join(map(str, (classes, jar)))
    result = step('backend-image-contract-jvm', [home / 'bin/java', '-ea', '-cp', cp, CLASS], scratch, clean)
    require(result.splitlines().count(MARKER) == 1, 'actual local contract marker')


def local(src):
    plan(src)
    javac = shutil.which('javac')
    require(javac is not None, 'JDK missing')
    def step(label, cmd, cwd, env):
        result = subprocess.run(list(map(str, cmd)), cwd=cwd, env=env, text=True,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60, check=True)
        print(result.stdout, end='', flush=True)
        return result.stdout
    with tempfile.TemporaryDirectory(prefix='backend-image-local-') as tmp:
        contract(src, Path(tmp).resolve(), Path(javac).resolve().parent.parent, os.environ, step)


def adopt(src, root, work, aars, env, deadline, producer, position, prior):
    rows = preflight(src)
    source = files(src)
    sha = position['sha']
    require(prior['shas'] == {n: sha(p) for n, p in aars.items()}, 'same-run view AAR drift')
    route = runpy.run_path(str(fixed(src, 'migration/adopt-libass-route.py', ROUTE)))
    writes = route['project'](root, rows)
    require(set(writes) == {root / TARGET}, 'only PlayerView may change')
    font = position['font_helper'](src)
    ops = font['helper'](src, font['OPS'], font['OPS_BLOB'])
    proof = position['state_helper'](src)['class_proof'](src, position)
    aar = aars['lib-ui']
    before = ops['archive'](aar)
    require(ADDED.isdisjoint(before[1][0]) and UI + 'PlayerView.class' in before[1][0], 'class baseline')
    others = {n: sha(p) for n, p in aars.items() if n != 'lib-ui'}
    scratch = work / 'backend-image-evidence'
    scratch.mkdir()
    proof['intermediate_family'](root, aar, before[1][0], OLD, 'backend-image-before')
    saved = scratch / 'PlayerView.java'
    target = root / TARGET
    saved.write_bytes(target.read_bytes())
    addition = target.parent / SOURCE
    require(addition.parent.resolve() == addition.parent and not addition.exists(), 'new source collision')
    target.write_bytes(writes[target])
    with addition.open('xb') as stream:
        stream.write(source[SOURCE].read_bytes())
    command = font['command'](env)
    if '--offline' not in command:
        command.append('--offline')
    script, captures = proof['capture_script'](root, scratch, modules=('lib-ui',))
    step = producer['run_step']
    step('backend-image-real-ui-assemble', command + ['--no-build-cache', '--init-script', script,
        ':lib-ui:assembleRelease'], root, env, work / 'logs', deadline, 600)
    after = ops['archive'](aar)
    config = proof['load_capture'](captures, 'lib-ui', root, Path(env['ANDROID_HOME']))
    require(all(str(p) in config['sources'] for p in (target, addition)), 'actual UI Javac inputs')
    def family(jar):
        classes = proof['class_bytes'](jar)
        return {n: classes[n] for n in proof['family'](classes, OWNERS)}
    replay_old = proof['source_replay']('backend-image-original', config, [saved], before[0],
        OWNERS, scratch, env, step, work / 'logs', deadline, root, 'lib-ui')
    replay_new = proof['source_replay']('backend-image-projected', config, [target, addition], before[0],
        OWNERS, scratch, env, step, work / 'logs', deadline, root, 'lib-ui')
    require(replay_old == family(before[0]) and replay_new == family(after[0]), 'exact class family replay')
    require(set(replay_new) == set(replay_old) | ADDED and ADDED.isdisjoint(replay_old), 'class inventory')
    changed = {n for n in replay_old if replay_old[n] != replay_new[n]}
    require(UI + 'PlayerView.class' in changed, 'actual PlayerView byte change')
    ops['delta'](before[1], after[1], ADDED, changed)
    proof['intermediate_family'](root, aar, after[1][0], OWNERS, 'backend-image-after')
    require(others == {n: sha(p) for n, p in aars.items() if n != 'lib-ui'}, 'other AAR drift')
    jar = scratch / 'actual-ui.jar'
    jar.write_bytes(after[0])
    shas = {n: sha(p) for n, p in aars.items()}
    def local_step(label, cmd, cwd, clean):
        step(label, cmd, cwd, clean, work / 'logs', deadline, 90)
        return (work / 'logs' / (label + '.log')).read_text(encoding='utf-8')
    contract(src, scratch, env['JAVA_HOME'], env, local_step, jar=jar)
    require(shas == {n: sha(p) for n, p in aars.items()}, 'AAR drift during contract')
    fixed(root, TARGET, rows[0]['result'])
    print('PASS_BACKEND_IMAGE_REAL_UI_AAR_EXACT_REPLAY', json.dumps(sorted(changed)),
          '25 NOT_ANDROID_VIEW_OR_DEVICE', flush=True)
    return {'shas': shas, 'added': ADDED}


if __name__ == '__main__':
    require(len(sys.argv) == 3 and sys.argv[1] == '--local', 'usage: adopt-backend-image.py --local <source-root>')
    local(Path(sys.argv[2]).resolve())
