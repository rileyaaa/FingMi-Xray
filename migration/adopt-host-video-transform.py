#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Restore fixed TV's video-only transform on the actual same-author PlayerView."""
import json
from pathlib import Path
import runpy
import xml.etree.ElementTree as ET

BASE = 'migration/host-video/'
VALUE = 'VideoTransform.java'
VALUE_BLOB = '8a5e8ad4a49ed0069149f39d13a3be31b0763b00'
PLAN = 'player-view-transform.json'
PLAN_BLOB = '6586ddcbc91b9cf04b116bacae1f3ba4382fd002'
PLAYER_PATH = 'libraries/ui/src/main/java/androidx/media3/ui/PlayerView.java'
PLAYER_BASE = 'd98439852845556acc9efa9a57f8a52f8c1455bc'
PLAYER_PORT = 'c1f543c4979abc1d39a14a7b0df461b6345161ea'
VALUE_PATH = 'libraries/common/src/main/java/androidx/media3/common/' + VALUE
VALUE_CLASS = 'androidx/media3/common/VideoTransform.class'
PLAYER_OWNER = 'androidx/media3/ui/PlayerView'
PLAYER_CLASS = PLAYER_OWNER + '.class'
PLAYER_FAMILY = {PLAYER_CLASS} | {PLAYER_OWNER + '$' + name + '.class' for name in (
    'ControllerVisibilityListener', 'FullscreenButtonClickListener', 'ArtworkDisplayMode',
    'ImageDisplayMode', 'ShowBuffering', 'ComponentListener', 'Api34', 'SurfaceSyncGroupCompatV34')}
PLAYER_NESTED_CHANGED = {PLAYER_OWNER + '$' + name + '.class' for name in (
    'ComponentListener', 'Api34', 'SurfaceSyncGroupCompatV34')}
PLAYER_MARKER = PLAYER_OWNER + '$1.class'
JACOCO = 'b9ef646f38ceaccd61a1345c1aae0388c6ebb436'
TEST = 'PlayerViewVideoTransformTest.java'
TEST_BLOB = '0929acf75f2723e33bbd1222b05503e0456bca90'
TEST_CLASS = 'androidx.media3.ui.danmaku.PlayerViewVideoTransformTest'
CASES = {'videoOnlyScalePanAndUntransformedBounds', 'aspectOverrideFitFillAndResetKeepTransform',
         'renderReplacementAndLayoutKeepNormalizedPan', 'animationFinishCancellationAndValueBoundaries'}
DEPS = '651d634ac0565d781fa525f06d802d52b453c6c1'


def require(ok, why):
    if not ok:
        raise RuntimeError('host video transform: ' + why)


def preflight(src, position):
    fixed = position['fixed']
    fixed(src, BASE + VALUE, VALUE_BLOB)
    fixed(src, BASE + TEST, TEST_BLOB)
    plan = json.loads(fixed(src, BASE + PLAN, PLAN_BLOB).read_bytes())
    require(plan['schema'] == 1 and plan['repository'] == 'FongMi/media'
            and plan['commit'] == '3c2cbe8ac742c2fe15eff52f03eeb3b1b648848d'
            and plan['path'] == PLAYER_PATH and plan['base'] == PLAYER_BASE
            and plan['result'] == PLAYER_PORT and len(plan['edits']) == 10,
            'fixed actual PlayerView port plan drift')
    command = fixed(src, 'app/src/main/java/com/fongmi/android/tv/player/exo/ExoCommand.java',
                    'b9f853d449a6a8ae3d3cfb8f67e37d7106757f93').read_text(encoding='utf-8')
    touch = fixed(src, 'app/src/mobile/java/com/fongmi/android/tv/ui/custom/TouchInput.java',
                  '5b5f5fd40d1d2d49e6d7766580e901d2b13e29bd').read_text(encoding='utf-8')
    docs = fixed(src, 'website/app/playback-commands.ts',
                 'd598dc0c4bd3ea6fc5b2a057d7b5182a4a3cfd5d').read_text(encoding='utf-8')
    require(all(s in command for s in ('VideoTransform.MAX_SCALE', 'playerView.getVideoTransform()',
        'playerView.setVideoTransform(new VideoTransform(', 'playerView.getVideoAspectRatioOverride()',
        'playerView.setVideoAspectRatioOverride(aspectRatio)'))
        and all(s in touch for s in ('videoView.finishVideoTransformAnimation()',
            'pinchContentBounds.set(videoView.getVideoBounds())',
            'transform.panX * pinchContentBounds.width() * transform.scaleX',
            'offsetX / (pinchContentBounds.width() * scaleX)',
            'videoView.animateVideoTransform(target, 180)', 'VideoTransform.DEFAULT'))
        and all(s in docs for s in ('10000', '保留額外縮放與平移', '字幕、彈幕與控制介面大小不變')),
        'fixed TV command/touch/documentation contract drift')
    print('PASS_HOST_VIDEO_FIXED_TV_COMMAND_TOUCH_CONTRACT_NOT_HOST_JAVAC', flush=True)
    return plan


