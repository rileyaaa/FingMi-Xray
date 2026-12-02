#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Actual PlayerView subtitle layer adoption after the fixed route/offset candidates."""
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

BASE = 'migration/libass-view/'
UI = 'androidx/media3/ui/'
ASS = UI + 'libass/'
JAVA = 'libraries/ui/src/main/java/'
SOURCES = {
    'SubtitleViewEpoch.java': 'f8a2fee11ffef320bc9cdd48574552ab3452806f',
    'SubtitleViewEpochContract.java': '518f1bb10b84c7212863a03afacb6615b0363c9c',
    'LibassSubtitleLayer.java': 'a3ddbec7a88bd310fccaa84cef40f0dc5ad7657e',
    'LibassPlayerViewController.java': '811436e03ed23b83e69b27bfa49a9f8d08355940',
    'SubtitleAppearance.java': '0345b020970076fc6ed1118387c2ef9b9f35f377',
    'LibassViewFrameFixture.java': 'dc90b66346691567d14357d2845c746c7a280942',
    'LibassPlayerViewControllerTest.java': 'b11759bc9baea793d5e344ffa472bc4975a4978a',
}
PRODUCT = ('SubtitleViewEpoch.java', 'LibassSubtitleLayer.java', 'LibassPlayerViewController.java',
           'SubtitleAppearance.java')
APPEARANCE = '42da597a0a9413b21b116c0d21a16fc44aa15e7b'
PLAN = 'bc27c866a1fc647919619d1a216cdfa0bf3bfd77'
VIEW_PACKAGE = '6d8b408fb854fc0e59d172a35c553afeaa909d8b'
ACTUAL_PACKAGE = 'b81865f1ffddeb67bdb58d51aef88b28cb300086'
ROUTE = 'e18b3ab72d6e81c01bbc874a9c3e31a7780cb295'
PRESENTATION = '68b069e76166f4c65453df455a0312030d3cfa61'
DEPS = 'b086f2486a2d0cd7ecbdfc61189c5544626eedfb'
AGENT = '7d33c31b19ea5c614c8e97c1a1089ed292ca118b'
OLD_OWNERS = {UI + n for n in ('PlayerView', 'SubtitleView', 'CanvasSubtitleOutput',
                               'SubtitlePainter', 'WebViewSubtitleOutput')}
NEW_OWNERS = {ASS + n.removesuffix('.java') for n in PRODUCT}
ADDED = {ASS + n + '.class' for n in (
    'SubtitleViewEpoch', 'SubtitleAppearance', 'LibassSubtitleLayer', 'LibassSubtitleLayer$NativeSlot',
    'LibassPlayerViewController', 'LibassPlayerViewController$Source',
    'LibassPlayerViewController$SessionSource')}
REQUIRED = {n + '.class' for n in OLD_OWNERS} | {UI + 'SubtitleView$Output.class'}
TEST = ASS.replace('/', '.') + 'LibassPlayerViewControllerTest'
FIXTURE = 'androidx.media3.exoplayer.libass.LibassViewFrameFixture'
CASES = {'nativeEmptyHoldAndOrdinaryFallback', 'sameUriTransitionAndActualTrackCallbackClearNative',
         'playerReplacementDetachAndOldCloseCannotAffectNewOwner', 'forcedStyleAndExplicitFaceUseRealOrdinaryOutput',
         'unresolvedFontPreferenceStaysFallbackUntilCleared', 'oneAppearancePublicationKeepsBothOrdinaryStylesAndResets'}
MARKER = 'PASS_LIBASS_VIEW_EPOCH_CONTRACT 40'
HOST = 'app/src/main/java/com/fongmi/android/tv/'
UI_DEP = 'dependencies { implementation(project(":lib-exoplayer")) }\n'


def require(ok, why):
    if not ok:
        raise RuntimeError('libass view: ' + why)


def blob(raw):
    return hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()


def fixed(root, path, oid):
    p = root / path
    require(p.is_file() and p.resolve() == p and blob(p.read_bytes()) == oid, 'fixed input ' + path)
    return p


def files(src):
    return {n: fixed(src, BASE + n, oid) for n, oid in SOURCES.items()}


