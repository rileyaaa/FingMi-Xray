#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Adopt Exo's four decoder modes through fixed Media3 selector and renderer consumers."""
import hashlib
import json
from pathlib import Path
import runpy
import sys
import xml.etree.ElementTree as ET

BASE = 'migration/exo-decoder/'
EXO = 'androidx/media3/exoplayer/'
PACKAGE = EXO + 'trackselection/'
JAVA = 'libraries/exoplayer/src/main/java/'
COMMON = 'libraries/common/src/main/java/androidx/media3/common/DecoderMode.java'
COMMON_BLOB = '3422b3d57144be00e2d592ebbe99d046d861198f'
NEW = {
    'DecoderMode.java': 'f32dce99be63eeca19a1b7bdc11289de8323c63f',
    'DecoderManager.java': 'b91f1f8f5ee893992ab2c9ae5f695f48936dcd08',
}
CONTRACT = 'DecoderContract.java'
TEST = 'DecoderManagerTest.java'
SOURCES = {**NEW, CONTRACT: '358819159aa1f9bef400780885313fb0f8e1bcd3',
           TEST: '5d7d9e13a5b5a95a7b356f25351e52d615093f5a',
           'verify-period-selection.py': 'a058d87ebb45cf7641f2a9ee1be7b90624b4410e',
           'local-contract.py': '46b339d2ed7c8aa9facdf948a45171e7f8073f4f',
           'local-contract.txt': '33f07b4a1f1986943b9749d1b9b720f7f5b360f1'}
PLAN = '8bf9f77b7b4439529ed068beba4c86a0745cc6f9'
ROUTE = 'd7db4243c57c7a319755707ce659ae38e688c762'
DEPS = '02a03f5239703db8b409c385840d5252410f7052'
AGENT = 'd4499618eaf90a5b4c7e58e58481254cb51e8f20'
ROWS = {
    'trackselection/DefaultTrackSelector.java': ('0807e203dce4f8f44add1a79eb8c45715c9d73d4', 'adfeb7d95a77c10162b42595b9084e7ae96ce444', 1),
    'trackselection/DecodeTrackSelector.java': ('181c7b300aa8c02969ae880ab8bcec4e95c97a91', 'da22373a70ef46a94ea1c4a11116f836358499ed', 4),
    'DefaultRenderersFactory.java': ('180705bee56a3d8b3ba0c983f20626ce034287d4', '3f164cfc40bebbd068ccf80c05bac9026cfab7fc', 5),
    'mediacodec/MediaCodecRenderer.java': ('cd731fd2d0f0b3c68ab82b8ce248fdd006cc7496', '086427f65ad5317a0694b40bb9e7097ca9ceab05', 6),
    'ExoPlayerImplInternal.java': ('b0413c4b2ff1b161826838172ed50c2c18a98cc5', 'f3b7a78fb0c7d3a01989a386658b02850fce81c6', 1),
}
PRELOAD_PROJECT = 'b6de601912f730e7cfc1c310c46cbd70a887fd16'
PRELOAD_PACKAGE = EXO + 'source/preload/'
PRELOAD_OLD = {PRELOAD_PACKAGE + n for n in (
    'BasePreloadManager', 'DefaultPreloadManager', 'PreloadMediaSource', 'PreloadManagerListener')}
PRELOAD_NEW = PRELOAD_PACKAGE + 'PreloadAttempt'
OLD = {EXO + name.removesuffix('.java') for name in ROWS} | PRELOAD_OLD
OWNERS = OLD | {EXO + name.removesuffix('.java') for name in NEW} | {PRELOAD_NEW}
ADDED = {EXO + n + '.class' for n in ('DecoderMode', 'DecoderManager', 'DecoderManager$ManagedCodecSelector')} | {PRELOAD_NEW + '.class'}
TEST_CLASS = PACKAGE.replace('/', '.') + TEST.removesuffix('.java')
CASES = {'actualMedia3DecoderPolicyAndSelectorHooks'}


def require(ok, why):
    if not ok:
        raise RuntimeError('Exo decoder: ' + why)


def blob(raw):
    return hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()


def fixed(root, path, oid):
    p = root / path
    require(p.is_file() and p.resolve() == p and blob(p.read_bytes()) == oid, 'fixed source ' + path)
    return p


def files(src):
    return {name: fixed(src, BASE + name, oid) for name, oid in SOURCES.items()}


def preload_project(src):
    return runpy.run_path(str(fixed(src, 'migration/exo-preload-attempt/project.py', PRELOAD_PROJECT)))


