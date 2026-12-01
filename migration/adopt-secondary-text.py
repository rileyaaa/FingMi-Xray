#!/usr/bin/env python3
"""Real TV dual-text renderer selection/source adoption.

The fixed TV already constructs the second TextRenderer and passes the
selector factory. Preserve the original decoder/track selection delegate.
Scoped lane proves actual AAR compilation and executes the real AAR policy.
Android selector activation/renderer delivery remains a mandatory full gate.
"""
import hashlib
import json
import os
from pathlib import Path
import runpy
import xml.etree.ElementTree as ET

BASE = 'migration/subtitle-selection/'
COMMON = 'androidx/media3/common/text/'
EXO = 'androidx/media3/exoplayer/'
SOURCES = {
    'SubtitleSelectionState.java': ('common', COMMON, '100bed8029c0f49bff5294ef0fc87746b9f0eeab'),
    'SecondaryTextPolicy.java': ('exoplayer', EXO + 'trackselection/', 'cc5c65eaf74fd20d369294689db63f8c56250e98'),
    'SecondaryTextTrackSelector.java': ('exoplayer', EXO + 'trackselection/', '25d5574d833f6a94deb5cf4a1dad9ab819d520e9'),
    'SecondaryTextOutput.java': ('exoplayer', EXO + 'text/', 'a763daa30b2cc72d717569eb62444851a9e11f42'),
}
TEST = 'SecondaryTextPolicyContract.java'
TEST_BLOB = 'b461faeb7eef3e373260b7030a90364e51dc467f'
ANDROID_TEST = 'SecondaryTextTrackSelectorTest.java'
ANDROID_TEST_BLOB = 'b7f78006264c85a493021d468bb77cf2f3146252'
TEST_CLASS = 'androidx.media3.exoplayer.trackselection.SecondaryTextTrackSelectorTest'
TEST_CASES = {
    'manualAndActualActivation', 'autoAndInvalidRequestDoNotDuplicatePrimary',
    'mediaGenerationAndPreloadSelectionDoNotActivate',
    'primaryClearPromotesActualSecondaryOnlyForSameMedia',
    'disabledAndMissingRendererRespectOriginalDelegate', 'realSecondaryOutputAndDetach',
}
ADDED_COMMON = {COMMON + 'SubtitleSelectionState.class'}
ADDED_EXO = {EXO + p + '.class' for p in (
    'trackselection/SecondaryTextPolicy',
    'trackselection/SecondaryTextTrackSelector',
    'trackselection/SecondaryTextTrackSelector$Factory',
    'trackselection/SecondaryTextTrackSelector$Request',
    'trackselection/SecondaryTextTrackSelector$Activation',
    'text/SecondaryTextOutput', 'text/SecondaryTextOutput$Listener',
)}
HOST = 'app/src/main/java/com/fongmi/android/tv/'
HOST_FILES = {
    'player/exo/ExoPlayerSession.java': '1361170eb1591ddccdca79251fd6cd6d0b17da9c',
    'player/exo/ExoUtil.java': '3854f2c178a2a0c73af4a258543ccb3950de7da9',
    'player/exo/ExoSubtitleController.java': 'a924836d66ad69ca11460d57c68bfaacf5cf101e',
    'player/PlayerManager.java': '6d7d4ef2082e04dfc1b7b3e1719792a14d62e3fa',
    'player/track/TrackUtil.java': '97d732542b4fe33f62dde7f77e2389434c2cc4ef',
    'ui/dialog/SubtitleSettingPanel.java': '985db18c2c3feac451ebee0e490d65876fc1263d',
    'ui/dialog/TrackDialog.java': '6a6813af77d03b058e8f47a2b83e7befb030dd03',
}
PRIOR = {
    'lib-common': 'f835fd9dca0dd562e56430dc0861b468888dbb85301cff314753f1dcdd1fc186',
    'lib-exoplayer': '796308065167042b7c3680e93c54ddc8cba30660b8c57e225f7a4dcf869fcb3c',
    'lib-extractor': '9770d59181f95ca96e38f45946fcfb5013819bb19d5fa711b30c75a961f00651',
}

def require(ok, why):
    if not ok:
        raise RuntimeError('secondary text adoption: ' + why)

