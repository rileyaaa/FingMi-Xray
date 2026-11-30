#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Ordinary cue provenance after route and independent offset adoption."""
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

BASE = 'migration/ordinary-cue/'
JAVA = 'libraries/exoplayer/src/main/java/'
EXO = 'androidx/media3/exoplayer/'
TEXT = EXO + 'text/'
PRODUCT = {
    'OrdinaryCueDispatch.java': '137e47bbc9dcb8c3c870784b40e94f6d3d4a9bb3',
    'OwnedTextOutput.java': 'fc3d07ed5f53e55b072e77202e740745a1e7b8e0',
}
CONTRACT = 'OrdinaryCueDispatchContract.java'
CONTRACT_BLOB = 'c61a23d7199a8ab286646bcc5bb073cb7910faa1'
TEST = 'androidx.media3.exoplayer.text.OrdinaryCueRendererTest'
TEST_BLOB = 'e6f43e8f0950ca148cadb30810c54e9dfa9eec77'
CASES = {'sameUriPeriodReplacementRejectsQueuedRendererOutput', 'samePeriodTrackChangeRetainsOtherSlot'}
PLAN = '954a690aac35d5fad401fa7a9331b7d5eeaa853d'
ROUTE = '16b27924f8eee288881832541f97552da7387df8'
PRESENTATION = 'a6c2d60ffa7c0ab43f72920bb3fee89dae63dab1'
DEPS = '651d634ac0565d781fa525f06d802d52b453c6c1'
AGENT = 'b9ef646f38ceaccd61a1345c1aae0388c6ebb436'
RAW_PHASES = 'd33a6a2f64759ae15975e240984e44fed491125a'
OLD_OWNERS = {EXO + n for n in ('text/TextRenderer', 'ExoPlayerImpl', 'ExoPlayerImplInternal',
                               'text/SecondaryTextOutput', 'libass/LibassSubtitleController')}
NEW_OWNERS = {TEXT + n.removesuffix('.java') for n in PRODUCT}
REQUIRED = {n + '.class' for n in OLD_OWNERS} | {
    EXO + 'ExoPlayerImpl$ComponentListener.class', EXO + 'ExoPlayerImplInternal$PlaybackInfoUpdate.class'}
ADDED = {TEXT + n + '.class' for n in (
    'OwnedTextOutput', 'OrdinaryCueDispatch', 'OrdinaryCueDispatch$1', 'OrdinaryCueDispatch$Application',
    'OrdinaryCueDispatch$Batch', 'OrdinaryCueDispatch$Delivery', 'OrdinaryCueDispatch$Origin',
    'OrdinaryCueDispatch$Sink', 'OrdinaryCueDispatch$Slot')}
MARKER = 'PASS_ORDINARY_CUE_DISPATCH_CONTRACT 39'
MUTANTS = (
    ('stream_value_equality', 'origin.stream == stream', 'origin.stream.equals(stream)',
     'equal stream is not actual selected stream'),
    ('ignore_period', 'dispatch.samePeriod.test(origin.period, period)', 'true',
     'period mismatches even reused stream'),
    ('reuse_seek_generation', 'replace(old.period, old.stream, old.streamOffsetUs);',
     '// deliberately reuse the retired generation', 'same stream reset has fresh generation'),
    ('restamp_current', 'if (origin == null || origin.slot != this || origin.retired',
     'origin = current;\n      if (origin == null || origin.slot != this || origin.retired',
     'track switch rejects old cue and old clear'),
    ('ignore_pending_ack', '&& allowed.getAsBoolean()', '&& true', 'pending acknowledgement guard'),
    ('ignore_ticket', 'ticket == generation && allowed.getAsBoolean()', 'allowed.getAsBoolean()',
     'reentry cancels remainder of old application delivery'),
)


def require(ok, why):
    if not ok:
        raise RuntimeError('ordinary cue: ' + why)


def blob(raw):
    return hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()


