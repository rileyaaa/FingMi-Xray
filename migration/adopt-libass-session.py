#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Adopt real libass playback ownership/controller on the full candidate only."""
import json
import os
import runpy
import subprocess
import time
import xml.etree.ElementTree as ET

BASE = 'migration/libass-session/'
PACKAGE = 'androidx/media3/exoplayer/libass/'
TARGET = 'libraries/exoplayer/src/main/java/' + PACKAGE
SELECTOR_SOURCE = 'libraries/exoplayer/src/main/java/androidx/media3/exoplayer/trackselection/SecondaryTextTrackSelector.java'
SELECTOR_CLASS = 'androidx/media3/exoplayer/trackselection/SecondaryTextTrackSelector.class'
SELECTOR_BASE = '25d5574d833f6a94deb5cf4a1dad9ab819d520e9'
SELECTOR_PORT = '45cca2a1a5de50a7e32709bf5f6d718d4aae15e0'
SELECTOR_TAIL = '''
  /** A previous or preload activation must not masquerade as the current item. */
  public SubtitleSelectionState getSubtitleSelectionStateForMediaItem(@Nullable MediaItem mediaItem) {
    Activation value = active;
    return value != null && sameMedia(value.mediaItem, mediaItem)
        ? value.state : SubtitleSelectionState.EMPTY;
  }
}
'''
SOURCES = {
    'LibassLibrary.java': '210a7073e8e8064414a5543fd0ee2d2f73a87b19',
    'LibassClockRenderer.java': '427755c171047e6a3c840323826ece7309a08e4a',
    'LibassPlaybackSession.java': '863b027895d7d791d4f3cd39c8404ade9b055658',
    'LibassSessionParserFactory.java': '406b603d8ab3d74368eb392dc9ecc25e25f514f8',
    'LibassSubtitleController.java': '1d13a13827502adf5af2ef6700ec3b5ffc6939d7',
}
ADDED = {PACKAGE + name.removesuffix('.java') + '.class' for name in SOURCES} | {
    PACKAGE + 'LibassLibrary$1.class',
    PACKAGE + 'LibassClockRenderer$Listener.class',
    PACKAGE + 'LibassPlaybackSession$OwnedState.class',
    PACKAGE + 'LibassPlaybackSession$MediaComponents.class',
    PACKAGE + 'LibassSessionParserFactory$ExternalAssParser.class',
}
TEST = 'LibassPlaybackSessionTest.java'
TEST_BLOB = 'fe51aa4013ab75da586a45b977dbf8042ae8a365'
TEST_CLASS = 'androidx.media3.exoplayer.libass.LibassPlaybackSessionTest'
TEST_CASES = {'generationReplacementAndClose', 'preloadPromotionAndCancellation',
              'disabledUsesOriginalParserAndExtractor', 'actualTrackIdentity',
              'activatedSelectionBelongsToExactGeneration'}


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def preflight(src, position):
    fixed = position['fixed']
    for name, oid in {**SOURCES, TEST: TEST_BLOB}.items():
        fixed(src, BASE + name, oid)
    session = fixed(src, 'app/src/main/java/com/fongmi/android/tv/player/exo/ExoPlayerSession.java',
                    '1361170eb1591ddccdca79251fd6cd6d0b17da9c').read_text()
    controller = fixed(src, 'app/src/main/java/com/fongmi/android/tv/player/exo/ExoSubtitleController.java',
                       'a924836d66ad69ca11460d57c68bfaacf5cf101e').read_text()
    factory = fixed(src, 'app/src/main/java/com/fongmi/android/tv/player/exo/ExoMediaSourceFactory.java',
                    '591bac5944a2e1b95b3ac73a25dfa1eb678b4830').read_text()
    require(all(s in session for s in (
        'new LibassPlaybackSession(configuration)',
        'new LibassSubtitleController(player, libassPlaybackSession, secondaryTextTrackSelectorFactory, secondaryTextOutput)',
        'libassPlaybackSession.setPreloadMediaItem(mediaItem)',
        'libassPlaybackSession.setPreloadMediaItem(null)',
        'libassSubtitleController.close()', 'libassPlaybackSession.close()'))
        and all(s in controller for s in (
            'libassPlaybackSession.setFontScale(SubtitleSetting.getAppliedScale(), true)',
            'libassSubtitleController.getSubtitleSelectionState()',
            'libassSubtitleController.setSecondaryTextTrackSelectionOverride(selection)'))
        and 'createMediaComponents(mediaItem, extractorsFactory, transcript)' in factory,
        'fixed TV session/controller/factory contract drift')
    print('PASS_LIBASS_SESSION_FIXED_TV_CONTRACT_TRANSCRIPT_AND_VIEW_STILL_OPEN', flush=True)


