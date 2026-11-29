#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Real font catalog and PlayerView danmaku ownership; scoped build and full adoption."""
import concurrent.futures
import json
import os
from pathlib import Path
import runpy
import sys
import tempfile
import time
import traceback
import xml.etree.ElementTree as ET

BASE = 'migration/host-ui/'
FONT = '53683c41f96e1e3d50061616ab8f3049ff8ae3c2'
POSITION = 'f1b598ff24688f1632b63bb3b3474fd4aad4dae7'
SESSION = '428ef12c3f271f59009f7d1db8dded7eb537e8c7'
VIDEO = 'b944b6726ae17153168e9735c38d99860bdfb705'
TRACK = 'd18f003db92dc7f2d783e623be5ad7b0ed879626'
MEDIA_PORTS = '216c09cf0439a72b0a5c8799b2b689002d40d948'
PLAN = '81a7f4e07dfae4d373e865c1dcf7d20d51d76385'
EXTRA = 'fd8ee5881e666523a4d310e8d681a99d1c03f804'
HOST_PLAN = '86beb3d76cc264295c9eb6ed050e57ad3eea781f'
DEPS = 'ac2e62cb789295e5eb36862e701daa1522119b88'
SOURCES = {
    'SubtitleFontFile.java': ('common', 'androidx/media3/common/text/', '493dd04ae5d2b51feae60c75489b5173f33213aa'),
    'LibassFontFile.java': ('exoplayer', 'androidx/media3/exoplayer/libass/', 'da8c1f22b93c15a54cc7bc420dcddcf8ba927030'),
    'DanmakuPlayerViewController.java': ('ui', 'androidx/media3/ui/danmaku/', 'c01c0d9ec505ae28cf138dd3a51064ae25ff995c'),
}
COMMON = {'androidx/media3/common/text/SubtitleFontFile.class'}
EXO = {'androidx/media3/exoplayer/libass/LibassFontFile' + name + '.class'
       for name in ('', '$NameValue', '$Face')}
UI_DIR = 'androidx/media3/ui/danmaku/'
UI = {UI_DIR + 'DanmakuPlayerViewController.class'}
EXPECTED = {'lib-common': COMMON, 'lib-exoplayer': EXO, 'lib-ui': UI}
FONT_TEST = 'FontFileContract.java'
FONT_TEST_BLOB = '6059d899690c5ad85b061b866fc100246604bb86'
UI_TEST = 'DanmakuPlayerViewControllerTest.java'
UI_TEST_BLOB = '6212c6c9e9d5afb24c5ab46ebe5ef5cd51424b63'
FIXTURE_TEST = 'SurfaceFrameFixtureContractTest.java'
FIXTURE_TEST_BLOB = '9afb004d8f4d35af096bbf26e51ca088d124b0e5'
FIXTURE_TEST_CLASS = 'androidx.media3.ui.danmaku.SurfaceFrameFixtureContractTest'
FIXTURE_MARKER = 'PASS_STOCK_ROBOLECTRIC_SURFACE_FRAME_NEGATIVE_CONTROL_NOT_PRODUCT'
UI_TEST_CLASS = 'androidx.media3.ui.danmaku.DanmakuPlayerViewControllerTest'
UI_CASES = {'actualOwnerSnapshotAndDetach', 'sameUriNewGenerationClearsOldTimeline',
            'liveDispatchAndQueuedOldGeneration', 'disabledAndClosedDoNotDispatch'}
HOST_ROWS = {
    'app/src/main/java/com/fongmi/android/tv/player/LiveDanmaku.java':
        ('71aa83bc6a5db5da6cbc2ca12dc4175f69d838cd', '29e59bb10399b995cd92914643b08848e4f20cf2', 7),
    'app/src/main/java/com/fongmi/android/tv/ui/activity/PlaybackActivity.java':
        ('c7a3a03290da7f28bf65cdb6ef7aae9bcbabe850', 'd6dad3fed2b3e5623e0d4aab3051a4a45ff399da', 2),
}


def require(ok, why):
    if not ok:
        raise RuntimeError('host UI: ' + why)


