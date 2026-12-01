#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Bind libass to actual selected progressive-period groups and acknowledged playback clock."""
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

BASE = 'migration/libass-route/'
EXO = 'androidx/media3/exoplayer/'
PACKAGE = EXO + 'libass/'
JAVA = 'libraries/exoplayer/src/main/java/'
SOURCES = {
    'LibassRouteIndex.java': '5d8e512f1ac01d405de955ce4bdcac0a4ec74286',
    'LibassRouteContract.java': '40dee5990b03ddf87061176fcd1dbb58a3e3b1b1',
    'LibassTrackRegistry.java': '6591b8d9183b93b29632d567e6c8767b26cb7382',
    'LibassNativeExtractor.java': 'f3757d65d300d86a663100cbc179c335ecd20c23',
    'LibassNativeOwner.java': 'dfaa5d4a45b53bfb831f6170f3febfe4c245cca1',
    'LibassNativeRender.java': 'ad99d228141b505d95b7325a23d58bde033a6f90',
    'LibassPlaybackAccess.java': 'aad094d03393af3f21845e4420de3823e40c9056',
    'LibassExtractorsFactory.java': '24df693d5818c4bb629836724e0591077e59f13b',
    'LibassSessionParserFactory.java': 'a965b31e09ef13a090ca31c6f8e0c4c445c43aad',
    'LibassPlaybackSession.java': '47dce0d85f512c458b0bfc6eb92e394c734c989d',
    'LibassSubtitleController.java': '196566b341e82fde4003d0da6beb82b7f4cb5a35',
    'LibassRouteNativeContract.java': 'f858bb90c21c608de0a5b214ec50e54af8dc1883',
    'LibassMergeFixture.java': 'b55749f28ec5df3966c2d965ba043ad60ef2f72a',
    'LibassPlaybackSessionTest.java': '6bc519f9ea811371b88508fd0550ebee835930a7',
}
OLD = {
    'LibassExtractorsFactory.java': '013ee2f5a85a59293524166eb3605d56a54a6cdf',
    'LibassSessionParserFactory.java': '406b603d8ab3d74368eb392dc9ecc25e25f514f8',
    'LibassPlaybackSession.java': '863b027895d7d791d4f3cd39c8404ade9b055658',
    'LibassSubtitleController.java': '1d13a13827502adf5af2ef6700ec3b5ffc6939d7',
}
NEW = ('LibassRouteIndex.java', 'LibassTrackRegistry.java', 'LibassNativeExtractor.java',
       'LibassNativeOwner.java', 'LibassNativeRender.java', 'LibassPlaybackAccess.java')
PORTS = {'source-port.json': 'f0339119edd7b8343c939e97aeff459de99ffea6',
         'render-port.json': 'c89f5b9ecb90b6f96926ac20322c2aaf826fc8c2',
         'host-port.json': 'c5061a821aa69c9df68813dd8068e368ccfdf15c'}
PURE = {PACKAGE + n + '.class' for n in ('LibassRouteIndex', 'LibassRouteIndex$Entry',
         'LibassRouteIndex$Period', 'LibassRouteIndex$Route')}
ADDED = PURE | {PACKAGE + n + '.class' for n in ('LibassTrackRegistry', 'LibassTrackRegistry$Period',
         'LibassNativeExtractor', 'LibassNativeOwner', 'LibassNativeRender', 'LibassPlaybackSession$RenderFrames')} | {
         EXO + 'LibassPlaybackAccess.class', EXO + 'LibassPlaybackAccess$Snapshot.class'}
