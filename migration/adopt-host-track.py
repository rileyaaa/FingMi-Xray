#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Adopt the real fixed TV audio-track command selection API into common."""
import json
from pathlib import Path
import runpy
import xml.etree.ElementTree as ET

BASE = 'migration/host-track/'
SOURCE = 'TrackSelectionUtil.java'
SOURCE_BLOB = '99b4afd9d69a5d140f2f8b4eab6aff00dfe0958b'
TEST = 'HostTrackSelectionTest.java'
TEST_BLOB = '82a3d7b0d30377968d13b84cc3de60abbf1df3b2'
TARGET = 'androidx/media3/common/util/'
CLASS = TARGET + 'TrackSelectionUtil.class'
TEST_CLASS = 'androidx.media3.common.util.HostTrackSelectionTest'
CASES = {
    'exactIdNotOrdinalAndIndependentType', 'explicitListRejectsInvalidAtomically',
    'explicitListOrderAndImmediateRepeatedReverse', 'normalCycleIncludesOffBothDirections',
    'autoRestoresPolicyAndSelectionReenablesAudio', 'unavailableCommandsOrNoPlayableTrackDoNotWrite',
}
DEPS = 'b086f2486a2d0cd7ecbdfc61189c5544626eedfb'


def require(ok, why):
    if not ok:
        raise RuntimeError('host track: ' + why)


def preflight(src, position):
    position['fixed'](src, BASE + SOURCE, SOURCE_BLOB)
    position['fixed'](src, BASE + TEST, TEST_BLOB)
    command = position['fixed'](src, 'app/src/main/java/com/fongmi/android/tv/player/exo/ExoCommand.java',
                                'b9f853d449a6a8ae3d3cfb8f67e37d7106757f93').read_text(encoding='utf-8')
    contract = position['fixed'](src, 'website/app/playback-commands.ts',
                                 'd598dc0c4bd3ea6fc5b2a057d7b5182a4a3cfd5d').read_text(encoding='utf-8')
    require(all(s in command for s in (
        'import androidx.media3.common.util.TrackSelectionUtil;',
        'TrackSelectionUtil.cycleTrack(player, C.TRACK_TYPE_AUDIO, !parsed.reverse, true)',
        'TrackSelectionUtil.cycleTrack(player, C.TRACK_TYPE_AUDIO, parsed.trackIds, !parsed.reverse, false)',
        'TrackSelectionUtil.setTrackTypeDisabled(player, C.TRACK_TYPE_AUDIO, true)',
        'TrackSelectionUtil.resetTrackSelection(player, C.TRACK_TYPE_AUDIO)',
        'TrackSelectionUtil.selectTrack(player, C.TRACK_TYPE_AUDIO, parsed.trackIds.get(0))',
    )) and all(s in contract for s in (
        '音軌 ID 不是清單索引', '只接受不重複的 ID', '任一 ID 不存在、無法播放或有歧義時不執行',
        '循環包含關閉音訊', '依列出的 ID 順序輪切', '清除手動指定，依語言偏好與預設旗標重新選軌',
    )), 'fixed TV command and documented ID semantics drift')
    print('PASS_HOST_TRACK_FIXED_TV_CONTRACT_5_CALLS_NOT_HOST_JAVAC', flush=True)


def adopt(src, root, work, aars, env, deadline, producer, position, prior):
    preflight(src, position)
    sha = position['sha']
    require(prior['shas'] == {n: sha(p) for n, p in aars.items()}, 'previous same-run AAR drift')
    font = position['font_helper'](src)
    ops = font['helper'](src, font['OPS'], font['OPS_BLOB'])
    common = aars['lib-common']
    before = ops['archive'](common)
    require(CLASS not in before[1][0], 'class already supplied')
    others = {n: sha(p) for n, p in aars.items() if n != 'lib-common'}
    target = root / 'libraries/common/src/main/java' / TARGET / SOURCE
    require(target.parent.is_dir(), 'actual common util package absent')
    with target.open('xb') as out:
        out.write(position['fixed'](src, BASE + SOURCE, SOURCE_BLOB).read_bytes())
    command = font['command'](env)
    if '--offline' not in command:
        command.append('--offline')
    producer['run_step']('host-track-real-common-assemble', command + [':lib-common:assembleRelease'],
                         root, env, work / 'logs', deadline, 600)
    outputs = [p for p in (root / 'libraries/common').rglob('lib-common-release.aar') if 'outputs' in p.parts]
    require(outputs == [common], 'actual common AAR identity')
    after = ops['archive'](common)
    print('HOST_TRACK_ACTUAL_CLASS_DELTA', json.dumps({
        'added': sorted(set(after[1][0]) - set(before[1][0])),
        'removed': sorted(set(before[1][0]) - set(after[1][0])),
        'changed': sorted(k for k in before[1][0].keys() & after[1][0].keys()
                          if before[1][0][k] != after[1][0][k]),
    }, sort_keys=True), flush=True)
    ops['delta'](before[1], after[1], {CLASS}, set())
    require(others == {n: sha(p) for n, p in aars.items() if n != 'lib-common'},
            'unrelated AAR drift')
    shas = {n: sha(p) for n, p in aars.items()}
    folder = work / 'host-track-contract'
    folder.mkdir()
    jar = folder / 'actual-common.jar'
    jar.write_bytes(after[0])
    producer['run_step']('host-track-actual-abi',
        [Path(env['JAVA_HOME']) / 'bin/javap', '-classpath', jar, '-c', '-p', TEST_CLASS.removesuffix('HostTrackSelectionTest') + 'TrackSelectionUtil'],
        folder, env, work / 'logs', deadline, 60)
    raw = (work / 'logs/host-track-actual-abi.log').read_text(encoding='utf-8')
    edges = ('Player.getCurrentTracks', 'Player.getTrackSelectionParameters',
             'Player.setTrackSelectionParameters', 'Player.isCommandAvailable',
             'Tracks$Group.getTrackFormat', 'Tracks$Group.isTrackSupported', 'Tracks$Group.isTrackSelected',
             'TrackSelectionOverride."<init>"', 'TrackSelectionParameters$Builder.setOverrideForType',
             'TrackSelectionParameters$Builder.clearOverridesOfType',
             'TrackSelectionParameters$Builder.setTrackTypeDisabled')
    require(all(edge in raw for edge in edges), 'actual track-selection bytecode call edges drift')
    require(shas == {n: sha(p) for n, p in aars.items()}, 'AAR changed during ABI check')
    print('PASS_HOST_TRACK_REAL_COMMON_AAR_STRICT_DELTA', 1, len(edges), json.dumps(shas, sort_keys=True),
          'NOT_HOST_JAVAC_OR_DEVICE', flush=True)
    return {'shas': shas, 'added': {CLASS}}


