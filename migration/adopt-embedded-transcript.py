#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Adopt selected, actually decoded embedded text after the previous AAR gates."""
import hashlib
import json
import os
import re
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

BASE = 'migration/embedded-transcript/'
COMMON = 'androidx/media3/common/text/'
EXO = 'androidx/media3/exoplayer/'
TEXT = EXO + 'text/'
JAVA = 'src/main/java/'
SOURCES = {
    'EmbeddedSubtitleCapture.java': 'fa16dab0538e0f1f1fc36d7049216081e5cbf0ed',
    'EmbeddedSubtitleListener.java': '21ff07c27641fe6ed1f6cefdeef530942528f0d9',
    'EmbeddedTranscriptStore.java': 'c3384fe6ea480a25fecf632e9a03f1c65cb32716',
    'TranscriptPlaybackAccess.java': '861879cbb566b920ef9a936ac96f2aabb8de799e',
    'SubtitleContent.java': 'a419149495c58dc03a1b1d2a04837be96f2095dd',
    'SubtitleTranscriptSession.java': 'd61d3aea5b0b5991f4f5b2d6faf96fd4f06952fc',
    'EmbeddedTranscriptContract.java': 'e445a3b53f90d62b24c5b25ff49857173d540e28',
    'EmbeddedSubtitleCaptureTest.java': '79e0c06e375e0ebefd52a2baa2e47ceb12be6f26',
}
PORT = '8a4f3a3a7a52b443360f12df4455f6f7491f07ab'
PROOF = '88d9a7378ef3b3e5a5f068fa94132267c60d5e58'
PACKAGE_PROOF = 'b81865f1ffddeb67bdb58d51aef88b28cb300086'
OLD_OWNERS = {'lib-common': {COMMON + 'SubtitleContent'},
              'lib-exoplayer': {EXO + 'ExoPlayerImpl', TEXT + 'TextRenderer', TEXT + 'SubtitleTranscriptSession'}}
NEW_OWNERS = {'lib-common': OLD_OWNERS['lib-common'],
              'lib-exoplayer': OLD_OWNERS['lib-exoplayer'] | {TEXT + n for n in
                  ('EmbeddedSubtitleCapture', 'EmbeddedSubtitleListener', 'EmbeddedTranscriptStore')} |
                  {EXO + 'TranscriptPlaybackAccess'}}
PURE = {TEXT + n + '.class' for n in ('EmbeddedTranscriptStore', 'EmbeddedTranscriptStore$1',
                                     'EmbeddedTranscriptStore$Slot', 'EmbeddedTranscriptStore$Ticket')}
ADDED = PURE | {TEXT + n + '.class' for n in ('EmbeddedSubtitleCapture', 'EmbeddedSubtitleListener')} | {EXO + 'TranscriptPlaybackAccess.class'}
REPLACED = {'lib-common': {COMMON + 'SubtitleContent$Builder.class'},
            'lib-exoplayer': {EXO + 'ExoPlayerImpl.class', TEXT + 'TextRenderer.class', TEXT + 'SubtitleTranscriptSession.class'}}
OLD = {'SubtitleContent.java': '0d7257858d99c519bda112aa7e3d33f34ee02064',
       'SubtitleTranscriptSession.java': 'a1a5da4e45d418f0fa47644b1bb87ff2a175b8ea'}
TEST_CLASS = TEXT.replace('/', '.') + 'EmbeddedSubtitleCaptureTest'
CASES = {'actualRendererUsesSelectedFormatAndPeriodClock', 'canceledDuringConsumingReadNeverPublishes',
         'sameUidDifferentWindowSequenceRejected', 'exactSelectedFormatsRejectAmbiguity'}
MARKER = 'PASS_EMBEDDED_TRANSCRIPT_LOCAL 47 PERIOD_MAPPING_AND_TICKET_NOT_ANDROID_RENDERER'
DEPS = 'b086f2486a2d0cd7ecbdfc61189c5544626eedfb'
AGENT = '7d33c31b19ea5c614c8e97c1a1089ed292ca118b'
PREVIOUS = {'subtitle-content': ('9d839893cb2daed73d24a6678310d4b6bd284a3c', 'run_contract'),
            'subtitle-transcript': ('396937ecbe599ed64f7c67d038856b65f8f2fbab', 'contract')}
