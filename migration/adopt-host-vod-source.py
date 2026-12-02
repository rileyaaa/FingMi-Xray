#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Real VOD source wrappers; only an exact same-run exoplayer AAR delta is adopted."""
import json
from pathlib import Path
import runpy
import xml.etree.ElementTree as ET

BASE = 'migration/host-vod-source/'
PACKAGE = 'androidx/media3/exoplayer/source/'
TARGET = 'libraries/exoplayer/src/main/java/' + PACKAGE
SOURCES = {
    'DefaultPositionMediaSource.java': '4d02949882c176eb6f11f9fd1959942b6c051870',
    'EndTrimMediaSource.java': 'b585ea74b2a31026f450e3db507cdb570f885894',
}
TEST = 'HostVodSourceTest.java'
TEST_BLOB = 'b523611f84a0a190d5b7fe1fc7b207f38f399f6e'
TEST_CLASS = 'androidx.media3.exoplayer.source.HostVodSourceTest'
CASES = {
    'queuedPositionKeepsMediaAndPeriodIdentity',
    'queuedPositionReclampsOnRefreshAndPreservesLive',
    'endTrimUpdatesRealClippingPeriodAndOriginalDuration',
    'unknownLiveAndOversizedEndingStayUnmanaged',
    'concatenatedMultiPeriodKeepsHostFallback',
    'nestedPreloadPositionTracksTrimAndReleaseCancelsQueuedUpdate',
}
ADDED = {PACKAGE + n + '.class' for n in (
    'DefaultPositionMediaSource', 'DefaultPositionMediaSource$PositionTimeline',
    'EndTrimMediaSource', 'EndTrimMediaSource$TailTimeline',
    'EndTrimMediaSource$OwnedPeriod', 'EndTrimMediaSource$Snapshot', 'EndTrimMediaSource$Trim',
)}
MEDIA_BASE = {
    'WrappingMediaSource.java': '9fc3f37093a9401912273a0485dca5a73a976a71',
    'ForwardingTimeline.java': 'becf42395e9a2297782ced303aca0de81c435a3b',
    'ClippingMediaPeriod.java': '4b7f554fa7d0c8ed956b89aec8b0af1f96054761',
    'BaseMediaSource.java': '8d2536198c29f24c58ef833efad3ba51b96b6bf4',
    'ConcatenatingMediaSource2.java': '1ac41c174651b61dec2c3cd68ecec5a4cce510b8',
    'MediaSource.java': '5fbecfb74f0ccf041216927c305b195257b56f6e',
    'SinglePeriodTimeline.java': '18ef814fbb75608797f0854d864e691dc5e152b9',
    'MaskingMediaSource.java': 'cf3fc6719c68c27442b9ebe2a4bf61edb443c814',
}
DEPS = 'b086f2486a2d0cd7ecbdfc61189c5544626eedfb'
AGENT = '7d33c31b19ea5c614c8e97c1a1089ed292ca118b'


def require(ok, why):
    if not ok:
        raise RuntimeError('host VOD source: ' + why)


def preflight(src, position):
    fixed = position['fixed']
    for name, oid in {**SOURCES, TEST: TEST_BLOB}.items():
        fixed(src, BASE + name, oid)
    engine = fixed(src, 'app/src/main/java/com/fongmi/android/tv/player/exo/ExoPlayerEngine.java',
                   '968e64bc90344a0053b2b1783ac5d42d5ac06489').read_text(encoding='utf-8')
    controller = fixed(src, 'app/src/main/java/com/fongmi/android/tv/playback/vod/VodPlaybackController.java',
                       '28fb39ff54d2d1679a504a640b4b35df4b6a1c74').read_text(encoding='utf-8')
    require(all(s in engine for s in (
        'IsoDiscPreparation.isIso(item) ? null : new EndTrimMediaSource(source, this.spec.getEnding())',
        'endingSource.setEndTrimDurationMs(endingMs)',
        'preloadEndingSource.setEndTrimDurationMs(endingMs)',
        'endingSource.isEndTrimActive()',
        'endingSource.getOriginalDurationMs()',
        'new EndTrimMediaSource(session.createMediaSource(item), spec.getEnding())',
        'player.addMediaSource(new DefaultPositionMediaSource(preloadEndingSource, startPositionMs))',
    )) and 'if (!host.isPlaybackEndingManaged() && !manualEndingTriggered)' in controller,
        'fixed TV VOD source/host fallback contract drift')
    print('PASS_HOST_VOD_FIXED_TV_SOURCE_CONTRACT_NOT_HOST_JAVAC', flush=True)