def preflight(src):
    files(src)
    fixed(src, BASE + 'verify-agp-phases.py', 'd02fcd3d4fc1da14f274762b41451e642955cb6f')
    runpy.run_path(str(fixed(src, BASE + 'test-agp-phase-evidence.py',
                             'c953092b3a64f0dbec820892c741fc80d7301160')))
    q = json.loads(fixed(src, BASE + 'port.json', PLAN).read_bytes())
    require(q['schema'] == 1 and q['repository'] == 'FongMi/media'
            and q['commit'] == '3c2cbe8ac742c2fe15eff52f03eeb3b1b648848d'
            and len(q['files']) == len(ROWS), 'plan identity')
    require({row['path']: (row['base'], row['result'], len(row['edits'])) for row in q['files']}
            == {JAVA + EXO + n: row for n, row in ROWS.items()}, 'exact projection inventory')
    host = 'app/src/main/java/com/fongmi/android/tv/player/exo/'
    session = fixed(src, host + 'ExoPlayerSession.java', '1361170eb1591ddccdca79251fd6cd6d0b17da9c').read_text(encoding='utf-8')
    util = fixed(src, host + 'ExoUtil.java', '3854f2c178a2a0c73af4a258543ccb3950de7da9').read_text(encoding='utf-8')
    require(all(s in session for s in ('new DecoderManager(', 'decoderManager.registerTrackSelector(',
            'decoderManager.attach(', 'decoderManager.selectAudioDecoder(', 'decoderManager.selectVideoDecoder(',
            'decoderManager.getAudioMode()', 'decoderManager.getVideoMode()', 'decoderManager.detach()'))
            and 'setDecoderManager(decoderManager)' in util
            and 'protected Parameters resolveParametersForSelection(' in session
            and 'preference.matches(getMediaItem(periodId, timeline))' in session
            and 'parameters.buildUpon().setOverrideForType(override).build()' in session,
            'fixed TV decoder and episode-selection consumers')
    print('PASS_EXO_DECODER_FIXED_TV_CONSUMERS_NOT_JAVAC', flush=True)
    preload_rows = preload_project(src)['preflight'](src)
    require({r['path'] for r in preload_rows} == {JAVA + owner + '.java' for owner in PRELOAD_OLD}
            and {r['path'] for r in preload_rows}.isdisjoint(r['path'] for r in q['files']),
            'exact preload owner inventory')
    return q['files'] + preload_rows


