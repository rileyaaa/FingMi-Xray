#!/usr/bin/env python3
"""Same-run real source ports: the fixed ISO edition URI and SDR effects.

No claim of full ISO navigation, HDR effects, native libass or decoder
closure. All candidate AARs are rebuilt from source in the owned project.
The fixed historical GPL and Media3 Apache license texts remain available.
"""
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import re
import runpy
import struct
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
ISO_PREVIOUS_AFTER = '9ef80ac7208d610910b4972bca10e191a8b61245'
ISO_AFTER = '668bcc477ef51a5a5cf746ff277f52b02c7a9446'
ISO_CLASS = 'androidx/media3/exoplayer/source/iso/IsoMediaSource'
ISO_NESTED = {ISO_CLASS + '$Factory.class', ISO_CLASS + '$ParseCallback.class'}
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
    'verify-video-shaders.py': '8dc81282931c4eb37809277c2b88d317f948b3e6',
    'prepare-runner-egl.py': '96d272319daf7efaedd77e0149ce5d87ef655356',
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
    fixed(src, 'migration/prepare-gradle-deps.py', '651d634ac0565d781fa525f06d802d52b453c6c1')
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

def iso_sources(root):
    old = fixed(root, ISO_SOURCE, ISO_BEFORE).decode('utf-8')
    body = """    String fragment = uri.getFragment();
    if (fragment != null && fragment.startsWith(EDITION_FRAGMENT_PREFIX)) {
      try {
        return Integer.parseInt(fragment.substring(EDITION_FRAGMENT_PREFIX.length()));
      } catch (NumberFormatException ignored) {
      }
    }
    return C.INDEX_UNSET;"""
    previous = exact(old, 'import androidx.media3.datasource.DataSource;\n',
                     'import androidx.media3.datasource.DataSource;\nimport androidx.media3.datasource.IsoUri;\n')
    previous = exact(previous, '  private static final String EDITION_FRAGMENT_PREFIX = "edition=";\n\n', '')
    previous = exact(previous, body, '    return IsoUri.parseEditionIndex(uri);')
    require(blob(previous.encode()) == ISO_PREVIOUS_AFTER, 'previous ISO result blob drift')
    stable = exact(old, '  private static final String EDITION_FRAGMENT_PREFIX = "edition=";',
                   '  // Edition fragment grammar is owned by IsoUri.')
    stable = exact(stable, body, '\n'.join((
        '    // Keep subsequent source line positions stable for the unchanged nested classes.',
        '    // The whole decoded-fragment grammar lives in the datasource producer.',
        '    return androidx.media3.datasource.IsoUri.parseEditionIndex(uri);',
        '', '', '', '', '')))
    require(blob(stable.encode()) == ISO_AFTER, 'line-stable ISO result blob drift')
    before_lines, old_lines, stable_lines = old.splitlines(), previous.splitlines(), stable.splitlines()
    require(len(before_lines) == len(stable_lines) and len(before_lines) - len(old_lines) == 8 and
            {i for i, (a,b) in enumerate(zip(before_lines, stable_lines), 1) if a != b} ==
            {54, *range(90,98)} and before_lines[98:] == stable_lines[98:],
            'line-stable ISO source edit boundary')
    return old, previous, stable


def install_iso(root, src, source, expected):
    require(blob(source.encode()) == expected, 'unexpected ISO producer source')
    with (root / ISO_URI).open('xb') as f:
        f.write(fixed(src, PORT_DIR + 'IsoUri.java', ISO_URI_BLOB))
    (root / ISO_SOURCE).write_bytes(source.encode())
    print('ISO_EDITION_URI_SOURCE_REPLAY', ISO_BEFORE, expected, ISO_URI_BLOB, flush=True)


