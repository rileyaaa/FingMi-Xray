#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Whole-file subtitle reader; actual AAR and Android parser tests stay mandatory."""
import hashlib
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

BASE = 'migration/subtitle-content/'
COMMON = 'androidx/media3/common/text/'
EXO = 'androidx/media3/exoplayer/text/'
MPV = 'androidx/media3/mpvplayer/'
SOURCES = {
    'lib-common': (COMMON, {'SubtitleContent.java': '0d7257858d99c519bda112aa7e3d33f34ee02064',
                            'SubtitleContentLoader.java': '6505967032b898ca5c1975215444ac0923604bb9'}),
    'lib-exoplayer': (EXO, {'SubtitleFileBytes.java': 'f2f303446a097dc289eb7a34eeb964d41231aabb',
                            'DefaultSubtitleContentLoader.java': '05c6d0f6708d697d29c2ef2de5a7a903af8a0de8'}),
    'lib-mpvplayer': (MPV, {'MpvSubtitleContentLoader.java': '19c71a25becda4f3915aafa0e64fb0f99bd72a59'}),
}
ADDED = {
    'lib-common': {COMMON + n + '.class' for n in ('SubtitleContent', 'SubtitleContent$State',
                   'SubtitleContent$Entry', 'SubtitleContent$Builder', 'SubtitleContent$1', 'SubtitleContentLoader')},
    'lib-exoplayer': {EXO + n + '.class' for n in ('SubtitleFileBytes', 'DefaultSubtitleContentLoader',
                      'DefaultSubtitleContentLoader$1', 'DefaultSubtitleContentLoader$CaptureParser')},
    'lib-mpvplayer': {MPV + 'MpvSubtitleContentLoader.class'},
}
CONTRACT = 'SubtitleContentContract.java'
CONTRACT_BLOB = 'ca7e96b57e6f613d6e5110514f86a57a25f10ae5'
TEST = 'DefaultSubtitleContentLoaderTest.java'
TEST_BLOB = '71dec36ee750422896115afab73ea1d7ffcc0d29'
TEST_CLASS = 'androidx.media3.exoplayer.text.DefaultSubtitleContentLoaderTest'
CASES = {'realSubripTimingAndUnicode', 'realWebvttAndSsaParsers',
         'sourceMimeBeatsTranscodedTrackAndOpaqueUri', 'unsupportedDoesNotOpenAndOversizeCloses',
         'openFailureClosesAndInterruptedDoesNotOpen'}
MARKER = 'PASS_SUBTITLE_CONTENT_LOCAL 20 VALUE_AND_BOUNDED_IO_NOT_ANDROID_PARSER'
DEPS = 'b086f2486a2d0cd7ecbdfc61189c5544626eedfb'
AGENT = '7d33c31b19ea5c614c8e97c1a1089ed292ca118b'
MEDIA = {
    'common/src/main/java/androidx/media3/common/C.java': '4750bd5c042b0093155ae1793f703ac7401f0e52',
    'common/src/main/java/androidx/media3/common/Format.java': '741805e55f7c317431cb13d2b7f2ae425fe95e08',
    'common/src/main/java/androidx/media3/common/MediaItem.java': '8404c1cc968d432bb070c4a95e5f7cd570dcbdb7',
    'common/src/main/java/androidx/media3/common/text/Cue.java': '74e808c45f88648d91fa77bbbb6f475d6320c601',
    'datasource/src/main/java/androidx/media3/datasource/DataSourceInputStream.java': '61cfca5d7b3d40b4c4d2417b51c9fa605a158235',
    'datasource/src/main/java/androidx/media3/datasource/DataSpec.java': '5d0e52cee49672ab418d4c14bacda64ec39b34aa',
    'datasource/src/main/java/androidx/media3/datasource/ByteArrayDataSource.java': '560b079aeb2d8dad7ef536abac4804e9d9cf87aa',
    'extractor/src/main/java/androidx/media3/extractor/DefaultExtractorInput.java': '0a91430a75b08cd0633897eaf6f43ce5092fc766',
    'extractor/src/main/java/androidx/media3/extractor/DiscardingTrackOutput.java': '82d89d71b48335eb901f63e3fd1d6a694bd364d6',
    'extractor/src/main/java/androidx/media3/extractor/text/SubtitleExtractor.java': '41ff0d71c8cfffb0f19075e6b4f556e54d71d052',
    'extractor/src/main/java/androidx/media3/extractor/text/SubtitleParser.java': 'd040408e2e9e572b242c10a4a42a8b0d9cc6cf94',
    'extractor/src/main/java/androidx/media3/extractor/text/DefaultSubtitleParserFactory.java': 'c28351a6ea144540ba992ae9dd09add90a95dc43',
    'extractor/src/main/java/androidx/media3/extractor/text/CuesWithTiming.java': 'cb8a6ea8f00fdf2a7516b597658686f6e9c35e5f',
}


def require(ok, why):
    if not ok:
        raise RuntimeError('subtitle content: ' + why)