def preflight(src, position):
    for name, (_, _, oid) in SOURCES.items():
        position['fixed'](src, BASE + name, oid)
    position['fixed'](src, BASE + TEST, TEST_BLOB)
    position['fixed'](src, BASE + ANDROID_TEST, ANDROID_TEST_BLOB)
    host = {p: position['fixed'](src, HOST + p, oid).read_text()
            for p, oid in HOST_FILES.items()}
    requirements = {
        'player/exo/ExoPlayerSession.java': (
            'new SecondaryTextTrackSelector.Factory(decodeTrackSelectorFactory)',
            'new SecondaryTextOutput()', '.setTrackSelectorFactory(secondaryTextTrackSelectorFactory)',
            'new LibassSubtitleController(player, libassPlaybackSession, secondaryTextTrackSelectorFactory, secondaryTextOutput)'),
        'player/exo/ExoUtil.java': (
            'super.buildTextRenderers(', 'out.add(new TextRenderer(secondaryTextOutput, outputLooper))'),
        'player/exo/ExoSubtitleController.java': (
            'setSecondaryTextTrackAutoSelectionEnabled(', 'setSecondaryTextTrackSelectionOverride(selection)',
            'getSubtitleSelectionState()'),
        'player/PlayerManager.java': ('getSubtitleSelectionState().activeSecondarySelection',
            'engine.restoreSecondarySubtitleSelection(selection)', 'secondaryOff.setSelected(false)'),
        'player/track/TrackUtil.java': ('new TrackSelectionOverride(group, List.of())',
            'setOverrideForType(override)'),
        'ui/dialog/SubtitleSettingPanel.java': ('state.secondaryCandidates',
            'state.requestedSecondarySelection', 'state.secondaryPromotedToPrimary',
            'state.activeSecondarySelection', 'state.primarySelection'),
        'ui/dialog/TrackDialog.java': ('state.isPrimary(selection)', 'state.isActiveSecondary(selection)'),
    }
    require(all(all(fragment in host[name] for fragment in fragments)
                for name, fragments in requirements.items()), 'fixed TV real consumer call contract drift')
    print('PASS_SECONDARY_TEXT_FIXED_TV_HOST_CONTRACT', len(host), 'SOURCE_NOT_FULL_TV_JAVAC', flush=True)