def class_line_numbers(raw):
    """Diagnostic only: mask line_number u2 values, preserving every other byte.

    Do not use this normalization to accept the final AAR. The final strict
    delta remains byte exact for every class other than the outer ISO class.
    """
    data = bytearray(raw)
    pos = 0
    utf8 = {}
    lines = []

    def take(size):
        nonlocal pos
        require(size >= 0 and pos + size <= len(data), 'truncated class file')
        start = pos
        pos += size
        return start

    def u1():
        return data[take(1)]

    def u2():
        return struct.unpack_from('>H', data, take(2))[0]

    def u4():
        return struct.unpack_from('>I', data, take(4))[0]

    require(u4() == 0xCAFEBABE, 'invalid class magic')
    take(4)  # minor/major
    count = u2()
    index = 1
    while index < count:
        tag = u1()
        if tag == 1:
            size = u2()
            start = take(size)
            utf8[index] = bytes(data[start:start+size])
        elif tag in (3,4,9,10,11,12,17,18):
            take(4)
        elif tag in (5,6):
            take(8)
            index += 1
        elif tag in (7,8,16,19,20):
            take(2)
        elif tag == 15:
            take(3)
        else:
            raise RuntimeError('unexpected class constant pool tag '+str(tag))
        index += 1
    require(index == count, 'class constant pool length')

    def attributes(n, context):
        nonlocal pos
        for _ in range(n):
            name = utf8.get(u2())
            size = u4()
            end = pos + size
            require(name is not None and end <= len(data), 'invalid class attribute')
            if context == 'method' and name == b'Code':
                take(4)
                take(u4())
                take(u2()*8)
                attributes(u2(), 'code')
            elif context == 'code' and name == b'LineNumberTable':
                for _ in range(u2()):
                    pc = u2()
                    offset = take(2)
                    line = struct.unpack_from('>H', data, offset)[0]
                    lines.append((offset, pc, line))
                    data[offset:offset+2] = b'\0\0'
            else:
                take(size)
            require(pos == end, 'class attribute size drift')

    take(6)
    take(u2()*2)
    for kind in ('field','method'):
        for _ in range(u2()):
            take(6)
            attributes(u2(), kind)
    attributes(u2(), 'class')
    require(pos == len(data), 'trailing class bytes')
    return bytes(data), lines


def report_class_delta(stage, name, before, after):
    """Full class inventory hashed; every actual differing entry printed."""
    old, new = before[1][0], after[1][0]
    canonical = lambda rows: hashlib.sha256(
        json.dumps(rows, sort_keys=True, separators=(',',':')).encode()).hexdigest()
    added = set(new)-set(old)
    removed = set(old)-set(new)
    changed = {n for n in set(old)&set(new) if old[n]!=new[n]}
    print('MEDIA_PORTS_CLASS_INVENTORY',stage,name,len(old),canonical(old),
          len(new),canonical(new),len(added),len(removed),len(changed),flush=True)
    for key in sorted(added|removed|changed):
        print('MEDIA_PORTS_CLASS_DELTA',stage,name,key,old.get(key,'ABSENT'),
              new.get(key,'ABSENT'),flush=True)
    return added,removed,changed


def diagnose_previous_iso(before, previous, delta):
    added, removed, changed = report_class_delta('previous-layout','lib-exoplayer',before,previous)
    require(not added and not removed and ISO_CLASS+'.class' in changed and
            changed <= {ISO_CLASS+'.class'}|ISO_NESTED,
            'previous layout changed classes outside the two fixed nested declarations')
    # This is a rejected, scratch-only historical control. The nested classes
    # may be diagnosed, never allowed into the final replacement whitelist.
    with ZipFile(BytesIO(before[0])) as old, ZipFile(BytesIO(previous[0])) as new:
        for name in sorted(changed-{ISO_CLASS+'.class'}):
            a, al = class_line_numbers(old.read(name))
            b, bl = class_line_numbers(new.read(name))
            require(a==b and al and len(al)==len(bl) and all(
                x[:2]==y[:2] and x[2]-y[2]==8 for x,y in zip(al,bl)),
                'previous layout nested class has non-line-number byte changes: '+name)
            print('PASS_PREVIOUS_ISO_NESTED_LINE_NUMBER_ONLY',name,len(al),
                  'SHIFT_MINUS_8_OTHER_BYTES_EXACT',flush=True)
    delta(before[1],previous[1],set(),changed)
    if changed == {ISO_CLASS+'.class'}:
        print('PREVIOUS_ISO_NESTED_DELTA_NOT_REPRODUCED_IN_CONTROL',flush=True)
    else:
        print('PASS_PREVIOUS_ISO_DELTA_ATTRIBUTED_TO_SOURCE_LINE_SHIFT',len(changed)-1,flush=True)


def rebuild_control(root, work, aars, env, deadline, producer, label, modules):
    # All these dependencies have already built in this same run. Use the
    # original project, toolchain and cache offline; clean only exoplayer.
    test_env=dict(env,FINGMI_GRADLE_OFFLINE='1')
    require('lib-exoplayer' in modules, 'missing exoplayer control target')
    producer['run_step'](label, command(test_env) + ['--no-build-cache', ':lib-exoplayer:clean',
        *(':'+name+':assembleRelease' for name in modules)],
        root,test_env,work/'logs',deadline,300)
    log=(work/'logs'/(label+'.log')).read_text(encoding='utf-8').splitlines()
    require(log.count('> Task :lib-exoplayer:compileReleaseJavaWithJavac')==1,
            'control did not actually compile exoplayer: '+label)
    for name in modules:
        files=[p for p in (root/'libraries'/MODULES[name]).rglob(name+'-release.aar') if 'outputs' in p.parts]
        require(files==[aars[name]], 'rebuilt AAR identity '+name)
    print('PASS_ISO_REAL_CLEAN_JAVAC_CONTROL',label,flush=True)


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