def position_helper(src):
    import hashlib
    path = src / 'migration/adopt-libass-position.py'
    raw = path.read_bytes()
    require(path.resolve() == path and hashlib.sha1(
        b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest() == POSITION, 'position helper drift')
    return runpy.run_path(str(path))


def host_rows(src, position):
    plan = json.loads(position['fixed'](src, BASE + 'host-port.json', HOST_PLAN).read_bytes())
    require(plan['schema'] == 1 and plan['upstream'] == 'd3a0b84b24cf6628d72a4dbc2be453875b005536'
            and plan['prior_plan'] == '84313f28efc294ef2661c9d1bd0f146e10babc33'
            and len(plan['rows']) == 2 and
            {r['path']: (r['base'], r['result'], len(r['edits'])) for r in plan['rows']} == HOST_ROWS,
            'fixed host overlay manifest drift')
    result = {}
    for row in plan['rows']:
        old = position['fixed'](src, row['path'], row['base']).read_bytes()
        new = old
        for before, after in row['edits']:
            a, b = before.encode(), after.encode()
            require(a and new.count(a) == 1, 'host exact anchor drift: ' + row['path'])
            new = new.replace(a, b, 1)
        require(position['blob'](new) == row['result'], 'host exact result drift: ' + row['path'])
        result[row['path']] = (row['base'], row['result'], new)
    return result


def preflight(src, position):
    for name, (_, _, oid) in SOURCES.items():
        position['fixed'](src, BASE + name, oid)
    position['fixed'](src, BASE + FONT_TEST, FONT_TEST_BLOB)
    position['fixed'](src, BASE + UI_TEST, UI_TEST_BLOB)
    position['fixed'](src, BASE + FIXTURE_TEST, FIXTURE_TEST_BLOB)
    external = position['fixed'](src, 'app/src/main/java/com/fongmi/android/tv/player/subtitle/ExternalFont.java',
                                 '6d91178353fbf391290c7820992e401fa03d39e7').read_text()
    require(all(s in external for s in ('LibassFontFile.getFamilyName(file)', 'LibassFontFile.listFaces(file)',
                'face.index', 'face.inCollection', 'face.styleName', 'face.familyName',
                'new SubtitleFontFile(file(), faceIndex)')), 'fixed TV font consumer drift')
    rows = host_rows(src, position)
    activity = rows[next(p for p in rows if p.endswith('/PlaybackActivity.java'))][2].decode()
    live = rows[next(p for p in rows if p.endswith('/LiveDanmaku.java'))][2].decode()
    require(all(s in activity for s in ('danmakuController::post', 'danmakuController.getItems()',
                'danmakuController.bind(playerView)', 'danmakuController.bind(null)',
                'liveDanmaku.setDataSource(live && bound != null ? uri : null, bound)'))
            and all(s in live for s in ('mainHandler.post(() -> deliver(token, parsed))',
                'if (!isCurrent(token) || source == null) return;',
                'sameMedia(sourceItem, sourcePlayer.getCurrentMediaItem())')),
            'fixed TV live delivery source contract drift')
    print('PASS_HOST_UI_FIXED_TV_SOURCE_CONTRACT', len(rows), 'NOT_HOST_JAVAC', flush=True)


def apply_host(src, host, position):
    # Only on the already-owned disposable actual app copy; staged upstream
    # identity and all prior 65 recovery/Xray ports remain unchanged.
    for path, (base, result, data) in host_rows(src, position).items():
        target = position['fixed'](host, path, base)
        target.write_bytes(data)
        position['fixed'](host, path, result)
        print('HOST_UI_EXACT_ACTUAL_HOST_OVERLAY', path, base, result, flush=True)


def adopt(src, root, work, aars, env, deadline, producer, position, prior):
    preflight(src, position)
    sha = position['sha']
    require(prior['shas'] == {n: sha(p) for n, p in aars.items()}, 'same-run previous AAR identity drift')
    font = position['font_helper'](src)
    ops = font['helper'](src, font['OPS'], font['OPS_BLOB'])
    zip_evidence = font['helper'](src, font['CONSUMPTION'], font['CONSUMPTION_BLOB'])
    before = {n: ops['archive'](aars[n]) for n in EXPECTED}
    others = {n: sha(p) for n, p in aars.items() if n not in EXPECTED}
    require(all(classes.isdisjoint(before[n][1][0]) for n, classes in EXPECTED.items()),
            'font/UI class baseline collision')
    for name, (module, package, oid) in SOURCES.items():
        target = root / 'libraries' / module / 'src/main/java' / package / name
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open('xb') as out:
            out.write(position['fixed'](src, BASE + name, oid).read_bytes())
    command = font['command'](env)
    if '--offline' not in command:
        command.append('--offline')
    step = producer['run_step']
    step('host-ui-real-three-aar-assemble', command + [':' + n + ':assembleRelease' for n in EXPECTED],
         root, env, work / 'logs', deadline, 600)
    after = {n: ops['archive'](aars[n]) for n in EXPECTED}
    for name, added in EXPECTED.items():
        old = before[name][1]
        new = after[name][1]
        print('HOST_UI_ACTUAL_AAR_DELTA', name, json.dumps({
            'added': sorted(set(new[0]) - set(old[0])),
            'removed': sorted(set(old[0]) - set(new[0])),
            'changed': sorted(k for k in old[0].keys() & new[0].keys() if old[0][k] != new[0][k]),
            'added_nonclass': sorted(set(new[1]) - set(old[1])),
            'removed_nonclass': sorted(set(old[1]) - set(new[1])),
        }, sort_keys=True), flush=True)
        if name == 'lib-ui' and UI_DIR not in old[1]:
            # A single newly occupied package is the only permitted new
            # non-class member. Check the actual metadata against the exact
            # previously observed AGP/Javac directory form; no ZIP rewriting.
            entries_before = zip_evidence['archive_members'](before[name][0])
            entries_after = zip_evidence['archive_members'](after[name][0])
            print('HOST_UI_ACTUAL_PACKAGE_DIRECTORY', json.dumps(entries_after.get(UI_DIR), sort_keys=True),
                  flush=True)
            require(not any(p.startswith(UI_DIR) for p in entries_before)
                    and {p for p in entries_after if p.startswith(UI_DIR)} == {UI_DIR} | UI
                    and entries_after[UI_DIR] == zip_evidence['PACKAGE_ENTRY']
                    and new[1].get(UI_DIR) == zip_evidence['EMPTY_SHA'],
                    'exact occupied UI package directory identity drift')
            metadata = dict(new[1])
            del metadata[UI_DIR]
            ops['delta'](old, (new[0], metadata, new[2]), added, set())
        else:
            ops['delta'](old, new, added, set())
    require(others == {n: sha(p) for n, p in aars.items() if n not in EXPECTED},
            'unrelated AAR drift')
    shas = {n: sha(p) for n, p in aars.items()}
    folder = work / 'host-ui-contract'
    folder.mkdir()
    jars = {}
    for name, value in after.items():
        jar = folder / (name + '.jar')
        jar.write_bytes(value[0])
        jars[name] = jar
    java = Path(env['JAVA_HOME']) / 'bin'
    classes = folder / 'classes'
    classes.mkdir()
    fixture = Path('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf')
    require(fixture.is_file() and fixture.resolve() == fixture
            and sha(fixture) == 'ae7b7855e115a5966d8b1b3f80f254ccc117ec86f9965e202ee2940453837280',
            'previously verified real fixture font identity drift')
    cp = os.pathsep.join(str(jars[n]) for n in ('lib-common', 'lib-exoplayer'))
    step('host-ui-font-contract-javac', [java / 'javac', '--release', '21', '-encoding', 'UTF-8',
         '-cp', cp, '-d', classes, position['fixed'](src, BASE + FONT_TEST, FONT_TEST_BLOB)],
         folder, env, work / 'logs', deadline, 60)
    step('host-ui-font-contract-real-aar', [java / 'java', '-cp', str(classes) + os.pathsep + cp,
         'androidx.media3.exoplayer.libass.FontFileContract', jars['lib-common'], jars['lib-exoplayer'], fixture],
         folder, env, work / 'logs', deadline, 90)
    raw = (work / 'logs/host-ui-font-contract-real-aar.log').read_text(errors='strict')
    require(raw.splitlines().count('PASS_FONT_FILE_ACTUAL_AAR_CONTRACT 36') == 1,
            'actual font AAR assertion count')
    step('host-ui-danmaku-abi', [java / 'javap', '-classpath', jars['lib-ui'], '-c', '-p',
         'androidx.media3.ui.danmaku.DanmakuPlayerViewController'],
         folder, env, work / 'logs', deadline, 60)
    raw = (work / 'logs/host-ui-danmaku-abi.log').read_text(errors='strict')
    edges = ('PlayerView.getDanmakuController', 'DanmakuController.getItems', 'DanmakuController.sendNow',
             'PlayerView.setDanmakuSource', 'Handler.post', 'Player.addListener', 'Player.removeListener',
             'DanmakuController.clearItems', 'View', 'Player.getCurrentMediaItem')
    require(all(s in raw for s in edges), 'actual AAR call edge drift')
    require(shas == {n: sha(p) for n, p in aars.items()}, 'AAR changed during contract')
    print('PASS_HOST_UI_REAL_AAR_STRICT_DELTA', 1, 3, 1, json.dumps(shas, sort_keys=True),
          'NOT_ACTUAL_HOST_JAVAC_OR_DEVICE', flush=True)
    print('PASS_HOST_UI_DANMAKU_ACTUAL_AAR_CALL_EDGES', len(edges), flush=True)
    return {'shas': shas, 'added': COMMON | EXO | UI}


def configure_runtime(root):
    module = root / 'libraries/ui'
    gradle = module / 'build.gradle.kts'
    require('testImplementation(' not in gradle.read_text() and
            'fingmiHostUiComponents' not in gradle.read_text(), 'unexpected existing UI test model')
    with gradle.open('a', encoding='utf-8') as out:
        out.write("""
dependencies {
    testImplementation(libs.junit)
    testImplementation(libs.robolectric)
    testImplementation(project(":lib-exoplayer"))
}
android.testOptions.unitTests.isIncludeAndroidResources = true
tasks.withType(org.gradle.api.tasks.testing.Test::class.java).configureEach {
    systemProperty("robolectric.offline", "true")
    systemProperty("robolectric.dependency.dir", requireNotNull(System.getenv("FINGMI_ROBOLECTRIC_SDK_DIR")))
}
check(project.path == ":lib-ui" && projectDir.canonicalFile == rootProject.file("libraries/ui").canonicalFile)
val fingmiHostUiComponents = extensions.getByType(com.android.build.api.variant.AndroidComponentsExtension::class.java)
fingmiHostUiComponents.beforeVariants(fingmiHostUiComponents.selector().withBuildType("release")) { builder ->
    check(builder.name == "release")
    val unit = requireNotNull((builder as? com.android.build.api.variant.HasHostTestsBuilder)
        ?.hostTests?.get(com.android.build.api.variant.HostTestBuilder.UNIT_TEST_TYPE)) {
        "Actual :lib-ui release unit test builder absent"
    }
    unit.enable = true
    println("HOST_UI_RELEASE_UNIT_TEST_BUILDER_ENABLED :lib-ui release")
}
fingmiHostUiComponents.onVariants(fingmiHostUiComponents.selector().withBuildType("release")) { variant ->
    check(variant.name == "release")
    check((variant as? com.android.build.api.variant.HasHostTests)
        ?.hostTests?.get(com.android.build.api.variant.HostTestBuilder.UNIT_TEST_TYPE) != null) {
        "Actual :lib-ui release unit test model absent"
    }
    println("HOST_UI_RELEASE_UNIT_TEST_MODEL_PRESENT :lib-ui release")
}
tasks.withType(org.gradle.api.tasks.testing.Test::class.java).configureEach {
    if (name == "testReleaseUnitTest") {
        check(path == ":lib-ui:testReleaseUnitTest")
        testLogging {
            events("failed")
            exceptionFormat = org.gradle.api.tasks.testing.logging.TestExceptionFormat.FULL
            showCauses = true
            showStackTraces = true
            showStandardStreams = true
        }
        doFirst {
            println("HOST_UI_RELEASE_UNIT_TEST_EXECUTION :lib-ui:testReleaseUnitTest")
        }
    }
}
""")


def verify(src, root, work, aars, env, deadline, producer, position, state, prepared_model=False):
    require(state['shas'] == {n: position['sha'](p) for n, p in aars.items()},
            'AAR drift before Android view tests')
    require(env.get('FINGMI_ROBOLECTRIC_SDK_DIR'), 'fixed SDK absent; mandatory UI JUnit NOT_RUN')
    deps = runpy.run_path(str(position['fixed'](src, 'migration/prepare-gradle-deps.py', DEPS)))
    test_env = deps['offline_test_environment'](env)
    module = root / 'libraries/ui'
    if not prepared_model:
        configure_runtime(root)
    else:
        text = (module / 'build.gradle.kts').read_text(encoding='utf-8')
        require(text.count('val fingmiHostUiComponents =') == 1
                and text.count('testImplementation(libs.junit)') == 1
                and text.count('testImplementation(libs.robolectric)') == 1,
                'prepared actual UI model drift')
    agent = runpy.run_path(str(position['fixed'](src, 'migration/prepare-jacoco-agent.py',
        'a4cf2753046c06e9251867506170e8f0ca1e5883')))
    agent['prepare'](src, root, env, deadline, position, 'lib-ui')
    for name, oid, clazz in ((UI_TEST, UI_TEST_BLOB, UI_TEST_CLASS),
                             (FIXTURE_TEST, FIXTURE_TEST_BLOB, FIXTURE_TEST_CLASS)):
        target = module / 'src/test/java' / (clazz.replace('.', '/') + '.java')
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open('xb') as out:
            out.write(position['fixed'](src, BASE + name, oid).read_bytes())
    command = position['font_helper'](src)['command'](test_env)
    # Task discovery must precede execution and be bound to the exact module.
    # A successful :lib-ui-danmaku variant or test task is not evidence here.
    model = ('HOST_UI_RELEASE_UNIT_TEST_BUILDER_ENABLED :lib-ui release',
             'HOST_UI_RELEASE_UNIT_TEST_MODEL_PRESENT :lib-ui release')
    producer['run_step']('host-ui-real-release-task-model',
        command + [':lib-ui:testReleaseUnitTest', '--dry-run'],
        root, test_env, work / 'logs', deadline, 180)
    discovery = (work / 'logs/host-ui-real-release-task-model.log').read_text(encoding='utf-8').splitlines()
    require(all(discovery.count(label) == 1 for label in model)
            and discovery.count(':lib-ui:testReleaseUnitTest SKIPPED') == 1,
            'actual :lib-ui release unit test task graph absent')
    print('PASS_HOST_UI_REAL_RELEASE_TASK_MODEL :lib-ui:testReleaseUnitTest', flush=True)
    agent['run_test_step'](producer, 'host-ui-real-view-junit',
        command + [':lib-ui:testReleaseUnitTest', '--tests', UI_TEST_CLASS, '--tests', FIXTURE_TEST_CLASS],
        root, test_env, work / 'logs', deadline, 600, 'lib-ui', (UI_TEST_CLASS, FIXTURE_TEST_CLASS))
    lines = (work / 'logs/host-ui-real-view-junit.log').read_text(encoding='utf-8').splitlines()
    require(all(lines.count(label) == 1 for label in model)
            and lines.count('HOST_UI_RELEASE_UNIT_TEST_EXECUTION :lib-ui:testReleaseUnitTest') == 1
            and lines.count('> Task :lib-ui:testReleaseUnitTest') == 1,
            'actual :lib-ui release unit test did not execute')
    agent['verify'](src, root, env, position, 'lib-ui', work / 'logs/host-ui-real-view-junit.log')
    deps['verify_sdk'](env)
    reports = list(module.rglob('TEST-' + UI_TEST_CLASS + '.xml'))
    require(len(reports) == 1, 'actual UI JUnit report missing or ambiguous')
    report = ET.parse(reports[0]).getroot()
    rows = report.findall('testcase')
    require(len(rows) == len(UI_CASES) == int(report.get('tests', '0'))
            and {row.get('name') for row in rows} == UI_CASES
            and all(int(report.get(k, '0')) == 0 for k in ('errors', 'failures', 'skipped'))
            and all(row.get('classname') == UI_TEST_CLASS
                    and all(row.find(k) is None for k in ('error', 'failure', 'skipped')) for row in rows),
            'actual UI JUnit result drift')
    fixture = list(module.rglob('TEST-' + FIXTURE_TEST_CLASS + '.xml'))
    require(len(fixture) == 1, 'stock framework negative control result absent/ambiguous')
    diagnostic = ET.parse(fixture[0]).getroot()
    diagnostic_rows = diagnostic.findall('testcase')
    require(len(diagnostic_rows) == int(diagnostic.get('tests', '0')) == 1
            and diagnostic_rows[0].get('name') == 'stockShadowReproducesOriginalBindStack'
            and diagnostic_rows[0].get('classname') == FIXTURE_TEST_CLASS
            and all(int(diagnostic.get(k, '0')) == 0 for k in ('errors', 'failures', 'skipped'))
            and all(diagnostic_rows[0].find(k) is None for k in ('error', 'failure', 'skipped'))
            and sum((node.text or '').splitlines().count(FIXTURE_MARKER)
                    for node in diagnostic.findall('.//system-out')) == 1,
            'stock shadow negative-control cause/stack drift')
    require(state['shas'] == {n: position['sha'](p) for n, p in aars.items()},
            'AAR drift during Android view tests')
    print('PASS_HOST_UI_STOCK_SURFACE_FRAME_CAUSE_REPRODUCED_NOT_PRODUCT', flush=True)
    print('PASS_HOST_UI_ACTUAL_ANDROID_VIEW_JUNIT', len(rows), 'NOT_DEVICE', flush=True)


def scoped_android_ownership(src, root, work, modules, env, deadline, media, position, font):
    """Reconstruct the real prior source ports, not downloaded previous AARs.
    Run only the three unclosed Android groups and new video transform gates.
    Full/native/previous successful independent test gates are NOT claimed.
    """
    selection = position['selection_helper'](src)
    session = runpy.run_path(str(position['fixed'](src, 'migration/adopt-libass-session.py', SESSION)))
    video = runpy.run_path(str(position['fixed'](src, 'migration/adopt-host-video-transform.py', VIDEO)))
    track = runpy.run_path(str(position['fixed'](src, 'migration/adopt-host-track.py', TRACK)))
    ports = runpy.run_path(str(position['fixed'](src, 'migration/adopt-media-source-ports.py', MEDIA_PORTS)))
    position['preflight'](src, verify_prior=False)
    session['preflight'](src, position)
    video['preflight'](src, position)
    track['preflight'](src, position)
    # Reconstruct only the already accepted source ports needed by the
    # targeted Android tests, with exact source provenance and no native input.
    for name, oid in position['SOURCES'].items():
        with (root / position['TARGET'] / name).open('xb') as out:
            out.write(position['fixed'](src, position['BASE'] + name, oid).read_bytes())
    position['state_helper'](src)['port'](src, root, media, position)
    for name, (module, package, oid) in {**selection['SOURCES'], **SOURCES}.items():
        directory = root / 'libraries' / module / 'src/main/java' / package
        directory.mkdir(parents=True, exist_ok=True)
        base = selection['BASE'] if name in selection['SOURCES'] else BASE
        with (directory / name).open('xb') as out:
            out.write(position['fixed'](src, base + name, oid).read_bytes())
    selector = position['fixed'](root, session['SELECTOR_SOURCE'], session['SELECTOR_BASE'])
    original = selector.read_text(encoding='utf-8')
    require(original.endswith('}\n'), 'exact selector source EOF drift')
    patched = (original[:-2] + session['SELECTOR_TAIL']).encode('utf-8')
    require(position['blob'](patched) == session['SELECTOR_PORT'], 'exact selector generation port drift')
    selector.write_bytes(patched)
    for name, oid in session['SOURCES'].items():
        with (root / session['TARGET'] / name).open('xb') as out:
            out.write(position['fixed'](src, session['BASE'] + name, oid).read_bytes())
    target = root / 'libraries/common/src/main/java' / track['TARGET'] / track['SOURCE']
    with target.open('xb') as out:
        out.write(position['fixed'](src, track['BASE'] + track['SOURCE'], track['SOURCE_BLOB']).read_bytes())
    step = font['run_step']
    producer = {'run_step': step}
    names = ('lib-common', 'lib-extractor', 'lib-exoplayer', 'lib-ui', 'lib-ui-danmaku')
    step('host-android-real-prior-source-aar-inputs', font['command'](env) +
        [':' + n + ':assembleRelease' for n in names], root, env, work / 'logs', deadline, 600)
    aars = {}
    ops = font['helper'](src, font['OPS'], font['OPS_BLOB'])
    classes = set()
    required = {
        'lib-common': COMMON | selection['ADDED_COMMON'] | {track['CLASS']},
        'lib-extractor': position['state_helper'](src)['ADDED_EXTRACTOR'],
        'lib-exoplayer': EXO | position['ADDED'] | selection['ADDED_EXO'] | session['ADDED']
                         | position['state_helper'](src)['ADDED_EXO'] | {font['CLASS']},
        'lib-ui': UI,
        'lib-ui-danmaku': {'androidx/media3/ui/danmaku/DanmakuController.class',
                           'androidx/media3/ui/danmaku/DanmakuView.class'},
    }
    for name in names:
        dirs = [m['dir'] for m in modules if m['name'] == name]
        require(len(dirs) == 1, 'fixed scoped module identity')
        outputs = [p for p in (root / 'libraries' / dirs[0]).rglob(name + '-release.aar')
                   if 'outputs' in p.parts]
        require(len(outputs) == 1, 'actual reconstructed AAR absent ' + name)
        aars[name] = outputs[0]
        archive = ops['archive'](outputs[0])[1]
        require(required[name] <= set(archive[0]) and classes.isdisjoint(archive[0]),
                'reconstructed prior source class inventory/collision ' + name)
        classes.update(archive[0])
        print('HOST_ANDROID_REAL_INPUT_CLASSES', name,
              json.dumps({c: archive[0][c] for c in sorted(required[name])}, sort_keys=True), flush=True)
    state = {'shas': {n: position['sha'](p) for n, p in aars.items()}}
    print('PASS_HOST_ANDROID_REAL_RECONSTRUCTED_PRIOR_SOURCE_AARS_NOT_FULL',
          json.dumps(state['shas'], sort_keys=True), flush=True)
    deps = runpy.run_path(str(position['fixed'](src, 'migration/prepare-gradle-deps.py', DEPS)))
    deps['selftest']()
    owned = work / 'fixed-gradle-deps'
    owned.mkdir()
    deps['prepare_robolectric'](src, env, owned)
    # Verify the exact model block against the actual unchanged ISO helper
    # by applying the real configure function to a disposable projection.
    # Only the model is replayed: no already-passing ISO test is rerun.
    model_root = work / 'exact-iso-model-projection'
    gradle = model_root / 'libraries/exoplayer/build.gradle.kts'
    gradle.parent.mkdir(parents=True)
    gradle.touch(exist_ok=False)
    ports['configure_iso_test'](src, model_root, False)
    block = gradle.read_text(encoding='utf-8')
    require(block == selection['ISO_RUNTIME_BLOCK'], 'fixed ISO runtime model bytes drift')
    actual = root / 'libraries/exoplayer/build.gradle.kts'
    require('testImplementation(' not in actual.read_text(), 'unexpected scoped exoplayer test deps')
    with actual.open('a', encoding='utf-8') as out:
        out.write(block)
    failures = []
    video_state = {}
    def check(label, action):
        try:
            action()
            print('SCOPED_HOST_ANDROID_GATE_PASS', label, flush=True)
            return True
        except Exception:
            traceback.print_exc()
            failures.append(label)
            print('SCOPED_HOST_ANDROID_GATE_FAILED', label, flush=True)
            return False
    # Configure both real test consumers before any offline test. Resolve all
    # their configurations together, never warm just the next missing JAR.
    model = selection['configure_runtime'](root)
    configure_runtime(root)
    agent = runpy.run_path(str(position['fixed'](src, 'migration/prepare-jacoco-agent.py',
        'a4cf2753046c06e9251867506170e8f0ca1e5883')))
    closure_ready = check('HOST_ANDROID_TEST_INPUT_CLOSURE', lambda: agent['prepare_host_test_closure'](
        src, root, env, deadline, position, ('lib-exoplayer', 'lib-ui')))
    if closure_ready:
        check('SECONDARY_TEXT_ANDROID_JUNIT', lambda: selection['verify'](
            src, root, work, aars, env, deadline, producer, position, state, prepared_model=model))
        # Independent assertions still run if the preceding JUnit fails.
        check('LIBASS_SESSION_ANDROID_JUNIT', lambda: session['verify'](
            src, root, work, aars, env, deadline, producer, position, state))
        check('HOST_UI_ANDROID_JUNIT', lambda: verify(
            src, root, work, aars, env, deadline, producer, position, state, prepared_model=True))
    else:
        for label in ('SECONDARY_TEXT_ANDROID_JUNIT', 'LIBASS_SESSION_ANDROID_JUNIT', 'HOST_UI_ANDROID_JUNIT'):
            failures.append(label)
            print('SCOPED_HOST_ANDROID_GATE_NOT_RUN', label, 'ACTUAL_TEST_CLOSURE_UNCLOSED', flush=True)
    check('HOST_VIDEO_TRANSFORM_ADOPTION', lambda: video_state.update(video['adopt'](
        src, root, work, aars, env, deadline, producer, position, state)))
    if video_state and closure_ready:
        check('HOST_VIDEO_TRANSFORM_ANDROID_JUNIT', lambda: video['verify'](
            src, root, work, aars, env, deadline, producer, position, video_state))
    else:
        failures.append('HOST_VIDEO_TRANSFORM_ANDROID_JUNIT')
        print('SCOPED_HOST_ANDROID_GATE_NOT_RUN HOST_VIDEO_TRANSFORM_ANDROID_JUNIT', flush=True)
    require(not failures, 'SCOPED_HOST_ANDROID_GATES_FAILED ' + ','.join(failures))
    print('PASS_SCOPED_HOST_ANDROID_OWNERSHIP_AND_VIDEO_ONLY_FULL_GATES_STILL_REQUIRED_NO_APK', flush=True)


def main(src, scratch, env, android_ownership=False):
    position = position_helper(src)
    preflight(src, position)
    font = position['font_helper'](src)
    media = font['helper'](src, font['MEDIA'], font['MEDIA_BLOB'])
    plan = json.loads(position['fixed'](src, 'migration/native-media-source.json', PLAN).read_bytes())
    extra = json.loads(position['fixed'](src, 'migration/full-media-source.json', EXTRA).read_bytes())
    excluded = ('decoder_ffmpeg', 'mpvplayer')
    base_rows = [r for r in plan['files'] if not r['path'].startswith(
        tuple('libraries/' + n + '/' for n in excluded))]
    extra_rows = [r for r in extra['files'] if r['path'].startswith('libraries/ui/')]
    rows = base_rows + extra_rows
    modules = [m for m in plan['modules'] if m['dir'] not in excluded] + [
        m for m in extra['modules'] if m['dir'] == 'ui']
    require(plan['repository'] == extra['repository'] == 'FongMi/media'
            and plan['commit'] == extra['commit'] == media['REF']
            and plan['tree'] == extra['tree'] == 'b7a4d78a2168bd5065034d37a242b7e51785ea4e'
            and plan['license_blob'] == extra['license_blob'] == font['LICENSE']
            and extra['base_manifest_blob'] == PLAN
            and len(base_rows) == 1159 and sum(r['bytes'] for r in base_rows) == 11719892
            and len(extra_rows) == 174 and sum(r['bytes'] for r in extra_rows) == 1043790
            and len(rows) == len({r['path'] for r in rows}) == 1333 and len(modules) == 10
            and all('/jni/' not in r['path'] and '/jniLibs/' not in r['path']
                    and not r['path'].endswith(('.so', '.a', '.aar', '.apk', '.dll')) for r in rows),
            'exact source-only closure drift')
    with tempfile.TemporaryDirectory(prefix='fingmi-host-ui-', dir=scratch) as tmp:
        work = Path(tmp)
        root = work / 'media'
        root.mkdir()
        (work / 'logs').mkdir()
        deadline = time.monotonic() + 2100
        acquisition = min(deadline, time.monotonic() + 420)
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            for i in range(0, len(rows), 8):
                require(time.monotonic() < acquisition, 'fixed acquisition deadline')
                list(pool.map(lambda row: media['retrieve'](root, row), rows[i:i+8]))
        require({p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()}
                == {r['path'] for r in rows}, 'actual materialized source closure')
        position['fixed'](root, 'LICENSE', font['LICENSE'])
        media['configure'](root, dict(plan, files=rows, modules=modules),
                           src / 'migration/DanmakuTimelineSnapshotTest.java')
        target = root / font['TARGET']
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open('xb') as out:
            out.write(position['fixed'](src, font['PORT'], font['PORT_BLOB']).read_bytes())
        if android_ownership:
            return scoped_android_ownership(src, root, work, modules, env, deadline, media, position, font)
        # A baseline build is needed for strict same-run AAR comparison. No
        # previous font/JNI, selector, pixel, PCM, or native tests are replayed.
        step = font['run_step']
        names = ('lib-common', 'lib-exoplayer', 'lib-ui', 'lib-ui-danmaku')
        step('host-ui-real-baseline-aar', font['command'](env) +
            [':' + n + ':assembleRelease' for n in names], root, env, work / 'logs', deadline, 600)
        aars = {}
        for name in names:
            dirs = [m['dir'] for m in modules if m['name'] == name]
            require(len(dirs) == 1, 'fixed module identity')
            outputs = [p for p in (root / 'libraries' / dirs[0]).rglob(name + '-release.aar')
                       if 'outputs' in p.parts]
            require(len(outputs) == 1, 'actual baseline AAR absent ' + name)
            aars[name] = outputs[0]
        hashes = {n: position['sha'](p) for n, p in aars.items()}
        print('HOST_UI_ACTUAL_BASELINE_AAR', json.dumps(hashes, sort_keys=True), flush=True)
        state = adopt(src, root, work, aars, env, deadline, {'run_step': step}, position, {'shas': hashes})
        # Only after new structural and real JVM evidence, try the original
        # fixed dependency preparation once via its normal Maven path.
        # Its own rate-limit and identity gates remain unchanged.
        deps = runpy.run_path(str(position['fixed'](src, 'migration/prepare-gradle-deps.py', DEPS)))
        deps['selftest']()
        owned = work / 'fixed-gradle-deps'
        owned.mkdir()
        deps['prepare_robolectric'](src, env, owned)
        verify(src, root, work, aars, env, deadline, {'run_step': step}, position, state)
    print('PASS_SCOPED_HOST_UI_ONLY_FULL_VALIDATION_REQUIRED_NO_APK', flush=True)


if __name__ == '__main__':
    require(len(sys.argv) == 3 or (len(sys.argv) == 4 and sys.argv[3] == '--android-ownership'),
            'usage: adopt-host-ui.py <candidate> <scratch-parent> [--android-ownership]')
    main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), dict(os.environ), len(sys.argv) == 4)