def adopt(src, root, work, aars, env, deadline, producer, position):
    preflight(src, position)
    font = position['font_helper'](src)
    ops = font['helper'](src, font['OPS'], font['OPS_BLOB'])
    step = producer['run_step']
    modules = {'lib-common': ADDED_COMMON, 'lib-exoplayer': ADDED_EXO}
    before = {name: ops['archive'](aars[name]) for name in modules}
    prior = {name: position['sha'](path) for name, path in aars.items()}
    others = {name: value for name, value in prior.items() if name not in modules}
    if set(aars) == set(PRIOR):
        require(prior == PRIOR, 'accepted 46272100965 exact scoped input drift')
        print('PASS_SECONDARY_TEXT_PRIOR_STATE_AAR_IDENTITY_ONLY_46272100965',
              json.dumps(prior, sort_keys=True), flush=True)
    for name, (module, package, oid) in SOURCES.items():
        directory = root / 'libraries' / module / 'src/main/java' / package
        require(directory.is_dir(), 'fixed target package not present ' + package)
        with (directory / name).open('xb') as out:
            out.write(position['fixed'](src, BASE + name, oid).read_bytes())
    command = font['command'](env)
    if '--offline' not in command:
        command.append('--offline')
    step('secondary-text-real-common-exoplayer-aar',
         command + [':lib-common:assembleRelease', ':lib-exoplayer:assembleRelease'],
         root, env, work / 'logs', deadline, 600)
    after = {name: ops['archive'](aars[name]) for name in modules}
    for name, added in modules.items():
        old, new = before[name][1][0], after[name][1][0]
        actual_added = set(new) - set(old)
        missing = set(old) - set(new)
        changes = {n for n in set(old) & set(new) if old[n] != new[n]}
        print('SECONDARY_TEXT_ACTUAL_AAR_CLASS_DELTA', json.dumps({
            'module': name, 'added': {n: new[n] for n in sorted(actual_added)},
            'missing': sorted(missing), 'changed': sorted(changes),
            'unexpected_added': sorted(actual_added - added), 'expected_absent': sorted(added - actual_added)
        }, sort_keys=True), flush=True)
        ops['delta'](before[name][1], after[name][1], added, set())
    hashes = {name: position['sha'](path) for name, path in aars.items()}
    require(others == {name: value for name, value in hashes.items() if name not in modules},
            'unrelated prior state AAR changed')
    print('PASS_SECONDARY_TEXT_REAL_AAR_STRICT_DELTA', len(ADDED_COMMON), len(ADDED_EXO),
          json.dumps(hashes, sort_keys=True), flush=True)
    folder = work / 'secondary-text-contract'
    folder.mkdir()
    jars = {}
    for name, value in after.items():
        jar = folder / (name + '.jar')
        jar.write_bytes(value[0])
        jars[name] = jar
    java = Path(env['JAVA_HOME']) / 'bin'
    # Actual classfile descriptors and production call edges are a compile
    # contract, not a substitute for the Android activation test.
    reports = {
        'selector': ('lib-exoplayer', 'androidx.media3.exoplayer.trackselection.SecondaryTextTrackSelector',
            ('TrackSelector.selectTracks:', 'RendererCapabilities.supportsFormat:',
             'SecondaryTextPolicy.secondary:', 'SecondaryTextPolicy.promoted:',
             'FixedTrackSelection."<init>":', 'TrackSelector.onSelectionActivated:')),
        'factory': ('lib-exoplayer', 'androidx.media3.exoplayer.trackselection.SecondaryTextTrackSelector$Factory',
            ('TrackSelector$Factory.createTrackSelector:', 'SecondaryTextTrackSelector."<init>":')),
        'output': ('lib-exoplayer', 'androidx.media3.exoplayer.text.SecondaryTextOutput',
            ('SecondaryTextOutput$Listener.onSecondaryCues:', 'CueGroup.EMPTY_TIME_ZERO:')),
    }
    for tag, (module, clazz, fragments) in reports.items():
        label = 'secondary-text-abi-' + tag
        step(label, [java / 'javap', '-c', '-p', '-s', '-classpath', jars[module], clazz],
             folder, env, work / 'logs', deadline, 30)
        raw = (work / 'logs' / (label + '.log')).read_text(errors='strict')
        require(all(fragment in raw for fragment in fragments), 'actual compiled call edge missing ' + tag)
    print('PASS_SECONDARY_TEXT_ACTUAL_COMPILED_CALL_EDGES', 10, 'ANDROID_ACTIVATION_NOT_RUN', flush=True)
    classes = folder / 'classes'
    classes.mkdir()
    jar = jars['lib-exoplayer']
    step('secondary-text-policy-contract-javac',
         [java / 'javac', '--release', '21', '-cp', jar, '-d', classes,
          position['fixed'](src, BASE + TEST, TEST_BLOB)],
         folder, env, work / 'logs', deadline, 60)
    step('secondary-text-policy-actual-aar',
         [java / 'java', '-cp', str(classes) + os.pathsep + str(jar),
          'androidx.media3.exoplayer.trackselection.SecondaryTextPolicyContract', jar],
         folder, env, work / 'logs', deadline, 90)
    raw = (work / 'logs/secondary-text-policy-actual-aar.log').read_text(errors='strict')
    require(raw.splitlines().count('PASS_SECONDARY_TEXT_POLICY_ACTUAL_AAR 19745') == 1,
            'actual policy contract count')
    require(hashes == {name: position['sha'](path) for name, path in aars.items()},
            'AAR drift during new policy contract')
    return {'shas': hashes, 'added': ADDED_COMMON | ADDED_EXO}

# Exact release runtime block already registered by configure_iso_test in
# the pinned adopt-media-source-ports.py (2290619557e792a03ff92d02db5d63da33afacbe).
# Reuse that real model instead of rejecting it or appending duplicate dependencies.
ISO_RUNTIME_BLOCK = """
dependencies {
    testImplementation(libs.junit)
    testImplementation(libs.robolectric)
}
val fingmiIsoEditionComponents = extensions.getByType(com.android.build.api.variant.AndroidComponentsExtension::class.java)
fingmiIsoEditionComponents.beforeVariants(fingmiIsoEditionComponents.selector().withBuildType("release")) { builder ->
    val unit = requireNotNull((builder as? com.android.build.api.variant.HasHostTestsBuilder)
        ?.hostTests?.get(com.android.build.api.variant.HostTestBuilder.UNIT_TEST_TYPE))
    unit.enable = true
    println("ISO_EDITION_RELEASE_UNIT_TEST_BUILDER_ENABLED")
}
fingmiIsoEditionComponents.onVariants(fingmiIsoEditionComponents.selector().withBuildType("release")) { variant ->
    check((variant as? com.android.build.api.variant.HasHostTests)
        ?.hostTests?.get(com.android.build.api.variant.HostTestBuilder.UNIT_TEST_TYPE) != null)
    println("ISO_EDITION_RELEASE_UNIT_TEST_MODEL_PRESENT")
}
tasks.withType(org.gradle.api.tasks.testing.Test::class.java).configureEach {
    systemProperty("robolectric.offline", "true")
    systemProperty("robolectric.dependency.dir", requireNotNull(System.getenv("FINGMI_ROBOLECTRIC_SDK_DIR")))
}
"""