REMOVED = {PACKAGE + 'LibassPlaybackSession$OwnedState.class'}
REPLACED = {PACKAGE + n + '.class' for n in ('LibassExtractorsFactory', 'LibassExtractorsFactory$Bridge',
            'LibassSessionParserFactory', 'LibassSessionParserFactory$ExternalAssParser',
            'LibassPlaybackSession', 'LibassPlaybackSession$MediaComponents', 'LibassSubtitleController',
            'LibassMediaState', 'LibassFrame', 'LibassImage')} | {EXO + n + '.class' for n in (
            'source/BundledExtractorsAdapter', 'source/ProgressiveMediaPeriod', 'source/MergingMediaPeriod',
            'source/TimeOffsetMediaPeriod', 'source/DefaultMediaSourceFactory', 'text/TextRenderer', 'ExoPlayerImpl')}
DEPS = '651d634ac0565d781fa525f06d802d52b453c6c1'
AGENT = 'b9ef646f38ceaccd61a1345c1aae0388c6ebb436'
TEST = PACKAGE.replace('/', '.') + 'LibassPlaybackSessionTest'
CASES = {'actualMergedFormatsUseExactChildGroups', 'selectedExtractorInstancesOwnIndependentNativeStates',
         'ordinaryAndDisabledParserPathsArePreserved', 'activatedSelectionBelongsToExactGeneration'}
MARKER = 'PASS_LIBASS_ROUTE_LOCAL 41 EXACT_GROUP_LEASE_CLOCK_NOT_ANDROID_OR_JNI'


def require(ok, why):
    if not ok:
        raise RuntimeError('libass route: ' + why)


def blob(raw):
    return hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()


def fixed(root, path, oid):
    p = root / path
    require(p.is_file() and p.resolve() == p and blob(p.read_bytes()) == oid, 'fixed input ' + path)
    return p


def files(src):
    return {n: fixed(src, BASE + n, oid) for n, oid in SOURCES.items()}


def plan(src, name):
    data = json.loads(fixed(src, BASE + name, PORTS[name]).read_text(encoding='utf-8'))
    repo, rev = ('FongMi/TV', 'd3a0b84b24cf6628d72a4dbc2be453875b005536') if name == 'host-port.json' else (
        'FongMi/media', '3c2cbe8ac742c2fe15eff52f03eeb3b1b648848d')
    require(data['repository'] == repo and data['commit'] == rev, 'port revision')
    return data['patches']


def project(root, rows):
    writes = {}
    for row in rows:
        p = fixed(root, row['path'], row['base'])
        text = p.read_text(encoding='utf-8')
        require(p not in writes, 'duplicate port target')
        for old, new in row['edits']:
            require(text.count(old) == 1, 'port anchor ' + row['path'])
            text = text.replace(old, new, 1)
        raw = text.encode('utf-8')
        require(blob(raw) == row['result'], 'port result ' + row['path'])
        writes[p] = raw
    return writes


def preflight(src):
    files(src)
    for name in PORTS:
        plan(src, name)
    fixed(src, BASE + 'native_probe.py', '267d73c9e27754e09f6ce4be213194812b1a3f40')
    project(src, plan(src, 'host-port.json'))
    print('PASS_LIBASS_ROUTE_FIXED_HOST_SOURCE_PORT_NOT_ANDROID', flush=True)


def apply_host(src, root):
    for p, raw in project(root, plan(src, 'host-port.json')).items():
        p.write_bytes(raw)
    print('PASS_LIBASS_ROUTE_HOST_CLOCK_AND_PRELOAD_CALLS_PORTED', flush=True)


def run_local(src, scratch, java_home, env, step, jar=None):
    source = files(src)
    classes = scratch / 'route-classes'
    classes.mkdir()
    clean = dict(env, LC_ALL='C.UTF-8')
    for key in ('CLASSPATH', 'JAVA_TOOL_OPTIONS', '_JAVA_OPTIONS', 'JDK_JAVA_OPTIONS'):
        clean.pop(key, None)
    home = Path(java_home)
    cmd = [home / 'bin/javac', '--release', '8', '-encoding', 'UTF-8', '-Xlint:all,-options',
           '-Werror', '-d', classes]
    if jar is None:
        cmd += [source['LibassRouteIndex.java']]
    else:
        cmd += ['-cp', jar]
    step('libass-route-contract-javac', cmd + [source['LibassRouteContract.java']], scratch, clean)
    expected = {PACKAGE + 'LibassRouteContract.class'} | (PURE if jar is None else set())
    require({p.relative_to(classes).as_posix() for p in classes.rglob('*.class')} == expected, 'contract class inventory')
    cp = str(classes) if jar is None else os.pathsep.join(map(str, (classes, jar)))
    raw = step('libass-route-contract-jvm', [home / 'bin/java', '-ea', '-cp', cp,
        PACKAGE.replace('/', '.') + 'LibassRouteContract'], scratch, clean)
    require(raw.splitlines().count(MARKER) == 1, 'contract result missing')