def fixed(root, path, oid):
    p = root / path
    require(p.is_file() and p.resolve() == p and blob(p.read_bytes()) == oid, 'fixed input ' + path)
    return p


def files(src):
    return {name: fixed(src, BASE + name, oid) for name, oid in {
        **PRODUCT, CONTRACT: CONTRACT_BLOB, 'OrdinaryCueRendererTest.java': TEST_BLOB}.items()}


def plan(src):
    q = json.loads(fixed(src, BASE + 'port.json', PLAN).read_bytes())
    require(q['schema'] == 1 and q['media'] == '3c2cbe8ac742c2fe15eff52f03eeb3b1b648848d'
            and len(q['patches']) == len(OLD_OWNERS)
            and {r['path'] for r in q['patches']} == {JAVA + n + '.java' for n in OLD_OWNERS},
            'patch scope')
    return q


def preflight(src):
    files(src)
    plan(src)
    fixed(src, 'migration/adopt-libass-route.py', ROUTE)
    fixed(src, 'migration/adopt-subtitle-presentation.py', PRESENTATION)
    host = fixed(src, 'app/src/main/java/com/fongmi/android/tv/player/exo/ExoUtil.java',
                 '3854f2c178a2a0c73af4a258543ccb3950de7da9').read_text(encoding='utf-8')
    require('super.buildTextRenderers(context, output, outputLooper' in host
            and 'new TextRenderer(secondaryTextOutput, outputLooper)' in host, 'actual TV renderer slots')
    print('PASS_ORDINARY_CUE_FIXED_HOST_RENDERER_SCOPE_NOT_ANDROID', flush=True)


def run_local(src, scratch, java_home, env, step, jar=None):
    source = files(src)
    classes = scratch / 'cue-classes'
    classes.mkdir()
    clean = dict(env, LC_ALL='C.UTF-8')
    for key in ('CLASSPATH', 'JAVA_TOOL_OPTIONS', '_JAVA_OPTIONS', 'JDK_JAVA_OPTIONS'):
        clean.pop(key, None)
    home = Path(java_home)
    command = [home / 'bin/javac', '--release', '8', '-encoding', 'UTF-8',
               '-Xlint:all,-options', '-Werror', '-d', classes]
    command += [source['OrdinaryCueDispatch.java']] if jar is None else ['-cp', jar]
    step('ordinary-cue-contract-javac', command + [source[CONTRACT]], scratch, clean)
    cp = str(classes) if jar is None else os.pathsep.join(map(str, (classes, jar)))
    raw = step('ordinary-cue-contract-jvm', [home / 'bin/java', '-ea', '-cp', cp,
               TEXT.replace('/', '.') + CONTRACT.removesuffix('.java')], scratch, clean)
    require(raw.splitlines().count(MARKER) == 1, 'actual contract result')


def local(src):
    source = files(src)
    plan(src)
    javac = shutil.which('javac')
    require(javac is not None, 'JDK absent')
    home = Path(javac).resolve().parent.parent
    def step(label, cmd, cwd, env):
        result = subprocess.run(list(map(str, cmd)), cwd=cwd, env=env, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60, check=True)
        print(result.stdout, end='', flush=True)
        return result.stdout
    with tempfile.TemporaryDirectory(prefix='ordinary-cue-') as temp:
        scratch = Path(temp).resolve()
        run_local(src, scratch, home, os.environ, step)
        original = source['OrdinaryCueDispatch.java'].read_text(encoding='utf-8')
        for name, before, after, failure in MUTANTS:
            require(original.count(before) == 1, 'mutant anchor ' + name)
            case = scratch / name
            case.mkdir()
            mutant = case / 'OrdinaryCueDispatch.java'
            mutant.write_text(original.replace(before, after, 1), encoding='utf-8')
            classes = case / 'classes'
            classes.mkdir()
            command = [home / 'bin/javac', '--release', '8', '-encoding', 'UTF-8',
                       '-Xlint:all,-options', '-Werror', '-d', classes, mutant, source[CONTRACT]]
            step(name + '-javac', command, case, os.environ)
            result = subprocess.run(list(map(str, [home / 'bin/java', '-ea', '-cp', classes,
                TEXT.replace('/', '.') + CONTRACT.removesuffix('.java')])),
                cwd=case, env=os.environ, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                timeout=60)
            lines = result.stdout.splitlines()
            require(result.returncode == 1 and any('AssertionError: ' + failure in x for x in lines)
                    and MARKER not in lines, 'negative control ' + name)
            print('PASS_REJECTED_MUTANT', name, result.returncode,
                  next(x for x in lines if 'AssertionError: ' + failure in x), flush=True)
        print('PASS_ORDINARY_CUE_DISPATCH_NEGATIVE_CONTROLS', len(MUTANTS), flush=True)