def plan(src):
    q = json.loads(fixed(src, BASE + 'view-port.json', PLAN).read_bytes())
    require(q['schema'] == 1 and q['media'] == '3c2cbe8ac742c2fe15eff52f03eeb3b1b648848d'
            and q['tv'] == 'd3a0b84b24cf6628d72a4dbc2be453875b005536'
            and len(q['patches']) == len(OLD_OWNERS)
            and {row['path'] for row in q['patches']} == {JAVA + n + '.java' for n in OLD_OWNERS}
            and len(q['host']) == 1 and q['host'][0]['path'] == HOST + 'player/exo/ExoSubtitleController.java',
            'patch scope')
    return q


def appearance_helper(src):
    return runpy.run_path(str(fixed(src, BASE + 'verify-appearance.py', APPEARANCE)))


def preflight(src):
    files(src)
    plan(src)
    route = runpy.run_path(str(fixed(src, 'migration/adopt-libass-route.py', ROUTE)))
    fixed(src, 'migration/adopt-subtitle-presentation.py', PRESENTATION)
    fixed(src, BASE + 'verify-view-package.py', VIEW_PACKAGE)
    fixed(src, 'migration/embedded-transcript/verify-package.py', ACTUAL_PACKAGE)
    appearance_helper(src)['host_writes'](src, src, route)
    settings = fixed(src, HOST + 'setting/SubtitleSetting.java',
                     '6cfef21353c64457afe43f328feedecb8dd7276b').read_text(encoding='utf-8')
    engine = fixed(src, HOST + 'player/exo/ExoPlayerEngine.java',
                   '968e64bc90344a0053b2b1783ac5d42d5ac06489').read_text(encoding='utf-8')
    activity = fixed(src, HOST + 'ui/activity/PlaybackActivity.java',
                     'c7a3a03290da7f28bf65cdb6ef7aae9bcbabe850').read_text(encoding='utf-8')
    require(all(s in settings for s in ('ExternalFont.getTypeface(font)', 'setBitmapSubtitleBrightness(',
            'setTextSizeScale(getAppliedScale(), (float) DEFAULT_TEXT_SIZE_FRACTION)',
            'setApplyEmbeddedStyles(!isStyleForced())'))
            and 'subtitles.bindPlayerView(playerView);' in engine
            and 'playerView.setPlayer(player);' in activity
            and 'player().bindPlayerView(playerView);' in activity,
            'actual host view/style call edges')
    print('PASS_LIBASS_VIEW_FIXED_HOST_PROJECTION_NOT_ANDROID', flush=True)


def apply_host(src, root):
    route = runpy.run_path(str(fixed(src, 'migration/adopt-libass-route.py', ROUTE)))
    for p, raw in appearance_helper(src)['host_writes'](src, root, route).items():
        p.write_bytes(raw)


def run_local(src, scratch, java_home, env, step, jar=None):
    source = files(src)
    classes = scratch / 'epoch-classes'
    classes.mkdir()
    clean = dict(env, LC_ALL='C.UTF-8')
    for key in ('CLASSPATH', 'JAVA_TOOL_OPTIONS', '_JAVA_OPTIONS', 'JDK_JAVA_OPTIONS'):
        clean.pop(key, None)
    home = Path(java_home)
    command = [home / 'bin/javac', '--release', '8', '-encoding', 'UTF-8',
               '-Xlint:all,-options', '-Werror', '-d', classes]
    if jar is None:
        command += [source['SubtitleViewEpoch.java']]
    else:
        command += ['-cp', jar]
    step('libass-view-epoch-javac', command + [source['SubtitleViewEpochContract.java']], scratch, clean)
    cp = str(classes) if jar is None else os.pathsep.join(map(str, (classes, jar)))
    raw = step('libass-view-epoch-jvm', [home / 'bin/java', '-ea', '-cp', cp,
               ASS.replace('/', '.') + 'SubtitleViewEpochContract'], scratch, clean)
    require(raw.splitlines().count(MARKER) == 1, 'actual epoch contract result')