def local(src):
    javac = shutil.which('javac')
    require(javac is not None, 'JDK absent')
    def step(label, cmd, cwd, env):
        result = subprocess.run(list(map(str, cmd)), cwd=cwd, env=env, text=True, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, timeout=60, check=True)
        print(result.stdout, end='', flush=True)
        return result.stdout
    with tempfile.TemporaryDirectory(prefix='libass-route-') as temp:
        run_local(src, Path(temp).resolve(), Path(javac).resolve().parent.parent, os.environ, step)


def adopt(src, root, work, aars, env, deadline, producer, position, prior):
    preflight(src)
    sources = files(src)
    sha = position['sha']
    require(prior['shas'] == {n: sha(p) for n, p in aars.items()}, 'prior AAR drift')
    rows = plan(src, 'source-port.json') + plan(src, 'render-port.json')
    require({row['path'] for row in rows} == {JAVA + n.removesuffix('.class') + '.java' for n in REPLACED
            if '$' not in n and n.removeprefix(PACKAGE).removesuffix('.class') + '.java' not in OLD},
            'unexpected upstream port scope')
    writes = project(root, rows)
    for n, oid in OLD.items():
        writes[fixed(root, JAVA + PACKAGE + n, oid)] = sources[n].read_bytes()
    additions = {}
    for n in NEW:
        target = root / (JAVA + (EXO if n == 'LibassPlaybackAccess.java' else PACKAGE) + n)
        require(not target.exists() and target.parent.resolve() == target.parent, 'new class collision')
        additions[target] = sources[n].read_bytes()
    font = position['font_helper'](src)
    ops = font['helper'](src, font['OPS'], font['OPS_BLOB'])
    aar = aars['lib-exoplayer']
    before = ops['archive'](aar)[1]
    require(ADDED.isdisjoint(before[0]) and REMOVED | REPLACED <= set(before[0]), 'class baseline')
    others = {n: sha(p) for n, p in aars.items() if n != 'lib-exoplayer'}
    for p, raw in writes.items():
        p.write_bytes(raw)
    for p, raw in additions.items():
        with p.open('xb') as out:
            out.write(raw)
    command = font['command'](env)
    if '--offline' not in command:
        command.append('--offline')
    producer['run_step']('libass-route-real-aar-assemble', command + [':lib-exoplayer:assembleRelease'],
                         root, env, work / 'logs', deadline, 600)
    after = ops['archive'](aar)
    # The former MediaItem-based owner class has been intentionally removed.
    old_classes = {k: v for k, v in before[0].items() if k not in REMOVED}
    ops['delta']((old_classes, *before[1:]), after[1], ADDED, REPLACED)
    require(others == {n: sha(p) for n, p in aars.items() if n != 'lib-exoplayer'}, 'other AAR drift')
    scratch = work / 'libass-route-final-aar'
    scratch.mkdir()
    jar = scratch / 'actual.jar'
    jar.write_bytes(after[0])
    shas = {n: sha(p) for n, p in aars.items()}
    def step(label, cmd, cwd, clean):
        producer['run_step'](label, cmd, cwd, clean, work / 'logs', deadline, 90)
        return (work / 'logs' / (label + '.log')).read_text(encoding='utf-8')
    run_local(src, scratch, env['JAVA_HOME'], env, step, jar=jar)
    require(shas == {n: sha(p) for n, p in aars.items()}, 'AAR drift during route contract')
    print('PASS_LIBASS_ROUTE_REAL_AAR_STRICT_DELTA', len(ADDED), len(REPLACED), len(REMOVED), flush=True)
    return {'added': ADDED, 'removed': REMOVED, 'shas': shas}