def adopt(src, root, work, aars, env, deadline, producer, position, prior):
    preflight(src)
    source = files(src)
    sha = position['sha']
    require(prior['shas'] == {n: sha(p) for n, p in aars.items()}, 'same-run offset AAR drift')
    for name, oid in {
        EXO + 'BaseRenderer.java': 'fb63a3f3790f85cf70fe3fdd80952489a438f534',
        EXO + 'MediaPeriodHolder.java': '0bd317d58712d2d1a9b1931a430180171be318ee',
        EXO + 'DefaultRenderersFactory.java': '180705bee56a3d8b3ba0c983f20626ce034287d4',
        EXO + 'RendererHolder.java': '7bf617d2789b0cc5c71ff9bfd23f2abf461262f3',
        EXO + 'source/SampleStream.java': '9fba72bff615d1afa3a91511f31386dd3501392d',
    }.items():
        fixed(root, JAVA + name, oid)
    route = runpy.run_path(str(fixed(src, 'migration/adopt-libass-route.py', ROUTE)))
    writes = route['project'](root, plan(src)['patches'])
    font = position['font_helper'](src)
    ops = font['helper'](src, font['OPS'], font['OPS_BLOB'])
    aar = aars['lib-exoplayer']
    before = ops['archive'](aar)
    require(ADDED.isdisjoint(before[1][0]) and REQUIRED <= set(before[1][0]), 'class baseline')
    others = {n: sha(p) for n, p in aars.items() if n != 'lib-exoplayer'}
    scratch = work / 'ordinary-cue-class-evidence'
    scratch.mkdir()
    proof = runpy.run_path(str(fixed(src, 'migration/libass-state/single-exo-proof.py',
        '55488fccd248290f06bf74e7ec96c6d039160959')))['load'](src, scratch)
    proof['intermediate_family'](root, aar, before[1][0], OLD_OWNERS, 'ordinary-cue-before')
    phases = runpy.run_path(str(fixed(src, 'migration/exo-decoder/verify-agp-phases.py',
                                     RAW_PHASES)))
    # Keep the original strict raw/AAR equality for the cue owners. Include
    # the unchanged MediaCodecRenderer family only as a real packaging
    # witness, so the already verified typedef-stage validator is reused
    # unchanged. It is not part of the cue projection or replay targets.
    owners = OLD_OWNERS | NEW_OWNERS
    witness = {phases['OUTER'].removesuffix('.class')}
    require(witness.isdisjoint(owners), 'packaging witness overlaps cue targets')
    command = font['command'](env)
    if '--offline' not in command:
        command.append('--offline')
    step = producer['run_step']
    baseline = scratch / 'baseline'
    baseline.mkdir()
    script, captures, phase, trace = phases['install'](root, baseline, proof,
                                                       OLD_OWNERS | witness)
    step('ordinary-cue-same-stage-baseline', command + ['--no-build-cache',
        '--init-script', script, '--init-script', phase,
        ':lib-exoplayer:compileReleaseJavaWithJavac', '--rerun',
        ':lib-exoplayer:syncReleaseLibJars', '--rerun', ':lib-exoplayer:assembleRelease'],
        root, env, work / 'logs', deadline, 600)
    require(prior['shas'] == {n: sha(p) for n, p in aars.items()},
            'ordinary cue same-stage baseline AAR drift')
    proof['intermediate_family'](root, aar, before[1][0], OLD_OWNERS,
                                 'ordinary-cue-same-stage-before')
    raw, packed = phases['snapshot'](root, aar, proof, ops, OLD_OWNERS | witness,
                                     'ordinary-cue-baseline')
    old_phase = phases['validate'](trace, raw, packed)
    old_config = proof['load_capture'](captures, 'lib-exoplayer', root,
                                       Path(env['ANDROID_HOME']))
    require(all(str(p) in old_config['sources'] for p in writes),
            'actual ordinary cue baseline Javac sources')
    old_siblings, old_raw_jar = phases['raw_sibling_archive'](
        root, aar, old_config, old_phase, before[1][0], 'ordinary-cue-baseline')
    old_family = {n: old_siblings[n] for n in proof['family'](old_siblings, OLD_OWNERS)}
    original = scratch / 'original'
    original.mkdir()
    originals = []
    for p, raw in writes.items():
        old = original / p.name
        old.write_bytes(p.read_bytes())
        originals.append(old)
    replay_old = phases['replay'](proof, 'ordinary-cue-replay-old', old_config,
        originals, old_raw_jar, owners, scratch, env, step, work / 'logs', deadline,
        root, old_family)
    for p, raw in writes.items():
        p.write_bytes(raw)
    additions = []
    for name in PRODUCT:
        dest = root / (JAVA + TEXT + name)
        require(dest.parent.resolve() == dest.parent and not dest.exists(), 'new source collision')
        with dest.open('xb') as out:
            out.write(source[name].read_bytes())
        additions.append(dest)
    projected = scratch / 'projected'
    projected.mkdir()
    script, captures, phase, trace = phases['install'](root, projected, proof,
                                                       owners | witness)
    step('ordinary-cue-real-exoplayer-assemble', command + ['--no-build-cache',
         '--init-script', script, '--init-script', phase,
         ':lib-exoplayer:assembleRelease'], root, env, work / 'logs', deadline, 600)
    after = ops['archive'](aar)
    proof['intermediate_family'](root, aar, after[1][0], owners, 'ordinary-cue-after')
    config = proof['load_capture'](captures, 'lib-exoplayer', root, Path(env['ANDROID_HOME']))
    require(all(str(p) in config['sources'] for p in (*writes, *additions)), 'actual Javac inputs')
    def family_bytes(jar):
        classes = proof['class_bytes'](jar)
        return {n: classes[n] for n in proof['family'](classes, owners)}
    raw, packed = phases['snapshot'](root, aar, proof, ops, owners | witness,
                                     'ordinary-cue-projected')
    new_phase = phases['validate'](trace, raw, packed)
    require(old_phase['recipeSha256'] == new_phase['recipeSha256'] and
            old_phase['transformerClassSha256'] == new_phase['transformerClassSha256'],
            'ordinary cue recipe or transformer drift')
    new_siblings, new_raw_jar = phases['raw_sibling_archive'](
        root, aar, config, new_phase, after[1][0], 'ordinary-cue-projected')
    phases['unchanged_siblings'](proof, old_siblings, new_siblings, owners)
    new_family = {n: new_siblings[n] for n in proof['family'](new_siblings, owners)}
    replay_new = phases['replay'](proof, 'ordinary-cue-replay-new', config,
        [*writes, *additions], new_raw_jar, owners, scratch, env, step,
        work / 'logs', deadline, root, new_family)
    require(replay_old == family_bytes(before[0]) and replay_new == family_bytes(after[0]),
            'exact independent Exo class family byte witness')
    require(set(replay_new) == set(replay_old) | ADDED and ADDED.isdisjoint(replay_old),
            'exact new class inventory')
    changed = {n for n in replay_old if replay_old[n] != replay_new[n]}
    require(REQUIRED <= changed <= proof['family'](replay_old, OLD_OWNERS), 'reviewed family delta')
    ops['delta'](before[1], after[1], ADDED, changed)
    require(others == {n: sha(p) for n, p in aars.items() if n != 'lib-exoplayer'}, 'other AAR drift')
    print('ORDINARY_CUE_EXACT_CLASS_DELTA', json.dumps({'added': sorted(ADDED), 'changed': sorted(changed)},
          sort_keys=True), flush=True)
    jar = scratch / 'actual-exoplayer.jar'
    jar.write_bytes(after[0])
    shas = {n: sha(p) for n, p in aars.items()}
    def local_step(label, cmd, cwd, clean):
        step(label, cmd, cwd, clean, work / 'logs', deadline, 90)
        return (work / 'logs' / (label + '.log')).read_text(encoding='utf-8')
    run_local(src, scratch, env['JAVA_HOME'], env, local_step, jar=jar)
    require(shas == {n: sha(p) for n, p in aars.items()}, 'AAR drift during contract')
    print('PASS_ORDINARY_CUE_REAL_AAR_STRICT_REPLAY', len(ADDED), len(changed), flush=True)
    return {'added': ADDED, 'shas': shas}


