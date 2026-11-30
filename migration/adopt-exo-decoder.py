#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Adopt Exo's four decoder modes through fixed Media3 selector and renderer consumers."""
import hashlib
import json
from pathlib import Path
import runpy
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
           'local-contract.py': '46b339d2ed7c8aa9facdf948a45171e7f8073f4f',
           'local-contract.txt': '33f07b4a1f1986943b9749d1b9b720f7f5b360f1'}
PLAN = '2d60f0f07875a4630fe2e9ef259d1f8083e193a8'
ROUTE = '16b27924f8eee288881832541f97552da7387df8'
DEPS = '651d634ac0565d781fa525f06d802d52b453c6c1'
AGENT = 'b9ef646f38ceaccd61a1345c1aae0388c6ebb436'
ROWS = {
    'trackselection/DecodeTrackSelector.java': ('181c7b300aa8c02969ae880ab8bcec4e95c97a91', 'da22373a70ef46a94ea1c4a11116f836358499ed', 4),
    'DefaultRenderersFactory.java': ('180705bee56a3d8b3ba0c983f20626ce034287d4', '3f164cfc40bebbd068ccf80c05bac9026cfab7fc', 5),
    'mediacodec/MediaCodecRenderer.java': ('cd731fd2d0f0b3c68ab82b8ce248fdd006cc7496', '086427f65ad5317a0694b40bb9e7097ca9ceab05', 6),
    'ExoPlayerImplInternal.java': ('b0413c4b2ff1b161826838172ed50c2c18a98cc5', 'f3b7a78fb0c7d3a01989a386658b02850fce81c6', 1),
}
OLD = {EXO + name.removesuffix('.java') for name in ROWS}
OWNERS = OLD | {EXO + name.removesuffix('.java') for name in NEW}
ADDED = {EXO + n + '.class' for n in ('DecoderMode', 'DecoderManager', 'DecoderManager$ManagedCodecSelector')}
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


def preflight(src):
    files(src)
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
            and 'setDecoderManager(decoderManager)' in util, 'fixed TV decoder consumers')
    print('PASS_EXO_DECODER_FIXED_TV_CONSUMERS_NOT_JAVAC', flush=True)
    return q['files']


def adopt(src, root, work, aars, env, deadline, producer, position, prior, *, scoped_base=False):
    rows = preflight(src)
    if not scoped_base:
        # Full adoption follows subtitle-presentation and ordinary-cue.
        # The independent lane instead starts at the original upstream base.
        fixed(src, 'migration/subtitle-presentation/offset-port.json',
              '990777766d3ff05ca1a4abb49b5b3a7a84675a0a')
        fixed(src, 'migration/ordinary-cue/port.json',
              '954a690aac35d5fad401fa7a9331b7d5eeaa853d')
        rows = [dict(row, base='055734b76d55b8bf1effeaed1fba028318de6d08',
                     result='ef6735670ccf9d5691e90209b9b72be0a09ec341')
                if row['path'] == JAVA + EXO + 'ExoPlayerImplInternal.java' else row
                for row in rows]
    source = files(src)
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
    proof['intermediate_family'](root, aar, before[1][0], OLD, 'exo-decoder-before')
    original = scratch / 'original'
    original.mkdir()
    saved = []
    for p, raw in writes.items():
        backup = original / p.name
        with backup.open('xb') as stream:
            stream.write(p.read_bytes())
        saved.append(backup)
        p.write_bytes(raw)
    additions = []
    for name in NEW:
        p = root / (JAVA + EXO + name)
        require(p.parent.resolve() == p.parent and not p.exists(), 'new source collision')
        with p.open('xb') as stream:
            stream.write(source[name].read_bytes())
        additions.append(p)
    command = font['command'](env)
    if '--offline' not in command:
        command.append('--offline')
    script, captures = proof['capture_script'](root, scratch, modules=('lib-exoplayer',))
    step = producer['run_step']
    step('exo-decoder-real-assemble', command + ['--no-build-cache', '--init-script', script,
        ':lib-exoplayer:assembleRelease'], root, env, work / 'logs', deadline, 600)
    after = ops['archive'](aar)
    config = proof['load_capture'](captures, 'lib-exoplayer', root, Path(env['ANDROID_HOME']))
    require(all(str(p) in config['sources'] for p in [*writes, *additions]), 'actual exoplayer Javac inputs')

    def family(jar):
        classes = proof['class_bytes'](jar)
        return {n: classes[n] for n in proof['family'](classes, OWNERS)}

    replay_old = proof['source_replay']('exo-decoder-original', config, saved, before[0],
        OWNERS, scratch, env, step, work / 'logs', deadline, root, 'lib-exoplayer')
    replay_new = proof['source_replay']('exo-decoder-projected', config, [*writes, *additions], before[0],
        OWNERS, scratch, env, step, work / 'logs', deadline, root, 'lib-exoplayer')
    require(replay_old == family(before[0]) and replay_new == family(after[0]), 'exact class family replay')
    require(set(replay_new) == set(replay_old) | ADDED and ADDED.isdisjoint(replay_old), 'class inventory')
    changed = {n for n in replay_old if replay_old[n] != replay_new[n]}
    require({n + '.class' for n in OLD} <= changed, 'actual consumer byte change')
    ops['delta'](before[1], after[1], ADDED, changed)
    proof['intermediate_family'](root, aar, after[1][0], OWNERS, 'exo-decoder-after')
    require(others == {n: sha(p) for n, p in aars.items() if n != 'lib-exoplayer'}, 'other AAR drift')
    for row in rows:
        fixed(root, row['path'], row['result'])
    for name, oid in NEW.items():
        fixed(root, JAVA + EXO + name, oid)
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

