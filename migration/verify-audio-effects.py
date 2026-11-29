#!/usr/bin/env python3
"""Build/test the real same-source software PCM effect port in lib-common.

The exact historical algorithms and the fixed TV host consumer are pinned.
This is neither the missing 5.9 producer nor Android audio-session evidence.
No native binary, signer, credentials, upload, or publication are involved.
"""
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
import urllib.request
import xml.etree.ElementTree as ET

TV = 'c616c0aa3613e87529791587a9f71b78c278c991'
TV_DIR = 'app/src/main/java/com/fongmi/android/tv/player/effect/audio/'
TV_LICENSE = 'f288702d2fa16d3cdf0035b15a9fcbc552cd88e7'
BASE_PLAN = '60ab9031f281f04d805323e8f396603d3b02e3bb'
MEDIA_HELPER = 'acd1a17a7bf85c05d530950366e7ba16ffef3e54'
CHANNEL_HELPER = '33de3bf4d85802aeeb15539c2cc3402016e39e6c'
ADOPT_HELPER = 'c822938157278258e33a7e84fde16676d9083d5b'
BEFORE = '54a6b7fa3208acbd6ffd13c6c5783731f893567735e644657273392a45bf1710'
JAVA_DIR = 'libraries/common/src/main/java/androidx/media3/common/audio/'
CLASS_DIR = 'androidx/media3/common/audio/'
PROJECT_DIR = 'migration/audio-effects/'
TEST_CLASS = 'androidx.media3.common.audio.AudioEffectsPcmTest'
# name, original TV source basename, original Git blob, original bytes, port blob
PORTS = (
    ('AudioEffectParameters', 'AudioEffectConfig', '3df57178de690a71d2967ee854b3a883871f5c25', 5944, '0df7b9fd6ce5709400aa4942ea1d069bbd3f145c'),
    ('AudioEffectProcessor', 'AudioEffectProcessor', 'daf5d21646531cad476325dec0185691ed1df1ab', 9037, '56fa2b60f35f1482a9f12f7b38e9c230d80d18b5'),
    ('AudioLimiter', 'AudioLimiter', '86dd59f193f86b32a2e4a56e367489c2e648ef65', 943, '5948891f0892f107f4f913a2c317109996b7c8e1'),
    ('AudioLoudnessNormalizer', 'AudioLoudnessNormalizer', '67f3332873896ce78a77fbf6d4926d64d32358f6', 2486, '860e4d6ca26ae018c9a0ce42c9b500e9dacdad9f'),
    ('AudioSoftwareEqualizer', 'AudioSoftwareEqualizer', 'ae747a1cb5887790f0805b87eb663385657f8486', 4907, 'f8d23029bdb765fa2e2aa71a745a5dbffb3f7ec9'),
    ('AudioStabilizer', 'AudioStabilizer', '4a446cdd010341bcc7b729cc07ae65fd59ae0aab', 1218, '39e985a3c4c14eef4b4ad7ce3c50922d5be0e1a9'),
)
HOST = {
    'app/src/main/java/com/fongmi/android/tv/setting/AudioSetting.java': 'abfa35a88fdd40f00454fea8abfdad5daba7635c',
    TV_DIR + 'AudioEffectConfig.java': 'fe304d22b3b1a4c22b80c8d846259603d030af5d',
    TV_DIR + 'AudioEffectBands.java': '4786b8b964055faf6e53668bba8c1fb2e843b192',
    TV_DIR + 'AudioEffectPreset.java': '5bf2eca6b9a19ec2d3866be68b00010554328e3e',
    TV_DIR + 'AudioPresetLevels.java': 'eee4a774b6188de5bcf7e7b9ed8b71bba53f95a5',
}
TESTS = {
    'AudioEffectsPcmTest.java': 'cff73fb651e2dcb14910b424cbf3065c4f49e53e',
    'HostAudioContract.java': 'cfb75b0e7fc395eab78f678e80155f075f54d186',
    'Prefers.java': '06242aac784d54d7f13de7de425161c8918b3ea2',
}
TEST_CASES = {
    'immutableParametersAndHeadroom',
    'bypassPreservesPcm16AndFloatBits',
    'floatAndPcm16GainWithoutDoublePreamp',
    'channelMatricesAndBalance',
    'realSoftwareEqualizerUsesExplicitHzAndIsolatesChannels',
    'limiterNonFiniteAndIncompleteFrames',
    'loudnessStabilityChunkAndFlushEquivalence',
    'pendingFormatUsesOldRateUntilFlushAndResetBypasses',
}