def verify(src, root, work, aars, env, deadline, producer, position, state):
    require(state['shas'] == {n: position['sha'](p) for n, p in aars.items()},
            'AAR drift before track JUnit')
    require(env.get('FINGMI_ROBOLECTRIC_SDK_DIR'), 'fixed SDK absent; mandatory track selection JUnit NOT_RUN')
    deps = runpy.run_path(str(position['fixed'](src, 'migration/prepare-gradle-deps.py', DEPS)))
    test_env = deps['offline_test_environment'](env)
    module = root / 'libraries/common'
    gradle = module / 'build.gradle.kts'
    text = gradle.read_text(encoding='utf-8')
    if 'val fingmiPcmComponents =' not in text:
        deps['configure_pcm_runtime'](root)
        with gradle.open('a', encoding='utf-8') as out:
            out.write("""
tasks.withType(org.gradle.api.tasks.testing.Test::class.java).configureEach {
    systemProperty("robolectric.offline", "true")
    systemProperty("robolectric.dependency.dir", requireNotNull(System.getenv("FINGMI_ROBOLECTRIC_SDK_DIR")))
}
""")
        deps['verify_actual_pcm_graph'](root, test_env, deadline)
    else:
        require(text.count('val fingmiPcmComponents =') == 1
                and text.count('testImplementation(libs.junit)') == 1
                and text.count('testImplementation(libs.robolectric)') == 1
                and 'systemProperty("robolectric.offline", "true")' in text,
                'actual common test model drift')
    target = module / 'src/test/java' / (TEST_CLASS.replace('.', '/') + '.java')
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open('xb') as out:
        out.write(position['fixed'](src, BASE + TEST, TEST_BLOB).read_bytes())
    producer['run_step']('host-track-real-common-junit',
        position['font_helper'](src)['command'](test_env) +
        [':lib-common:testReleaseUnitTest', '--tests', TEST_CLASS],
        root, test_env, work / 'logs', deadline, 600)
    deps['verify_sdk'](env)
    lines = (work / 'logs/host-track-real-common-junit.log').read_text(encoding='utf-8').splitlines()
    require('AUDIO_PCM_RELEASE_UNIT_TEST_BUILDER_ENABLED' in lines
            and 'AUDIO_PCM_RELEASE_UNIT_TEST_MODEL_PRESENT' in lines
            and '> Task :lib-common:testReleaseUnitTest' in lines,
            'actual common release unit test did not run')
    reports = list(module.rglob('TEST-' + TEST_CLASS + '.xml'))
    require(len(reports) == 1, 'missing or ambiguous actual common track JUnit report')
    report = ET.parse(reports[0]).getroot()
    rows = report.findall('testcase')
    require(len(rows) == len(CASES) == int(report.get('tests', '0'))
            and {row.get('name') for row in rows} == CASES
            and all(int(report.get(k, '0')) == 0 for k in ('errors', 'failures', 'skipped'))
            and all(row.get('classname') == TEST_CLASS
                    and all(row.find(k) is None for k in ('error', 'failure', 'skipped')) for row in rows),
            'actual common track selection test result drift')
    require(state['shas'] == {n: position['sha'](p) for n, p in aars.items()},
            'AAR drift during track JUnit')
    print('PASS_HOST_TRACK_ACTUAL_COMMON_ROBOLECTRIC_JUNIT', len(rows),
          'SYNTHETIC_TRACK_METADATA_REAL_PLAYER_COMMAND_BOUNDARY_NO_DEVICE', flush=True)