def adopt(src, root, work, aars, env, deadline, producer, position, prior):
    preflight(src, position)
    fixed = position['fixed']
    sha = position['sha']
    require(prior['shas'] == {n: sha(p) for n, p in aars.items()},
            'previous same-run AAR drift')
    for name, oid in MEDIA_BASE.items():
        fixed(root, TARGET + name, oid)
    fixed(root, 'libraries/common/src/main/java/androidx/media3/common/Timeline.java',
          'ddc1080ffda65aefa60c1ada149008785e11f325')
    font = position['font_helper'](src)
    ops = font['helper'](src, font['OPS'], font['OPS_BLOB'])
    exo = aars['lib-exoplayer']
    before = ops['archive'](exo)
    require(ADDED.isdisjoint(before[1][0]), 'class already supplied')
    others = {n: sha(p) for n, p in aars.items() if n != 'lib-exoplayer'}
    for name, oid in SOURCES.items():
        with (root / TARGET / name).open('xb') as out:
            out.write(fixed(src, BASE + name, oid).read_bytes())
    command = font['command'](env)
    if '--offline' not in command:
        command.append('--offline')
    producer['run_step']('host-vod-real-exoplayer-assemble',
                         command + [':lib-exoplayer:assembleRelease'],
                         root, env, work / 'logs', deadline, 600)
    outputs = [p for p in (root / 'libraries/exoplayer').rglob('lib-exoplayer-release.aar')
               if 'outputs' in p.parts]
    require(outputs == [exo], 'actual exoplayer AAR identity')
    after = ops['archive'](exo)
    print('HOST_VOD_ACTUAL_CLASS_DELTA', json.dumps({
        'added': sorted(set(after[1][0]) - set(before[1][0])),
        'removed': sorted(set(before[1][0]) - set(after[1][0])),
        'changed': sorted(k for k in before[1][0].keys() & after[1][0].keys()
                          if before[1][0][k] != after[1][0][k]),
    }, sort_keys=True), flush=True)
    ops['delta'](before[1], after[1], ADDED, set())
    require(others == {n: sha(p) for n, p in aars.items() if n != 'lib-exoplayer'},
            'unrelated AAR drift')
    jar = work / 'host-vod-actual-exoplayer.jar'
    jar.write_bytes(after[0])
    classes = [PACKAGE.replace('/', '.') + n for n in (
        'DefaultPositionMediaSource', 'DefaultPositionMediaSource$PositionTimeline',
        'EndTrimMediaSource', 'EndTrimMediaSource$TailTimeline')]
    producer['run_step']('host-vod-actual-abi',
        [Path(env['JAVA_HOME']) / 'bin/javap', '-classpath', jar, '-c', '-p', *classes],
        root, env, work / 'logs', deadline, 60)
    raw = (work / 'logs/host-vod-actual-abi.log').read_text(encoding='utf-8')
    edges = ('WrappingMediaSource.', 'ForwardingTimeline.', 'Timeline.getWindow',
             'ClippingMediaPeriod.updateClipping', 'MediaSource.createPeriod',
             'MediaSource.releasePeriod', 'Handler.post', 'Handler.removeCallbacksAndMessages')
    require(all(edge in raw for edge in edges), 'actual VOD source bytecode call edges drift')
    shas = {n: sha(p) for n, p in aars.items()}
    print('PASS_HOST_VOD_REAL_AAR_STRICT_DELTA', len(ADDED), len(edges),
          json.dumps(shas, sort_keys=True),
          'NOT_HOST_JAVAC_OR_DEVICE', flush=True)
    return {'shas': shas, 'added': ADDED}


def verify(src, root, work, aars, env, deadline, producer, position, state):
    require(state['shas'] == {n: position['sha'](p) for n, p in aars.items()},
            'AAR drift before VOD JUnit')
    deps = runpy.run_path(str(position['fixed'](src, 'migration/prepare-gradle-deps.py', DEPS)))
    agent = runpy.run_path(str(position['fixed'](src, 'migration/prepare-jacoco-agent.py', AGENT)))
    # This is the same real exoplayer test model and complete fixed offline
    # graph already used for secondary text and Libass. Do not add dependencies.
    agent['verify'](src, root, env, position, 'lib-exoplayer')
    test_env = deps['offline_test_environment'](env)
    module = root / 'libraries/exoplayer'
    require('SECONDARY_TEXT_RELEASE_UNIT_TEST_MODEL_PRESENT' in
            (module / 'build.gradle.kts').read_text(encoding='utf-8'), 'actual release test model absent')
    target = module / 'src/test/java' / (TEST_CLASS.replace('.', '/') + '.java')
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open('xb') as out:
        out.write(position['fixed'](src, BASE + TEST, TEST_BLOB).read_bytes())
    font = position['font_helper'](src)
    agent['run_test_step'](producer, 'host-vod-real-android-junit',
        font['command'](test_env) + [':lib-exoplayer:testReleaseUnitTest', '--tests', TEST_CLASS],
        root, test_env, work / 'logs', deadline, 600, 'lib-exoplayer', (TEST_CLASS,))
    log = work / 'logs/host-vod-real-android-junit.log'
    agent['verify'](src, root, env, position, 'lib-exoplayer', log)
    position['selection_helper'](src)['verify_runtime_log'](log)
    deps['verify_sdk'](env)
    reports = list(module.rglob('TEST-' + TEST_CLASS + '.xml'))
    require(len(reports) == 1, 'missing or ambiguous VOD JUnit report')
    report = ET.parse(reports[0]).getroot()
    rows = report.findall('testcase')
    require(len(rows) == len(CASES) == int(report.get('tests', '0'))
            and {row.get('name') for row in rows} == CASES
            and all(int(report.get(k, '0')) == 0 for k in ('errors', 'failures', 'skipped'))
            and all(row.get('classname') == TEST_CLASS and all(row.find(k) is None
                    for k in ('error', 'failure', 'skipped')) for row in rows),
            'actual VOD source JUnit result drift')
    require(state['shas'] == {n: position['sha'](p) for n, p in aars.items()},
            'AAR drift during VOD JUnit')
    print('PASS_HOST_VOD_ACTUAL_SOURCE_JUNIT', len(rows),
          'REAL_SOURCE_TIMELINE_AND_CLIPPING_PERIOD_SYNTHETIC_CHILD_NOT_DEVICE', flush=True)