def adopt(src, root, work, aars, env, deadline, producer, position, prior):
    preflight(src, position)
    sha = position['sha']
    fixed = position['fixed']
    require(prior['shas'] == {name: sha(path) for name, path in aars.items()},
            'session adoption requires same-run proven prior AARs')
    font = position['font_helper'](src)
    ops = font['helper'](src, font['OPS'], font['OPS_BLOB'])
    exo = aars['lib-exoplayer']
    before = ops['archive'](exo)
    require(SELECTOR_CLASS in before[1][0] and ADDED.isdisjoint(before[1][0]),
            'wrong session class baseline')
    others = {name: sha(path) for name, path in aars.items() if name != 'lib-exoplayer'}
    selector = fixed(root, SELECTOR_SOURCE, SELECTOR_BASE)
    source = selector.read_text(encoding='utf-8')
    require(source.endswith('}\n'), 'selector source EOF drift')
    port = (source[:-2] + SELECTOR_TAIL).encode('utf-8')
    require(position['blob'](port) == SELECTOR_PORT, 'selector generation source replay drift')
    selector.write_bytes(port)
    for name, oid in SOURCES.items():
        with (root / TARGET / name).open('xb') as out:
            out.write(fixed(src, BASE + name, oid).read_bytes())
    producer['run_step']('libass-session-real-exoplayer-assemble',
        font['command'](env) + [':lib-exoplayer:assembleRelease'],
        root, env, work / 'logs', deadline, 600)
    after = ops['archive'](exo)
    old_classes, new_classes = before[1][0], after[1][0]
    print('LIBASS_SESSION_ACTUAL_CLASS_DELTA', json.dumps({
        'added': sorted(set(new_classes) - set(old_classes)),
        'removed': sorted(set(old_classes) - set(new_classes)),
        'changed': sorted(k for k in old_classes.keys() & new_classes.keys()
                          if old_classes[k] != new_classes[k])
    }), flush=True)
    ops['delta'](before[1], after[1], ADDED, {SELECTOR_CLASS})
    require(others == {name: sha(path) for name, path in aars.items() if name != 'lib-exoplayer'},
            'session adoption changed unrelated AAR')
    jar = work / 'libass-session-actual-aar.jar'
    jar.write_bytes(after[0])
    contracts = {
        'LibassPlaybackSession': ('LibassMediaState.setActiveTracks', 'LibassMediaState.close',
                                  'LibassExtractorsFactory.', 'LibassSessionParserFactory.',
                                  'LibassClockRenderer.', 'LibassMediaState.renderFrame'),
        'LibassSubtitleController': ('ExoPlayer.getTrackSelector',
                                     'SecondaryTextTrackSelector.getSubtitleSelectionStateForMediaItem',
                                     'SecondaryTextTrackSelector.setSecondaryTextTrackSelectionOverride',
                                     'LibassPlaybackSession.activate', 'ExoPlayer.removeListener'),
        'LibassSessionParserFactory$ExternalAssParser': ('SubtitleParser.parse',
                                                        'LibassMediaState.addExternalTrack'),
    }
    for name, edges in contracts.items():
        remaining = min(60, deadline - time.monotonic())
        require(remaining > 0, 'session bytecode inspection deadline')
        javap = subprocess.run(['javap', '-classpath', str(jar), '-c', '-p',
                                PACKAGE.replace('/', '.') + name],
                               cwd=root, env=env, text=True, capture_output=True, timeout=remaining)
        require(javap.returncode == 0 and all(edge in javap.stdout for edge in edges),
                'actual AAR call edge drift ' + name + ': ' + repr([e for e in edges if e not in javap.stdout]))
    shas = {name: sha(path) for name, path in aars.items()}
    print('PASS_LIBASS_SESSION_REAL_AAR_STRICT_DELTA', len(ADDED), 1,
          json.dumps(shas, sort_keys=True), flush=True)
    print('PASS_LIBASS_SESSION_ACTUAL_CALL_EDGES', sum(map(len, contracts.values())),
          'NOT_PLAYER_VIEW_OR_ANDROID_EXTRACTION', flush=True)
    return {'added': ADDED, 'shas': shas}