def verify(src, root, work, aars, env, deadline, producer, position, state):
    require(state['shas'] == {n: position['sha'](p) for n, p in aars.items()}, 'AAR drift before test')
    module = root / 'libraries/exoplayer'
    dest = module / 'src/test/java' / (TEST.replace('.', '/') + '.java')
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open('xb') as out:
        out.write(files(src)['OrdinaryCueRendererTest.java'].read_bytes())
    deps = runpy.run_path(str(fixed(src, 'migration/prepare-gradle-deps.py', DEPS)))
    agent = runpy.run_path(str(fixed(src, 'migration/prepare-jacoco-agent.py', AGENT)))
    agent['verify'](src, root, env, position, 'lib-exoplayer')
    test_env = deps['offline_test_environment'](env)
    require('SECONDARY_TEXT_RELEASE_UNIT_TEST_MODEL_PRESENT' in (module / 'build.gradle.kts').read_text(),
            'fixed test model')
    command = position['font_helper'](src)['command'](test_env) + [
        ':lib-exoplayer:testReleaseUnitTest', '--tests', TEST]
    label = 'ordinary-cue-real-renderer-junit'
    agent['run_test_step'](producer, label, command, root, test_env, work / 'logs', deadline, 600,
                           'lib-exoplayer', (TEST,))
    log = work / 'logs' / (label + '.log')
    agent['verify'](src, root, env, position, 'lib-exoplayer', log)
    position['selection_helper'](src)['verify_runtime_log'](log)
    deps['verify_sdk'](env)
    reports = list(module.rglob('TEST-' + TEST + '.xml'))
    require(len(reports) == 1, 'JUnit report')
    report = ET.parse(reports[0]).getroot()
    rows = report.findall('testcase')
    require(len(rows) == len(CASES) == int(report.get('tests', '0'))
            and {row.get('name') for row in rows} == CASES
            and all(int(report.get(k, '0')) == 0 for k in ('errors', 'failures', 'skipped'))
            and all(row.get('classname') == TEST and all(row.find(k) is None
                    for k in ('error', 'failure', 'skipped')) for row in rows), 'JUnit result')
    require(state['shas'] == {n: position['sha'](p) for n, p in aars.items()}, 'AAR drift during test')
    print('PASS_ORDINARY_CUE_REAL_RENDERER_JUNIT', len(CASES), 'SAMPLE_STREAM_FIXTURE_NOT_FULL_PLAYER_OR_DEVICE',
          flush=True)


if __name__ == '__main__':
    require(len(sys.argv) == 3 and sys.argv[1] == '--local',
            'usage: adopt-ordinary-cue.py --local <source-root>')
    local(Path(sys.argv[2]).resolve())