def require(ok, why):
    if not ok:
        raise RuntimeError('audio effects: ' + why)

def blob(data):
    return hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()

def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()

def fixed(src, path, oid):
    f = src / path
    require(f.is_file() and f.resolve() == f, 'missing/linked fixed source ' + path)
    raw = f.read_bytes()
    require(blob(raw) == oid, 'fixed blob drift ' + path)
    return raw

def dependency_helper(src):
    fixed(src, 'migration/prepare-gradle-deps.py', 'e1e92472a3f35dec658874c444012c59db29d45c')
    return runpy.run_path(str(src / 'migration/prepare-gradle-deps.py'))


def preflight(src):
    fixed(src, 'LICENSE.md', TV_LICENSE)
    dependency_helper(src)
    fixed(src, 'migration/build-media-java.py', MEDIA_HELPER)
    fixed(src, 'migration/verify-audio-source-port.py', CHANNEL_HELPER)
    fixed(src, 'migration/adopt-audio-source-port.py', ADOPT_HELPER)
    fixed(src, 'migration/media-java-source.json', BASE_PLAN)
    for path, oid in HOST.items():
        fixed(src, path, oid)
    for name, _, _, _, oid in PORTS:
        fixed(src, PROJECT_DIR + name + '.java', oid)
    for name, oid in TESTS.items():
        fixed(src, PROJECT_DIR + name, oid)
    print('PASS_AUDIO_EFFECTS_FIXED_SOURCE_PREFLIGHT', len(PORTS), len(HOST), len(TESTS), flush=True)

def historical(src, root, work, media, deadline):
    refs = work / 'audio-effects-historical'
    refs.mkdir()
    opener = urllib.request.build_opener(media['NoRedirect']())
    for name, original, oid, size, result in PORTS:
        require(time.monotonic() < deadline, 'historical source deadline')
        path = TV_DIR + original + '.java'
        url = 'https://raw.githubusercontent.com/FongMi/TV/' + TV + '/' + path
        with opener.open(urllib.request.Request(url, headers={'User-Agent': 'FingMi-pinned-source-build'}), timeout=30) as response:
            require(response.geturl() == url, 'historical source endpoint drift')
            data = response.read(size + 1)
        require(len(data) == size and blob(data) == oid, 'historical audio blob drift ' + original)
        (refs / (original + '.java')).write_bytes(data)
        print('AUDIO_EFFECTS_SOURCE_PORT', original, oid, name, result, flush=True)
    license_data = fixed(src, 'LICENSE.md', TV_LICENSE)
    license_path = root / 'LICENSE-TV-GPL-3.0.md'
    if license_path.exists():
        require(license_path.is_file() and license_path.resolve() == license_path
                and license_path.read_bytes() == license_data, 'TV license drift')
    else:
        license_path.write_bytes(license_data)
    (refs / 'LICENSE.md').write_bytes(license_data)

def command(env):
    cmd = ['bash', 'gradlew', '--no-daemon', '--no-configuration-cache', '--console=plain',
           '--max-workers=2', '-Dorg.gradle.java.home=' + env['JAVA_HOME'],
           '-Dorg.gradle.jvmargs=-Xmx4g -XX:MaxMetaspaceSize=768m']
    if env.get('FINGMI_GRADLE_OFFLINE') == '1':
        cmd.append('--offline')
    return cmd

def common_aar(root):
    files = [p for p in (root / 'libraries/common').rglob('lib-common-release.aar')
             if 'outputs' in p.parts]
    require(len(files) == 1, 'missing or ambiguous common AAR')
    return files[0]