MEDIA = {
    'exoplayer/src/main/java/' + EXO + 'BaseRenderer.java': 'fb63a3f3790f85cf70fe3fdd80952489a438f534',
    'exoplayer/src/main/java/' + EXO + 'RendererHolder.java': '7bf617d2789b0cc5c71ff9bfd23f2abf461262f3',
    'exoplayer/src/main/java/' + EXO + 'source/MergingMediaPeriod.java': '26e729bdb92a5591e253f732bd7067ed9e159376',
    'extractor/src/main/java/androidx/media3/extractor/text/CueDecoder.java': '7329de0d0981cdf9e330f62f532090fb0285866b',
    'extractor/src/main/java/androidx/media3/extractor/text/SubtitleTranscodingTrackOutput.java': 'a54ce0cb06786c3920b48c0f2670185243453a06',
    'extractor/src/main/java/androidx/media3/extractor/mkv/MatroskaExtractor.java': '9320c06c7683adc4d6485d71f52c13ec2e371242',
}


def require(ok, message):
    if not ok:
        raise RuntimeError('embedded transcript: ' + message)


def blob(raw):
    return hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()


def fixed(root, path, oid):
    p = root / path
    require(p.is_file() and p.resolve() == p and blob(p.read_bytes()) == oid, 'source identity ' + path)
    return p


def sources(src):
    return {n: fixed(src, BASE + n, oid) for n, oid in SOURCES.items()}


def preflight(src):
    sources(src)
    fixed(src, BASE + 'port.json', PORT)
    fixed(src, 'migration/libass-state/verify-class-delta.py', PROOF)
    fixed(src, BASE + 'verify-package.py', PACKAGE_PROOF)
    host = 'app/src/main/java/com/fongmi/android/tv/player/'
    fixed(src, host + 'exo/ExoPlayerSession.java', '1361170eb1591ddccdca79251fd6cd6d0b17da9c')
    engine = fixed(src, host + 'exo/ExoPlayerEngine.java', '968e64bc90344a0053b2b1783ac5d42d5ac06489').read_text(encoding='utf-8')
    require('getContent(' in engine, 'missing real TV content consumer')
    print('PASS_EMBEDDED_TRANSCRIPT_FIXED_SOURCE_CONSUMER_NOT_HOST_JAVAC', flush=True)


def contract(src, scratch, java_home, env, step, jars=()):
    files = sources(src)
    clean = dict(env, LC_ALL='C.UTF-8')
    for key in ('JAVA_TOOL_OPTIONS', '_JAVA_OPTIONS', 'JDK_JAVA_OPTIONS', 'CLASSPATH'):
        clean.pop(key, None)
    classes = scratch / 'classes'
    classes.mkdir()
    java_home = Path(java_home).resolve()
    cmd = [java_home / 'bin/javac', '--release', '8', '-encoding', 'UTF-8',
           '-Xlint:all,-options', '-Werror', '-d', classes]
    expected = {TEXT + n + '.class' for n in ('EmbeddedTranscriptContract', 'EmbeddedTranscriptContract$Period')}
    if jars:
        cmd += ['-classpath', os.pathsep.join(map(str, jars))]
    else:
        cmd += [files['SubtitleContent.java'], files['EmbeddedTranscriptStore.java']]
        expected |= PURE | {COMMON + n + '.class' for n in ('SubtitleContent', 'SubtitleContent$1',
                          'SubtitleContent$Builder', 'SubtitleContent$Entry', 'SubtitleContent$State')}
    step('embedded-transcript-contract-javac', cmd + [files['EmbeddedTranscriptContract.java']], scratch, clean)
    require({p.relative_to(classes).as_posix() for p in classes.rglob('*.class')} == expected, 'contract classes')
    raw = step('embedded-transcript-contract-jvm', [java_home / 'bin/java', '-ea', '-cp',
        os.pathsep.join(map(str, (classes, *jars))), TEXT.replace('/', '.') + 'EmbeddedTranscriptContract'], scratch, clean)
    require(raw.splitlines().count(MARKER) == 1, 'contract result absent')


