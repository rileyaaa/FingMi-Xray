#!/usr/bin/env python3
"""Same-run real source ports: the fixed ISO edition URI and SDR effects.

No claim of full ISO navigation, HDR effects, native libass or decoder
closure. All candidate AARs are rebuilt from source in the owned project.
The fixed historical GPL and Media3 Apache license texts remain available.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import sys
import traceback
import urllib.request
import xml.etree.ElementTree as ET
from zipfile import ZipFile

TV = 'c616c0aa3613e87529791587a9f71b78c278c991'
TV_DIR = 'app/src/main/java/com/fongmi/android/tv/player/effect/video/'
TV_LICENSE = 'f288702d2fa16d3cdf0035b15a9fcbc552cd88e7'
AUDIO_ARCHIVE = 'c822938157278258e33a7e84fde16676d9083d5b'
PROVEN_PCM = '2018d2a01368eded120ea87665df0499e283a03d8a2d350ae13a04fb33725292'
GUAVA = '2c3e41d1b380f2044d257947a3aa82dabf3ae4b978622745254aa18b6cf89ab0'
SDK = 'bf1b4387cc7ca94fc6ef684f040d9d16fbf16248e181819f020736ea2053f177'
PORT_DIR = 'migration/media-effects/'
VIDEO_DIR = 'libraries/effect/src/main/java/androidx/media3/effect/'
ISO_URI = 'libraries/datasource/src/main/java/androidx/media3/datasource/IsoUri.java'
ISO_SOURCE = 'libraries/exoplayer/src/main/java/androidx/media3/exoplayer/source/iso/IsoMediaSource.java'
ISO_TEST = 'androidx.media3.exoplayer.source.iso.IsoEditionUriTest'
VIDEO_TEST = 'fingmi.audit.FixedHostVideoTest'
VIDEO_TEST_JAR = 'fingmi-host-video-contract.jar'
ISO_BEFORE = 'e126d2897a460eb5ad92bdd6696430993cddb8f9'
ISO_AFTER = '9ef80ac7208d610910b4972bca10e191a8b61245'
ISO_URI_BLOB = '45c108dcbbe915e60af37d957532c3071216f56d'
VIDEO = (
    # output name, historical name, old blob, old byte size, fixed port blob
    ('ColorToneAdjustEffect', 'ColorToneAdjustEffect', '59144016814d854280a44f1c22c2dce7dc1d5c19', 2657, 'bd3c39820fa7b542be25324e2827f443cba4491e'),
    ('ColorToneAdjustShaderProgram', 'ColorToneAdjustShaderProgram', '3363a2cfa392585df8a08d72442df014ab4925b1', 2071, 'c4597c8330c6d6727ccf43114e10a90ea852ac8e'),
    ('DetailAdjustEffect', 'DetailAdjustEffect', '8b44ab24e13b2e3fb6e5620b679dae3ba8f91e5a', 954, 'c257e438afe6b8557a3948d2f6702482311f07c0'),
    ('DetailAdjustShaderProgram', 'DetailAdjustShaderProgram', '924ecce06a8c122c61776cf49eb3d6f5a956c408', 2824, 'ef1e74b89c43cece04f802b7b0e785501c77f4e3'),
    ('VideoAdjustShaderProgram', 'VideoAdjustShaderProgram', '94aa0be4f702eeb096e5dc4dcfa217d36e0febba', 2328, '95863b3f9e6fc1e88eec88899a7fb5471412e1d1'),
    ('VideoAdjustment', 'VideoEffectProfile', 'dcc512ff82b64e7a5febe2d1c0b01e9d2fab3d5e', 4586, '558cff067bb508a34f641d53c17e9769c0edc146'),
)
HOST_VIDEO = {
    TV_DIR + 'VideoEffectProfile.java': '8591a109837e9d4a86822f3b4165e76b2eb333e3',
    TV_DIR + 'VideoEffectPreset.java': '171da03f3b444e2e7c55da7a1613b331eeb4217e',
    TV_DIR + 'ExoVideoEffectController.java': '93d105eb83016a4579753d407e6357257fffa82d',
}
HOST_OTHER = {
    'app/src/main/java/com/fongmi/android/tv/setting/VideoSetting.java': '8016849c993adfa261a4181da7487411075f0009',
    'app/src/main/java/com/fongmi/android/tv/player/media/MediaItemFactory.java': 'c62d527ae4c8e22f228055981957991ae1be3f40',
}
TESTS = {
    'HostVideoContract.java': '991bc515fa586da6ef055c935b5adb547601cb41',
    'IsoEditionFragmentContract.java': '1743a2d52ed22c8b677ac9f52761ae5b4205c30d',
    'IsoEditionUriTest.java': 'f3ad3872507528649bda07ac60d0ede3176b2431',
    'FixedHostVideoTest.java': '8fb592c4dc0811103acc28b7cf2a978f96111343',
    'verify-video-shaders.py': 'aa567293d3861fcdeb36fed3561bc43700c69ee6',
}
FIXED_MEDIA = {
    ISO_SOURCE: ISO_BEFORE,
    'libraries/exoplayer/src/main/java/androidx/media3/exoplayer/video/MediaCodecVideoRenderer.java': '1243860787935d7ce47ab68df3137f2e588e00f2',
    'libraries/exoplayer/src/main/java/androidx/media3/exoplayer/ExoPlayerImpl.java': '8c7d8524224d4b29a3ea3fb590f058be7073bd6e',
    'libraries/exoplayer/src/main/java/androidx/media3/exoplayer/video/PlaybackVideoGraphWrapper.java': 'ca9bcf9527daf63529cec2a8cf192c641dea9f24',
    'libraries/common/src/main/java/androidx/media3/common/VideoFrameProcessor.java': '6ece89f2fbb4920c19ea5932f6a63d5a9881e942',
    'libraries/effect/src/main/java/androidx/media3/effect/DefaultVideoFrameProcessor.java': 'cef0340c2cc28994aa3ccc8e69e2e2ed9658a82b',
    'libraries/exoplayer/src/main/java/androidx/media3/exoplayer/source/iso/IsoParseLoadable.java': '12c3a1c2a79aab85b04988108c17cedf2a46bfc8',
    'libraries/exoplayer/src/main/java/androidx/media3/exoplayer/source/iso/IsoParsedMedia.java': 'abde0776b7627f8faca09adc569a40e567909234',
}
MODULES = {'lib-datasource': 'datasource', 'lib-exoplayer': 'exoplayer', 'lib-effect': 'effect'}

def require(ok, why):
    if not ok:
        raise RuntimeError('media source ports: ' + why)

def blob(data):
    return hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()

def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()

def fixed(root, path, oid):
    f = root / path
    require(f.is_file() and f.resolve() == f, 'missing/linked ' + path)
    data = f.read_bytes()
    require(blob(data) == oid, 'blob drift ' + path)
    return data

def dependency_helper(src):
    fixed(src, 'migration/prepare-gradle-deps.py', 'de982aaaf9c4e8f94313fbaea8c3b5ea66a8c123')
    return runpy.run_path(str(src / 'migration/prepare-gradle-deps.py'))


def preflight(src):
    fixed(src, 'LICENSE.md', TV_LICENSE)
    dependency_helper(src)
    fixed(src, 'migration/adopt-audio-source-port.py', AUDIO_ARCHIVE)
    for path, oid in (HOST_VIDEO | HOST_OTHER).items():
        fixed(src, path, oid)
    for name, _, _, _, oid in VIDEO:
        fixed(src, PORT_DIR + name + '.java', oid)
    fixed(src, PORT_DIR + 'IsoUri.java', ISO_URI_BLOB)
    for name, oid in TESTS.items():
        fixed(src, PORT_DIR + name, oid)
    # The real full source manifests already own every fixed upstream input.
    rows = {}
    for path, oid in (
        ('migration/native-media-source.json', '81a7f4e07dfae4d373e865c1dcf7d20d51d76385'),
        ('migration/full-media-source.json', 'fd8ee5881e666523a4d310e8d681a99d1c03f804'),
    ):
        plan = json.loads(fixed(src, path, oid))
        require(plan['commit'] == '3c2cbe8ac742c2fe15eff52f03eeb3b1b648848d', 'media commit drift')
        for row in plan['files']:
            require(row['path'] not in rows, 'source path collision')
            rows[row['path']] = row['blob']
    require(all(rows.get(path) == oid for path, oid in FIXED_MEDIA.items())
            and ISO_URI not in rows and all(VIDEO_DIR + n + '.java' not in rows for n, *_ in VIDEO),
            'fixed upstream media source ownership drift')
    print('PASS_MEDIA_SOURCE_PORTS_STATIC_INPUT_PREFLIGHT', len(VIDEO), len(FIXED_MEDIA), len(TESTS), flush=True)

def exact(s, old, new):
    require(s.count(old) == 1, 'ISO producer patch anchor drift')
    return s.replace(old, new, 1)

def patch_iso(root, src):
    old = fixed(root, ISO_SOURCE, ISO_BEFORE).decode('utf-8')
    new = exact(old, 'import androidx.media3.datasource.DataSource;\n',
                'import androidx.media3.datasource.DataSource;\nimport androidx.media3.datasource.IsoUri;\n')
    new = exact(new, '  private static final String EDITION_FRAGMENT_PREFIX = "edition=";\n\n', '')
    new = exact(new, """    String fragment = uri.getFragment();
    if (fragment != null && fragment.startsWith(EDITION_FRAGMENT_PREFIX)) {
      try {
        return Integer.parseInt(fragment.substring(EDITION_FRAGMENT_PREFIX.length()));
      } catch (NumberFormatException ignored) {
      }
    }
    return C.INDEX_UNSET;""", '    return IsoUri.parseEditionIndex(uri);')
    require(blob(new.encode()) == ISO_AFTER, 'reviewed ISO result blob drift')
    with (root / ISO_URI).open('xb') as f:
        f.write(fixed(src, PORT_DIR + 'IsoUri.java', ISO_URI_BLOB))
    (root / ISO_SOURCE).write_bytes(new.encode())
    print('ISO_EDITION_URI_SOURCE_REPLAY', ISO_BEFORE, ISO_AFTER, ISO_URI_BLOB, flush=True)

def historical(src, root, work, media):
    folder = work / 'video-effects-historical'
    folder.mkdir()
    opener = urllib.request.build_opener(media['NoRedirect']())
    for name, original, oid, size, result in VIDEO:
        url = 'https://raw.githubusercontent.com/FongMi/TV/' + TV + '/' + TV_DIR + original + '.java'
        with opener.open(urllib.request.Request(url, headers={'User-Agent': 'FingMi-pinned-source-build'}),
                         timeout=30) as response:
            require(response.geturl() == url, 'historical source endpoint drift')
            data = response.read(size+1)
        require(len(data) == size and blob(data) == oid, 'historical source blob drift ' + original)
        (folder / (original + '.java')).write_bytes(data)
        with (root / VIDEO_DIR / (name + '.java')).open('xb') as f:
            f.write(fixed(src, PORT_DIR + name + '.java', result))
        print('VIDEO_EFFECT_SOURCE_PORT', original, oid, name, result, flush=True)
    license_data = fixed(src, 'LICENSE.md', TV_LICENSE)
    require(fixed(root, 'LICENSE-TV-GPL-3.0.md', TV_LICENSE) == license_data,
            'missing previous same-run GPL source license')
    (folder / 'LICENSE.md').write_bytes(license_data)
    return folder

def command(env):
    cmd = ['bash', 'gradlew', '--no-daemon', '--no-configuration-cache', '--console=plain',
           '--max-workers=2', '-Dorg.gradle.java.home=' + env['JAVA_HOME'],
           '-Dorg.gradle.jvmargs=-Xmx4g -XX:MaxMetaspaceSize=768m']
    if env.get('FINGMI_GRADLE_OFFLINE') == '1':
        cmd.append('--offline')
    return cmd

def configure_iso_test(src, root, host_ready):
    path = root / 'libraries/exoplayer/build.gradle.kts'
    text = path.read_text(encoding='utf-8')
    require('testImplementation(' not in text and 'fingmiIsoEditionComponents' not in text,
            'unexpected exoplayer test model')
    with path.open('a', encoding='utf-8') as out:
        out.write("""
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
""")
    test = root / 'libraries/exoplayer/src/test/java/androidx/media3/exoplayer/source/iso/IsoEditionUriTest.java'
    require(not test.exists(), 'test source collision')
    test.parent.mkdir(parents=True, exist_ok=True)
    test.write_bytes(fixed(src, PORT_DIR + test.name, TESTS[test.name]))
    if host_ready:
        require((path.parent / VIDEO_TEST_JAR).is_file(), 'compiled actual host contract jar absent')
        with path.open('a', encoding='utf-8') as out:
            out.write("""