def verify(src, root, work, aars, env, deadline, producer, position, state):
    require(state['shas'] == {name: position['sha'](path) for name, path in aars.items()},
            'session AAR drift before Android ownership tests')
    deps = runpy.run_path(str(position['fixed'](src, 'migration/prepare-gradle-deps.py',
        'ac2e62cb789295e5eb36862e701daa1522119b88')))
    agent = runpy.run_path(str(position['fixed'](src, 'migration/prepare-jacoco-agent.py',
        'a4cf2753046c06e9251867506170e8f0ca1e5883')))
    agent['verify'](src, root, env, position, 'lib-exoplayer')
    test_env = deps['offline_test_environment'](env)
    module = root / 'libraries/exoplayer'
    require('SECONDARY_TEXT_RELEASE_UNIT_TEST_MODEL_PRESENT' in
            (module / 'build.gradle.kts').read_text(),
            'real Android test model from secondary selection gate missing')
    dest = module / 'src/test/java' / (TEST_CLASS.replace('.', '/') + '.java')
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open('xb') as out:
        out.write(position['fixed'](src, BASE + TEST, TEST_BLOB).read_bytes())
    font = position['font_helper'](src)
    agent['run_test_step'](producer, 'libass-session-real-android-junit',
        font['command'](test_env) + [':lib-exoplayer:testReleaseUnitTest', '--tests', TEST_CLASS],
        root, test_env, work / 'logs', deadline, 600, 'lib-exoplayer', (TEST_CLASS,))
    agent['verify'](src, root, env, position, 'lib-exoplayer',
                    work / 'logs/libass-session-real-android-junit.log')
    position['selection_helper'](src)['verify_runtime_log'](work / 'logs/libass-session-real-android-junit.log')
    deps['verify_sdk'](env)
    reports = list(module.rglob('TEST-' + TEST_CLASS + '.xml'))
    require(len(reports) == 1, 'actual session Android JUnit report absent/ambiguous')
    report = ET.parse(reports[0]).getroot()
    rows = report.findall('testcase')
    require(int(report.get('tests', '0')) == len(rows) == len(TEST_CASES)
            and {row.get('name') for row in rows} == TEST_CASES
            and all(int(report.get(k, '0')) == 0 for k in ('errors', 'failures', 'skipped'))
            and all(row.get('classname') == TEST_CLASS and all(row.find(k) is None
                    for k in ('error', 'failure', 'skipped')) for row in rows),
            'actual session ownership JUnit result drift')
    require(state['shas'] == {name: position['sha'](path) for name, path in aars.items()},
            'session AAR drift during Android tests')
    print('PASS_LIBASS_SESSION_ACTUAL_ANDROID_OWNERSHIP_JUNIT', len(rows),
          'NO_ANDROID_NATIVE_DECODE_OR_PLAYER_VIEW', flush=True)