def local(src):
    javac = shutil.which('javac')
    require(javac is not None, 'JDK absent')
    def step(label, command, cwd, env):
        result = subprocess.run(list(map(str, command)), cwd=cwd, env=env, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60, check=True)
        print(result.stdout, end='', flush=True)
        return result.stdout
    with tempfile.TemporaryDirectory(prefix='embedded-transcript-local-') as temp:
        contract(src, Path(temp).resolve(), Path(javac).resolve().parent.parent, os.environ, step)


def class_proof(src, scratch):
    # Reuse the already accepted actual-task observer and strict independent
    # javac implementation. Only expand its fixed module enumeration.
    raw = fixed(src, 'migration/libass-state/verify-class-delta.py', PROOF).read_bytes()
    for old, new in (
        (b"modules in (('lib-extractor', 'lib-exoplayer'), ('lib-ui',))",
         b"modules in (('lib-extractor', 'lib-exoplayer'), ('lib-ui',), ('lib-common', 'lib-exoplayer'))"),
        (b"module in ('lib-exoplayer', 'lib-extractor', 'lib-ui')",
         b"module in ('lib-exoplayer', 'lib-extractor', 'lib-ui', 'lib-common')"),
    ):
        require(raw.count(old) == 1, 'compiler proof module enumeration drift')
        raw = raw.replace(old, new, 1)
    path = scratch / 'verify-embedded-javac.py'
    with path.open('xb') as stream:
        stream.write(raw)
    return runpy.run_path(str(path))


def exact_family_delta(old, new, replay_old, replay_new, added, required):
    require(old == replay_old and new == replay_new,
            'actual embedded AAR family differs from independently compiled source')
    require(set(old).isdisjoint(added) and set(new) == set(old) | added,
            'embedded independently compiled family inventory drift')
    changed = {n for n in old if old[n] != new[n]}
    require(required <= changed, 'required embedded consumer byte delta missing')
    return changed


def family_selftest(ops):
    # A nested compiler member is admissible only if both exact source
    # witnesses agree. The original whole-AAR check still rejects changes
    # outside the fixed families, missing members and nonclass/native drift.
    before = {'owner.class': b'old', 'owner$1.class': b'old-inner'}
    after = {'owner.class': b'new', 'owner$1.class': b'new-inner', 'new.class': b'new-type'}
    added, required = {'new.class'}, {'owner.class'}
    changed = exact_family_delta(before, after, dict(before), dict(after), added, required)
    require(changed == {'owner.class', 'owner$1.class'}, 'nested family selftest')
    bad = [
        (before, after, dict(before, **{'owner$1.class': b'other'}), after),
        (before, after, before, dict(after, **{'owner$1.class': b'other'})),
        (before, dict(after, **{'unexpected.class': b'new'}), before,
         dict(after, **{'unexpected.class': b'new'})),
        (before, {n: v for n, v in after.items() if n != 'owner$1.class'}, before,
         {n: v for n, v in after.items() if n != 'owner$1.class'}),
        (before, dict(after, **{'owner.class': b'old'}), before,
         dict(after, **{'owner.class': b'old'})),
    ]
    for args in bad:
        try:
            exact_family_delta(*args, added, required)
        except RuntimeError:
            continue
        raise RuntimeError('embedded transcript: family witness negative control accepted')
    left = ({**before, 'other.class': b'keep'}, {'manifest': b'same'}, {'jni': b'same'})
    right = ({**after, 'other.class': b'keep'}, {'manifest': b'same'}, {'jni': b'same'})
    ops['delta'](left, right, added, changed)
    for mutant in ((dict(right[0], **{'other.class': b'drift'}), *right[1:]),
                   (right[0], {'manifest': b'drift'}, right[2]),
                   (right[0], right[1], {'jni': b'drift'})):
        try:
            ops['delta'](left, mutant, added, changed)
        except RuntimeError:
            continue
        raise RuntimeError('embedded transcript: whole AAR negative control accepted')
    print('PASS_EMBEDDED_TRANSCRIPT_EXACT_FAMILY_SELFTEST', 2, len(bad) + 3, flush=True)