def fixed(root, path, oid):
    p = root / path
    require(p.is_file() and p.resolve() == p, 'missing or linked source ' + path)
    raw = p.read_bytes()
    require(hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest() == oid,
            'fixed blob drift ' + path)
    return p


def source_preflight(src):
    files = {}
    for _, names in SOURCES.values():
        for name, oid in names.items():
            files[name] = fixed(src, BASE + name, oid)
    files[CONTRACT] = fixed(src, BASE + CONTRACT, CONTRACT_BLOB)
    files[TEST] = fixed(src, BASE + TEST, TEST_BLOB)
    return files


def preflight(src):
    source_preflight(src)
    host = 'app/src/main/java/com/fongmi/android/tv/'
    loader = fixed(src, host + 'player/subtitle/SubtitleFileContent.java',
                   '6c1f7cc8de7fae9f5e7156ae8a55905573b8a6ad').read_text(encoding='utf-8')
    panel = fixed(src, host + 'ui/dialog/PlaybackContentPanel.java',
                  'eecf356bc57ddc7fe6d5193f23c33220011fcee7').read_text(encoding='utf-8')
    require(all(x in loader for x in ('implements MpvSubtitleContentLoader',
        'return new DefaultSubtitleContentLoader(factory).load(item, uri, format)',
        'ExoMediaSourceFactory.createDataSourceFactory(ExoUtil.extractHeaders(item), ExoUtil.extractAuth(item), proxy)',
        'SUPPORTED_SCHEMES.contains(UriUtil.scheme(uri))')) and all(x in panel for x in (
        'first.entries', 'SubtitleContent.Entry', 'entry.startTimeUs', 'entry.endTimeUs',
        'entry.image', 'entry.text', 'SubtitleContent.State.COMPLETE',
        'case LOADING', 'case ERROR', 'case UNSUPPORTED', 'case PARTIAL', 'case TRUNCATED')),
        'actual TV file/reader contract drift')
    print('PASS_SUBTITLE_CONTENT_FIXED_TV_SOURCE_NOT_HOST_JAVAC', flush=True)


def run_contract(src, scratch, java_home, env, step, jars=()):
    files = source_preflight(src)
    clean = dict(env, LC_ALL='C.UTF-8')
    for key in ('JAVA_TOOL_OPTIONS', '_JAVA_OPTIONS', 'JDK_JAVA_OPTIONS', 'CLASSPATH'):
        clean.pop(key, None)
    classes = scratch / 'classes'
    classes.mkdir()
    java_home = Path(java_home).resolve()
    cmd = [java_home / 'bin/javac', '--release', '8', '-encoding', 'UTF-8',
           '-Xlint:all,-options', '-Werror', '-d', classes]
    expected = {EXO + 'SubtitleContentContract.class', EXO + 'SubtitleContentContract$1.class'}
    if jars:
        cmd += ['-classpath', os.pathsep.join(map(str, jars)), files[CONTRACT]]
    else:
        cmd += [files['SubtitleContent.java'], files['SubtitleFileBytes.java'], files[CONTRACT]]
        expected |= (ADDED['lib-common'] - {COMMON + 'SubtitleContentLoader.class'}) | {EXO + 'SubtitleFileBytes.class'}
    step('subtitle-content-contract-javac', cmd, scratch, clean)
    require({p.relative_to(classes).as_posix() for p in classes.rglob('*.class')} == expected,
            'pure contract class inventory drift')
    log = step('subtitle-content-contract-jvm', [java_home / 'bin/java', '-ea', '-cp',
        os.pathsep.join(map(str, (classes, *jars))), 'androidx.media3.exoplayer.text.SubtitleContentContract'],
        scratch, clean)
    require(log.splitlines().count(MARKER) == 1, 'actual pure contract result absent')


def local(src):
    javac = shutil.which('javac')
    require(javac is not None, 'JDK absent')
    def step(label, cmd, cwd, env):
        result = subprocess.run(list(map(str, cmd)), cwd=cwd, env=env, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60, check=True)
        print(result.stdout, end='', flush=True)
        return result.stdout
    with tempfile.TemporaryDirectory(prefix='subtitle-content-local-') as temp:
        run_contract(src, Path(temp).resolve(), Path(javac).resolve().parent.parent, os.environ, step)