def configure_pcm_tests(src, root):
    path = root / 'libraries/common/build.gradle.kts'
    text = path.read_text(encoding='utf-8')
    require('testImplementation(' not in text and 'fingmiPcmComponents' not in text,
            'unexpected common test model')
    # The existing pinned Media3 catalog already provides JUnit 4.13.2 and
    # Robolectric 4.16. Only the disposable common module gets these test deps.
    with path.open('a', encoding='utf-8') as out:
        out.write("""
dependencies {
    testImplementation(libs.junit)
    testImplementation(libs.robolectric)
}
val fingmiPcmComponents = extensions.getByType(com.android.build.api.variant.AndroidComponentsExtension::class.java)
fingmiPcmComponents.beforeVariants(fingmiPcmComponents.selector().withBuildType("release")) { builder ->
    val unit = requireNotNull((builder as? com.android.build.api.variant.HasHostTestsBuilder)
        ?.hostTests?.get(com.android.build.api.variant.HostTestBuilder.UNIT_TEST_TYPE))
    unit.enable = true
    println("AUDIO_PCM_RELEASE_UNIT_TEST_BUILDER_ENABLED")
}
fingmiPcmComponents.onVariants(fingmiPcmComponents.selector().withBuildType("release")) { variant ->
    check((variant as? com.android.build.api.variant.HasHostTests)
        ?.hostTests?.get(com.android.build.api.variant.HostTestBuilder.UNIT_TEST_TYPE) != null)
    println("AUDIO_PCM_RELEASE_UNIT_TEST_MODEL_PRESENT")
}
tasks.withType(org.gradle.api.tasks.testing.Test::class.java).configureEach {
    systemProperty("robolectric.offline", "true")
    systemProperty("robolectric.dependency.dir", requireNotNull(System.getenv("FINGMI_ROBOLECTRIC_SDK_DIR")))
}
""")
    test = root / 'libraries/common/src/test/java/androidx/media3/common/audio/AudioEffectsPcmTest.java'
    require(not test.exists(), 'test source collision')
    test.parent.mkdir(parents=True, exist_ok=True)
    test.write_bytes(fixed(src, PROJECT_DIR + test.name, TESTS[test.name]))

def verify_junit(root):
    files = list((root / 'libraries/common').rglob('TEST-' + TEST_CLASS + '.xml'))
    require(len(files) == 1, 'missing or ambiguous real PCM JUnit report')
    report = ET.parse(files[0]).getroot()
    cases = report.findall('testcase')
    require(int(report.get('tests', '0')) == len(TEST_CASES) and
            all(int(report.get(k, '0')) == 0 for k in ('failures', 'errors', 'skipped')) and
            len(cases) == len(TEST_CASES) and {c.get('name') for c in cases} == TEST_CASES and
            all(c.get('classname') == TEST_CLASS and
                not any(c.find(k) is not None for k in ('failure', 'error', 'skipped')) for c in cases),
            'PCM JUnit cases or results drift')
    print('PASS_AUDIO_EFFECTS_REAL_PCM_JUNIT_ROBOLECTRIC', len(cases), 'NO_DEVICE', flush=True)

def host_contract(src, work, jar, env, deadline, producer):
    folder = work / 'actual-tv-audio-config'
    folder.mkdir()
    files = []
    for path, oid in HOST.items():
        target = folder / path.removeprefix('app/src/main/java/')
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(fixed(src, path, oid))
        files.append(target)
    for name in ('Prefers.java', 'HostAudioContract.java'):
        target = folder / name
        target.write_bytes(fixed(src, PROJECT_DIR + name, TESTS[name]))
        files.append(target)
    classes = folder / 'classes'
    classes.mkdir()
    step = producer['run_step']
    step('audio-effects-actual-tv-config-javac',
         ['javac', '--release', '21', '-cp', jar, '-d', classes, *files],
         folder, env, work / 'logs', deadline, 60)
    step('audio-effects-actual-tv-config-java',
         ['java', '-cp', str(classes) + os.pathsep + str(jar), 'HostAudioContract'],
         folder, env, work / 'logs', deadline, 60)
    require((work / 'logs/audio-effects-actual-tv-config-java.log').read_text(encoding='utf-8').splitlines()
            == ['PASS_FIXED_TV_AUDIO_CONFIG_BOUNDARY_PREFERS_ONLY 16'], 'host audio contract result')