def prove_player_family(root, work, aars, before, after, old_source, player,
                        proof, captures, scratch, env, deadline, producer, position):
    # Independently compile the exact old and projected PlayerView sources
    # against the actual same-task JavaCompile inputs. The common AAR has
    # already passed an exact +1-only delta, so both replays use the same
    # extended classpath without any altered existing Common class.
    config = proof['load_capture'](captures, 'lib-ui', root, Path(env['ANDROID_HOME']))
    require(str(player) in config['sources'], 'actual UI Javac did not consume fixed PlayerView')
    old_dir = scratch / 'original'
    old_dir.mkdir()
    original = old_dir / player.name
    original.write_bytes(old_source)
    require(position['blob'](original.read_bytes()) == PLAYER_BASE
            and position['blob'](player.read_bytes()) == PLAYER_PORT, 'exact replay source drift')
    anchor = b'  private final class ComponentListener'
    projected = player.read_bytes()
    require(old_source.count(anchor) == projected.count(anchor) == 1
            and old_source.split(anchor)[1] == projected.split(anchor)[1],
            'fixed ComponentListener/Api34/SurfaceSyncGroup source bodies changed')
    print('PASS_HOST_VIDEO_FIXED_NESTED_SOURCE_TAIL_UNCHANGED', 3, flush=True)
    owners = {PLAYER_OWNER}
    step = producer['run_step']
    def family_bytes(jar):
        classes = proof['class_bytes'](jar)
        return {n: classes[n] for n in proof['family'](classes, owners)}
    actual_old = family_bytes(before[0])
    actual_new = family_bytes(after[0])
    replay_old = proof['source_replay']('host-video-replay-player-old', config, [original],
        before[0], owners, scratch, env, step, work / 'logs', deadline, root, 'lib-ui')
    replay_new = proof['source_replay']('host-video-replay-player-new', config, [player],
        before[0], owners, scratch, env, step, work / 'logs', deadline, root, 'lib-ui')
    proof['require_witness'](actual_old, replay_old, PLAYER_FAMILY, PLAYER_MARKER, 'PlayerView-old')
    proof['require_witness'](actual_new, replay_new, PLAYER_FAMILY, PLAYER_MARKER, 'PlayerView-new')
    require(set(replay_old) == set(replay_new), 'unexpected PlayerView class inventory delta')
    for replay in (replay_old, replay_new):
        if PLAYER_MARKER in replay:
            proof['marker_identity'](replay[PLAYER_MARKER], PLAYER_MARKER)
    changed = {n for n in replay_old if replay_old[n] != replay_new[n]}
    require(changed == {PLAYER_CLASS} | PLAYER_NESTED_CHANGED,
            'fixed independently replayed PlayerView delta differs from reviewed four-class closure')
    # Report exact signatures from both real AARs. Internal classes have
    # unchanged source bodies and must retain their full javap descriptors.
    signatures = scratch / 'signatures'
    signatures.mkdir()
    for name in sorted(changed):
        reports = []
        for side, classes in (('old', actual_old), ('new', actual_new)):
            path = signatures / (side + '-' + name.rsplit('/', 1)[-1])
            path.write_bytes(classes[name])
            tag = 'host-video-abi-' + side + '-' + name.rsplit('/', 1)[-1]
            step(tag, [Path(env['JAVA_HOME']) / 'bin/javap', '-p', '-s', path],
                 signatures, env, work / 'logs', deadline, 30)
            reports.append((work / 'logs' / (tag + '.log')).read_text(encoding='utf-8').splitlines())
        import difflib
        delta = list(difflib.unified_diff(reports[0], reports[1], fromfile='old', tofile='new', lineterm=''))
        require(len(delta) <= 256, 'bounded actual PlayerView signature report')
        print('HOST_VIDEO_ACTUAL_ABI_DELTA', name, json.dumps(delta, ensure_ascii=True), flush=True)
        if name in PLAYER_NESTED_CHANGED:
            require(not delta, 'unexpected unchanged nested source signature drift ' + name)
    print('PASS_HOST_VIDEO_INDEPENDENT_JAVAC_RAW_BYTES_AND_ABI',
          json.dumps({n: [proof['digest'](actual_old[n]), proof['digest'](actual_new[n])]
                      for n in sorted(changed)}, sort_keys=True), flush=True)
    return changed