def verify_native(src, work, aars, env, deadline, producer, position, state):
    sha = position['sha']
    require(state['shas'] == {n: sha(p) for n, p in aars.items()}, 'AAR drift before native contract')
    folder = work / 'libass-position-jni'
    so = folder / 'libmedia3ass.so'
    font_file = Path('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf')
    require(so.is_file() and not so.is_symlink() and sha(font_file) == position['FONT_SHA'], 'prior JNI inputs')
    previous = (work / 'logs/libass-state-real-jni.log').read_text(encoding='utf-8')
    require(previous.splitlines().count('PASS_LIBASS_MEDIA_STATE_CONTRACT 40') == 1, 'prior real JNI contract absent')
    clean = {'PATH': '/usr/bin:/bin', 'LANG': 'C.UTF-8', 'LC_ALL': 'C.UTF-8',
             'HOME': str(folder), 'XDG_CACHE_HOME': str(folder / 'xdg')}
    package_dir = folder / 'libass-host-packages'
    dirs = sorted(p for p in package_dir.rglob('x86_64-linux-gnu') if p.is_dir())
    if dirs:
        require(all(p.resolve() == p for p in dirs), 'native dependency path')
        clean['LD_LIBRARY_PATH'] = os.pathsep.join(map(str, dirs))
    linkage = subprocess.check_output(['/usr/bin/ldd', str(so)], env=clean, text=True, timeout=30)
    require('not found' not in linkage, 'prior JNI linkage')
    libs = [Path(line.split('=>', 1)[1].strip().split()[0]).resolve()
            for line in linkage.splitlines() if 'libass.so.' in line and '=>' in line]
    require(len(libs) == 1 and sha(libs[0]) == position['LIBASS_SHA'], 'prior libass identity')
    saved = {p: sha(p) for p in (so, libs[0], font_file)}
    scratch = work / 'libass-route-final-aar'
    jar = scratch / 'actual.jar'
    classes = scratch / 'native-classes'
    fixture = scratch / 'fixture'
    classes.mkdir(); fixture.mkdir()
    home = Path(env['JAVA_HOME'])
    producer['run_step']('libass-route-native-javac', [home / 'bin/javac', '--release', '21',
        '-cp', jar, '-d', classes, files(src)['LibassRouteNativeContract.java']],
        scratch, clean, work / 'logs', deadline, 60)
    label = 'libass-route-final-real-jni'
    producer['run_step'](label, [home / 'bin/java', '-Xcheck:jni', '-cp',
        os.pathsep.join(map(str, (classes, jar))), PACKAGE.replace('/', '.') + 'LibassRouteNativeContract',
        jar, so, fixture, font_file], scratch, clean, work / 'logs', deadline, 90)
    raw = (work / 'logs' / (label + '.log')).read_text(encoding='utf-8')
    require(raw.splitlines().count('PASS_LIBASS_ROUTE_REAL_AAR_JNI 27 LINUX_NOT_ANDROID') == 1
            and 'WARNING in native method' not in raw and 'FATAL ERROR in native method' not in raw
            and saved == {p: sha(p) for p in saved}
            and sha(fixture / 'fonts' / font_file.name) == position['FONT_SHA'], 'real native route evidence')
    require(state['shas'] == {n: sha(p) for n, p in aars.items()}, 'AAR drift during native contract')


