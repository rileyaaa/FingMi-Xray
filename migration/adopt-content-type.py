#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Resolve ambiguous HTTP source type without changing public media ownership."""
import hashlib
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

BASE = 'migration/content-type/'
PACKAGE = 'androidx/media3/exoplayer/source/'
TARGET = 'libraries/exoplayer/src/main/java/' + PACKAGE
SOURCES = {
    'ContentTypeProbe.java': '2092fb1bb6f3ae96cc9daf05db22e97230f49c37',
    'ContentTypeResolvingMediaSource.java': '1171f515cbd489b0169cf0c58810ce931d99e1b9',
}
CONTRACT = 'ContentTypeProbeContract.java'
CONTRACT_BLOB = '18f181ec9b65f6476a97a8d9ffbf29b63e4361d4'
TEST = 'ContentTypeResolvingMediaSourceTest.java'
TEST_BLOB = '7f8f8c5fd4488b6cbe57217f5e778b6fd2a0ddaf'
TEST_CLASS = 'androidx.media3.exoplayer.source.ContentTypeResolvingMediaSourceTest'
CASES = {'knownFormatsAndLocalSourcesDoNotProbe',
         'ambiguousSourceRoutesRealManifestAndPreservesIdentityAndPeriod',
         'explicitAliasAndHeaderOnlyRouting', 'unknownOrFailedProbeKeepsOriginalSourceAndCloses',
         'canceledProbeCannotAttachChildAfterReprepare'}
MARKER = 'PASS_CONTENT_TYPE_PROBE_LOCAL 43 BOUNDED_IO_NOT_ANDROID_SOURCE'
ADDED = {PACKAGE + n + '.class' for n in ('ContentTypeProbe', 'ContentTypeResolvingMediaSource',
    'ContentTypeResolvingMediaSource$Factory', 'ContentTypeResolvingMediaSource$Probe',
    'ContentTypeResolvingMediaSource$ItemIdentityTimeline')}
DEPS = '02a03f5239703db8b409c385840d5252410f7052'
AGENT = 'd4499618eaf90a5b4c7e58e58481254cb51e8f20'
MEDIA = {
    'common/src/main/java/androidx/media3/common/FileTypes.java': 'f32a90de4d042624c14dcc6d3b4bcb6f4da7b4eb',
    'common/src/main/java/androidx/media3/common/util/Util.java': '9b1b7fdf44415afe6651f511344ecd41f1d516f3',
    'common/src/main/java/androidx/media3/common/MediaItem.java': '8404c1cc968d432bb070c4a95e5f7cd570dcbdb7',
    'common/src/main/java/androidx/media3/common/Timeline.java': 'ddc1080ffda65aefa60c1ada149008785e11f325',
    'datasource/src/main/java/androidx/media3/datasource/DataSource.java': 'fc93269055c2a260549ed348b50c18cdb0879c4d',
    'datasource/src/main/java/androidx/media3/datasource/DataSourceInputStream.java': '61cfca5d7b3d40b4c4d2417b51c9fa605a158235',
    'datasource/src/main/java/androidx/media3/datasource/DataSpec.java': '5d0e52cee49672ab418d4c14bacda64ec39b34aa',
    'exoplayer/src/main/java/androidx/media3/exoplayer/source/CompositeMediaSource.java': '2640a7fce0e4fc4883b81ed476938a1851c6500d',
    'exoplayer/src/main/java/androidx/media3/exoplayer/source/BaseMediaSource.java': '8d2536198c29f24c58ef833efad3ba51b96b6bf4',
    'exoplayer/src/main/java/androidx/media3/exoplayer/source/ForwardingTimeline.java': 'becf42395e9a2297782ced303aca0de81c435a3b',
    'exoplayer/src/main/java/androidx/media3/exoplayer/source/MediaSource.java': '5fbecfb74f0ccf041216927c305b195257b56f6e',
    'exoplayer/src/main/java/androidx/media3/exoplayer/source/MaskingMediaSource.java': 'cf3fc6719c68c27442b9ebe2a4bf61edb443c814',
    'exoplayer/src/main/java/androidx/media3/exoplayer/source/DefaultMediaSourceFactory.java': '5f4f23d57f52713fe6692033e80a1bb782bc668b',
    'exoplayer/src/main/java/androidx/media3/exoplayer/source/SinglePeriodTimeline.java': '18ef814fbb75608797f0854d864e691dc5e152b9',
    'exoplayer/src/main/java/androidx/media3/exoplayer/source/ConcatenatingMediaSource2.java': '1ac41c174651b61dec2c3cd68ecec5a4cce510b8',
    'exoplayer/src/main/java/androidx/media3/exoplayer/source/preload/PreloadMediaSource.java': '20cedc7349d7709692bb1e6ff52d99357dfc4ff9',
    'exoplayer/src/main/java/androidx/media3/exoplayer/upstream/Loader.java': '8e51b0d1a817587248814b98f4170d9660e8f56e',
}