def configure_runtime(root):
    module = root / 'libraries/exoplayer'
    gradle = module / 'build.gradle.kts'
    text = gradle.read_text(encoding='utf-8')
    require('fingmiSecondaryTextComponents' not in text, 'duplicate secondary registration')
    if 'val fingmiIsoEditionComponents =' in text:
        require(text.count(ISO_RUNTIME_BLOCK) == 1
                and text.count('testImplementation(libs.junit)') == 1
                and text.count('testImplementation(libs.robolectric)') == 1
                and text.count('systemProperty("robolectric.offline", "true")') == 1
                and text.count('systemProperty("robolectric.dependency.dir", requireNotNull(System.getenv("FINGMI_ROBOLECTRIC_SDK_DIR")))') == 1,
                'existing fixed ISO release test model drift')
        model = 'REUSE_FIXED_ISO'
    else:
        require('testImplementation(' not in text, 'unrecognized existing exoplayer test model')
        model = 'REGISTER_NEW'
    with gradle.open('a', encoding='utf-8') as out:
        if model == 'REGISTER_NEW':
            out.write("""
dependencies {
    testImplementation(libs.junit)
    testImplementation(libs.robolectric)
}
tasks.withType(org.gradle.api.tasks.testing.Test::class.java).configureEach {
    systemProperty("robolectric.offline", "true")
    systemProperty("robolectric.dependency.dir", requireNotNull(System.getenv("FINGMI_ROBOLECTRIC_SDK_DIR")))
}
""")
        # A distinct project/variant callback checks the actual existing
        # builder and unit model even when the ISO lane already enabled them.
        out.write("""
check(project.path == ":lib-exoplayer" && projectDir.canonicalFile == rootProject.file("libraries/exoplayer").canonicalFile)
val fingmiSecondaryTextComponents = extensions.getByType(com.android.build.api.variant.AndroidComponentsExtension::class.java)
fingmiSecondaryTextComponents.beforeVariants(fingmiSecondaryTextComponents.selector().withBuildType("release")) { builder ->
    check(builder.name == "release")
    val unit = requireNotNull((builder as? com.android.build.api.variant.HasHostTestsBuilder)
        ?.hostTests?.get(com.android.build.api.variant.HostTestBuilder.UNIT_TEST_TYPE))
""")
        if model == 'REGISTER_NEW':
            out.write("    unit.enable = true\n")
        else:
            out.write("    check(unit.enable)\n")
        out.write("""
    println("SECONDARY_TEXT_RELEASE_UNIT_TEST_BUILDER_ENABLED :lib-exoplayer release")
}
fingmiSecondaryTextComponents.onVariants(fingmiSecondaryTextComponents.selector().withBuildType("release")) { variant ->
    check(variant.name == "release")
    check((variant as? com.android.build.api.variant.HasHostTests)
        ?.hostTests?.get(com.android.build.api.variant.HostTestBuilder.UNIT_TEST_TYPE) != null)
    println("SECONDARY_TEXT_RELEASE_UNIT_TEST_MODEL_PRESENT :lib-exoplayer release")
}
tasks.withType(org.gradle.api.tasks.testing.Test::class.java).configureEach {
    if (name == "testReleaseUnitTest") {
        check(path == ":lib-exoplayer:testReleaseUnitTest")
        testLogging {
            events("failed")
            exceptionFormat = org.gradle.api.tasks.testing.logging.TestExceptionFormat.FULL
            showCauses = true
            showStackTraces = true
        }
        doFirst {
            println("SECONDARY_TEXT_RELEASE_UNIT_TEST_EXECUTION :lib-exoplayer:testReleaseUnitTest")
        }
    }
}
""")
    print('SECONDARY_TEXT_TEST_MODEL_MODE', model, flush=True)
    return model