def local(src):
    # Pure source contract deliberately needs no Android project or Gradle.
    files(src)
    plan(src)
    javac = shutil.which('javac')
    require(javac is not None, 'JDK absent')
    def step(label, cmd, cwd, env):
        result = subprocess.run(list(map(str, cmd)), cwd=cwd, env=env, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60, check=True)
        print(result.stdout, end='', flush=True)
        return result.stdout
    with tempfile.TemporaryDirectory(prefix='libass-view-') as temp:
        run_local(src, Path(temp).resolve(), Path(javac).resolve().parent.parent, os.environ, step)


def adopt(src, root, work, aars, env, deadline, producer, position, prior):
    preflight(src)
    source = files(src)
    sha = position['sha']
    require(prior['shas'] == {n: sha(p) for n, p in aars.items()}, 'same-run offset AAR drift')
    route = runpy.run_path(str(fixed(src, 'migration/adopt-libass-route.py', ROUTE)))
    writes = route['project'](root, plan(src)['patches'])
    font = position['font_helper'](src)
    ops = font['helper'](src, font['OPS'], font['OPS_BLOB'])
    proof = position['state_helper'](src)['class_proof'](src, position)
    aar = aars['lib-ui']
    review = runpy.run_path(str(fixed(src, BASE + 'verify-view-package.py', VIEW_PACKAGE)))
    package = runpy.run_path(str(fixed(src, 'migration/embedded-transcript/verify-package.py', ACTUAL_PACKAGE)))
    zip_evidence = font['helper'](src, font['CONSUMPTION'], font['CONSUMPTION_BLOB'])
    review['selftest'](ops, zip_evidence)
    resources = review['resource_sources'](src, root)
    old_ref = work / 'libass-view-prior-ui.aar'
    package['fixed_reference'](old_ref, aar, prior['shas']['lib-ui'])
    before = ops['archive'](aar)
    require(before == ops['archive'](old_ref), 'actual prior UI AAR byte reference')
    before_members = review['snapshot'](old_ref, before, zip_evidence)
    require(ADDED.isdisjoint(before[1][0]) and REQUIRED <= set(before[1][0]), 'class baseline')
    others = {n: sha(p) for n, p in aars.items() if n != 'lib-ui'}
    proof['intermediate_family'](root, aar, before[1][0], OLD_OWNERS, 'libass-view-before')
    scratch = work / 'libass-view-class-evidence'
    scratch.mkdir()
    original = scratch / 'original'
    original.mkdir()
    originals = []
    for p, raw in writes.items():
        old = original / p.name
        old.write_bytes(p.read_bytes())
        originals.append(old)
        p.write_bytes(raw)
    additions = []
    for name in PRODUCT:
        dest = root / (JAVA + ASS + name)
        dest.parent.mkdir(parents=True, exist_ok=True)
        require(dest.parent.resolve() == dest.parent and not dest.exists(), 'new UI source collision')
        with dest.open('xb') as out:
            out.write(source[name].read_bytes())
        additions.append(dest)
    gradle = root / 'libraries/ui/build.gradle.kts'
    require(gradle.is_file() and gradle.resolve() == gradle, 'actual UI Gradle path')
    raw = gradle.read_text(encoding='utf-8')
    require('implementation(project(":lib-exoplayer"))' not in raw and UI_DEP not in raw,
            'UI implementation dependency drift')
    # Only the already built, fixed source project; no new Maven coordinate.
    with gradle.open('a', encoding='utf-8') as out:
        out.write('\n' + UI_DEP)
    command = font['command'](env)
    if '--offline' not in command:
        command.append('--offline')
    script, captures = proof['capture_script'](root, scratch, modules=('lib-ui',))
    owners = OLD_OWNERS | NEW_OWNERS
    witness = package['capture'](root, scratch, {'lib-ui': owners}, {'lib-ui': aar})
    tasks = [item for task in ('compileReleaseJavaWithJavac', 'extractReleaseAnnotations',
             'syncReleaseLibJars', 'bundleReleaseAar') for item in (':lib-ui:' + task, '--rerun')]
    step = producer['run_step']
    step('libass-view-real-ui-assemble', command + ['--no-build-cache', '--init-script', script,
        '--init-script', witness, *tasks, ':lib-ui:assembleRelease'],
        root, env, work / 'logs', deadline, 600)
    candidate_sha = sha(aar)
    after = ops['archive'](aar)
    after_members = review['snapshot'](aar, after, zip_evidence)
    print('LIBASS_VIEW_ACTUAL_CONTAINER_IDENTITY', json.dumps({
        'before_aar_sha256': prior['shas']['lib-ui'], 'after_aar_sha256': candidate_sha,
        'before_classes_jar_sha256': hashlib.sha256(before[0]).hexdigest(),
        'after_classes_jar_sha256': hashlib.sha256(after[0]).hexdigest()},
        sort_keys=True), flush=True)
    review['differences'](before_members, after_members, before[1], after[1])
    package['verify_bundle'](scratch, 'lib-ui', root, aar, prior['shas']['lib-ui'])
    package['fixed_reference'](old_ref, aar, prior['shas']['lib-ui'])
    require(review['resource_sources'](src, root) == resources
            and gradle.read_text(encoding='utf-8') == raw + '\n' + UI_DEP,
            'UI resource or fixed implementation dependency drift')
    require(sha(aar) == candidate_sha, 'UI AAR container changed after actual bundle')
    proof['intermediate_family'](root, aar, after[1][0], owners, 'libass-view-after')
    config = proof['load_capture'](captures, 'lib-ui', root, Path(env['ANDROID_HOME']))
    require(all(str(p) in config['sources'] for p in (*writes, *additions)), 'actual UI Javac inputs')
    def family_bytes(jar):
        classes = proof['class_bytes'](jar)
        return {n: classes[n] for n in proof['family'](classes, owners)}
    replay_old = proof['source_replay']('libass-view-replay-old', config, originals,
        before[0], owners, scratch, env, step, work / 'logs', deadline, root, 'lib-ui')
    replay_new = proof['source_replay']('libass-view-replay-new', config, [*writes, *additions],
        before[0], owners, scratch, env, step, work / 'logs', deadline, root, 'lib-ui')
    require(replay_old == family_bytes(before[0]) and replay_new == family_bytes(after[0]),
            'exact independent UI class family byte witness')
    require(set(replay_new) == set(replay_old) | ADDED and ADDED.isdisjoint(replay_old),
            'exact new UI class inventory')
    changed = {n for n in replay_old if replay_old[n] != replay_new[n]}
    require(REQUIRED <= changed <= proof['family'](replay_old, OLD_OWNERS), 'reviewed UI family delta')
    # The new physical AAR must be the actual bundle of this compiler and
    # sync task, not a reconstructed or normalized ZIP. Its packed family
    # is independently compared to the actual raw replay.
    packaged, _ = package['verify'](scratch, 'lib-ui', owners, after, replay_new, proof)
    require(packaged == replay_new, 'UI compiler/packaged family bytes changed')
    review['strict_delta'](before_members, after_members, before[1], after[1],
                           ADDED, changed, ops, zip_evidence)
    require(sha(old_ref) == prior['shas']['lib-ui'] and sha(aar) == candidate_sha and
            ops['archive'](aar) == after, 'UI archive changed during member proof')
    require(others == {n: sha(p) for n, p in aars.items() if n != 'lib-ui'}, 'other AAR drift')
    print('LIBASS_VIEW_EXACT_UI_CLASS_DELTA', json.dumps({'added': sorted(ADDED), 'changed': sorted(changed)},
          sort_keys=True), flush=True)
    jar = scratch / 'actual-ui.jar'
    jar.write_bytes(after[0])
    shas = {n: sha(p) for n, p in aars.items()}
    def local_step(label, cmd, cwd, clean):
        step(label, cmd, cwd, clean, work / 'logs', deadline, 90)
        return (work / 'logs' / (label + '.log')).read_text(encoding='utf-8')
    run_local(src, scratch, env['JAVA_HOME'], env, local_step, jar=jar)
    common = scratch / 'appearance-actual-common.jar'
    common.write_bytes(ops['archive'](aars['lib-common'])[0])
    appearance_helper(src)['run_local'](src, scratch, env['JAVA_HOME'], env, local_step,
                                       jars=(jar, common))
    require(shas == {n: sha(p) for n, p in aars.items()}, 'AAR drift during view contract')
    print('PASS_LIBASS_VIEW_REAL_AAR_STRICT_REPLAY', len(ADDED), len(changed), flush=True)
    return {'added': ADDED, 'shas': shas}