def require(ok, why):
    if not ok:
        raise RuntimeError('content type source: ' + why)


def fixed(root, path, oid):
    p = root / path
    require(p.is_file() and p.resolve() == p, 'missing or linked source ' + path)
    raw = p.read_bytes()
    require(hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest() == oid,
            'fixed blob drift ' + path)
    return p


def source_preflight(src):
    return {n: fixed(src, BASE + n, oid) for n, oid in
            {**SOURCES, CONTRACT: CONTRACT_BLOB, TEST: TEST_BLOB}.items()}


def preflight(src):
    source_preflight(src)
    host = 'app/src/main/java/com/fongmi/android/tv/player/'
    media = fixed(src, host + 'exo/ExoMediaSourceFactory.java',
                  '591bac5944a2e1b95b3ac73a25dfa1eb678b4830').read_text(encoding='utf-8')
    session = fixed(src, host + 'exo/ExoPlayerSession.java',
                    '1361170eb1591ddccdca79251fd6cd6d0b17da9c').read_text(encoding='utf-8')
    require(all(x in media for x in ('SubtitleTranscript transcript = subtitleTranscriptSession.forMediaItem(mediaItem)',
        'createDataSourceFactory(ExoUtil.extractHeaders(mediaItem), ExoUtil.extractAuth(mediaItem), proxy)',
        'new DefaultMediaSourceFactory(dataSourceFactory, extractorsFactory).setSubtitleParserFactory(subtitleParserFactory)',
        'return new ContentTypeResolvingMediaSource.Factory(factory, dataSourceFactory)',
        'drm.setDrmHttpDataSourceFactory(dataSourceFactory)',
        'new ConcatenatingMediaSource2.Builder().setMediaItem(mediaItem)'))
        and 'ExoMediaSourceFactory.supplier(libassPlaybackSession, subtitleTranscriptSession, proxy)' in session,
        'actual TV media source/Xray/preload contract drift')
    print('PASS_CONTENT_TYPE_FIXED_TV_SOURCE_CONTRACT_NOT_HOST_JAVAC', flush=True)


def contract(src, scratch, java_home, env, step, jar=None):
    files = source_preflight(src)
    clean = dict(env, LC_ALL='C.UTF-8')
    for key in ('JAVA_TOOL_OPTIONS', '_JAVA_OPTIONS', 'JDK_JAVA_OPTIONS', 'CLASSPATH'):
        clean.pop(key, None)
    classes = scratch / 'classes'
    classes.mkdir()
    java_home = Path(java_home).resolve()
    command = [java_home / 'bin/javac', '--release', '8', '-encoding', 'UTF-8',
               '-Xlint:all,-options', '-Werror', '-d', classes]
    expected = {PACKAGE + n + '.class' for n in ('ContentTypeProbeContract',
                'ContentTypeProbeContract$1', 'ContentTypeProbeContract$2', 'ContentTypeProbeContract$ShortReads')}
    if jar is not None:
        command += ['-classpath', jar, files[CONTRACT]]
    else:
        command += [files['ContentTypeProbe.java'], files[CONTRACT]]
        expected.add(PACKAGE + 'ContentTypeProbe.class')
    step('content-type-contract-javac', command, scratch, clean)
    require({p.relative_to(classes).as_posix() for p in classes.rglob('*.class')} == expected,
            'pure contract class inventory drift')
    cp = str(classes) if jar is None else os.pathsep.join(map(str, (classes, jar)))
    raw = step('content-type-contract-jvm', [java_home / 'bin/java', '-ea', '-cp', cp,
                    'androidx.media3.exoplayer.source.ContentTypeProbeContract'], scratch, clean)
    require(raw.splitlines().count(MARKER) == 1, 'actual probe contract output absent')


def local(src):
    javac = shutil.which('javac')
    require(javac is not None, 'JDK absent')
    def step(label, command, cwd, env):
        result = subprocess.run(list(map(str, command)), cwd=cwd, env=env, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60, check=True)
        print(result.stdout, end='', flush=True)
        return result.stdout
    with tempfile.TemporaryDirectory(prefix='content-type-local-') as temp:
        contract(src, Path(temp).resolve(), Path(javac).resolve().parent.parent, os.environ, step)