def adopt(src, root, work, aars, env, deadline, producer, position, prior, *, scoped_base=False):
    rows = preflight(src)
    if not scoped_base:
        # Full adoption follows subtitle-presentation and ordinary-cue.
        # The independent lane instead starts at the original upstream base.
        fixed(src, 'migration/subtitle-presentation/offset-port.json',
              '63347b1e39ed2edeb8b1e067d42a79f37f0b07e5')
        fixed(src, 'migration/ordinary-cue/port.json',
              '954a690aac35d5fad401fa7a9331b7d5eeaa853d')
        rows = [dict(row, base='055734b76d55b8bf1effeaed1fba028318de6d08',
                     result='ef6735670ccf9d5691e90209b9b72be0a09ec341')
                if row['path'] == JAVA + EXO + 'ExoPlayerImplInternal.java' else row
                for row in rows]
    source = files(src)
    preload = preload_project(src)
    preload_source = preload['production_source'](src)
    common = fixed(root, COMMON, COMMON_BLOB)
    sha = position['sha']
    require(prior['shas'] == {n: sha(p) for n, p in aars.items()}, 'same-run previous AAR drift')
    route = runpy.run_path(str(fixed(src, 'migration/adopt-libass-route.py', ROUTE)))
    writes = route['project'](root, rows)
    require(set(writes) == {root / row['path'] for row in rows}, 'source projection inventory')
    font = position['font_helper'](src)
    ops = font['helper'](src, font['OPS'], font['OPS_BLOB'])
    aar = aars['lib-exoplayer']
    before = ops['archive'](aar)
    require(ADDED.isdisjoint(before[1][0]) and all(n + '.class' in before[1][0] for n in OLD),
            'class baseline')
    others = {n: sha(p) for n, p in aars.items() if n != 'lib-exoplayer'}
    scratch = work / 'exo-decoder-evidence'
    scratch.mkdir()
    proof = runpy.run_path(str(fixed(src, 'migration/libass-state/single-exo-proof.py',
        '55488fccd248290f06bf74e7ec96c6d039160959')))['load'](src, scratch)
    phases = runpy.run_path(str(fixed(src, 'migration/exo-decoder/verify-agp-phases.py',
        'd02fcd3d4fc1da14f274762b41451e642955cb6f')))
    # Log the previous ambiguous comparison without treating it as a pass.
    previous_raw, previous_packed = phases['snapshot'](root, aar, proof, ops, OLD, 'pre-adoption')
    command = font['command'](env)
    if '--offline' not in command:
        command.append('--offline')
    step = producer['run_step']
    step('exo-period-selection-local-contract', [sys.executable, source['verify-period-selection.py']],
         scratch, env, work / 'logs', deadline, 60)
    preload['contract'](src, scratch, work, env, deadline, producer)
    baseline = scratch / 'baseline'
    baseline.mkdir()
    script, captures, phase, trace = phases['install'](root, baseline, proof, OLD)
    # Re-execute only the two actual producer tasks against the now-current
    # common enum inputs. No clean, global rerun, cache import or AAR edit.
    step('exo-decoder-same-stage-baseline', command + ['--no-build-cache',
        '--init-script', script, '--init-script', phase,
        ':lib-exoplayer:compileReleaseJavaWithJavac', '--rerun',
        ':lib-exoplayer:syncReleaseLibJars', '--rerun', ':lib-exoplayer:assembleRelease'],
        root, env, work / 'logs', deadline, 600)
    require(prior['shas'] == {n: sha(p) for n, p in aars.items()},
            'pre-adoption same-stage baseline AAR byte drift')
    old_raw, old_packed = phases['snapshot'](root, aar, proof, ops, OLD, 'baseline')
    phases['report']('previous-to-same-stage-raw', previous_raw, old_raw)
    phases['equal']('previous-to-same-stage-packed', previous_packed, old_packed)
    old_phase = phases['validate_decoder'](trace, old_raw, old_packed)
    old_config = proof['load_capture'](captures, 'lib-exoplayer', root, Path(env['ANDROID_HOME']))
    require(all(str(p) in old_config['sources'] for p in writes), 'actual baseline Javac inputs')
    # AAR packaging strips source-retention typedefs from siblings as well
    # as the target family. Replay against verified raw Javac bytes from
    # this very stage, never the delivered AAR or an invented annotation.
    old_siblings, old_raw_jar = phases['raw_sibling_archive'](
        root, aar, old_config, old_phase, before[1][0], 'baseline')
    original = scratch / 'original'
    original.mkdir()
    saved = []
    for p, raw in writes.items():
        backup = original / p.name
        with backup.open('xb') as stream:
            stream.write(p.read_bytes())
        saved.append(backup)
    replay_old = phases['replay'](proof, 'exo-decoder-original', old_config, saved, old_raw_jar,
        OWNERS, scratch, env, step, work / 'logs', deadline, root, old_raw)
    for p, raw in writes.items():
        p.write_bytes(raw)
    additions = []
    for name in NEW:
        p = root / (JAVA + EXO + name)
        require(p.parent.resolve() == p.parent and not p.exists(), 'new source collision')
        with p.open('xb') as stream:
            stream.write(source[name].read_bytes())
        additions.append(p)
    p = root / (JAVA + PRELOAD_NEW + '.java')
    require(p.parent.resolve() == p.parent and not p.exists() and not p.is_symlink(),
            'new preload source collision')
    with p.open('xb') as stream:
        stream.write(preload_source.read_bytes())
    additions.append(p)
    projected = scratch / 'projected'
    projected.mkdir()
    script, captures, phase, trace = phases['install'](root, projected, proof, OWNERS)
    step('exo-decoder-real-assemble', command + ['--no-build-cache', '--init-script', script,
        '--init-script', phase, ':lib-exoplayer:assembleRelease'],
        root, env, work / 'logs', deadline, 600)
    after = ops['archive'](aar)
    config = proof['load_capture'](captures, 'lib-exoplayer', root, Path(env['ANDROID_HOME']))
    require(all(str(p) in config['sources'] for p in [*writes, *additions]), 'actual exoplayer Javac inputs')

    new_raw, new_packed = phases['snapshot'](root, aar, proof, ops, OWNERS, 'projected')
    new_phase = phases['validate_decoder'](trace, new_raw, new_packed)
    require(old_phase['recipeSha256'] == new_phase['recipeSha256'] and
            old_phase['transformerClassSha256'] == new_phase['transformerClassSha256'],
            'actual packaging recipe or transformer drift')
    new_siblings, new_raw_jar = phases['raw_sibling_archive'](
        root, aar, config, new_phase, after[1][0], 'projected')
    phases['unchanged_siblings'](proof, old_siblings, new_siblings, OWNERS)
    replay_new = phases['replay'](proof, 'exo-decoder-projected', config, [*writes, *additions],
        new_raw_jar, OWNERS, scratch, env, step, work / 'logs', deadline, root, new_raw)
    require(set(replay_new) == set(replay_old) | ADDED and ADDED.isdisjoint(replay_old),
            'raw independent class inventory')
    require(set(new_packed) == set(old_packed) | ADDED and ADDED.isdisjoint(old_packed),
            'exact packaged class inventory')
    changed = {n for n in old_packed if old_packed[n] != new_packed[n]}
    require({n + '.class' for n in OLD} <= changed, 'actual consumer byte change')
    # The expected changed set comes from the independently replayed raw
    # family passed through the verified actual AGP packaging transformation.
    # The original complete AAR delta (all class and nonclass/native members)
    # is unchanged and must still pass.
    ops['delta'](before[1], after[1], ADDED, changed)
    require(others == {n: sha(p) for n, p in aars.items() if n != 'lib-exoplayer'}, 'other AAR drift')
    for row in rows:
        fixed(root, row['path'], row['result'])
    for name, oid in NEW.items():
        fixed(root, JAVA + EXO + name, oid)
    fixed(root, JAVA + PRELOAD_NEW + '.java', preload['FILES'][preload['NEW']])
    fixed(root, COMMON, COMMON_BLOB)
    print('PASS_EXO_DECODER_REAL_AAR_EXACT_REPLAY', json.dumps(sorted(changed)),
          'NOT_CODEC_RUNTIME_OR_HOST_JAVAC', flush=True)
    return {'shas': {n: sha(p) for n, p in aars.items()}, 'added': ADDED}