def verify_runtime_log(path, model=None):
    lines = path.read_text(encoding='utf-8').splitlines()
    required = ('SECONDARY_TEXT_RELEASE_UNIT_TEST_BUILDER_ENABLED :lib-exoplayer release',
                'SECONDARY_TEXT_RELEASE_UNIT_TEST_MODEL_PRESENT :lib-exoplayer release',
                'SECONDARY_TEXT_RELEASE_UNIT_TEST_EXECUTION :lib-exoplayer:testReleaseUnitTest',
                '> Task :lib-exoplayer:testReleaseUnitTest')
    require(all(lines.count(label) == 1 for label in required),
            'actual exoplayer release unit task/model did not execute')
    if model == 'REUSE_FIXED_ISO':
        require(lines.count('ISO_EDITION_RELEASE_UNIT_TEST_BUILDER_ENABLED') == 1
                and lines.count('ISO_EDITION_RELEASE_UNIT_TEST_MODEL_PRESENT') == 1,
                'prior ISO test model not present during execution')


def verify(src, root, work, aars, env, deadline, producer, position, state, prepared_model=None):
    # Real Android/JUnit is a mandatory independent full-build gate; never
    # download a substitute SDK or re-resolve against a different repository.
    require(state['shas'] == {name: position['sha'](path) for name, path in aars.items()},
            'same-run adopted AAR bytes changed before Android selector test')
    deps = runpy.run_path(str(position['fixed'](src, 'migration/prepare-gradle-deps.py',
        '651d634ac0565d781fa525f06d802d52b453c6c1')))
    test_env = deps['offline_test_environment'](env)
    module = root / 'libraries/exoplayer'
    if prepared_model is None:
        model = configure_runtime(root)
    else:
        model = prepared_model
        text = (module / 'build.gradle.kts').read_text(encoding='utf-8')
        require(model == 'REUSE_FIXED_ISO' and text.count(ISO_RUNTIME_BLOCK) == 1
                and text.count('val fingmiSecondaryTextComponents =') == 1,
                'prepared actual exoplayer model drift')
    agent = runpy.run_path(str(position['fixed'](src, 'migration/prepare-jacoco-agent.py',
        'b9ef646f38ceaccd61a1345c1aae0388c6ebb436')))
    agent['prepare'](src, root, env, deadline, position, 'lib-exoplayer')
    dest = module / 'src/test/java' / (TEST_CLASS.replace('.', '/') + '.java')
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open('xb') as out:
        out.write(position['fixed'](src, BASE + ANDROID_TEST, ANDROID_TEST_BLOB).read_bytes())
    font = position['font_helper'](src)
    agent['run_test_step'](producer, 'secondary-text-real-android-selector-junit',
        font['command'](test_env) + [':lib-exoplayer:testReleaseUnitTest', '--tests', TEST_CLASS],
        root, test_env, work / 'logs', deadline, 600, 'lib-exoplayer', (TEST_CLASS,))
    agent['verify'](src, root, env, position, 'lib-exoplayer',
                    work / 'logs/secondary-text-real-android-selector-junit.log')
    verify_runtime_log(work / 'logs/secondary-text-real-android-selector-junit.log', model)
    deps['verify_sdk'](env)
    reports = list(module.rglob('TEST-' + TEST_CLASS + '.xml'))
    require(len(reports) == 1, 'actual Android JUnit report absent/ambiguous')
    report = ET.parse(reports[0]).getroot()
    rows = report.findall('testcase')
    require(int(report.get('tests', '0')) == len(rows) == len(TEST_CASES)
            and {row.get('name') for row in rows} == TEST_CASES
            and all(int(report.get(k, '0')) == 0 for k in ('errors', 'failures', 'skipped'))
            and all(row.get('classname') == TEST_CLASS and all(row.find(k) is None
                    for k in ('error', 'failure', 'skipped')) for row in rows),
            'actual Android selector test cases/results drift')
    require(state['shas'] == {name: position['sha'](path) for name, path in aars.items()},
            'AAR bytes changed during Android selector test')
    print('PASS_SECONDARY_TEXT_ACTUAL_ANDROID_SELECTOR_JUNIT', len(rows),
          'ROBOLECTRIC_NOT_DEVICE_OR_REAL_MEDIA_DECODE', flush=True)