def adopt(src, root, work, aars, env, deadline, producer, position, prior):
    preflight(src)
    files = source_preflight(src)
    sha = position['sha']
    require(prior['shas'] == {n: sha(p) for n, p in aars.items()}, 'same-run AAR drift')
    for path, oid in MEDIA.items():
        fixed(root, 'libraries/' + path, oid)
    font = position['font_helper'](src)
    ops = font['helper'](src, font['OPS'], font['OPS_BLOB'])
    exo = aars['lib-exoplayer']
    before = ops['archive'](exo)
    require(ADDED.isdisjoint(before[1][0]), 'class collision')
    others = {n: sha(p) for n, p in aars.items() if n != 'lib-exoplayer'}
    for name in SOURCES:
        with (root / TARGET / name).open('xb') as out:
            out.write(files[name].read_bytes())
    command = font['command'](env)
    if '--offline' not in command:
        command.append('--offline')
    producer['run_step']('content-type-real-exoplayer-assemble',
        command + [':lib-exoplayer:assembleRelease'], root, env, work / 'logs', deadline, 600)
    outputs = [p for p in (root / 'libraries/exoplayer').rglob('lib-exoplayer-release.aar') if 'outputs' in p.parts]
    require(outputs == [exo], 'actual exoplayer AAR identity')
    after = ops['archive'](exo)
    ops['delta'](before[1], after[1], ADDED, set())
    require(others == {n: sha(p) for n, p in aars.items() if n != 'lib-exoplayer'}, 'unrelated AAR drift')
    scratch = work / 'content-type-real-aar-test'
    scratch.mkdir()
    jar = scratch / 'exoplayer.jar'
    jar.write_bytes(after[0])
    def step(label, cmd, cwd, clean):
        producer['run_step'](label, cmd, cwd, clean, work / 'logs', deadline, 60)
        return (work / 'logs' / (label + '.log')).read_text(encoding='utf-8')
    shas = {n: sha(p) for n, p in aars.items()}
    contract(src, scratch, env['JAVA_HOME'], env, step, jar=jar)
    require(shas == {n: sha(p) for n, p in aars.items()}, 'AAR drift during contract')
    print('PASS_CONTENT_TYPE_REAL_AAR_STRICT_DELTA', len(ADDED), 43,
          'NOT_REAL_PLAYBACK_OR_HOST_JAVAC', flush=True)
    return {'shas': shas, 'added': ADDED}


def verify(src, root, work, aars, env, deadline, producer, position, state):
    require(state['shas'] == {n: position['sha'](p) for n, p in aars.items()}, 'AAR drift before JUnit')
    files = source_preflight(src)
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
        out.write(files[TEST].read_bytes())
    agent['run_test_step'](producer, 'content-type-real-android-junit',
        position['font_helper'](src)['command'](test_env) + [':lib-exoplayer:testReleaseUnitTest', '--tests', TEST_CLASS],
        root, test_env, work / 'logs', deadline, 600, 'lib-exoplayer', (TEST_CLASS,))
    log = work / 'logs/content-type-real-android-junit.log'
    agent['verify'](src, root, env, position, 'lib-exoplayer', log)
    position['selection_helper'](src)['verify_runtime_log'](log)
    deps['verify_sdk'](env)
    reports = list(module.rglob('TEST-' + TEST_CLASS + '.xml'))
    require(len(reports) == 1, 'missing/ambiguous actual source JUnit report')
    report = ET.parse(reports[0]).getroot()
    rows = report.findall('testcase')
    require(len(rows) == len(CASES) == int(report.get('tests', '0'))
            and {row.get('name') for row in rows} == CASES
            and all(int(report.get(k, '0')) == 0 for k in ('errors', 'failures', 'skipped'))
            and all(row.get('classname') == TEST_CLASS and all(row.find(k) is None
                    for k in ('error', 'failure', 'skipped')) for row in rows), 'actual source JUnit failure')
    require(state['shas'] == {n: position['sha'](p) for n, p in aars.items()}, 'AAR drift during JUnit')
    print('PASS_CONTENT_TYPE_REAL_ANDROID_JUNIT', len(rows),
          'REAL_LOADER_SOURCE_LIFECYCLE_SYNTHETIC_CHILD_NO_NETWORK_OR_DEVICE', flush=True)


if __name__ == '__main__':
    require(len(sys.argv) == 3 and sys.argv[1] == '--local',
            'usage: adopt-content-type.py --local <candidate-source-root>')
    local(Path(sys.argv[2]).resolve())