def adopt(src, root, work, aars, env, deadline, producer, position, prior, backups):
    preflight(src)
    files = sources(src)
    sha = position['sha']
    require(prior['shas'] == {n: sha(p) for n, p in aars.items()}, 'prior AAR drift')
    for path, oid in MEDIA.items():
        fixed(root, 'libraries/' + path, oid)
    plan = json.loads(fixed(src, BASE + 'port.json', PORT).read_text(encoding='utf-8'))
    require(plan['repository'] == 'FongMi/media' and plan['commit'] == '3c2cbe8ac742c2fe15eff52f03eeb3b1b648848d', 'media revision')
    require({p['path'] for p in plan['patches']} == {'libraries/exoplayer/' + JAVA + EXO + 'ExoPlayerImpl.java',
                                                   'libraries/exoplayer/' + JAVA + TEXT + 'TextRenderer.java'}, 'patch scope')
    writes = {}
    for p in plan['patches']:
        target = fixed(root, p['path'], p['base'])
        text = target.read_text(encoding='utf-8')
        for old, new in p['edits']:
            require(text.count(old) == 1, 'patch anchor ' + p['path'])
            text = text.replace(old, new, 1)
        raw = text.encode('utf-8')
        require(blob(raw) == p['result'], 'patch result ' + p['path'])
        writes[target] = raw
    for name, oid in OLD.items():
        prefix = 'libraries/common/' + JAVA + COMMON if name == 'SubtitleContent.java' else 'libraries/exoplayer/' + JAVA + TEXT
        writes[fixed(root, prefix + name, oid)] = files[name].read_bytes()
    additions = {}
    for name in ('EmbeddedSubtitleCapture.java', 'EmbeddedSubtitleListener.java', 'EmbeddedTranscriptStore.java', 'TranscriptPlaybackAccess.java'):
        prefix = EXO if name == 'TranscriptPlaybackAccess.java' else TEXT
        target = root / ('libraries/exoplayer/' + JAVA + prefix + name)
        require(not target.exists() and target.parent.resolve() == target.parent, 'new source collision')
        additions[target] = files[name].read_bytes()
    font = position['font_helper'](src)
    ops = font['helper'](src, font['OPS'], font['OPS_BLOB'])
    # The full entry already created separate byte-exact rollback copies.
    # They are the immutable comparison inputs, not the Gradle output paths.
    package = runpy.run_path(str(fixed(src, BASE + 'verify-package.py', PACKAGE_PROOF)))
    require(set(backups)==set(REPLACED), 'original AAR reference inventory')
    for n, original_path in backups.items():
        require(original_path == work / ('embedded-transcript-prior-' + n + '.aar'),
                'original AAR reference path '+n)
        package['fixed_reference'](original_path, aars[n], prior['shas'][n])
        require(sha(aars[n]) == prior['shas'][n], 'live original AAR drift '+n)
    before = {n: ops['archive'](backups[n]) for n in REPLACED}
    require(ADDED.isdisjoint(before['lib-exoplayer'][1][0]), 'class collision')
    others = {n: sha(p) for n, p in aars.items() if n not in REPLACED}
    family_selftest(ops)
    package['selftest']()
    package['rebuild_selftest'](ops)
    scratch = work / 'embedded-transcript-real-aar-test'
    scratch.mkdir()
    proof = class_proof(src, scratch)
    sdk = Path(env['ANDROID_HOME'])
    step = producer['run_step']
    logs = work / 'logs'
    clean = dict(env, LC_ALL='C.UTF-8')
    for key in ('JAVA_TOOL_OPTIONS', '_JAVA_OPTIONS', 'JDK_JAVA_OPTIONS', 'CLASSPATH'):
        clean.pop(key, None)
    command = font['command'](env)
    if '--offline' not in command:
        command.append('--offline')
    modules = ('lib-common', 'lib-exoplayer')
    old_paths, new_paths, prior_raw = {}, {}, {}
    for n in modules:
        prefix = root / 'libraries' / n.removeprefix('lib-') / JAVA
        old_paths[n] = sorted(p for p in writes if p.is_relative_to(prefix))
        new_paths[n] = sorted(p for p in (*writes, *additions) if p.is_relative_to(prefix))
        require({p.relative_to(prefix).as_posix().removesuffix('.java') for p in old_paths[n]} == OLD_OWNERS[n]
                and {p.relative_to(prefix).as_posix().removesuffix('.java') for p in new_paths[n]} == NEW_OWNERS[n],
                'fixed compiler owner/source inventory ' + n)
        prior_raw[n] = package['prior_raw'](root, aars[n], OLD_OWNERS[n], proof)
        packaged = {k: v for k, v in before[n][1][0].items()
                    if proof['family']({k}, OLD_OWNERS[n])}
        package['report'](n + '-prior', prior_raw[n], packaged)
    renderer = root / 'libraries/exoplayer' / JAVA / (TEXT + 'TextRenderer.java')
    for raw in (renderer.read_bytes(), writes[renderer]):
        text = raw.decode('utf-8')
        require(re.search(r'@Retention\(RetentionPolicy\.SOURCE\)\s+@Target\(TYPE_USE\)\s+'
                          r'@IntDef\(\{[^}]+\}\)\s+private @interface ReplacementState \{\}', text),
                'fixed TextRenderer SOURCE-retention typedef changed')
    # Capture and replay original tasks BEFORE changing common or exoplayer;
    # the old Exo compiler classpath must not silently use the new common jar.
    baseline = scratch / 'baseline'
    baseline.mkdir()
    def actual_assemble(folder, owners, label):
        script, captures = proof['capture_script'](root, folder, modules=modules)
        packaging = package['capture'](root, folder, owners, aars)
        # Force the real compiler, annotations, sync and bundle actions only
        # for these modules. Same Gradle graph; no source/flag substitutions.
        tasks = [item for n in modules for task in ('compileReleaseJavaWithJavac',
                 'extractReleaseAnnotations', 'syncReleaseLibJars', 'bundleReleaseAar')
                 for item in (':' + n + ':' + task, '--rerun')]
        start = {n: sha(p) for n, p in aars.items()}
        require(start == prior['shas'], 'original AAR bytes changed before real assembly '+label)
        step(label, command + ['--no-build-cache', '--init-script', script,
             '--init-script', packaging, *tasks], root, clean, logs, deadline, 600)
        for n in modules:
            package['verify_bundle'](folder, n, root, aars[n], start[n])
        require(others == {n: sha(p) for n,p in aars.items() if n not in REPLACED},
                'unrelated AAR changed during actual assembly '+label)
        return captures
    captures = actual_assemble(baseline, OLD_OWNERS, 'embedded-transcript-original-actual-assemble')
    # A real bundle task writes its own output. Compare the rebuilt witness to
    # the independent, original SHA-bound reference, never update prior shas.
    rebuilt, verdicts = {}, {}
    rebuilt_shas = {n: sha(aars[n]) for n in modules}
    for n in modules:
        rebuilt[n], verdicts[n] = package['compare_rebuild'](
            n, backups[n], aars[n], prior['shas'][n], ops)
    require(all(verdicts.values()), 'original AAR replay member/container drift '+str(verdicts))
    def family(jar, owners):
        entries = proof['class_bytes'](jar)
        return {n: entries[n] for n in proof['family'](entries, owners)}
    original = {}
    for n in modules:
        baseline_aar = rebuilt[n]
        config = proof['load_capture'](captures, n, root, sdk)
        require(all(str(p) in config['sources'] for p in old_paths[n]), 'actual old Javac membership ' + n)
        replay = proof['source_replay']('embedded-original-' + n, config, old_paths[n],
            before[n][0], OLD_OWNERS[n], baseline, clean, step, logs, deadline, root, n)
        original[n], actual_raw = package['verify'](baseline, n, OLD_OWNERS[n],
            baseline_aar, replay, proof)
        package['report'](n + '-prior-versus-same-task-raw', prior_raw[n], actual_raw)
        require(prior_raw[n] == actual_raw and original[n] == family(before[n][0], OLD_OWNERS[n]),
                'prior AAR/raw not reproduced by original fixed compiler and packager ' + n)
    # Re-establish the exact original container bytes before any source edit.
    # The full entry retains the same originals for its failure rollback.
    for n in modules:
        package['fixed_reference'](backups[n], aars[n], prior['shas'][n])
        require(sha(aars[n]) == rebuilt_shas[n] and ops['archive'](aars[n]) == rebuilt[n],
                'rebuilt AAR drift after compiler witness '+n)
        shutil.copyfile(backups[n], aars[n])
    require(prior['shas'] == {n: sha(p) for n,p in aars.items()},
            'exact prior AAR bytes not restored before source projection')
    print('PASS_EMBEDDED_TRANSCRIPT_ORIGINAL_AAR_BYTES_RESTORED',len(modules),flush=True)
    for target, raw in writes.items():
        target.write_bytes(raw)
    for target, raw in additions.items():
        with target.open('xb') as out:
            out.write(raw)
    projected = scratch / 'projected'
    projected.mkdir()
    captures = actual_assemble(projected, NEW_OWNERS, 'embedded-transcript-real-aar-assemble')
    jars = []
    verified_changes = {}
    for n in modules:
        outputs = [p for p in (root / 'libraries' / n.removeprefix('lib-')).rglob(n + '-release.aar') if 'outputs' in p.parts]
        require(outputs == [aars[n]], 'actual AAR identity ' + n)
        after = ops['archive'](aars[n])
        added = ADDED if n == 'lib-exoplayer' else set()
        # Record the real inventory BEFORE any strict delta rejection.
        proof['report'](n + '-embedded-transcript', before[n], after, added, REPLACED[n])
        config = proof['load_capture'](captures, n, root, sdk)
        require(all(str(p) in config['sources'] for p in new_paths[n]), 'actual new Javac membership ' + n)
        replay = proof['source_replay']('embedded-projected-' + n, config, new_paths[n],
            before[n][0], NEW_OWNERS[n], projected, clean, producer['run_step'], logs, deadline, root, n)
        replay_packaged, _ = package['verify'](projected, n, NEW_OWNERS[n], after, replay, proof)
        changed = exact_family_delta(family(before[n][0], OLD_OWNERS[n]),
            family(after[0], NEW_OWNERS[n]), original[n], replay_packaged, added, REPLACED[n])
        # No family or prefix exemption: only the independently reproduced
        # concrete changed names may differ; enforce every original class,
        # all jar metadata, every native/resource member and other AAR bytes.
        ops['delta'](before[n][1], after[1], added, changed)
        verified_changes[n] = sorted(changed)
        print('PASS_EMBEDDED_TRANSCRIPT_EXACT_CLASS_REPLAY', n,
              json.dumps(verified_changes[n], sort_keys=True), flush=True)
        jar = scratch / (n + '.jar')
        jar.write_bytes(after[0])
        jars.append(jar)
    require(all(p.read_bytes() == raw for p, raw in {**writes, **additions}.items()),
            'projected source drift after assembly/replay')
    require(others == {n: sha(p) for n, p in aars.items() if n not in REPLACED}, 'unrelated AAR drift')
    shas = {n: sha(p) for n, p in aars.items()}
    def step(label, cmd, cwd, clean):
        label = 'embedded-recheck-' + label
        producer['run_step'](label, cmd, cwd, clean, work / 'logs', deadline, 60)
        return (work / 'logs' / (label + '.log')).read_text(encoding='utf-8')
    contract(src, scratch, env['JAVA_HOME'], env, step, jars=jars)
    for name, (oid, method) in PREVIOUS.items():
        helper = runpy.run_path(str(fixed(src, 'migration/adopt-' + name + '.py', oid)))
        folder = scratch / name
        folder.mkdir()
        helper[method](src, folder, env['JAVA_HOME'], env, step, jars=jars)
    require(shas == {n: sha(p) for n, p in aars.items()}, 'AAR drift during contracts')
    for n in modules:
        package['fixed_reference'](backups[n], aars[n], prior['shas'][n])
    print('PASS_EMBEDDED_TRANSCRIPT_REAL_AAR_STRICT_DELTA', len(ADDED), sum(map(len, verified_changes.values())), 47, 20, 59,
          'NOT_REAL_DEVICE_OR_COMPLETE_TRANSCRIPT', flush=True)
    return {'shas': shas, 'added': ADDED}