def reproduce_effects(src, root, work, common, env, deadline, media, producer):
    preflight(src)
    adopt = runpy.run_path(str(src / 'migration/adopt-audio-source-port.py'))
    require(sha(common) == BEFORE, 'verified channel-port baseline drift')
    _, before = adopt['archive'](common)
    historical(src, root, work, media, deadline)
    for name, _, _, _, oid in PORTS:
        target = root / JAVA_DIR / (name + '.java')
        with target.open('xb') as out:
            out.write(fixed(src, PROJECT_DIR + name + '.java', oid))
    step = producer['run_step']
    step('audio-effects-assemble', command(env) + [':lib-common:assembleRelease'],
         root, env, work / 'logs', deadline, 600)
    require(common_aar(root) == common, 'rebuilt AAR path drift')
    jar, after = adopt['archive'](common)
    added = set(after[0]) - set(before[0])
    required = {CLASS_DIR + n + '.class' for n, *_ in PORTS} | {
        CLASS_DIR + 'AudioEffectParameters$Builder.class',
        CLASS_DIR + 'AudioEffectProcessor$ProcessorSettings.class',
    }
    # Java 8 target compilers may create synthetic private-constructor access
    # classes. Do not accept any unrelated top-level or nested class.
    optional = {CLASS_DIR + 'AudioEffectParameters$1.class',
                CLASS_DIR + 'AudioEffectProcessor$1.class'}
    require(required <= added <= required | optional, 'unexpected PCM AAR class set')
    adopt['delta'](before, after, added, set())
    built_sha = sha(common)
    require(common.stat().st_size == 684198 and len(added) == 9 and
            built_sha == '2018d2a01368eded120ea87665df0499e283a03d8a2d350ae13a04fb33725292',
            'run 46247719803 exact proven PCM AAR drift')
    print('PASS_PROVEN_PCM_AAR_REPRODUCED_46247719803', built_sha, flush=True)
    print('PASS_AUDIO_EFFECTS_CLASS_PAYLOAD_DELTA', common.stat().st_size, built_sha,
          len(added), 'only PCM classes added', flush=True)
    jarpath = work / 'verified-pcm-common.jar'
    jarpath.write_bytes(jar)
    return added


def validate_effects(src, root, work, common, env, deadline, producer):
    built_sha = sha(common)
    require(built_sha == '2018d2a01368eded120ea87665df0499e283a03d8a2d350ae13a04fb33725292',
            'PCM test input AAR drift')
    jarpath = work / 'verified-pcm-common.jar'
    step = producer['run_step']
    failures = []
    try:
        host_contract(src, work, jarpath, env, deadline, producer)
    except Exception:
        traceback.print_exc()
        failures.append('ACTUAL_TV_CONFIG')
    try:
        deps = dependency_helper(src)
        test_env = deps['offline_test_environment'](env)
        configure_pcm_tests(src, root)
        step('audio-effects-pcm-tests', command(test_env) + [':lib-common:testReleaseUnitTest', '--tests', TEST_CLASS],
             root, test_env, work / 'logs', deadline, 900)
        deps['verify_sdk'](env)
        log = (work / 'logs/audio-effects-pcm-tests.log').read_text(encoding='utf-8')
        require('AUDIO_PCM_RELEASE_UNIT_TEST_BUILDER_ENABLED' in log.splitlines()
                and 'AUDIO_PCM_RELEASE_UNIT_TEST_MODEL_PRESENT' in log.splitlines(), 'actual release test model absent')
        verify_junit(root)
        require(sha(common) == built_sha, 'common AAR changed during test')
    except Exception:
        traceback.print_exc()
        failures.append('PCM_TESTS')
    require(not failures, 'independent gates failed: ' + ','.join(failures))
    print('PASS_AUDIO_EFFECTS_SOURCE_AAR', common.stat().st_size, built_sha,
          9, 'real source and host config; no APK/device/distribution', flush=True)


def build_effects(src, root, work, common, env, deadline, media, producer):
    added = reproduce_effects(src, root, work, common, env, deadline, media, producer)
    validate_effects(src, root, work, common, env, deadline, producer)
    return added

def adopt_full(src, root, work, aars, seen, env, deadline, media, producer):
    require(len(aars) == 18, 'full AAR closure required')
    others = {k: sha(v) for k, v in aars.items() if k != 'lib-common'}
    added = reproduce_effects(src, root, work, aars['lib-common'], env, deadline, media, producer)
    require(seen.isdisjoint(added) and all(sha(aars[k]) == v for k, v in others.items()),
            'unrelated class or AAR changed')
    seen.update(added)
    print('PASS_FULL_AUDIO_EFFECTS_AAR_REPRODUCTION_ONLY', '17 other AARs identical; tests still required', flush=True)


