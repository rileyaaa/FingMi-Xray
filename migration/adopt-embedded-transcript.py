#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Adopt selected, actually decoded embedded text after the previous AAR gates."""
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
DEPS = '651d634ac0565d781fa525f06d802d52b453c6c1'
AGENT = 'b9ef646f38ceaccd61a1345c1aae0388c6ebb436'
PREVIOUS = {'subtitle-content': ('7dbaa859223165a0be72d3928b22a6557a035a3e', 'run_contract'),
            'subtitle-transcript': ('f655f8d15f2f270c463e0b3fc14506a9b9f09a76', 'contract')}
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


def adopt(src, root, work, aars, env, deadline, producer, position, prior):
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
    before = {n: ops['archive'](aars[n]) for n in REPLACED}
    require(ADDED.isdisjoint(before['lib-exoplayer'][1][0]), 'class collision')
    others = {n: sha(p) for n, p in aars.items() if n not in REPLACED}
    for target, raw in writes.items():
        target.write_bytes(raw)
    for target, raw in additions.items():
        with target.open('xb') as out:
            out.write(raw)
    command = font['command'](env)
    if '--offline' not in command:
        command.append('--offline')
    producer['run_step']('embedded-transcript-real-aar-assemble', command +
        [':lib-common:assembleRelease', ':lib-exoplayer:assembleRelease'], root, env, work / 'logs', deadline, 600)
    scratch = work / 'embedded-transcript-real-aar-test'
    scratch.mkdir()
    jars = []
    for n, replaced in REPLACED.items():
        outputs = [p for p in (root / 'libraries' / n.removeprefix('lib-')).rglob(n + '-release.aar') if 'outputs' in p.parts]
        require(outputs == [aars[n]], 'actual AAR identity ' + n)
        after = ops['archive'](aars[n])
        ops['delta'](before[n][1], after[1], ADDED if n == 'lib-exoplayer' else set(), replaced)
        jar = scratch / (n + '.jar')
        jar.write_bytes(after[0])
        jars.append(jar)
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
    print('PASS_EMBEDDED_TRANSCRIPT_REAL_AAR_STRICT_DELTA', len(ADDED), 4, 47, 20, 59,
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