def adopt(src, root, work, aars, env, deadline, producer, position, prior):
    preflight(src)
    sha = position['sha']
    require(prior['shas'] == {n: sha(p) for n, p in aars.items()}, 'same-run AAR drift')
    for path, oid in MEDIA.items():
        fixed(root, 'libraries/' + path, oid)
    font = position['font_helper'](src)
    ops = font['helper'](src, font['OPS'], font['OPS_BLOB'])
    before = {n: ops['archive'](aars[n]) for n in SOURCES}
    others = {n: sha(p) for n, p in aars.items() if n not in SOURCES}
    for module, (package, names) in SOURCES.items():
        require(ADDED[module].isdisjoint(before[module][1][0]), 'source class collision ' + module)
        for name, oid in names.items():
            target = root / 'libraries' / module.removeprefix('lib-') / 'src/main/java' / package / name
            with target.open('xb') as out:
                out.write(fixed(src, BASE + name, oid).read_bytes())
    command = font['command'](env)
    if '--offline' not in command:
        command.append('--offline')
    producer['run_step']('subtitle-content-real-aar-assemble', command + [
        ':' + n + ':assembleRelease' for n in SOURCES], root, env, work / 'logs', deadline, 600)
    after = {n: ops['archive'](aars[n]) for n in SOURCES}
    for n in SOURCES:
        outputs = [p for p in (root / 'libraries' / n.removeprefix('lib-')).rglob(n + '-release.aar')
                   if 'outputs' in p.parts]
        require(outputs == [aars[n]], 'actual AAR output identity ' + n)
        ops['delta'](before[n][1], after[n][1], ADDED[n], set())
    require(others == {n: sha(p) for n, p in aars.items() if n not in SOURCES}, 'unrelated AAR drift')
    scratch = work / 'subtitle-content-real-aar-test'
    scratch.mkdir()
    jars = []
    for n in ('lib-common', 'lib-exoplayer'):
        jar = scratch / (n + '.jar')
        jar.write_bytes(after[n][0])
        jars.append(jar)
    def step(label, cmd, cwd, clean):
        producer['run_step'](label, cmd, cwd, clean, work / 'logs', deadline, 60)
        return (work / 'logs' / (label + '.log')).read_text(encoding='utf-8')
    shas = {n: sha(p) for n, p in aars.items()}
    run_contract(src, scratch, env['JAVA_HOME'], env, step, jars=tuple(jars))
    require(shas == {n: sha(p) for n, p in aars.items()}, 'AAR drift during JVM tests')
    print('PASS_SUBTITLE_CONTENT_REAL_AAR_STRICT_DELTA', 6, 4, 1, 20,
          'NOT_ANDROID_PARSER_OR_HOST_JAVAC', flush=True)
    return {'shas': shas, 'added': set().union(*ADDED.values())}


def verify(src, root, work, aars, env, deadline, producer, position, state):
    require(state['shas'] == {n: position['sha'](p) for n, p in aars.items()},
            'AAR drift before real parser tests')
    deps = runpy.run_path(str(fixed(src, 'migration/prepare-gradle-deps.py', DEPS)))
    agent = runpy.run_path(str(fixed(src, 'migration/prepare-jacoco-agent.py', AGENT)))
    agent['verify'](src, root, env, position, 'lib-exoplayer')
    test_env = deps['offline_test_environment'](env)
    module = root / 'libraries/exoplayer'
    require('SECONDARY_TEXT_RELEASE_UNIT_TEST_MODEL_PRESENT' in
            (module / 'build.gradle.kts').read_text(encoding='utf-8'), 'fixed release test model missing')
    target = module / 'src/test/java' / (TEST_CLASS.replace('.', '/') + '.java')
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open('xb') as out:
        out.write(fixed(src, BASE + TEST, TEST_BLOB).read_bytes())
    font = position['font_helper'](src)
    agent['run_test_step'](producer, 'subtitle-content-real-parser-junit',
        font['command'](test_env) + [':lib-exoplayer:testReleaseUnitTest', '--tests', TEST_CLASS],
        root, test_env, work / 'logs', deadline, 600, 'lib-exoplayer', (TEST_CLASS,))
    log = work / 'logs/subtitle-content-real-parser-junit.log'
    agent['verify'](src, root, env, position, 'lib-exoplayer', log)
    position['selection_helper'](src)['verify_runtime_log'](log)
    deps['verify_sdk'](env)
    reports = list(module.rglob('TEST-' + TEST_CLASS + '.xml'))
    require(len(reports) == 1, 'missing/ambiguous real parser JUnit report')
    report = ET.parse(reports[0]).getroot()
    rows = report.findall('testcase')
    require(len(rows) == len(CASES) == int(report.get('tests', '0'))
            and {row.get('name') for row in rows} == CASES
            and all(int(report.get(k, '0')) == 0 for k in ('errors', 'failures', 'skipped'))
            and all(row.get('classname') == TEST_CLASS and all(row.find(k) is None
                    for k in ('error', 'failure', 'skipped')) for row in rows), 'parser JUnit failure')
    require(state['shas'] == {n: position['sha'](p) for n, p in aars.items()},
            'AAR drift during parser JUnit')
    print('PASS_SUBTITLE_CONTENT_REAL_FILE_PARSER_JUNIT', len(rows),
          'SYNTHETIC_FILES_REAL_PARSER_NO_PLAYBACK_SESSION_OR_DEVICE', flush=True)


if __name__ == '__main__':
    require(len(sys.argv) == 3 and sys.argv[1] == '--local',
            'usage: adopt-subtitle-content.py --local <candidate-source-root>')
    local(Path(sys.argv[2]).resolve())