def adopt(src, root, work, aars, env, deadline, producer, position, prior):
    plan = preflight(src, position)
    sha = position['sha']
    require(prior['shas'] == {n: sha(p) for n, p in aars.items()}, 'same-run previous AAR drift')
    font = position['font_helper'](src)
    ops = font['helper'](src, font['OPS'], font['OPS_BLOB'])
    before = {n: ops['archive'](aars[n]) for n in ('lib-common', 'lib-ui')}
    require(VALUE_CLASS not in before['lib-common'][1][0]
            and PLAYER_CLASS in before['lib-ui'][1][0], 'wrong transform baseline')
    others = {n: sha(p) for n, p in aars.items() if n not in before}
    proof = position['state_helper'](src)['class_proof'](src, position)
    scratch = work / 'host-video-class-evidence'
    scratch.mkdir()
    proof['intermediate_family'](root, aars['lib-ui'], before['lib-ui'][1][0],
                                 {PLAYER_OWNER}, 'host-video-before')
    player = position['fixed'](root, PLAYER_PATH, PLAYER_BASE)
    old_source = player.read_bytes()
    data = old_source
    for old, new in plan['edits']:
        old, new = old.encode('utf-8'), new.encode('utf-8')
        require(old and data.count(old) == 1, 'actual PlayerView exact source anchor drift')
        data = data.replace(old, new, 1)
    require(position['blob'](data) == PLAYER_PORT, 'actual PlayerView result blob drift')
    require(b'Apache License, Version 2.0' in data, 'source license lost')
    player.write_bytes(data)
    with (root / VALUE_PATH).open('xb') as out:
        out.write(position['fixed'](src, BASE + VALUE, VALUE_BLOB).read_bytes())
    command = font['command'](env)
    if '--offline' not in command:
        command.append('--offline')
    script, captures = proof['capture_script'](root, scratch, modules=('lib-ui',))
    producer['run_step']('host-video-real-common-ui-assemble',
        command + ['--no-build-cache', '--init-script', script,
                   ':lib-common:assembleRelease', ':lib-ui:assembleRelease'],
        root, env, work / 'logs', deadline, 600)
    after = {n: ops['archive'](aars[n]) for n in before}
    for n in before:
        old, new = before[n][1][0], after[n][1][0]
        print('HOST_VIDEO_ACTUAL_AAR_DELTA', n, json.dumps({
            'added': sorted(set(new) - set(old)), 'removed': sorted(set(old) - set(new)),
            'changed': sorted(k for k in old.keys() & new.keys() if old[k] != new[k]),
        }, sort_keys=True), flush=True)
    ops['delta'](before['lib-common'][1], after['lib-common'][1], {VALUE_CLASS}, set())
    proof['intermediate_family'](root, aars['lib-ui'], after['lib-ui'][1][0],
                                 {PLAYER_OWNER}, 'host-video-after')
    current_hashes = {n: sha(p) for n, p in aars.items()}
    changed = prove_player_family(root, work, aars, before['lib-ui'], after['lib-ui'],
        old_source, player, proof, captures, scratch, env, deadline, producer, position)
    ops['delta'](before['lib-ui'][1], after['lib-ui'][1], set(), changed)
    require(current_hashes == {n: sha(p) for n, p in aars.items()}, 'AAR changed during exact replay')
    require(others == {n: sha(p) for n, p in aars.items() if n not in before},
            'unrelated AAR drift')
    shas = {n: sha(p) for n, p in aars.items()}
    jar = work / 'host-video-actual-ui.jar'
    jar.write_bytes(after['lib-ui'][0])
    producer['run_step']('host-video-actual-abi',
        [Path(env['JAVA_HOME']) / 'bin/javap', '-classpath', jar, '-c', '-p',
         'androidx.media3.ui.PlayerView'], root, env, work / 'logs', deadline, 60)
    raw = (work / 'logs/host-video-actual-abi.log').read_text(encoding='utf-8')
    edges = ('View.setScaleX:', 'View.setScaleY:', 'View.setTranslationX:', 'View.setTranslationY:',
             'View.setPivotX:', 'View.setPivotY:', 'ValueAnimator.addUpdateListener:',
             'ValueAnimator.end:', 'ValueAnimator.cancel:', 'applyVideoTransform:',
             'updateAspectRatio:', 'onContentAspectRatioChanged:', 'setClipChildren:', 'Canvas.clipRect:')
    require(all(edge in raw for edge in edges), 'actual video view call edges drift')
    require(shas == {n: sha(p) for n, p in aars.items()}, 'transform AAR drift')
    print('PASS_HOST_VIDEO_REAL_AAR_STRICT_DELTA', 1, len(changed), len(edges), json.dumps(shas, sort_keys=True),
          'NOT_HOST_JAVAC_OR_DECODED_PIXELS_OR_DEVICE', flush=True)
    return {'shas': shas, 'added': {VALUE_CLASS}}