def verify(src, root, work, aars, env, deadline, producer, position, state):
    require(state['shas'] == {n: position['sha'](p) for n, p in aars.items()}, 'AAR drift before JUnit')
    files = sources(src)
    deps = runpy.run_path(str(fixed(src, 'migration/prepare-gradle-deps.py', DEPS)))
    agent = runpy.run_path(str(fixed(src, 'migration/prepare-jacoco-agent.py', AGENT)))
    agent['verify'](src, root, env, position, 'lib-exoplayer')
    test_env = deps['offline_test_environment'](env)
    module = root / 'libraries/exoplayer'
    require('SECONDARY_TEXT_RELEASE_UNIT_TEST_MODEL_PRESENT' in (module / 'build.gradle.kts').read_text(encoding='utf-8'), 'fixed test model')
    target = module / 'src/test/java' / (TEST_CLASS.replace('.', '/') + '.java')
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open('xb') as out:
        out.write(files['EmbeddedSubtitleCaptureTest.java'].read_bytes())
    cases = {TEST_CLASS: CASES}
    for name, (oid, _) in PREVIOUS.items():
        helper = runpy.run_path(str(fixed(src, 'migration/adopt-' + name + '.py', oid)))
        clazz = helper['TEST_CLASS']
        fixed(module, 'src/test/java/' + clazz.replace('.', '/') + '.java', helper['TEST_BLOB'])
        cases[clazz] = helper['CASES']
    command = position['font_helper'](src)['command'](test_env) + [':lib-exoplayer:testReleaseUnitTest']
    for clazz in cases:
        command += ['--tests', clazz]
    label = 'embedded-transcript-real-android-junit'
    agent['run_test_step'](producer, label, command, root, test_env, work / 'logs', deadline, 600, 'lib-exoplayer', tuple(cases))
    log = work / 'logs' / (label + '.log')
    agent['verify'](src, root, env, position, 'lib-exoplayer', log)
    position['selection_helper'](src)['verify_runtime_log'](log)
    deps['verify_sdk'](env)
    for clazz, expected in cases.items():
        reports = list(module.rglob('TEST-' + clazz + '.xml'))
        require(len(reports) == 1, 'actual JUnit report ' + clazz)
        report = ET.parse(reports[0]).getroot()
        rows = report.findall('testcase')
        require(len(rows) == len(expected) == int(report.get('tests', '0')) and {row.get('name') for row in rows} == expected
                and all(int(report.get(k, '0')) == 0 for k in ('errors', 'failures', 'skipped'))
                and all(row.get('classname') == clazz and all(row.find(k) is None for k in ('error', 'failure', 'skipped')) for row in rows),
                'actual JUnit failure ' + clazz)
    require(state['shas'] == {n: position['sha'](p) for n, p in aars.items()}, 'AAR drift during JUnit')
    print('PASS_EMBEDDED_TRANSCRIPT_REAL_ANDROID_JUNIT', sum(map(len, cases.values())),
          'SYNTHETIC_CUE_STREAM_REAL_RENDERER_AND_PREVIOUS_TESTS_NOT_DEVICE', flush=True)


if __name__ == '__main__':
    require(len(sys.argv) == 3 and sys.argv[1] == '--local', 'usage: adopt-embedded-transcript.py --local <candidate-source-root>')
    local(Path(sys.argv[2]).resolve())