def run_sdr(src,work,aar,history,env,deadline,producer):
    for name in ('prepare-runner-egl.py','verify-video-shaders.py'):
        fixed(src,PORT_DIR+name,TESTS[name])
    label='media-ports-real-sdr-gl'
    log=work/'logs'/(label+'.log')
    try:
        producer['run_step'](label,[sys.executable,str(src/PORT_DIR/'prepare-runner-egl.py'),
            str(src/PORT_DIR/'verify-video-shaders.py'),aar,history],
            work,env,work/'logs',deadline,600)
    finally:
        if log.is_file():
            require(log.stat().st_size<=4*1024*1024,'Mesa log exceeds provenance budget')
            lines=log.read_text(encoding='utf-8',errors='replace').splitlines()
            # run_step only forwards a bounded tail; retain every genuine
            # package/version/digest and backend label in the job log.
            records=[line for line in lines if line.startswith((
                'SDR_EGL_SYSTEM_PACKAGE_FILE ', 'SDR_EGL_PROVISION_OFFICIAL_UBUNTU ',
                'SDR_EGL_USE_EXISTING_TRUSTED_RUNNER_PACKAGES','PASS_SDR_EGL_',
                'SDR_GL_ACTUAL_BACKEND ','PASS_SDR_ACTUAL_MESA_GLES_PIXEL_CASES ',
                'PASS_VIDEO_EFFECTS_ACTUAL_AAR_GLSL_BYTE_PARITY '))]
            require(len(records)<=100,'Mesa provenance record budget')
            for line in records:
                print('SDR_ACTUAL_LOG_REPLAY',line,flush=True)
    require(log.is_file() and lines.count(
        'PASS_SDR_ACTUAL_MESA_GLES_PIXEL_CASES 12 TWO_REUSED_PROGRAMS_NO_ANDROID_DEVICE')==1
        and sum(line.startswith('PASS_SDR_EGL_ACTUAL_LOADED_PACKAGE_PROVENANCE ') for line in lines)==1,
        'actual Mesa pixel or loaded-package provenance missing')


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
    original, previous, stable = iso_sources(root)
    # A/A': prove a real no-source-change clean rebuild against the same
    # preceding PCM/full-source inputs, not a Gradle UP-TO-DATE observation.
    untouched={name:digest(path) for name,path in aars.items() if name!='lib-exoplayer'}
    rebuild_control(root,work,aars,env,deadline,producer,
                    'media-ports-iso-unchanged-control',('lib-exoplayer',))
    unchanged=archive(aars['lib-exoplayer'])
    report_class_delta('unchanged-source','lib-exoplayer',before['lib-exoplayer'],unchanged)
    delta(before['lib-exoplayer'][1],unchanged[1],set(),set())
    require(all(digest(aars[name])==value for name,value in untouched.items()),
            'unrelated AAR changed in unchanged-source control')
    require(fixed(root,ISO_SOURCE,ISO_BEFORE)==original.encode(),'unchanged source drift')
    print('PASS_ISO_UNCHANGED_SOURCE_REBUILD_ALL_CLASS_AND_PAYLOAD_BYTES',flush=True)
    # B: replay the exact previous source projection with the same IsoUri
    # and real SDR sources, to establish (or disprove) the historical cause.
    install_iso(root,src,previous,ISO_PREVIOUS_AFTER)
    historical(src,root,work,media)
    rebuild_control(root,work,aars,env,deadline,producer,
                    'media-ports-iso-previous-layout-control',tuple(MODULES))
    previous_aar=archive(aars['lib-exoplayer'])
    independent_failures=[]
    # The previous-layout attribution is independently mandatory. Even if
    # the hypothesis is disproven, still try the line-stable strict delta
    # and other actual tests; do not treat an unexplained historical change
    # as an accepted exception.
    try:
        diagnose_previous_iso(unchanged,previous_aar,delta)
    except Exception:
        traceback.print_exc()
        independent_failures.append('PREVIOUS_LAYOUT_ATTRIBUTION')
        print('MEDIA_PORTS_INDEPENDENT_GATE_FAILED PREVIOUS_LAYOUT_ATTRIBUTION',flush=True)
    # The datasource and effect AARs have no dependency on this exoplayer
    # class delta. Validate them now rather than lose their real independent
    # evidence if a subsequent exoplayer control fails.
    effect_dir = 'androidx/media3/effect/'
    added_video = set(archive(aars['lib-effect'])[1][0]) - set(before['lib-effect'][1][0])
    required_video = {effect_dir + n + '.class' for n, *_ in VIDEO} | {
        effect_dir + 'ColorToneAdjustEffect$Parameters.class', effect_dir + 'VideoAdjustment$Builder.class'}
    optional_video = {effect_dir + 'VideoAdjustment$1.class'}
    added_iso = {'androidx/media3/datasource/IsoUri.class'}
    require(required_video <= added_video <= required_video | optional_video,
            'unexpected video class delta')
    for name, added in (('lib-datasource',added_iso),('lib-effect',added_video)):
        current=archive(aars[name])
        report_class_delta('independent-source',name,before[name],current)
        delta(before[name][1],current[1],added,set())
    independent_shas={name:digest(aars[name]) for name in ('lib-datasource','lib-effect','lib-common')}
    for label, action in (
        ('ACTUAL_ISO_FRAGMENT_JVM',lambda:verify_iso_fragment(src,work,aars,env,deadline,producer)),
        ('ACTUAL_SDR_GLSL',lambda:run_sdr(src,work,aars['lib-effect'],
            work/'video-effects-historical',env,deadline,producer)),
    ):
        try:
            action()
        except Exception:
            traceback.print_exc()
            independent_failures.append(label)
            print('MEDIA_PORTS_INDEPENDENT_GATE_FAILED',label,flush=True)
        else:
            print('MEDIA_PORTS_INDEPENDENT_GATE_PASS',label,flush=True)
    require(all(digest(aars[name])==value for name,value in independent_shas.items()),
            'independent AAR changed during verification')
    # C: only the ISO producer layout changes; datasource/effect inputs stay
    # byte-identical to B. No normalization/expanded whitelist in final delta.
    require(fixed(root,ISO_SOURCE,ISO_PREVIOUS_AFTER)==previous.encode(),'previous ISO source drift')
    stable_inputs={name:digest(path) for name,path in aars.items() if name!='lib-exoplayer'}
    (root/ISO_SOURCE).write_bytes(stable.encode())
    require(fixed(root,ISO_SOURCE,ISO_AFTER)==stable.encode(),'stable ISO write drift')
    rebuild_control(root,work,aars,env,deadline,producer,
                    'media-ports-iso-line-stable-real-assemble',('lib-exoplayer',))
    require(all(digest(aars[name])==value for name,value in stable_inputs.items()),
            'non-exoplayer AAR changed during line-stable control')
    after = {name: archive(aars[name]) for name in MODULES}
    for name in MODULES:
        report_class_delta('final-line-stable',name,before[name],after[name])
    replace_iso = {ISO_CLASS + '.class'}
    delta(before['lib-effect'][1], after['lib-effect'][1], added_video, set())
    delta(before['lib-datasource'][1], after['lib-datasource'][1], added_iso, set())
    delta(before['lib-exoplayer'][1], after['lib-exoplayer'][1], set(), replace_iso)
    require(all(after['lib-exoplayer'][1][0].get(name)==before['lib-exoplayer'][1][0].get(name)
                and name in before['lib-exoplayer'][1][0] for name in ISO_NESTED),
            'line-stable nested class bytes drift')
    print('PASS_ISO_LINE_STABLE_NESTED_CLASS_BYTES_EXACT',len(ISO_NESTED),flush=True)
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
    return {'shas':all_shas,'added':len(added),'replaced':len(replace_iso),
            'independent_failures':independent_failures}


def verify_full(src, root, work, aars, env, deadline, producer, state):
    require(state and state['shas']=={name:digest(path) for name,path in aars.items()},
            'ISO/SDR reproduced AARs absent or changed before validation')
    failures = list(state['independent_failures'])
    host_ready = False
    try:
        compile_host_video(src, root, work, aars, env, deadline, producer)
        host_ready = True
    except Exception:
        traceback.print_exc()
        failures.append('TV_VIDEO_ACTUAL_COMPILE')
        print('MEDIA_PORTS_INDEPENDENT_GATE_FAILED TV_VIDEO_ACTUAL_COMPILE', flush=True)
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