def verify(src, root, work, aars, env, deadline, producer, position, state):
    require(state['shas'] == {n: position['sha'](p) for n, p in aars.items()}, 'AAR drift before JUnit')
    module = root / 'libraries/exoplayer'
    source = files(src)
    dest = fixed(module, 'src/test/java/' + TEST.replace('.', '/') + '.java',
                 '115472991cb1e09c1496bf093faa5dca49d95bc1')
    # The obsolete owner tests already ran on their own AAR before this stage.
    dest.write_bytes(source['LibassPlaybackSessionTest.java'].read_bytes())
    merge = module / 'src/test/java' / EXO / 'source/LibassMergeFixture.java'
    merge.parent.mkdir(parents=True, exist_ok=True)
    with merge.open('xb') as out:
        out.write(source['LibassMergeFixture.java'].read_bytes())
    deps = runpy.run_path(str(fixed(src, 'migration/prepare-gradle-deps.py', DEPS)))
    agent = runpy.run_path(str(fixed(src, 'migration/prepare-jacoco-agent.py', AGENT)))
    agent['verify'](src, root, env, position, 'lib-exoplayer')
    test_env = deps['offline_test_environment'](env)
    require('SECONDARY_TEXT_RELEASE_UNIT_TEST_MODEL_PRESENT' in (module / 'build.gradle.kts').read_text(),
            'fixed test model')
    # Retest embedded and both earlier ordinary subtitle suites on the final AAR.
    cases = {TEST: CASES}
    previous = {
        'embedded-transcript': 'c5b1cb476db233df2cb7405b2d52a71cdf95a004',
        'subtitle-content': '7dbaa859223165a0be72d3928b22a6557a035a3e',
        'subtitle-transcript': 'f655f8d15f2f270c463e0b3fc14506a9b9f09a76',
    }
    for name, oid in previous.items():
        helper = runpy.run_path(str(fixed(src, 'migration/adopt-' + name + '.py', oid)))
        clazz = helper['TEST_CLASS']
        expected_blob = helper['SOURCES']['EmbeddedSubtitleCaptureTest.java'] if name == 'embedded-transcript' else helper['TEST_BLOB']
        fixed(module, 'src/test/java/' + clazz.replace('.', '/') + '.java', expected_blob)
        cases[clazz] = helper['CASES']
    command = position['font_helper'](src)['command'](test_env) + [':lib-exoplayer:testReleaseUnitTest']
    for clazz in cases:
        command += ['--tests', clazz]
    label = 'libass-route-real-android-junit'
    agent['run_test_step'](producer, label, command, root, test_env, work / 'logs', deadline, 600,
                           'lib-exoplayer', tuple(cases))
    log = work / 'logs' / (label + '.log')
    agent['verify'](src, root, env, position, 'lib-exoplayer', log)
    position['selection_helper'](src)['verify_runtime_log'](log)
    deps['verify_sdk'](env)
    for clazz, expected in cases.items():
        reports = list(module.rglob('TEST-' + clazz + '.xml'))
        require(len(reports) == 1, 'JUnit report ' + clazz)
        report = ET.parse(reports[0]).getroot()
        rows = report.findall('testcase')
        require(len(rows) == len(expected) == int(report.get('tests', '0'))
                and {row.get('name') for row in rows} == expected
                and all(int(report.get(k, '0')) == 0 for k in ('errors', 'failures', 'skipped'))
                and all(row.get('classname') == clazz and all(row.find(k) is None
                        for k in ('error', 'failure', 'skipped')) for row in rows),
                'JUnit result ' + clazz)
    require(state['shas'] == {n: position['sha'](p) for n, p in aars.items()}, 'AAR drift during JUnit')
    print('PASS_LIBASS_ROUTE_REAL_ANDROID_JUNIT', sum(map(len, cases.values())),
          'REAL_MERGER_AND_ADAPTER_FIXTURE_NOT_DEVICE_OR_PLAYERVIEW', flush=True)


if __name__ == '__main__':
    require(len(sys.argv) == 3 and sys.argv[1] == '--local', 'usage: adopt-libass-route.py --local <source-root>')
    local(Path(sys.argv[2]).resolve())