def verify_full(src, root, work, aars, env, deadline, producer):
    others = {k: sha(v) for k, v in aars.items() if k != 'lib-common'}
    validate_effects(src, root, work, aars['lib-common'], env, deadline, producer)
    require(all(sha(aars[k]) == v for k, v in others.items()), 'unrelated AAR changed during PCM tests')
    print('PASS_FULL_AUDIO_EFFECTS_ADOPTION', '17 other AARs identical', flush=True)

def scoped(src, scratch, env):
    preflight(src)
    media = runpy.run_path(str(src / 'migration/build-media-java.py'))
    oracle = runpy.run_path(str(src / 'migration/verify-audio-source-port.py'))
    producer = runpy.run_path(str(src / 'migration/build-native-producer.py'))
    plan = json.loads(fixed(src, 'migration/media-java-source.json', BASE_PLAN))
    rows = plan['files']
    require(plan['repository'] == 'FongMi/media' and plan['commit'] == media['REF']
            and plan['tree'] == 'b7a4d78a2168bd5065034d37a242b7e51785ea4e'
            and len(rows) == 302 and len({r['path'] for r in rows}) == 302
            and all(media['source_allowed'](r['path']) for r in rows), 'base source closure drift')
    with tempfile.TemporaryDirectory(prefix='fingmi-pcm-effects-', dir=scratch) as tmp:
        work = Path(tmp)
        root = work / 'media'
        root.mkdir()
        (work / 'logs').mkdir()
        deadline = time.monotonic() + 1400
        acquisition = min(deadline, time.monotonic() + 300)
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            for i in range(0, len(rows), 4):
                require(time.monotonic() < acquisition, 'source acquisition deadline')
                list(pool.map(lambda row: media['retrieve'](root, row), rows[i:i+4]))
        require({p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()}
                == {r['path'] for r in rows} and
                blob((root / 'LICENSE').read_bytes()) == plan['license_blob'], 'source/license closure')
        media['configure'](root, plan, src / 'migration/DanmakuTimelineSnapshotTest.java')
        # Reproduce exactly the already verified two-port common AAR; no
        # repeated native producer, no historical AAR transport.
        reference = work / 'channel-reference'
        media['retrieve'](reference, {'path': oracle['MIX_PATH'], 'blob': oracle['MIX_BASE'], 'bytes': 6906})
        mix = (reference / oracle['MIX_PATH']).read_text(encoding='utf-8')
        url = 'https://raw.githubusercontent.com/FongMi/TV/' + oracle['TV'] + '/' + oracle['MODE_PATH']
        with urllib.request.build_opener(media['NoRedirect']()).open(
            urllib.request.Request(url, headers={'User-Agent': 'FingMi-pinned-source-build'}), timeout=30) as response:
            require(response.geturl() == url, 'channel mode endpoint drift')
            raw = response.read(1462)
        require(len(raw) == 1461 and blob(raw) == oracle['MODE_BASE'], 'channel mode source drift')
        sources = (
            ('AudioChannelMix.java', oracle['exact'](mix, oracle['OLD_MIX'], oracle['COMMON']), oracle['MIX_PORT']),
            ('AudioChannelMode.java', oracle['mode_port'](raw.decode('utf-8')), oracle['MODE_PORT']),
        )
        for name, data, oid in sources:
            require(blob(data.encode()) == oid, 'verified channel port drift')
            with (root / JAVA_DIR / name).open('xb') as out:
                out.write(data.encode())
        producer['run_step']('audio-effects-channel-baseline', command(env) + [':lib-common:assembleRelease'],
                             root, env, work / 'logs', deadline, 600)
        common = common_aar(root)
        require(sha(common) == BEFORE, 'prior exact channel AAR not reproduced')
        build_effects(src, root, work, common, env, deadline, media, producer)
    print('SCOPE_AUDIO_EFFECTS_ONLY; FULL_VALIDATION_REQUIRED; NO_APK_NO_UPLOAD', flush=True)

if __name__ == '__main__':
    require(len(sys.argv) == 3, 'usage: verify-audio-effects.py <candidate> <scratch-parent>')
    src, scratch = (Path(p).resolve() for p in sys.argv[1:])
    scoped(src, scratch, dict(os.environ))