dependencies {
    testImplementation(project(":lib-effect"))
    testRuntimeOnly(files("fingmi-host-video-contract.jar"))
}
""")
        test = root / 'libraries/exoplayer/src/test/java/fingmi/audit/FixedHostVideoTest.java'
        require(not test.exists(), 'video test source collision')
        test.parent.mkdir(parents=True, exist_ok=True)
        test.write_bytes(fixed(src, PORT_DIR + test.name, TESTS[test.name]))

def test_iso_and_video(src, root, work, env, deadline, producer, host_ready):
    deps = dependency_helper(src)
    test_env = deps['offline_test_environment'](env)
    configure_iso_test(src, root, host_ready)
    tasks = [':lib-exoplayer:testReleaseUnitTest', '--tests', ISO_TEST]
    if host_ready:
        tasks += ['--tests', VIDEO_TEST]
    producer['run_step']('media-ports-iso-video-actual-tests', command(test_env) + tasks,
                         root, test_env, work / 'logs', deadline, 600)
    deps['verify_sdk'](env)
    lines = (work / 'logs/media-ports-iso-video-actual-tests.log').read_text(encoding='utf-8').splitlines()
    require('ISO_EDITION_RELEASE_UNIT_TEST_BUILDER_ENABLED' in lines
            and 'ISO_EDITION_RELEASE_UNIT_TEST_MODEL_PRESENT' in lines, 'ISO actual test model absent')
    files = list((root / 'libraries/exoplayer').rglob('TEST-' + ISO_TEST + '.xml'))
    require(len(files) == 1, 'missing/ambiguous actual ISO report')
    report = ET.parse(files[0]).getroot()
    cases = report.findall('testcase')
    require(int(report.get('tests', '0')) == len(cases) == 3 and
            all(int(report.get(k, '0')) == 0 for k in ('failures', 'errors', 'skipped')) and
            {c.get('name') for c in cases} == {'encodedPathAndQueryAreUntouched',
                'originalParserGrammarAndInvalidInput', 'actualIsoMediaSourceFactoryConsumesEdition'} and
            all(c.get('classname') == ISO_TEST and
                not any(c.find(k) is not None for k in ('failure', 'error', 'skipped')) for c in cases),
            'ISO actual JUnit case/result drift')
    print('PASS_ISO_URI_ACTUAL_PRODUCER_FACTORY_JUNIT', 3, 'NO_DISC_LOAD_NAVIGATION_BDJ_OR_DEVICE', flush=True)
    if host_ready:
        video = list((root / 'libraries/exoplayer').rglob('TEST-' + VIDEO_TEST + '.xml'))
        require(len(video) == 1, 'missing actual host video test report')
        v = ET.parse(video[0]).getroot()
        cases = v.findall('testcase')
        require(int(v.get('tests', '0')) == len(cases) == 1 and
                all(int(v.get(k, '0')) == 0 for k in ('failures', 'errors', 'skipped')) and
                cases[0].get('classname') == VIDEO_TEST and
                cases[0].get('name') == 'profilesAndPausedRedrawUseRealEffectSnapshots' and
                not any(cases[0].find(k) is not None for k in ('failure', 'error', 'skipped')),
                'actual host video JUnit result drift')
        labels = [line for node in v.findall('.//system-out') for line in (node.text or '').splitlines()
                  if re.fullmatch(r'PASS_FIXED_TV_VIDEO_PROFILE_AND_LIVE_CONTROLLER [1-9][0-9]* PLAYER_MESSAGE_BOUNDARY_DOUBLE_NO_DEVICE', line)]
        require(len(labels) == 1 and int(labels[0].split()[1]) >= 300, 'actual host video result label drift')
        print(labels[0], flush=True)
        print('PASS_FIXED_HOST_VIDEO_ROBOLECTRIC_JUNIT', 1, flush=True)

def compile_host_video(src, root, work, aars, env, deadline, producer):
    folder = work / 'actual-tv-video-contract'
    folder.mkdir()
    files = []
    for path, oid in HOST_VIDEO.items():
        target = folder / path.removeprefix('app/src/main/java/')
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(fixed(src, path, oid))
        files.append(target)
    test = folder / 'HostVideoContract.java'
    test.write_bytes(fixed(src, PORT_DIR + test.name, TESTS[test.name]))
    files.append(test)
    sdk = Path(env['ANDROID_HOME']) / 'platforms/android-37.0/android.jar'
    require(sdk.is_file() and digest(sdk) == SDK, 'fixed SDK37 jar drift')
    cache = Path(env.get('GRADLE_USER_HOME', str(Path.home() / '.gradle')))
    guava = list((cache / 'caches/modules-2/files-2.1/com.google.guava/guava/33.3.1-android')
                 .glob('*/guava-33.3.1-android.jar'))
    require(len(guava) == 1 and digest(guava[0]) == GUAVA, 'actual Guava drift')
    jars = []
    for name, aar in sorted(aars.items()):
        jar = folder / (name + '.jar')
        with ZipFile(aar) as z:
            require(z.namelist().count('classes.jar') == 1, 'AAR class jar identity ' + name)
            jar.write_bytes(z.read('classes.jar'))
        jars.append(jar)
    cp = os.pathsep.join(map(str, [*jars, sdk, guava[0]]))
    classes = folder / 'classes'
    classes.mkdir()
    step = producer['run_step']
    step('media-ports-actual-tv-video-javac', ['javac', '--release', '21', '-cp', cp, '-d', classes, *files],
         folder, env, work / 'logs', deadline, 60)
    # Keep the JDK21 host compilation separate from Java8 Media3 source.
    # Only the scratch JVM test runtime sees this jar, never an AAR or APK.
    jar = root / 'libraries/exoplayer' / VIDEO_TEST_JAR
    require(not jar.exists(), 'host contract jar collision')
    members = sorted(classes.rglob('*.class'))
    require(len(members) >= 4 and all(p.is_file() and p.resolve() == p for p in members),
            'actual host class output absent')
    with ZipFile(jar, 'x') as z:
        for path in members:
            z.write(path, path.relative_to(classes).as_posix())
    print('PASS_FIXED_TV_VIDEO_ACTUAL_JAVAC_TEST_RUNTIME_ONLY', len(members), flush=True)
    # Numerical snapshots use the actual host and AAR implementation, with
    # no Android method invocation and no replacement framework classes.
    step('media-ports-actual-tv-video-profiles-jvm',
         ['java', '-cp', str(classes) + os.pathsep + cp,
          'com.fongmi.android.tv.player.effect.video.HostVideoContract', '--profiles-only'],
         folder, env, work / 'logs', deadline, 60)
    lines=(work/'logs/media-ports-actual-tv-video-profiles-jvm.log').read_text(encoding='utf-8').splitlines()
    labels=[line for line in lines if re.fullmatch(
        r'PASS_FIXED_TV_VIDEO_PROFILE_SNAPSHOTS [1-9][0-9]* ACTUAL_AAR_PLAIN_JVM_NO_ANDROID_RUNTIME',line)]
    require(len(labels)==1 and int(labels[0].split()[1])>=300,'actual video numerical snapshot gate')


def verify_iso_fragment(src, work, aars, env, deadline, producer):
    folder=work/'actual-iso-fragment-contract'
    folder.mkdir()
    jars=[]
    for name in ('lib-datasource','lib-common'):
        jar=folder/(name+'.jar')
        with ZipFile(aars[name]) as z:
            require(z.namelist().count('classes.jar')==1,'ISO actual AAR class jar identity')
            jar.write_bytes(z.read('classes.jar'))
        jars.append(jar)
    sdk=Path(env['ANDROID_HOME'])/'platforms/android-37.0/android.jar'
    require(sdk.is_file() and digest(sdk)==SDK,'fixed SDK37 jar drift')
    test=folder/'IsoEditionFragmentContract.java'
    test.write_bytes(fixed(src,PORT_DIR+test.name,TESTS[test.name]))
    classes=folder/'classes'
    classes.mkdir()
    cp=os.pathsep.join(map(str,[*jars,sdk]))
    step=producer['run_step']
    step('media-ports-actual-iso-fragment-javac',
         ['javac','--release','21','-cp',cp,'-d',classes,test],
         folder,env,work/'logs',deadline,60)
    step('media-ports-actual-iso-fragment-jvm',
         ['java','-cp',str(classes)+os.pathsep+cp,'androidx.media3.datasource.IsoEditionFragmentContract'],
         folder,env,work/'logs',deadline,60)
    lines=(work/'logs/media-ports-actual-iso-fragment-jvm.log').read_text(encoding='utf-8').splitlines()
    require(lines.count('PASS_ACTUAL_ISO_FRAGMENT_GRAMMAR 3092 NO_ANDROID_URI_OR_DISC_FACTORY')==1,
            'actual ISO fragment result drift')


def reproduce_full(src, root, work, aars, seen, env, deadline, media, producer):
    preflight(src)
    require(len(aars) == 18 and digest(aars['lib-common']) == PROVEN_PCM,
            'same-run proven PCM AAR prerequisite')
    for path, oid in FIXED_MEDIA.items():
        fixed(root, path, oid)
    archive_ops = runpy.run_path(str(src / 'migration/adopt-audio-source-port.py'))
    archive, delta = archive_ops['archive'], archive_ops['delta']
    before = {name: archive(aars[name]) for name in MODULES}
    others = {name: digest(path) for name, path in aars.items() if name not in MODULES}
    patch_iso(root, src)
    history = historical(src, root, work, media)
    producer['run_step']('media-ports-real-assemble',
                         command(env) + [':' + name + ':assembleRelease' for name in MODULES],
                         root, env, work / 'logs', deadline, 600)
    for name, module in MODULES.items():
        files = [p for p in (root / 'libraries' / module).rglob(name + '-release.aar') if 'outputs' in p.parts]
        require(files == [aars[name]], 'rebuilt AAR identity ' + name)
    after = {name: archive(aars[name]) for name in MODULES}
    effect_dir = 'androidx/media3/effect/'
    added_video = set(after['lib-effect'][1][0]) - set(before['lib-effect'][1][0])
    required_video = {effect_dir + n + '.class' for n, *_ in VIDEO} | {
        effect_dir + 'ColorToneAdjustEffect$Parameters.class', effect_dir + 'VideoAdjustment$Builder.class'}
    optional_video = {effect_dir + 'VideoAdjustment$1.class'}
    require(required_video <= added_video <= required_video | optional_video, 'unexpected video class delta')
    added_iso = {'androidx/media3/datasource/IsoUri.class'}
    replace_iso = {'androidx/media3/exoplayer/source/iso/IsoMediaSource.class'}
    delta(before['lib-effect'][1], after['lib-effect'][1], added_video, set())
    delta(before['lib-datasource'][1], after['lib-datasource'][1], added_iso, set())
    delta(before['lib-exoplayer'][1], after['lib-exoplayer'][1], set(), replace_iso)
    added = added_video | added_iso
    require(seen.isdisjoint(added) and replace_iso <= seen
            and all(digest(aars[name]) == value for name, value in others.items()),
            'unrelated class or AAR changed')
    all_shas = {name: digest(path) for name, path in aars.items()}
    for name in MODULES:
        print('MEDIA_PORTS_REAL_AAR_DELTA', name, aars[name].stat().st_size, all_shas[name], flush=True)
    print('PASS_MEDIA_PORTS_CLASS_PAYLOAD_DELTA', len(added), len(replace_iso),
          '15 other AARs unchanged', flush=True)
    # Legacy public ISO reader API remains unchanged (implementation now uses
    # the unique datasource grammar). Inspect the actual before/after jars.
    for label, raw in (('old', before['lib-exoplayer'][0]), ('new', after['lib-exoplayer'][0])):
        (work / ('iso-' + label + '.jar')).write_bytes(raw)
    classname = 'androidx.media3.exoplayer.source.iso.IsoMediaSource'
    def api(label):
        return producer['output'](['javap', '-classpath', work / ('iso-' + label + '.jar'),
                                   '-public', '-s', classname], work, env)
    require(api('old') == api('new'), 'existing ISO public API drift')
    seen.update(added)
    print('PASS_FULL_ISO_URI_SDR_AAR_REPRODUCTION_ONLY',len(added),len(replace_iso),
          'STRUCTURE_ONLY_ANDROID_JUNIT_STILL_REQUIRED',flush=True)
    return {'shas':all_shas,'added':len(added),'replaced':len(replace_iso)}


def verify_full(src, root, work, aars, env, deadline, producer, state):
    require(state and state['shas']=={name:digest(path) for name,path in aars.items()},
            'ISO/SDR reproduced AARs absent or changed before validation')
    history=work/'video-effects-historical'
    failures = []
    host_ready = False
    try:
        compile_host_video(src, root, work, aars, env, deadline, producer)
        host_ready = True
    except Exception:
        traceback.print_exc()
        failures.append('TV_VIDEO_ACTUAL_COMPILE')
        print('MEDIA_PORTS_INDEPENDENT_GATE_FAILED TV_VIDEO_ACTUAL_COMPILE', flush=True)
    for label, action in (
        ('ACTUAL_ISO_FRAGMENT_JVM', lambda: verify_iso_fragment(src, work, aars, env, deadline, producer)),
        ('ACTUAL_SDR_GLSL', lambda: producer['run_step']('media-ports-real-sdr-gl',
            [sys.executable, str(src / PORT_DIR / 'verify-video-shaders.py'), aars['lib-effect'], history],
            work, env, work / 'logs', deadline, 120)),
    ):
        try:
            action()
        except Exception:
            traceback.print_exc()
            failures.append(label)
            print('MEDIA_PORTS_INDEPENDENT_GATE_FAILED', label, flush=True)
        else:
            print('MEDIA_PORTS_INDEPENDENT_GATE_PASS', label, flush=True)
    if not env.get('FINGMI_ROBOLECTRIC_SDK_DIR'):
        failures.append('ISO_AND_HOST_VIDEO_JUNIT_NOT_RUN')
        print('MEDIA_PORTS_JUNIT_NOT_RUN_FIXED_ROBOLECTRIC_DEPENDENCIES_UNAVAILABLE',flush=True)
    else:
        try:
            test_iso_and_video(src, root, work, env, deadline, producer, host_ready)
        except Exception:
            traceback.print_exc()
            failures.append('ISO_AND_HOST_VIDEO_JUNIT')
            print('MEDIA_PORTS_INDEPENDENT_GATE_FAILED ISO_AND_HOST_VIDEO_JUNIT',flush=True)
        else:
            print('MEDIA_PORTS_INDEPENDENT_GATE_PASS ISO_AND_HOST_VIDEO_JUNIT',flush=True)
    require(state['shas']=={name:digest(path) for name,path in aars.items()},
            'verified AAR changed during tests')
    require(not failures, 'source port gates failed ' + ','.join(failures))
    print('PASS_FULL_ISO_URI_AND_SDR_SOURCE_ADOPTION', state['added'], state['replaced'],
          'NO_DISC_MENU_BDJ_HDR_LIBASS_OR_DEVICE_CLOSURE', flush=True)