def verify(src, root, work, aars, env, deadline, producer, position, state):
    require(state['shas'] == {n: position['sha'](p) for n, p in aars.items()}, 'AAR drift before UI tests')
    module = root / 'libraries/ui'
    for clazz, name in ((TEST, 'LibassPlayerViewControllerTest.java'), (FIXTURE, 'LibassViewFrameFixture.java')):
        dest = module / 'src/test/java' / (clazz.replace('.', '/') + '.java')
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open('xb') as out:
            out.write(files(src)[name].read_bytes())
    prior_ui = runpy.run_path(str(fixed(src, 'migration/adopt-host-ui.py', 'a071227ec61ed7896fd559edc0e48d279b9c6bbe')))
    prior_video = runpy.run_path(str(fixed(src, 'migration/adopt-host-video-transform.py',
                                         'f72cb5b1b313605a3cc54ed7107e8df52b685449')))
    cases = {TEST: CASES, prior_ui['UI_TEST_CLASS']: prior_ui['UI_CASES'],
             prior_video['TEST_CLASS']: prior_video['CASES']}
    for clazz, oid in ((prior_ui['UI_TEST_CLASS'], prior_ui['UI_TEST_BLOB']),
                       (prior_video['TEST_CLASS'], prior_video['TEST_BLOB'])):
        fixed(module, 'src/test/java/' + clazz.replace('.', '/') + '.java', oid)
    deps = runpy.run_path(str(fixed(src, 'migration/prepare-gradle-deps.py', DEPS)))
    agent = runpy.run_path(str(fixed(src, 'migration/prepare-jacoco-agent.py', AGENT)))
    agent['verify'](src, root, env, position, 'lib-ui')
    test_env = deps['offline_test_environment'](env)
    model = (module / 'build.gradle.kts').read_text(encoding='utf-8')
    require(model.count(UI_DEP) == 1 and model.count('val fingmiHostUiComponents =') == 1
            and model.count('testImplementation(libs.robolectric)') == 1, 'fixed UI model')
    command = position['font_helper'](src)['command'](test_env) + [':lib-ui:testReleaseUnitTest']
    for clazz in cases:
        command += ['--tests', clazz]
    label = 'libass-view-real-android-junit'
    agent['run_test_step'](producer, label, command, root, test_env, work / 'logs', deadline, 600,
                           'lib-ui', tuple(cases))
    log = work / 'logs' / (label + '.log')
    lines = log.read_text(encoding='utf-8').splitlines()
    require(all(lines.count(name) == 1 for name in (
        'HOST_UI_RELEASE_UNIT_TEST_BUILDER_ENABLED :lib-ui release',
        'HOST_UI_RELEASE_UNIT_TEST_MODEL_PRESENT :lib-ui release',
        'HOST_UI_RELEASE_UNIT_TEST_EXECUTION :lib-ui:testReleaseUnitTest',
        '> Task :lib-ui:testReleaseUnitTest')), 'actual UI test task/model not executed')
    agent['verify'](src, root, env, position, 'lib-ui', log)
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
                        for k in ('error', 'failure', 'skipped')) for row in rows), 'JUnit result ' + clazz)
    require(state['shas'] == {n: position['sha'](p) for n, p in aars.items()}, 'AAR drift during UI tests')
    print('PASS_LIBASS_VIEW_ACTUAL_UI_FIXTURE_JUNIT', sum(map(len, cases.values())),
          'SYNTHETIC_FRAMES_NOT_NATIVE_DEVICE', flush=True)


if __name__ == '__main__':
    require(len(sys.argv) == 3 and sys.argv[1] == '--local',
            'usage: adopt-libass-view.py --local <source-root>')
    local(Path(sys.argv[2]).resolve())