def verify(src, root, work, aars, env, deadline, producer, position, state):
    require(state['shas'] == {n: position['sha'](p) for n, p in aars.items()},
            'video AAR drift before real UI JUnit')
    deps = runpy.run_path(str(position['fixed'](src, 'migration/prepare-gradle-deps.py', DEPS)))
    agent = runpy.run_path(str(position['fixed'](src, 'migration/prepare-jacoco-agent.py', JACOCO)))
    agent['verify'](src, root, env, position, 'lib-ui')
    test_env = deps['offline_test_environment'](env)
    module = root / 'libraries/ui'
    model = (module / 'build.gradle.kts').read_text(encoding='utf-8')
    require(model.count('val fingmiHostUiComponents =') == 1
            and model.count('testImplementation(libs.robolectric)') == 1
            and 'HOST_UI_RELEASE_UNIT_TEST_EXECUTION :lib-ui:testReleaseUnitTest' in model,
            'real UI test model from host UI gate absent')
    target = module / 'src/test/java' / (TEST_CLASS.replace('.', '/') + '.java')
    require((target.parent / 'DanmakuPlayerViewControllerTest.java').is_file(),
            'exact laid-out SurfaceView fixture absent')
    with target.open('xb') as out:
        out.write(position['fixed'](src, BASE + TEST, TEST_BLOB).read_bytes())
    agent['run_test_step'](producer, 'host-video-real-view-junit',
        position['font_helper'](src)['command'](test_env) +
        [':lib-ui:testReleaseUnitTest', '--tests', TEST_CLASS],
        root, test_env, work / 'logs', deadline, 600, 'lib-ui', (TEST_CLASS,))
    lines = (work / 'logs/host-video-real-view-junit.log').read_text(encoding='utf-8').splitlines()
    require(all(lines.count(label) == 1 for label in (
        'HOST_UI_RELEASE_UNIT_TEST_BUILDER_ENABLED :lib-ui release',
        'HOST_UI_RELEASE_UNIT_TEST_MODEL_PRESENT :lib-ui release',
        'HOST_UI_RELEASE_UNIT_TEST_EXECUTION :lib-ui:testReleaseUnitTest',
        '> Task :lib-ui:testReleaseUnitTest')), 'real video UI task/model did not execute')
    agent['verify'](src, root, env, position, 'lib-ui', work / 'logs/host-video-real-view-junit.log')
    deps['verify_sdk'](env)
    reports = list(module.rglob('TEST-' + TEST_CLASS + '.xml'))
    require(len(reports) == 1, 'actual video JUnit report absent/ambiguous')
    report = ET.parse(reports[0]).getroot()
    rows = report.findall('testcase')
    require(len(rows) == len(CASES) == int(report.get('tests', '0'))
            and {row.get('name') for row in rows} == CASES
            and all(int(report.get(k, '0')) == 0 for k in ('errors', 'failures', 'skipped'))
            and all(row.get('classname') == TEST_CLASS
                    and all(row.find(k) is None for k in ('error', 'failure', 'skipped')) for row in rows),
            'actual video layout JUnit results drift')
    require(state['shas'] == {n: position['sha'](p) for n, p in aars.items()},
            'video AAR drift during real UI JUnit')
    print('PASS_HOST_VIDEO_ACTUAL_VIEW_GEOMETRY_JUNIT', len(rows),
          'REAL_VIEW_LAYOUT_AND_RENDER_REPLACEMENT_NOT_DECODED_PIXELS_OR_DEVICE', flush=True)