def verify(src, root, work, aars, env, deadline, producer, position, state):
    require(state['shas'] == {n: position['sha'](p) for n, p in aars.items()}, 'AAR drift before JUnit')
    source = files(src)
    deps = runpy.run_path(str(fixed(src, 'migration/prepare-gradle-deps.py', DEPS)))
    agent = runpy.run_path(str(fixed(src, 'migration/prepare-jacoco-agent.py', AGENT)))
    agent['verify'](src, root, env, position, 'lib-exoplayer')
    test_env = deps['offline_test_environment'](env)
    module = root / 'libraries/exoplayer'
    require('SECONDARY_TEXT_RELEASE_UNIT_TEST_MODEL_PRESENT' in
            (module / 'build.gradle.kts').read_text(encoding='utf-8'), 'fixed release test model missing')
    # Neither test-only Android boundaries nor the FileTypes excerpt enter this real module.
    for name in (CONTRACT, TEST):
        target = module / 'src/test/java' / PACKAGE / name
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open('xb') as stream:
            stream.write(source[name].read_bytes())
    label = 'exo-decoder-real-android-junit'
    agent['run_test_step'](producer, label,
        position['font_helper'](src)['command'](test_env) + [':lib-exoplayer:testReleaseUnitTest', '--tests', TEST_CLASS],
        root, test_env, work / 'logs', deadline, 600, 'lib-exoplayer', (TEST_CLASS,))
    log = work / 'logs' / (label + '.log')
    agent['verify'](src, root, env, position, 'lib-exoplayer', log)
    position['selection_helper'](src)['verify_runtime_log'](log)
    deps['verify_sdk'](env)
    reports = list(module.rglob('TEST-' + TEST_CLASS + '.xml'))
    require(len(reports) == 1, 'missing/ambiguous Exo decoder JUnit report')
    report = ET.parse(reports[0]).getroot()
    rows = report.findall('testcase')
    require(len(rows) == len(CASES) == int(report.get('tests', '0'))
            and {row.get('name') for row in rows} == CASES
            and all(int(report.get(k, '0')) == 0 for k in ('errors', 'failures', 'skipped'))
            and all(row.get('classname') == TEST_CLASS and all(row.find(k) is None
                    for k in ('error', 'failure', 'skipped')) for row in rows), 'actual Exo decoder JUnit failure')
    require(state['shas'] == {n: position['sha'](p) for n, p in aars.items()}, 'AAR drift during JUnit')
    print('PASS_EXO_DECODER_REAL_ANDROID_SELECTOR_JUNIT', len(rows),
          'SELECTOR_CONTRACT_ONLY_NO_REAL_CODEC_OR_DEVICE', flush=True)

