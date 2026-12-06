#!/usr/bin/env python3
"""Full-scope, runner-local continuation of the real 5.9 media build.

Never evaluate the product signing blocks, read a key, publish, upload, install,
or represent an unsigned validation APK as a production/upgrade candidate.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import time
import traceback
import tempfile
import warnings
import concurrent.futures
from io import BytesIO
from zipfile import ZipFile

HOST_JAVAC_POLICY = 'b0de3043c1b4235c6a8a9e8fdb70f18279b8fd28'
UNSIGNED_TASK_GUARD = 'b5ef31ea2c2df03ea703973935f2cfa166e811b7'
HOST_ELF_AUDIT = '665067589efdc51638f9bbb1eae624ada40f1a12'
HOST_NATIVE_INPUTS = '24c87d7c8b85873a046676c043f7b7def5e0e1c7'
HOST_AVIF_REBUILD = 'aae87d2b44118ddad49222686e1f7f067198bee9'
HOST_NATIVE_GRADLE = 'b1b8963a9b5a8e9f6b0a53573f30f27fcea0a309'
EXTRA_PLAN = 'fd8ee5881e666523a4d310e8d681a99d1c03f804'
AUDIO_ADOPTION = 'c822938157278258e33a7e84fde16676d9083d5b'
AUDIO_EFFECTS = 'e901bdc95295c353831af73c9d9b29f63dd5f323'
MEDIA_PORTS = '5e0d04dd67a292d7fed2d5286412a2ca5d156c2c'
EQUALIZER = 'f8e80bc60293a3cb66c3a33b35753e4ff20b920e'
ISO_SUBTITLE = '9b4e57c25b0113fb2c402146067d5f74b75f9e6a'
LIBASS_FONT = '046c9c3ede0908113c7d201580b2851cd769c286'
LIBASS_POSITION = '3d36848838166a888c6202cd88a9dc89a9fec599'
LIBASS_SESSION = '9cb0b09d32101abd62c53249a1f77a8caaff5033'
HOST_UI = 'a8d983c111144773083251387306b303bf6b49e6'
HOST_TRACK = '565a0b33abb180cf4cbfb3179d4f9c56ddcd7756'
HOST_VIDEO = 'ab2db647f289a02f4285342192b2407811cea709'
HOST_VOD = '4f600809f945895a1bc66568b3b4cc9a82a8d199'
ANDROID_LIBASS = '2c6e81c0b308185a6caed2afa1658f6b8786f2ef'
ANDROID_HDMV = '2b466c6d546c3b2a71e62ff101a7b3ce4fd5a752'
MPV_CONFIG = '66419bf4252d0b3ffaf95df24899ba909f623f43'
MPV_DECODER = '756f2030ba0441b80446eaa1e9eb2793d840f50e'
MPV_OFFSET = '5ff6db85504b4ee33d63e6d014c31a59f670f37f'
MPV_OWNER = 'c8a036ff5337d9e781cca3dff8327e52b7ed276d'
MPV_GPU_OUTPUT = 'b2a8fa4389d2fbd7f120084c1b022f1a1edb0056'
MPV_SURFACE_TARGET = 'eeb84551738b3822d55cc8844b9d339464d3747d'
MPV_SURFACE_ATTACHMENT = '25d475c92a41e4c71dbc5a3e51a2e990a65363fa'
MPV_OWNED_FRAME = '359797ad39f423d6d2cc2869a87aaa9c849c6c4c'
MPV_OWNED_GEOMETRY = 'da8795e518c9c36dbbc9bc7670d67518f984926e'
MPV_DISC_STREAM = '06c887a3635fa4decdec6827dd4315f59c6c7c81'
MPV_DYNAMIC = '6c865207b1aae9b9371c0c8a3c9e959ea8f315f8'
MPV_SUBTITLE_LAYOUT = '13087e2e366834c151fe0df80fff69bd43c323c8'
MPV_SUBTITLE_SESSION = 'e4d553e6faa816b90eb144b9f0f1210e6d1b21d2'
MPV_LOG_MODE = '88786de9f855d9e13ccea453b0f73fbab05f49f0'
MPV_DEFERRED_SEEK = '6dd7ee8fc23256fff17d4374e3e01d56215102de'
MPV_DISC_MENU_STATE = '11e8bd91f00aa7fa5a4cc614c0ec3dc752c64584'
SUBTITLE_CONTENT = '14df03fe96a9e284cb21d3005c4ecdee3b80db42'
SUBTITLE_TRANSCRIPT = '527500bb140742cc1570eac593b426ed7daf65b1'
CONTENT_TYPE = 'f19181ba7967fb42f6a069d91da51c537d8d327c'
EMBEDDED_TRANSCRIPT = '6d44c8d3c7cf5035d901db118f10e3d8d9c5f92c'
LIBASS_ROUTE = 'd7db4243c57c7a319755707ce659ae38e688c762'
SUBTITLE_PRESENTATION = 'cd3b45ad6d46e3fe38abef4b4af739a299d3596a'
ORDINARY_CUE = 'bda2022751260ff771a2508f64514dd4efc90f78'
LIBASS_VIEW = 'c296106acf772f888367da973ec488626d5632a9'
BACKEND_IMAGE = '1d744e11517645708fc9a8f5f1b98296a4f0e9ea'
ISO_DISC_PREPARATION = '98c8bc946885429b3efd507685e3e55bae99b306'
EXO_DECODER = '295e1f1236683dbfcc86ea88bc1c279b20e1164e'
BASE_PLAN = '81a7f4e07dfae4d373e865c1dcf7d20d51d76385'
MEDIA_REF = '3c2cbe8ac742c2fe15eff52f03eeb3b1b648848d'
MEDIA_TREE = 'b7a4d78a2168bd5065034d37a242b7e51785ea4e'
EXTRA = ('session', 'ui', 'exoplayer_rtsp', 'effect', 'exoplayer_hls',
         'exoplayer_dash', 'exoplayer_smoothstreaming')
ABIS = ('arm64-v8a', 'armeabi-v7a')
ABI_FLAVORS = dict(arm64=ABIS[0], arm32=ABIS[1])
FIXED_RUNTIME = {
    'runtime/build.gradle': 'ec26527b2e102c84fe26a4db40913d2c99d90491',
    'runtime/src/main/AndroidManifest.xml': 'c997a6174e206b1b168056163beb34e20e8a7c33',
    'runtime/proguard-rules.pro': '2ae9f711cfa0307e84660ecb9720a3dd7ca2037b',
    'app/src/main/res/drawable/ic_module_mpv.xml': '0699566c909440624e3fdec3877fcf2069ed9c8c',
}
APP_PORT = '2b23d58023175cddb475758fa75d2f3adaaa0a8c'
SETTINGS_PORT = '5b2c701a7d96c4651ea6d5b6f755d71af291e555'
APP_LIBS = {
    'hook-release.aar': '179856a41a3e03ce569f00a66b8a82ca1071830c',
    'tvbus-release.aar': '2fda22082087a1702436717c72efe05b65efe5ca',
}


def require(ok, why):
    if not ok:
        raise RuntimeError('full candidate: ' + why)


def blob(data):
    return hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def fixed(src, path, sha):
    file = src / path
    require(file.is_file() and file.resolve() == file and blob(file.read_bytes()) == sha,
            'FIXED_INPUT_DRIFT ' + path)
    return file


def extra_plan(src):
    base = json.loads(fixed(src, 'migration/native-media-source.json', BASE_PLAN).read_bytes())
    plan = json.loads(fixed(src, 'migration/full-media-source.json', EXTRA_PLAN).read_bytes())
    rows = plan['files']
    names = tuple(row['dir'] for row in plan['modules'])
    require(plan['schema'] == 1 and plan['repository'] == 'FongMi/media' and
            plan['commit'] == MEDIA_REF and plan['tree'] == MEDIA_TREE and
            plan['base_manifest_blob'] == BASE_PLAN and plan['license_blob'] == base['license_blob']
            and names == EXTRA and len(rows) == plan['source_count'] == 701
            and sum(row['bytes'] for row in rows) == plan['source_bytes'] == 6133206
            and len({row['path'] for row in rows}) == len(rows)
            and not {row['path'] for row in rows}.intersection(row['path'] for row in base['files']),
            'PUBLIC_MEDIA_PLAN_IDENTITY')
    for row in rows:
        path = row['path']
        parts = path.split('/')
        require(parts[0] == 'libraries' and parts[1] in EXTRA and
                ((len(parts) >= 4 and parts[2:4] == ['src', 'main']) or
                 (len(parts) == 3 and parts[2] in ('build.gradle.kts', 'README.md',
                                                  'lint-baseline.xml', 'proguard-rules.txt'))) and
                all(p not in ('', '.', '..', '.git') for p in parts) and '\\' not in path and
                not re.search(r'\.(?:so|aar|apk|jar|a|dll|zip|dex|exe)$', path, re.I) and
                re.fullmatch(r'[0-9a-f]{40}', row['blob']) and
                row['mode'] in ('100644', '100755') and 0 <= row['bytes'] < 2 * 1024 * 1024,
                'PUBLIC_MEDIA_PATH_DRIFT')
    require(all(row['name'] == 'lib-' + row['dir'].replace('_', '-') for row in plan['modules']),
            'PUBLIC_MEDIA_MODULE_DRIFT')
    return base, plan


def extend_media(src, root, work, aars, seen, env, deadline, media, producer):
    base, plan = extra_plan(src)
    require(blob((root / 'LICENSE').read_bytes()) == plan['license_blob'],
            'PUBLIC_MEDIA_LICENSE_DRIFT')
    rows = plan['files']
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        for i in range(0, len(rows), 8):
            require(time.monotonic() < deadline, 'PUBLIC_MEDIA_SOURCE_DEADLINE')
            list(pool.map(lambda row: media['retrieve'](root, row), rows[i:i+8]))
    for row in rows:
        file = root / row['path']
        require(file.is_file() and not file.is_symlink() and
                file.stat().st_size == row['bytes'] and blob(file.read_bytes()) == row['blob'],
                'PUBLIC_MEDIA_BLOB_DRIFT ' + row['path'])
    settings = root / 'settings.gradle.kts'
    data = settings.read_text(encoding='utf-8')
    old = ', '.join('"' + m['name'] + '"' for m in base['modules'])
    new = ', '.join('"' + m['name'] + '"' for m in base['modules'] + plan['modules'])
    anchor = '  if (gradleName in setOf(' + old + ') && (moduleInfo.includeInCompositeBuild || gradle.parent == null)) {'
    require(data.count(anchor) == 1, 'PUBLIC_MEDIA_SETTINGS_DRIFT')
    settings.write_text(data.replace(anchor, anchor.replace(old, new), 1), encoding='utf-8')
    for row in plan['modules']:
        path = root / 'libraries' / row['dir'] / 'build.gradle.kts'
        text = path.read_text(encoding='utf-8')
        lines = []
        for line in text.splitlines(keepends=True):
            if re.match(r'\s*(?:testImplementation|androidTestImplementation|androidTestRuntimeOnly)\(', line):
                require(line.strip().endswith(')'), 'PUBLIC_MEDIA_MULTILINE_TEST_DEPENDENCY')
            else:
                lines.append(line)
        path.write_text(''.join(lines), encoding='utf-8')
    before = {name: digest(aar) for name, aar in aars.items()}
    print('PASS_FULL_PUBLIC_MEDIA_SOURCE', len(rows), plan['source_bytes'], flush=True)
    command = ['bash', 'gradlew', '--no-daemon', '--no-configuration-cache', '--console=plain',
               '--max-workers=2', '-Dorg.gradle.java.home=' + env['JAVA_HOME'],
               '-Dorg.gradle.jvmargs=-Xmx4g -XX:MaxMetaspaceSize=768m']
    if env.get('FINGMI_GRADLE_OFFLINE') == '1':
        command.append('--offline')
    producer['run_step']('full-public-media-gradle',
                         command + [':' + row['name'] + ':assembleRelease' for row in plan['modules']],
                         root, env, work / 'logs', deadline, 900)
    added = {}
    for row in plan['modules']:
        name = row['name']
        outputs = [p for p in (root / 'libraries' / row['dir']).rglob(name + '-release.aar')
                   if 'outputs' in p.parts]
        require(len(outputs) == 1, 'PUBLIC_MEDIA_AAR_ABSENT ' + name)
        aar = outputs[0]
        with ZipFile(aar) as z:
            names = z.namelist()
            require(len(names) == len(set(names)) and z.testzip() is None and
                    [n for n in names if n.endswith('.jar')] == ['classes.jar'] and
                    not any(n.endswith(('.so', '.apk', '.aar', '.a', '.dll')) for n in names),
                    'PUBLIC_MEDIA_AAR_PAYLOAD_DRIFT ' + name)
            with ZipFile(BytesIO(z.read('classes.jar'))) as jar:
                entries = jar.namelist()
                classes = {n for n in entries if n.endswith('.class')}
                require(len(entries) == len(set(entries)) and jar.testzip() is None and
                        row['required_class'] in classes and not seen.intersection(classes),
                        'PUBLIC_MEDIA_CLASS_DRIFT ' + name)
                seen.update(classes)
            if row['dir'] == 'ui':
                require('R.txt' in names and z.getinfo('R.txt').file_size > 0 and
                        any(n.startswith('res/') and not n.endswith('/') for n in names),
                        'PUBLIC_MEDIA_UI_RESOURCES_ABSENT')
            if row['dir'] == 'session':
                require(any(n.endswith('/IMediaSession.class') for n in classes),
                        'PUBLIC_MEDIA_SESSION_AIDL_ABSENT')
        added[name] = aar
        print('FULL_PUBLIC_MEDIA_AAR', name, aar.stat().st_size, digest(aar), flush=True)
    require(all(digest(aars[name]) == sha for name, sha in before.items()),
            'BASE_MEDIA_AAR_CHANGED_BY_EXTENSION')
    aars.update(added)
    print('PASS_FULL_PUBLIC_MEDIA_AAR_EXTENSION', len(added), len(aars), flush=True)


def gradle_base(src, root, host, env, *, host_consumer_rules=False):
    root.mkdir()
    for path in ('gradlew', 'gradle/wrapper/gradle-wrapper.jar',
                 'gradle/wrapper/gradle-wrapper.properties', 'gradle/libs.versions.toml'):
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(host / path, target)
    # Only verified upstream buildSrc files, never its generated caches.
    for path in sorted((src / 'buildSrc').rglob('*')):
        if path.is_file():
            require(path.resolve() == path, 'BUILDSRC_SYMLINK')
            target = root / path.relative_to(src)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
    props = ('android.builder.sdkDownload=false\n'
             'org.gradle.java.installations.auto-download=false\n'
             'org.gradle.java.installations.auto-detect=false\n'
             'org.gradle.java.installations.paths=' + env['JAVA_HOME'] + '\n')
    (root / 'gradle.properties').write_text(props, encoding='utf-8')
    (root / 'local.properties').write_text('sdk.dir=' + env['ANDROID_HOME'] + '\n', encoding='utf-8')
    # Exact fixed policy, enabled only for the owned full host assembly graph.
    # Never evaluate product signing/export/publish or relax the MPV policy.
    policy = fixed(src, 'migration/no-signing.init.gradle', UNSIGNED_TASK_GUARD)
    prefix = 'def allowHostConsumerRules = ' + ('true' if host_consumer_rules else 'false') + '\n'
    (root / 'no-signing.init.gradle').write_text(
        prefix + policy.read_text(encoding='utf-8'), encoding='utf-8')


def gradle_command(root, env):
    cmd = ['bash', 'gradlew', '--no-daemon', '--no-configuration-cache', '--console=plain',
           '--max-workers=2', '-I', str(root / 'no-signing.init.gradle'),
           '-Dorg.gradle.java.home=' + env['JAVA_HOME'],
           '-Dorg.gradle.jvmargs=-Xmx3g -XX:MaxMetaspaceSize=768m -Dfile.encoding=UTF-8 --add-exports jdk.compiler/com.sun.tools.javac.code=ALL-UNNAMED']
    if env.get('FINGMI_GRADLE_OFFLINE') == '1':
        cmd.append('--offline')
    return cmd


def unsigned_archive(apk, z):
    names = z.namelist()
    require(len(names) == len(set(names)) and z.testzip() is None, 'APK_ZIP_INTEGRITY')
    require(not any(re.match(r'^META-INF/(?:[^/]+\.(?:SF|RSA|DSA|EC)|SIG-[^/]+)$', name, re.I)
                    for name in names), 'APK_V1_SIGNATURE_PRESENT')
    # Signing blocks precede the ZIP central directory. A successful signed
    # artifact is explicitly forbidden, not relabeled as an unsigned probe.
    require(z.start_dir >= 16, 'APK_CENTRAL_DIRECTORY')
    with apk.open('rb') as stream:
        stream.seek(z.start_dir - 16)
        require(stream.read(16) != b'APK Sig Block 42', 'APK_SIGNING_BLOCK_PRESENT')
    return names


def selftest_unsigned_archive():
    # ZIP controls only; never create a cryptographic signature or a key.
    with tempfile.TemporaryDirectory(prefix='fingmi-unsigned-guard-') as tmp:
        root = Path(tmp)
        good = root / 'unsigned.zip'
        with ZipFile(good, 'w') as z:
            z.writestr('AndroidManifest.xml', b'fixture')
        with ZipFile(good) as z:
            unsigned_archive(good, z)
            start = z.start_dir
        v1 = root / 'v1-marker.zip'
        with ZipFile(v1, 'w') as z:
            z.writestr('AndroidManifest.xml', b'fixture')
            z.writestr('META-INF/TEST.SF', b'fixture marker, not a signature')
        dup = root / 'duplicate.zip'
        with warnings.catch_warnings():
            warnings.simplefilter('ignore', UserWarning)
            with ZipFile(dup, 'w') as z:
                z.writestr('AndroidManifest.xml', b'a')
                z.writestr('AndroidManifest.xml', b'b')
        block = root / 'block-marker.zip'
        raw = bytearray(good.read_bytes())
        raw[start:start] = b'APK Sig Block 42'
        eocd = raw.rfind(b'PK\x05\x06')
        raw[eocd+16:eocd+20] = (start + 16).to_bytes(4, 'little')
        block.write_bytes(raw)
        for path, reason in ((v1, 'APK_V1_SIGNATURE_PRESENT'), (dup, 'APK_ZIP_INTEGRITY'),
                             (block, 'APK_SIGNING_BLOCK_PRESENT')):
            try:
                with ZipFile(path) as z:
                    unsigned_archive(path, z)
            except RuntimeError as exc:
                require(str(exc) == 'full candidate: ' + reason, 'UNSIGNED_GUARD_WRONG_REJECTION')
            else:
                raise RuntimeError('full candidate: UNSIGNED_GUARD_MUTANT_ACCEPTED')
    print('PASS_FULL_UNSIGNED_ARCHIVE_SELFTEST 4', flush=True)


def apk_tools(env):
    sdk = Path(env['ANDROID_HOME']).resolve()
    tools = sdk / 'build-tools/37.0.0'
    require(re.search(r'(?m)^Pkg\.Revision\s*=\s*37\.0\.0\s*$',
                      (tools / 'source.properties').read_text()), 'APK_BUILD_TOOLS_DRIFT')
    paths = tuple(tools / name for name in ('aapt2', 'zipalign', 'apksigner'))
    require(all(p.is_file() and os.access(p, os.X_OK) for p in paths), 'APK_TOOLS_ABSENT')
    return paths


def apk_common(apk, package, abi, env, producer, version_code='590', version_name='5.9.0', *, deadline):
    producer['budget_timeout'](deadline, 120, 'apk-verification')
    aapt, zipalign, signer = apk_tools(env)
    out = producer['output']
    with ZipFile(apk) as z:
        names = unsigned_archive(apk, z)
        native = [n for n in names if n.lower().endswith('.so')]
        require(native and all(n.startswith('lib/' + abi + '/') and len(n.split('/')) == 3 for n in native),
                'APK_ABI_INVENTORY ' + apk.name + '/' + abi + ' ' + repr(native))
        require(not any(re.search(r'arcdav3a|avs3a', n, re.I) for n in native), 'APK_UNAUTHORIZED_AV3A')
        require(all(z.getinfo(n).compress_type == 0 for n in native), 'APK_COMPRESSED_NATIVE')
    badging = out([aapt, 'dump', 'badging', apk], apk.parent, env, deadline=deadline)
    head = re.search(r"(?m)^package: name='([^']+)' versionCode='([^']+)' versionName='([^']*)'", badging)
    require(head and head.groups() == (package, version_code, version_name), 'APK_PACKAGE_IDENTITY')
    require(re.search(r"(?m)^native-code:\s+'" + re.escape(abi) + r"'\s*$", badging),
            'APK_BADGING_ABI ' + abi)
    require(not re.search(r'(?m)^application-debuggable\s*$', badging), 'APK_DEBUGGABLE ' + apk.name)
    out([zipalign, '-c', '-P', '16', '-v', '4', apk], apk.parent, env, deadline=deadline)
    check = subprocess.run([str(signer), 'verify', str(apk)], cwd=apk.parent, env=env,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           timeout=producer['budget_timeout'](deadline, 60, 'apk-verification'))
    producer['budget_timeout'](deadline, 60, 'apk-verification', completed=True)
    require(check.returncode == 1, 'APK_UNSIGNED_VERIFIER_STATUS ' + str(check.returncode))
    return native


def verify_packaged_media_bytes(lib, abi, aars, expected, env, producer, retained, *, deadline):
    producer['budget_timeout'](deadline, 120, 'apk-verification')
    name = lib.name
    module = ('exoplayer' if name in ('libmedia3ass.so', 'libfingmi_disc.so') else
              'mpvplayer' if name == 'libc++_shared.so' else 'decoder_ffmpeg')
    if name == 'libgojni.so':
        wanted = {'arm64-v8a': '40b08a399871973ba6ad5898ca7097961337d7aeddb4b3378b153a66679eeece',
                  'armeabi-v7a': '6f01f219fe4087790cd8e647394de9dbefc61e0d750d927924b93f120b06fb7e'}[abi]
        source = retained
    else:
        wanted = expected[(module, abi, name)]
        source = aars[{'mpvplayer': 'lib-mpvplayer', 'decoder_ffmpeg': 'lib-decoder-ffmpeg',
                       'exoplayer': 'lib-exoplayer'}[module]]
    if digest(lib) == wanted:
        return
    require(name != 'libc++_shared.so', 'HOST_APK_CXX_BYTES')
    ndk = Path(env['ANDROID_HOME']).resolve() / 'ndk/28.2.13676358'
    require(re.search(r'(?m)^Pkg\.Revision\s*=\s*28\.2\.13676358\s*$',
                      (ndk / 'source.properties').read_text()), 'HOST_APK_STRIP_TOOLCHAIN_DRIFT')
    strip = ndk / 'toolchains/llvm/prebuilt/linux-x86_64/bin/llvm-strip'
    require(strip.is_file() and os.access(strip, os.X_OK), 'HOST_APK_STRIP_TOOL_ABSENT')
    original = lib.parent / ('original-' + name)
    stripped = lib.parent / ('stripped-' + name)
    with ZipFile(source) as z:
        original.write_bytes(z.read('jni/' + abi + '/' + name))
    require(digest(original) == wanted, 'HOST_APK_SOURCE_BYTES_DRIFT')
    producer['output']([strip, '--strip-unneeded', '-o', stripped, original], lib.parent, env, 90, deadline=deadline)
    require(digest(stripped) == digest(lib), 'HOST_APK_NATIVE_BYTE_DRIFT ' + name)
    print('PASS_HOST_APK_EXACT_STRIP_REPLAY', abi, name, wanted, digest(lib), flush=True)


def build_mpv_apks(src, work, host, expected, env, deadline, producer, readelf):
    for path, sha in FIXED_RUNTIME.items():
        fixed(src, path, sha)
    root = work / 'mpv-unsigned-apk-validation'
    gradle_base(src, root, host, env)
    (root / 'settings.gradle').write_text("""
pluginManagement { repositories { google(); mavenCentral(); gradlePluginPortal() } }
dependencyResolutionManagement {
    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)
    repositories { google(); mavenCentral() }
}
rootProject.name = 'mpv-unsigned-validation'
""", encoding='utf-8')
    # A separate no-code Android application model using the exact upstream
    # runtime manifest, icon, rules, ABI packaging and same-run prepared
    # payload. Product runtime/build.gradle remains read-only and is never
    # evaluated, and no signing config or credential is supplied.
    (root / 'build.gradle').write_text("""
plugins { alias libs.plugins.android.application }
android {
    namespace = 'com.fongmi.runtime.mpv'
    enableKotlin = false
    compileSdk libs.versions.compileSdk.get().toInteger()
    buildToolsVersion = libs.versions.buildTools.get()
    defaultConfig {
        applicationId 'com.fongmi.runtime.mpv'
        minSdk libs.versions.minSdk.get().toInteger()
        targetSdk libs.versions.targetSdk.get().toInteger()
        versionCode 590
        versionName '5.9.0'
        manifestPlaceholders = [runtimeLabel: 'mpv', runtimeIcon: 'ic_module_mpv', runtimeHasCode: false]
    }
    flavorDimensions = ['abi']
    productFlavors {
        arm64 { dimension 'abi'; ndk { abiFilters 'arm64-v8a' } }
        arm32 { dimension 'abi'; ndk { abiFilters 'armeabi-v7a' } }
    }
    buildFeatures { buildConfig = false }
    buildTypes {
        release {
            debuggable = false
            minifyEnabled = true
            shrinkResources = true
            proguardFiles getDefaultProguardFile('proguard-android-optimize.txt'), 'proguard-rules.pro'
        }
    }
    packaging.jniLibs {
        useLegacyPackaging = false
        keepDebugSymbols.add('**/*.so')
        excludes.add('**/libc++_shared.so')
    }
    androidResources { noCompress += ['imy', 'zip'] }
}
androidComponents.beforeVariants(androidComponents.selector().withBuildType('debug')) { builder -> builder.enable = false }
""", encoding='utf-8')
    for source, dest in (
        ('runtime/src/main/AndroidManifest.xml', 'src/main/AndroidManifest.xml'),
        ('runtime/proguard-rules.pro', 'proguard-rules.pro'),
        ('app/src/main/res/drawable/ic_module_mpv.xml', 'src/main/res/drawable/ic_module_mpv.xml'),
    ):
        target = root / dest
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src / source, target)
    for flavor, abi in ABI_FLAVORS.items():
        payload = host / 'build/payload' / abi
        shutil.copytree(payload / 'lib', root / 'src' / flavor / 'jniLibs')
        shutil.copytree(payload / 'assets', root / 'src' / flavor / 'assets')
    # Keep a small audit allowance for the two independently checked MPV APKs.
    assembly_deadline = deadline - 15
    print('MPV_APK_ASSEMBLY_BUDGET_SECONDS', max(0, int(assembly_deadline - time.monotonic())),
          'AUDIT_RESERVE', 15, flush=True)
    producer['run_step']('full-mpv-unsigned-apks',
                         gradle_command(root, env) + ['assembleArm64Release', 'assembleArm32Release'],
                         root, env, work / 'logs', assembly_deadline, 420)
    apks = sorted((root / 'build/outputs/apk').rglob('*.apk'))
    require(len(apks) == 2, 'MPV_UNSIGNED_APK_COUNT')
    for flavor, abi in ABI_FLAVORS.items():
        matches = [p for p in apks if flavor in p.relative_to(root / 'build/outputs/apk').parts]
        require(len(matches) == 1, 'MPV_UNSIGNED_APK_FLAVOR ' + flavor)
        apk = matches[0]
        native = apk_common(apk, 'com.fongmi.runtime.mpv', abi, env, producer, deadline=deadline)
        expected_names = {'lib/' + abi + '/libmpv.so', 'lib/' + abi + '/libplayer.so'}
        require(set(native) == expected_names, 'MPV_APK_RUNTIME_DUPLICATE_OR_MISSING')
        with ZipFile(apk) as z:
            require(not any(re.fullmatch(r'classes\d*\.dex', n) for n in z.namelist()) and
                    z.read('assets/runtime.json') == (host / 'build/payload' / abi / 'assets/runtime.json').read_bytes(),
                    'MPV_APK_METADATA_OR_CODE_DRIFT')
            inspect = root / ('inspect-' + abi)
            inspect.mkdir()
            for name in sorted(native):
                lib = inspect / name.rsplit('/', 1)[-1]
                lib.write_bytes(z.read(name))
                require(digest(lib) == expected[('mpvplayer', abi, lib.name)], 'MPV_APK_NATIVE_BYTE_DRIFT')
                producer['verify_elf'](lib, abi, env, readelf, True, deadline=deadline)
        apk_sha = digest(apk)
        producer['budget_timeout'](deadline, 120, 'apk-verification', completed=True)
        print('PASS_UNSIGNED_MPV_RUNTIME_VALIDATION_APK', abi, apk.stat().st_size, apk_sha,
              'NO_SIGNER_NO_INSTALL_NO_DISTRIBUTION', flush=True)
    producer['budget_timeout'](deadline, 120, 'apk-verification', completed=True)
    print('PASS_DUAL_ABI_UNSIGNED_MPV_RUNTIME_VALIDATION_APK', flush=True)


def host_projection(src):
    # Select only the exact non-signing parts of the reviewed product build
    # file for a new, isolated compilation project. Do not edit its signing
    # block, configure it, or provide placeholder passwords/keystores.
    source = fixed(src, 'app/build.gradle', APP_PORT).read_text(encoding='utf-8')
    head = source.index('def localProps =')
    android = source.index('android {\n')
    before_sign = source.index('    signingConfigs {\n')
    after_sign = source.index('    configurations.configureEach {\n')
    require(0 < head < android < before_sign < after_sign, 'APP_MODEL_ANCHORS')
    result = (source[:head] + source[android:before_sign] + """
    buildTypes {
        release {
            debuggable = false
            minifyEnabled = true
            shrinkResources = true
            proguardFiles getDefaultProguardFile('proguard-android-optimize.txt'), 'proguard-rules.pro'
        }
    }

""" + source[after_sign:] + """
androidComponents.beforeVariants(androidComponents.selector().withBuildType('debug')) { builder -> builder.enable = false }
""")
    require('signingConfig' not in result and 'localProps' not in result and
            'implementation fileTree(dir: "libs", include: ["*.aar"])' in result and
            'AbiApkPackaging.configure' in result, 'APP_UNSIGNED_PROJECTION_DRIFT')
    return result


def report_host_javac(log):
    # Bound output to source-relative coordinates and compiler symbol names.
    limit = 8 * 1024 * 1024
    require(log.is_file() and not log.is_symlink(), 'host javac log absent')
    with log.open('rb') as stream:
        data = stream.read(limit + 1)
    records = {}
    current = None
    count = 0
    totals = []
    tasks = []
    for line in data[:limit].decode('utf-8', errors='replace').splitlines():
        match = re.search(r'(?:^|/)(app/src/[A-Za-z0-9_./$-]+\.java):([0-9]+): error: (.*)$', line)
        if match:
            count += 1
            path, number, message = match.groups()
            package = re.fullmatch(r'package ([A-Za-z0-9_.$]+) does not exist', message)
            category = 'missing-package' if package else (
                'missing-symbol' if message == 'cannot find symbol' else 'other-javac-error')
            current = (path, int(number), category, package.group(1) if package else '')
            records.setdefault(current, set())
        elif current:
            detail = re.fullmatch(r'\s*(symbol|location):\s+([A-Za-z0-9_.$(),<>\[\] ?&-]{1,240})\s*', line)
            if detail:
                records[current].add(detail.group(1) + ': ' + detail.group(2).strip())
        total = re.fullmatch(r'\s*([0-9]+) errors?\s*', line)
        if total:
            totals.append(int(total.group(1)))
        task = re.fullmatch(r'> Task (:app:compile(?:Leanback|Mobile)ReleaseJavaWithJavac)(?: FAILED)?', line)
        if task:
            tasks.append(task.group(1))
            current = None
    for (path, number, category, package), details in sorted(records.items())[:1000]:
        print('HOST_JAVAC_DIAGNOSTIC', json.dumps({
            'path': path, 'line': number, 'category': category,
            'package': package, 'details': sorted(details)}, ensure_ascii=True), flush=True)
    print('HOST_JAVAC_SUMMARY', json.dumps({
        'visible': count, 'unique': len(records), 'emitted': min(len(records), 1000),
        'javac_reported_counts': totals[:16], 'tasks_seen': sorted(set(tasks)),
        'bounded_or_truncated': len(data) > limit or len(records) > 1000,
        'complete_api_closure_not_inferred': True}), flush=True)


def compile_host_candidate(src, work, host, aars, retained, env, deadline, producer, native_route_ready=False, native_view_ready=False, menu_state_ready=False, iso_route_ready=False, host_javac=False, startup_api=None, qualify_native_inputs=False, readelf=None):
    require(retained is not None and retained.is_file() and not retained.is_symlink(),
            'HOST_RETAINED_XRAY_INPUT_NOT_AVAILABLE')
    root = work / 'host-unsigned-validation'
    gradle_base(src, root, host, env, host_consumer_rules=True)
    # The complete actual main/leanback/mobile sources and resources, not a
    # curated subset, and the original catvod/xray/recovery dependencies.
    for path in ('catvod', 'tv-recovery', 'libxray', 'xray'):
        shutil.copytree(src / path, root / path)
    for path in ('app/src', 'app/schemas', 'app/libs'):
        shutil.copytree(src / path, root / path)
    host_ui(src)['apply_host'](src, root, libass_position(src))
    iso_disc_preparation(src)['apply_playback_host'](src, root)
    menu_host = runpy.run_path(str(fixed(src, 'migration/disc-menu-host/project.py', 'ff2038b7c769f4aca885137e78800da5ddafd48f')))
    # Full-disc UI is unavailable in this host; keep native/library contracts.
    menu_host['contract'](env['JAVA_HOME'])
    if native_route_ready:
        libass_route(src)['apply_host'](src, root)
    if native_view_ready:
        libass_view(src)['apply_host'](src, root)
    shutil.copyfile(src / 'app/proguard-rules.pro', root / 'app/proguard-rules.pro')
    with (root / 'app/proguard-rules.pro').open('a', encoding='utf-8') as rules:
        rules.write('\n# Candidate R8 audit: exact recovery identities.\n'
                    '-keep class com.fingmi.tvrecovery.TvNetworkLifecycle { *; }\n'
                    '-keep class com.fingmi.tvrecovery.NetworkRecoveryCoordinator { *; }\n')
    if iso_route_ready:
        iso_disc_preparation(src)['apply_host_imports'](src, root)
    if menu_state_ready:
        mpv_disc_menu_state(src)['apply_script_owner_host'](src, root)
    runpy.run_path(str(fixed(src, 'migration/adopt-private-media-boundary.py', '3571d22aa02899367aac1505a92413fd4c4c2730')))['apply'](src, root, iso_route_ready, env)
    menu_rows = runpy.run_path(str(fixed(src, 'migration/private-media-menu.py', '432a0c1cafc70528e2164418547d10b4340fa711')))['apply'](src, root, menu_state_ready)
    runpy.run_path(str(fixed(src, 'migration/private-media-drm.py', '7d6870a3f7f84c19b74c5b56df68c8f191656a00')))['apply'](src, root, menu_rows, env)
    # Retire the ordinary preload request on stop and preserve only exact owned source handoff.
    exo_decoder(src)['preload_project'](src)['apply_host'](src, root)
    runpy.run_path(str(fixed(src, 'migration/xray-explicit-stop.py', '9520bae881e4bbaf606fab9d3a2810a5f1951f40')))['apply'](src, root)
    runpy.run_path(str(fixed(src, 'migration/host-output-compat.py', '41cab0a7a0400ea369a4b48d621aa9f7fdd41080')))['apply'](src, root)
    mpv_disc_menu_state(src)['startup_io_project'](src)['apply_host'](src, root)
    runpy.run_path(str(fixed(src, 'migration/foreground-recovery.py', 'f903465a336d238b5d985a60f3926bedb1a36293')))['apply'](src, root)
    require({p.name for p in (root / 'app/libs').iterdir()} == set(APP_LIBS) and
            all(blob((root / 'app/libs' / p).read_bytes()) == sha for p, sha in APP_LIBS.items()),
            'FIXED_HOST_BUNDLED_AAR_DRIFT')
    for name, aar in aars.items():
        target = root / 'app/libs' / (name + '-release.aar')
        require(not target.exists(), 'HOST_AAR_COLLISION ' + name)
        shutil.copyfile(aar, target)
        require(digest(target) == digest(aar), 'HOST_AAR_COPY_DRIFT')
    for name in ('lib-mpvplayer', 'lib-decoder-ffmpeg'):
        path = root / 'app/libs' / (name + '-release.aar')
        require(name in aars and path.is_file() and digest(path) == digest(aars[name]), 'HOST_REQUIRED_AAR_ABSENT ' + name)
        print('PASS_HOST_REQUIRED_AAR', path.name, digest(path), flush=True)
    # A real adopted MPV provider must supply the exact public startup members
    # to the shared app/libs input of both actual flavor Javac tasks. A rollback
    # may still be compiled diagnostically, but cannot claim this receipt.
    if menu_state_ready:
        helper = mpv_disc_menu_state(src)
        path = root / 'app/libs/lib-mpvplayer-release.aar'
        require(startup_api is not None and startup_api ==
                helper['startup_aar_inventory'](aars['lib-mpvplayer']) ==
                helper['startup_aar_inventory'](path), 'HOST_MPV_STARTUP_API_INPUT_DRIFT')
        print('PASS_HOST_MPV_STARTUP_API_AAR_INPUT', digest(path),
              json.dumps(startup_api, sort_keys=True), 'Leanback Mobile', flush=True)
    else:
        require(startup_api is None, 'unexpected startup API receipt on diagnostic route')
        print('HOST_MPV_STARTUP_API_NOT_VERIFIED_DIAGNOSTIC_ONLY', flush=True)
    xray_aar = root / 'libxray/libs/libXray.aar'
    require(not xray_aar.exists(), 'HOST_RETAINED_XRAY_COLLISION')
    xray_aar.parent.mkdir(exist_ok=True)
    shutil.copyfile(retained, xray_aar)
    require(digest(xray_aar) == digest(retained), 'HOST_XRAY_COPY_DRIFT')
    settings = fixed(src, 'settings.gradle', SETTINGS_PORT).read_text(encoding='utf-8')
    for name in ('chaquo', 'nodejs', 'quickjs', 'thunder'):
        anchor = "include ':" + name + "'\n"
        require(settings.count(anchor) == 1, 'HOST_ENGINE_SCOPE_DRIFT')
        settings = settings.replace(anchor, '', 1)
    (root / 'settings.gradle').write_text(settings, encoding='utf-8')
    shutil.copyfile(fixed(src, 'build.gradle', 'e75bf126cf8e166daf53b2e7605b812cb5987275'), root / 'build.gradle')
    (root / 'app/build.gradle').write_text(host_projection(src) + """
tasks.withType(org.gradle.api.tasks.compile.JavaCompile).configureEach {
    options.compilerArgs.addAll(['-Xmaxerrs', '1000'])
}
""", encoding='utf-8')
    print('FULL_HOST_UNSIGNED_INPUTS', len(aars), digest(xray_aar),
          'COMPLETE_SOURCE_NO_PRODUCT_SIGNING', flush=True)
    if qualify_native_inputs:
        require(not host_javac and readelf is not None, 'host native input qualification context')
        audit = runpy.run_path(str(fixed(src, 'migration/host-elf-audit.py', HOST_ELF_AUDIT)))
        inputs = runpy.run_path(str(fixed(src, 'migration/host-native-inputs.py', HOST_NATIVE_INPUTS)))
        rebuild = runpy.run_path(str(fixed(src, 'migration/avif-rebuild.py', HOST_AVIF_REBUILD)))
        inputs['prepare'](root, work, env, deadline, producer, gradle_command, audit, readelf,
                          fixed(src, 'migration/host-native-inputs.gradle', HOST_NATIVE_GRADLE), rebuild)
    cmd = gradle_command(root, env)
    label = 'full-host-actual-compile'
    input_shas = {name: digest(path) for name, path in aars.items()}
    retained_sha = digest(retained)
    print('HOST_ACTUAL_COMPILE_BUDGET_SECONDS', max(0, int(deadline - time.monotonic())), flush=True)
    # Fresh owned host project; insist on actual compilation, not cache or
    # UP-TO-DATE. The original two flavor tasks and --continue are retained.
    try:
        producer['run_step'](label,
            cmd + ['--no-build-cache', '--continue', ':app:compileLeanbackReleaseJavaWithJavac',
                   '--rerun', ':app:compileMobileReleaseJavaWithJavac', '--rerun'],
            root, env, work / 'logs', deadline, 600)
        policy = runpy.run_path(str(fixed(src, 'migration/host-javac-scope.py', HOST_JAVAC_POLICY)))
        policy['compile_tasks_executed']((work / 'logs' / (label + '.log')).read_text(encoding='utf-8'))
    except Exception:
        log = work / 'logs' / (label + '.log')
        if log.is_file() and not log.is_symlink():
            report_host_javac(log)
        else:
            print('HOST_ACTUAL_COMPILE_LOG_NOT_CREATED', flush=True)
        raise
    require(input_shas == {name: digest(path) for name, path in aars.items()} and
            all(digest(root / 'app/libs' / (name + '-release.aar')) == value
                for name, value in input_shas.items()) and
            digest(retained) == digest(xray_aar) == retained_sha, 'host compile input byte drift')
    print('HOST_ACTUAL_COMPILE_AAR_INPUTS', json.dumps(input_shas, sort_keys=True), flush=True)
    print('PASS_HOST_JAVAC_SCOPE_ACTUAL_COMPILE_BOTH_DEVICE_FLAVORS_NO_SIGNING' if host_javac else
          'PASS_FULL_HOST_ACTUAL_COMPILE_BOTH_DEVICE_FLAVORS_NO_SIGNING', flush=True)
    return root


def verify_unsigned_task_guard(root, work, env, deadline, producer):
    # Exercise the *same* generated init script and fixed Gradle distribution
    # against a separate, offline, no-action graph. No Android/signing inputs,
    # repository credentials, or actual signing/publishing/install operations.
    fixture = work / 'unsigned-task-guard-fixture'
    fixture.mkdir()
    (fixture / 'settings.gradle').write_text(
        "rootProject.name = 'unsigned-task-guard-fixture'\n"
        "include ':app', ':catvod', ':other'\n", encoding='utf-8')
    for name in ('app', 'catvod', 'other'):
        (fixture / name).mkdir()
    (fixture / 'app/build.gradle').write_text("""
plugins {
    id 'signing'
    id 'maven-publish'
}
tasks.register('fixtureSignature', org.gradle.plugins.signing.Sign)
tasks.register('fixturePublication', org.gradle.api.publish.maven.tasks.PublishToMavenRepository)
tasks.register('signLeanbackRelease', org.gradle.plugins.signing.Sign)
tasks.register('publishReleasePublicationToMavenRepository',
               org.gradle.api.publish.maven.tasks.PublishToMavenRepository)
['minifyLeanbackReleaseWithR8', 'minifyMobileReleaseWithR8',
 'installLeanbackRelease', 'uninstallMobileRelease', 'uploadArchives',
 'exportLeanbackReleaseApks'].each { name -> tasks.register(name) }
tasks.register('assembleLeanbackRelease') {
    dependsOn('minifyLeanbackReleaseWithR8', 'fixtureSignature', 'fixturePublication',
              'signLeanbackRelease', 'publishReleasePublicationToMavenRepository',
              'installLeanbackRelease', 'uninstallMobileRelease', 'uploadArchives',
              'exportLeanbackReleaseApks', ':catvod:exportReleaseConsumerProguardFiles',
              ':catvod:exportReleaseConsumerProguardFilesExtra',
              ':other:exportReleaseConsumerProguardFiles')
}
tasks.register('assembleMobileRelease') { dependsOn('minifyMobileReleaseWithR8') }
""", encoding='utf-8')
    (fixture / 'catvod/build.gradle').write_text(
        "tasks.register('exportReleaseConsumerProguardFiles')\n"
        "tasks.register('exportReleaseConsumerProguardFilesExtra')\n", encoding='utf-8')
    (fixture / 'other/build.gradle').write_text(
        "tasks.register('exportReleaseConsumerProguardFiles')\n", encoding='utf-8')
    cmd = gradle_command(root, env)
    if '--offline' not in cmd:
        cmd.append('--offline')
    label = 'unsigned-task-guard-negative-graph'
    try:
        producer['run_step'](label,
            cmd + ['--dry-run', '-p', str(fixture),
                   ':app:assembleLeanbackRelease', ':app:assembleMobileRelease'],
            root, env, work / 'logs', deadline, 90)
    except RuntimeError as exc:
        require(str(exc) == 'native step failed: ' + label, 'UNSIGNED_TASK_GUARD_FIXTURE_EXECUTION')
    else:
        raise RuntimeError('full candidate: UNSIGNED_TASK_GUARD_NEGATIVE_GRAPH_ACCEPTED')
    log = (work / 'logs' / (label + '.log')).read_text(encoding='utf-8', errors='replace')
    expected = {':app:' + name for name in (
        'fixtureSignature', 'fixturePublication', 'signLeanbackRelease',
        'publishReleasePublicationToMavenRepository', 'installLeanbackRelease',
        'uninstallMobileRelease', 'uploadArchives', 'exportLeanbackReleaseApks')}
    expected.update({':catvod:exportReleaseConsumerProguardFiles',
                     ':catvod:exportReleaseConsumerProguardFilesExtra',
                     ':other:exportReleaseConsumerProguardFiles'})
    rejected = re.findall(r'(?m)^FORBIDDEN_VALIDATION_TASK (:[A-Za-z0-9:_-]+) [A-Za-z0-9_.$]+\s*$', log)
    require(len(rejected) == len(expected) and set(rejected) == expected and
            'Forbidden validation task:' in log and
            'PASS_HOST_UNSIGNED_TASK_GRAPH_BOTH_RELEASE_R8_NO_SIGNING' not in log and
            'PASS_UNSIGNED_TASK_POLICY_FIXTURES ' in log, 'UNSIGNED_TASK_GUARD_NEGATIVE_GRAPH_IDENTITY')
    print('PASS_UNSIGNED_TASK_GUARD_NEGATIVE_GRAPH', len(expected),
          'REAL_GRADLE_SIGN_PUBLISH_TYPES_INSTALL_NAME_FIXTURES_NO_ACTIONS', flush=True)


def report_unsigned_host_graph(log, *, required):
    # run_step prints a bounded tail, so explicitly retain the safe task paths
    # from the real host graph even when the later build fails.
    if not log.is_file() or log.is_symlink() or log.stat().st_size > 8 * 1024 * 1024:
        require(not required, 'HOST_UNSIGNED_TASK_GRAPH_LOG_ABSENT_OR_OVERSIZE')
        return
    data = log.read_text(encoding='utf-8', errors='replace')
    headers = re.findall(r'(?m)^HOST_UNSIGNED_TASK_GRAPH_BEGIN ([0-9]+)$', data)
    paths = re.findall(r'(?m)^HOST_UNSIGNED_TASK_GRAPH (:[A-Za-z0-9:_-]+)$', data)
    local = re.findall(r'(?m)^HOST_UNSIGNED_LOCAL_CONSUMER_RULE_TASK (:[A-Za-z0-9:_-]+) ([A-Za-z0-9_.$]+)$', data)
    blocked = re.findall(r'(?m)^FORBIDDEN_VALIDATION_TASK (:[A-Za-z0-9:_-]+) ([A-Za-z0-9_.$]+)$', data)
    complete = (len(headers) == 1 and int(headers[0]) == len(paths) and
                len(paths) == len(set(paths)) and 0 < len(paths) <= 2000)
    if complete:
        print('HOST_UNSIGNED_REAL_GRAPH', len(paths), json.dumps(paths), flush=True)
        for path, cls in local:
            print('HOST_UNSIGNED_REAL_LOCAL_RULE', path, cls, flush=True)
        for path, cls in blocked:
            print('HOST_UNSIGNED_REAL_FORBIDDEN_TASK', path, cls, flush=True)
    if required:
        require(complete and not blocked and
                {':app:assembleLeanbackRelease', ':app:assembleMobileRelease',
                 ':app:minifyLeanbackReleaseWithR8', ':app:minifyMobileReleaseWithR8'}.issubset(paths)
                and ':catvod:exportReleaseConsumerProguardFiles' in {p for p, _ in local}
                and 'PASS_HOST_UNSIGNED_TASK_GRAPH_BOTH_RELEASE_R8_NO_SIGNING' in data and
                'PASS_UNSIGNED_TASK_POLICY_FIXTURES ' in data,
                'HOST_UNSIGNED_TASK_GRAPH_REQUIRED_RECEIPT')
        print('PASS_HOST_UNSIGNED_REAL_GRAPH_RECEIPT', len(paths), len(local), flush=True)


def package_host_candidate(root, work, aars, retained, expected, env, deadline, producer, readelf):
    # This separate gate is unreachable if mandatory media tests were not
    # executed or failed. A genuine javac diagnostic is not APK approval.
    require(root.is_dir() and env.get('FINGMI_ROBOLECTRIC_SDK_DIR'),
            'HOST_UNSIGNED_APK_PREREQUISITES_UNCLOSED')
    src = Path(env['FINGMI_WORK']) / 'candidate'
    budget = runpy.run_path(str(fixed(src, 'migration/host-javac-scope.py', HOST_JAVAC_POLICY)))
    guard_deadline, assembly_deadline = budget['host_package_windows'](deadline, time.monotonic())
    # Desktop JNI is not a production Android native input. Require the actual
    # same-run dual-ABI producer identity and its exact AAR member before APK.
    with ZipFile(aars['lib-exoplayer']) as archive:
        for abi in ABIS:
            for library in ('libmedia3ass.so', 'libfingmi_disc.so'):
                key = ('exoplayer', abi, library)
                member = 'jni/' + abi + '/' + library
                require(key in expected and archive.namelist().count(member) == 1 and
                        hashlib.sha256(archive.read(member)).hexdigest() == expected[key],
                        ('HOST_ANDROID_LIBASS_NATIVE_PRODUCER_NOT_CLOSED ' if library == 'libmedia3ass.so'
                         else 'HOST_ANDROID_HDMV_NATIVE_PRODUCER_NOT_CLOSED ') + abi)
    cmd=gradle_command(root,env)
    # Assembly must not consume the entire native window before the four
    # required APK identity, ELF, alignment and byte-replay audits.
    print('HOST_APK_ASSEMBLY_BUDGET_SECONDS', max(0, int(assembly_deadline - time.monotonic())),
          'AUDIT_RESERVE', budget['HOST_APK_AUDIT_SECONDS'],
          'GUARD_DEADLINE_REMAIN', max(0, int(guard_deadline - time.monotonic())),
          'ASSEMBLY_MIN', budget['HOST_ASSEMBLY_MIN_SECONDS'], flush=True)
    require(not list((root / 'app/build/outputs/apk').rglob('*.apk')), 'HOST_APK_OUTPUT_NOT_FRESH')
    verify_unsigned_task_guard(root, work, env, guard_deadline, producer)
    producer['budget_timeout'](guard_deadline, 90, 'unsigned-task-guard-negative-graph', completed=True)
    assembly_deadline = budget['host_assembly_window'](deadline, time.monotonic())
    graph_log = work / 'logs/full-host-unsigned-apks.log'
    try:
        producer['run_step']('full-host-unsigned-apks',
            cmd + [':app:assembleLeanbackRelease', ':app:assembleMobileRelease'],
            root, env, work / 'logs', assembly_deadline, budget['HOST_ASSEMBLY_CAP_SECONDS'],
            minimum_timeout=budget['HOST_ASSEMBLY_MIN_SECONDS'])
    except Exception:
        report_unsigned_host_graph(graph_log, required=False)
        raise
    report_unsigned_host_graph(graph_log, required=True)
    producer['budget_timeout'](assembly_deadline, 120, 'full-host-unsigned-apks', completed=True)
    apks = list((root / 'app/build/outputs/apk').rglob('*.apk'))
    audit = runpy.run_path(str(fixed(src, 'migration/host-elf-audit.py', HOST_ELF_AUDIT)))
    inputs = runpy.run_path(str(fixed(src, 'migration/host-native-inputs.py', HOST_NATIVE_INPUTS)))
    release = runpy.run_path(str(fixed(src, 'migration/unsigned-release-export.py', '0b011bc35ae6e4fd77775a79b48447f9f5c7e30c')))
    receipt = root / inputs['RECEIPT']
    require(receipt.is_file() and receipt.resolve() == receipt, 'HOST_NATIVE_INPUT_QUALIFICATION_RECEIPT_ABSENT')
    state = json.loads(receipt.read_text(encoding='utf-8'))
    require(set(state) == {'qualified', 'candidate'} and state['qualified'] == bool(state['candidate']),
            'HOST_NATIVE_INPUT_QUALIFICATION_RECEIPT_DRIFT')
    # No export before every independent APK/native/byte check and R8 passes.
    audited = audit['audit_host_packages'](root, apks, aars, expected, retained, env, deadline, producer, readelf,
                                apk_common, verify_packaged_media_bytes, inputs['verify_packaged_avif'],
                                state['candidate'], release['verify_r8'])
    if env.get('FINGMI_EXPORT_UNSIGNED_CANDIDATE') == '1':
        release['export'](work, apks, env, audited)
    producer['budget_timeout'](deadline, 120, 'apk-verification', completed=True)
    print('PASS_DUAL_ABI_UNSIGNED_TV_HOST_VALIDATION_APKS_BOTH_FLAVORS', flush=True)


def audio_adoption(src):
    return runpy.run_path(str(fixed(src, 'migration/adopt-audio-source-port.py', AUDIO_ADOPTION)))


def audio_effects(src):
    return runpy.run_path(str(fixed(src, 'migration/verify-audio-effects.py', AUDIO_EFFECTS)))


def media_ports(src):
    return runpy.run_path(str(fixed(src, 'migration/adopt-media-source-ports.py', MEDIA_PORTS)))


def equalizer(src):
    return runpy.run_path(str(fixed(src, 'migration/adopt-audio-equalizer.py', EQUALIZER)))


def iso_subtitle(src):
    return runpy.run_path(str(fixed(src, 'migration/adopt-iso-subtitle.py', ISO_SUBTITLE)))


def libass_font(src):
    return runpy.run_path(str(fixed(src, 'migration/adopt-libass-font.py', LIBASS_FONT)))


def libass_position(src):
    return runpy.run_path(str(fixed(src, 'migration/adopt-libass-position.py', LIBASS_POSITION)))


def libass_session(src):
    return runpy.run_path(str(fixed(src, 'migration/adopt-libass-session.py', LIBASS_SESSION)))


def host_ui(src):
    return runpy.run_path(str(fixed(src, 'migration/adopt-host-ui.py', HOST_UI)))


def host_track(src):
    return runpy.run_path(str(fixed(src, 'migration/adopt-host-track.py', HOST_TRACK)))


def host_video(src):
    return runpy.run_path(str(fixed(src, 'migration/adopt-host-video-transform.py', HOST_VIDEO)))


def host_vod(src):
    return runpy.run_path(str(fixed(src, 'migration/adopt-host-vod-source.py', HOST_VOD)))


def android_libass(src):
    return runpy.run_path(str(fixed(src, 'migration/build-android-libass.py', ANDROID_LIBASS)))


def mpv_config(src):
    return runpy.run_path(str(fixed(src, 'migration/adopt-mpv-config.py', MPV_CONFIG)))


def mpv_decoder(src):
    return runpy.run_path(str(fixed(src, 'migration/adopt-mpv-decoder.py', MPV_DECODER)))


def mpv_offset(src):
    return runpy.run_path(str(fixed(src, 'migration/adopt-mpv-offset.py', MPV_OFFSET)))


def mpv_owner(src):
    return runpy.run_path(str(fixed(src, 'migration/adopt-mpv-owner.py', MPV_OWNER)))


def mpv_gpu_output(src):
    return runpy.run_path(str(fixed(src, 'migration/adopt-mpv-gpu-output.py', MPV_GPU_OUTPUT)))


def mpv_surface_target(src):
    return runpy.run_path(str(fixed(src, 'migration/adopt-mpv-surface-target.py', MPV_SURFACE_TARGET)))


def mpv_surface_attachment(src):
    return runpy.run_path(str(fixed(src, 'migration/adopt-mpv-surface-attachment.py', MPV_SURFACE_ATTACHMENT)))


def mpv_owned_frame(src):
    return runpy.run_path(str(fixed(src, 'migration/adopt-mpv-owned-frame.py', MPV_OWNED_FRAME)))


def mpv_owned_geometry(src):
    return runpy.run_path(str(fixed(src, 'migration/adopt-mpv-owned-geometry.py', MPV_OWNED_GEOMETRY)))


def mpv_disc_stream(src):
    return runpy.run_path(str(fixed(src, 'migration/adopt-mpv-disc-stream.py', MPV_DISC_STREAM)))


def mpv_dynamic(src):
    return runpy.run_path(str(fixed(src, 'migration/adopt-mpv-dynamic-normalization.py', MPV_DYNAMIC)))


def mpv_subtitle_layout(src):
    return runpy.run_path(str(fixed(src, 'migration/adopt-mpv-subtitle-layout.py', MPV_SUBTITLE_LAYOUT)))


def mpv_subtitle_session(src):
    return runpy.run_path(str(fixed(src, 'migration/adopt-mpv-subtitle-session.py', MPV_SUBTITLE_SESSION)))


def mpv_log_mode(src):
    return runpy.run_path(str(fixed(src, 'migration/adopt-mpv-log-mode.py', MPV_LOG_MODE)))


def mpv_disc_menu_state(src):
    return runpy.run_path(str(fixed(src, 'migration/adopt-mpv-disc-menu-state.py', MPV_DISC_MENU_STATE)))


def mpv_deferred_seek(src):
    return runpy.run_path(str(fixed(src, 'migration/adopt-mpv-deferred-seek.py', MPV_DEFERRED_SEEK)))


def subtitle_content(src):
    return runpy.run_path(str(fixed(src, 'migration/adopt-subtitle-content.py', SUBTITLE_CONTENT)))


def subtitle_transcript(src):
    return runpy.run_path(str(fixed(src, 'migration/adopt-subtitle-transcript.py', SUBTITLE_TRANSCRIPT)))


def content_type(src):
    return runpy.run_path(str(fixed(src, 'migration/adopt-content-type.py', CONTENT_TYPE)))


def embedded_transcript(src):
    return runpy.run_path(str(fixed(src, 'migration/adopt-embedded-transcript.py', EMBEDDED_TRANSCRIPT)))


def libass_route(src):
    return runpy.run_path(str(fixed(src, 'migration/adopt-libass-route.py', LIBASS_ROUTE)))


def subtitle_presentation(src):
    return runpy.run_path(str(fixed(src, 'migration/adopt-subtitle-presentation.py', SUBTITLE_PRESENTATION)))


def ordinary_cue(src):
    return runpy.run_path(str(fixed(src, 'migration/adopt-ordinary-cue.py', ORDINARY_CUE)))


def libass_view(src):
    return runpy.run_path(str(fixed(src, 'migration/adopt-libass-view.py', LIBASS_VIEW)))


def backend_image(src):
    return runpy.run_path(str(fixed(src, 'migration/adopt-backend-image.py', BACKEND_IMAGE)))


def iso_disc_preparation(src):
    return runpy.run_path(str(fixed(src, 'migration/adopt-iso-disc-preparation.py', ISO_DISC_PREPARATION)))


def exo_decoder(src):
    return runpy.run_path(str(fixed(src, 'migration/adopt-exo-decoder.py', EXO_DECODER)))


def prepare_android_libass(src,work,states,native,notices,env,deadline,producer,readelf):
    # Native links are independent of the Android test SDK and are attempted
    # before any Media3 Gradle consumer. A failed native lane cannot supply
    # bytes to packaging, but must not conceal unrelated host diagnostics.
    try:
        return android_libass(src)['build'](
            src,work,states,native,notices,env,deadline,producer,readelf)
    except Exception:
        traceback.print_exc()
        print('ANDROID_LIBASS_PRODUCER_UNCLOSED_NO_HOST_APK',flush=True)
        return {}


def android_hdmv(src):
    return runpy.run_path(str(fixed(src, 'migration/build-android-disc.py', ANDROID_HDMV)))


def prepare_android_hdmv(src, work, states, native, notices, env, deadline, producer, readelf):
    try:
        return android_hdmv(src)['build'](src, work, states, native, notices, env, deadline, producer, readelf)
    except Exception:
        traceback.print_exc()
        print('ANDROID_HDMV_PRODUCER_UNCLOSED_NO_HOST_APK', flush=True)
        return {}


def preflight(src):
    foreground = runpy.run_path(str(fixed(src, 'migration/foreground-recovery.py', 'f903465a336d238b5d985a60f3926bedb1a36293')))
    foreground['preflight'](src)
    foreground['deferred_proxy_contract']()
    foreground['spider_retry_contract'](src)
    foreground['network_lifecycle_contract'](src)
    android_hdmv(src)['preflight'](src)
    extra_plan(src)
    audio_adoption(src)['preflight'](src)
    audio_effects(src)['preflight'](src)
    media_ports(src)['preflight'](src)
    equalizer(src)['preflight'](src)
    iso_subtitle(src)['preflight'](src)
    libass_font(src)['preflight'](src)
    libass_position(src)['preflight'](src)
    libass_session(src)['preflight'](src, libass_position(src))
    host_ui(src)['preflight'](src, libass_position(src))
    runpy.run_path(str(fixed(src, 'migration/disc-menu-host/project.py', 'ff2038b7c769f4aca885137e78800da5ddafd48f')))['preflight']()
    host_track(src)['preflight'](src, libass_position(src))
    host_video(src)['preflight'](src, libass_position(src))
    host_vod(src)['preflight'](src, libass_position(src))
    android_libass(src)['preflight'](src)
    mpv_config(src)['preflight'](src)
    mpv_decoder(src)['preflight'](src)
    mpv_offset(src)['preflight'](src)
    mpv_owner(src)['preflight'](src)
    mpv_gpu_output(src)['preflight'](src)
    mpv_surface_target(src)['preflight'](src)
    mpv_surface_attachment(src)['preflight'](src)
    mpv_owned_frame(src)['preflight'](src)
    subtitle_content(src)['preflight'](src)
    subtitle_transcript(src)['preflight'](src)
    content_type(src)['preflight'](src)
    embedded_transcript(src)['preflight'](src)
    libass_route(src)['preflight'](src)
    subtitle_presentation(src)['preflight'](src)
    ordinary_cue(src)['preflight'](src)
    libass_view(src)['preflight'](src)
    backend_image(src)['preflight'](src)
    iso_disc_preparation(src)['preflight'](src)
    exo_decoder(src)['preflight'](src)
    mpv_owned_geometry(src)['preflight'](src)
    mpv_disc_stream(src)['preflight'](src)
    mpv_dynamic(src)['preflight'](src)
    mpv_subtitle_layout(src)['preflight'](src)
    mpv_subtitle_session(src)['preflight'](src)
    mpv_log_mode(src)['preflight'](src)
    mpv_deferred_seek(src)['preflight'](src)
    mpv_disc_menu_state(src)['preflight'](src)
    mpv_disc_menu_state(src)['startup_io_project'](src)['cursor_contract'](src)
    for name, sha in (('private-media-menu.py', '432a0c1cafc70528e2164418547d10b4340fa711'), ('private-media-drm.py', '7d6870a3f7f84c19b74c5b56df68c8f191656a00'), ('unsigned-release-export.py', '0b011bc35ae6e4fd77775a79b48447f9f5c7e30c')):
        fixed(src, 'migration/' + name, sha)
    fixed(src, 'migration/xray-explicit-stop.py', '9520bae881e4bbaf606fab9d3a2810a5f1951f40')
    runpy.run_path(str(fixed(src, 'migration/host-output-compat.py', '41cab0a7a0400ea369a4b48d621aa9f7fdd41080')))['preflight'](src)
    host_projection(src)
    for path, sha in FIXED_RUNTIME.items():
        fixed(src, path, sha)
    fixed(src, 'migration/no-signing.init.gradle', UNSIGNED_TASK_GUARD)
    native_inputs = runpy.run_path(str(fixed(src, 'migration/host-native-inputs.py', HOST_NATIVE_INPUTS)))
    native_inputs['selftest_runtime_inventory']()
    native_inputs['selftest_jni_symbols']()
    runpy.run_path(str(fixed(src, 'migration/avif-rebuild.py', HOST_AVIF_REBUILD)))['selftest']()
    fixed(src, 'migration/host-native-inputs.gradle', HOST_NATIVE_GRADLE)
    fixed(src, 'migration/avif-upstream/LICENSE', '350eb9d15ce1553438b09b8cd14c803e86da316b')
    elf_audit = runpy.run_path(str(fixed(src, 'migration/host-elf-audit.py', HOST_ELF_AUDIT)))
    elf_audit['selftest']()
    elf_audit['selftest_batch']()
    selftest_unsigned_archive()
    print('PASS_FULL_CANDIDATE_STATIC_INPUT_PREFLIGHT_NO_APK', flush=True)


def continue_full(src, work, root, aars, seen, expected, env, deadline, media, producer, readelf, retained, audit, native_ass, native_disc, *, host_javac=False):
    if not host_javac and env.get('FINGMI_FULL_DEPENDENCY_RECOVERY') != '1':
        # The existing non-owned cache-only route must not start a shared daemon.
        return _continue_full(src, work, root, aars, seen, expected, env, deadline,
                              media, producer, readelf, retained, audit, native_ass, native_disc)
    policy = runpy.run_path(str(fixed(src, 'migration/host-javac-scope.py', HOST_JAVAC_POLICY)))
    if host_javac:
        require(retained is not None and not env.get('FINGMI_ROBOLECTRIC_SDK_DIR'),
                'scoped host compile must use the retained input without SDK28 warm')
    with policy['OwnedMediaGradle'](work, root, env, producer, deadline, full=not host_javac) as runner:
        return _continue_full(src, work, root, aars, seen, expected, env, deadline,
                              media, dict(producer, run_step=runner.step), readelf,
                              retained, audit, native_ass, native_disc,
                              policy=policy if host_javac else None, scoped_gradle=runner)


def _continue_full(src, work, root, aars, seen, expected, env, deadline, media, producer, readelf,
                   retained, audit, native_ass, native_disc, *, policy=None, scoped_gradle=None):
    host_javac = policy is not None
    host_deadline = deadline
    reserve = scoped_gradle.reserve_seconds if scoped_gradle is not None else 0
    if reserve:
        # Within the admitted native deadline; host gets its own reserve.
        deadline -= reserve
        print(('HOST_JAVAC_SCOPE' if host_javac else 'FULL_CANDIDATE') + '_RESERVE_SECONDS',
              reserve, flush=True)
    # Run each independent real target even if another one is blocked. No
    # artifact survives runner scratch unless the explicit full export gate succeeds.
    host = work / 'host-media-input'
    failures = []
    original_missing = None
    channel_missing = None
    pcm_missing = None
    iso_missing = None
    ports_state = {}
    eq_state = {}
    eq_missing = None
    iso_subtitle_state = {}
    iso_subtitle_missing = None
    font_state = {}
    font_missing = None
    position_state = {}
    session_state = {}
    ui_state = {}
    track_state = {}
    video_state = {}
    vod_state = {}
    ass_state = {}
    mpv_config_state = {}
    mpv_decoder_state = {}
    mpv_offset_state = {}
    mpv_owner_state = {}
    mpv_gpu_output_state = {}
    mpv_surface_target_state = {}
    mpv_surface_attachment_state = {}
    mpv_owned_frame_state = {}
    subtitle_content_state = {}
    subtitle_transcript_state = {}
    content_type_state = {}
    embedded_transcript_state = {}
    libass_route_state = {}
    subtitle_presentation_state = {}
    ordinary_cue_state = {}
    libass_view_state = {}
    backend_image_state = {}
    iso_disc_preparation_state = {}
    exo_decoder_state = {}
    mpv_geometry_state = {}
    mpv_disc_state = {}
    mpv_dynamic_state = {}
    mpv_subtitle_layout_state = {}
    mpv_subtitle_session_state = {}
    mpv_log_mode_state = {}
    mpv_deferred_seek_state = {}
    mpv_disc_menu_state_result = {}
    hdmv_state = {}
    host_state = {}
    structural = ('PUBLIC_MEDIA_EXTENSION', 'AUDIO_SOURCE_ADOPTION',
                  'AUDIO_EFFECTS_AAR_REPRODUCTION', 'ISO_URI_SDR_AAR_REPRODUCTION')

    # Preserve the original inventory reader. Once the exact relocated class
    # is present, audit a real owned copy of the two source trees with the
    # same checked import projection used by compile_host_candidate.
    original_audit = audit
    iso_audit_root = None

    def audit(staged, classes, generated_resources=()):
        nonlocal iso_audit_root
        if 'androidx/media3/exoplayer/source/iso/IsoDiscPreparation.class' not in classes:
            return original_audit(staged, classes, generated_resources)
        require(staged == src, 'unexpected ISO import audit root')
        if iso_audit_root is None:
            projected = work / 'iso-disc-preparation-import-audit'
            require(not projected.exists(), 'ISO import audit copy collision')
            for folder in ('app/src', 'catvod/src'):
                shutil.copytree(src / folder, projected / folder)
            iso_disc_preparation(src)['apply_host_imports'](src, projected)
            iso_audit_root = projected
        return original_audit(iso_audit_root, classes, generated_resources)

    def reproduce_ports():
        ports_state.update(media_ports(src)['reproduce_full'](
            src, root, work, aars, seen, env, deadline, media, producer))

    def adopt_equalizer():
        require(ports_state and ports_state['shas']=={name:digest(path) for name,path in aars.items()},
                'same-run ISO AAR bytes changed before equalizer adoption')
        eq_state.update(equalizer(src)['adopt'](src,root,work,aars,env,deadline,media,producer))
        require(seen.isdisjoint(eq_state['added']),'equalizer class collision')
        seen.update(eq_state['added'])

    def adopt_iso_subtitle():
        require(eq_state and eq_state['shas']=={name:digest(path) for name,path in aars.items()},
                'same-run equalizer AAR changed before ISO/subtitle adoption')
        iso_subtitle_state.update(iso_subtitle(src)['adopt'](src,root,work,aars,env,deadline,producer))
        require(seen.isdisjoint(iso_subtitle_state['added']),'ISO/subtitle class collision')
        seen.update(iso_subtitle_state['added'])

    def adopt_libass_font():
        require(iso_subtitle_state and iso_subtitle_state['shas']=={name:digest(path) for name,path in aars.items()},
                'same-run ISO/subtitle AAR changed before font configuration adoption')
        font_state.update(libass_font(src)['adopt'](src,root,work,aars,env,deadline,media,producer))
        require(seen.isdisjoint(font_state['added']),'libass font class collision')
        seen.update(font_state['added'])

    def adopt_libass_position():
        require(font_state and font_state['shas']=={name:digest(path) for name,path in aars.items()},
                'same-run font AAR bytes changed before position adoption')
        position_state.update(libass_position(src)['adopt'](src,root,work,aars,env,deadline,media,producer))
        require(seen.isdisjoint(position_state['added']),'libass position class collision')
        seen.update(position_state['added'])

    def adopt_libass_session():
        require(position_state and position_state['shas']=={name:digest(path) for name,path in aars.items()},
                'same-run secondary text AAR bytes changed before session adoption')
        session_state.update(libass_session(src)['adopt'](
            src, root, work, aars, env, deadline, producer, libass_position(src), position_state))
        require(seen.isdisjoint(session_state['added']), 'libass session class collision')
        seen.update(session_state['added'])

    def adopt_host_ui():
        require(session_state and session_state['shas']=={name:digest(path) for name,path in aars.items()},
                'same-run libass session AAR bytes changed before host UI adoption')
        ui_state.update(host_ui(src)['adopt'](
            src, root, work, aars, env, deadline, producer, libass_position(src), session_state))
        require(seen.isdisjoint(ui_state['added']), 'host UI class collision')
        seen.update(ui_state['added'])

    def adopt_host_track():
        require(ui_state and ui_state['shas']=={name:digest(path) for name,path in aars.items()},
                'same-run UI AAR bytes changed before track selection adoption')
        track_state.update(host_track(src)['adopt'](
            src, root, work, aars, env, deadline, producer, libass_position(src), ui_state))
        require(seen.isdisjoint(track_state['added']), 'host track class collision')
        seen.update(track_state['added'])

    def adopt_host_video():
        require(track_state and track_state['shas']=={name:digest(path) for name,path in aars.items()},
                'same-run track AAR bytes changed before video transform adoption')
        video_state.update(host_video(src)['adopt'](
            src, root, work, aars, env, deadline, producer, libass_position(src), track_state))
        require(seen.isdisjoint(video_state['added']), 'host video value class collision')
        seen.update(video_state['added'])

    def adopt_host_vod():
        require(video_state and video_state['shas']=={name:digest(path) for name,path in aars.items()},
                'same-run video AAR bytes changed before VOD source adoption')
        before = audit(src, seen, {'androidx.media3.ui.R'})
        exo = aars['lib-exoplayer']
        backup = work / 'host-vod-prior-exoplayer.aar'
        require(not backup.exists(), 'VOD rollback file collision')
        shutil.copyfile(exo, backup)
        require(digest(backup) == video_state['shas']['lib-exoplayer'],
                'VOD rollback input identity')
        try:
            candidate = host_vod(src)['adopt'](
                src, root, work, aars, env, deadline, producer, libass_position(src), video_state)
            require(seen.isdisjoint(candidate['added']), 'host VOD source class collision')
            missing = audit(src, seen | candidate['added'], {'androidx.media3.ui.R'})
            resolved = {'androidx.media3.exoplayer.source.DefaultPositionMediaSource',
                        'androidx.media3.exoplayer.source.EndTrimMediaSource'}
            require(resolved <= set(before) and missing == {k:v for k,v in before.items() if k not in resolved},
                    'HOST_VOD_SOURCE_IMPORT_INVENTORY_DELTA')
        except Exception:
            # An unadopted new source must not conceal independent real host
            # javac diagnostics. Restore only the exact same-run prior AAR;
            # if anything else drifted, fail closed at compile_host. The
            # adoption/JUnit/package gates remain red regardless of rollback.
            require(digest(backup) == video_state['shas']['lib-exoplayer'] and
                    all(digest(path) == video_state['shas'][name]
                        for name, path in aars.items() if name != 'lib-exoplayer'),
                    'cannot recover reviewed host diagnostic AAR set')
            shutil.copyfile(backup, exo)
            require(video_state['shas'] == {name:digest(path) for name,path in aars.items()},
                    'VOD diagnostic rollback bytes drift')
            print('HOST_VOD_ADOPTION_ROLLBACK_PRIOR_AAR_DIAGNOSTIC_ONLY_NO_APK', flush=True)
            raise
        finally:
            backup.unlink()
        vod_state.update(candidate)
        seen.update(candidate['added'])
        print('PASS_FULL_HOST_VOD_SOURCE_IMPORT_DELTA', len(before), len(missing),
              'EXPLICIT_IMPORTS_ONLY_NOT_APP_COMPILE_OR_DEVICE', flush=True)

    def adopt_android_libass():
        require(vod_state and vod_state['shas']=={name:digest(path) for name,path in aars.items()},
                'same-run VOD AAR bytes changed before Android libass')
        require(set(native_ass)==set(ABIS), 'Android libass dual ABI producer not established')
        exo=aars['lib-exoplayer']
        backup=work/'android-libass-prior-exoplayer.aar'
        require(not backup.exists(), 'Android libass rollback file collision')
        shutil.copyfile(exo,backup)
        require(digest(backup)==vod_state['shas']['lib-exoplayer'],'Android libass rollback input drift')
        try:
            candidate=android_libass(src)['adopt'](
                src,root,work,aars,env,deadline,producer,libass_position(src),vod_state,native_ass)
            require(not set(expected)&set(candidate['expected']), 'Android libass native identity collision')
        except Exception:
            require(digest(backup)==vod_state['shas']['lib-exoplayer'] and
                    all(digest(path)==vod_state['shas'][name]
                        for name,path in aars.items() if name!='lib-exoplayer'),
                    'cannot recover reviewed VOD diagnostic AAR set')
            shutil.copyfile(backup,exo)
            require(vod_state['shas']=={name:digest(path) for name,path in aars.items()},
                    'Android libass diagnostic rollback bytes drift')
            print('ANDROID_LIBASS_ADOPTION_ROLLBACK_PRIOR_AAR_DIAGNOSTIC_ONLY_NO_APK',flush=True)
            raise
        finally:
            backup.unlink()
        expected.update(candidate['expected'])
        ass_state.update(candidate)

    def adopt_mpv_config():
        # The inspector belongs to MPV, not Exoplayer. Its strict AAR and
        # pure JDK tests are independent of the VOD and Android Libass gates.
        prior = ass_state or vod_state or video_state
        require(prior and prior['shas']=={name:digest(path) for name,path in aars.items()},
                'same-run reviewed AAR bytes changed before MPV config')
        before = audit(src, seen, {'androidx.media3.ui.R'})
        mpv = aars['lib-mpvplayer']
        backup = work / 'mpv-config-prior-mpvplayer.aar'
        require(not backup.exists(), 'MPV config rollback file collision')
        shutil.copyfile(mpv, backup)
        require(digest(backup)==prior['shas']['lib-mpvplayer'], 'MPV config rollback identity')
        try:
            candidate = mpv_config(src)['adopt'](
                src, root, work, aars, env, deadline, producer, libass_position(src), prior)
            require(seen.isdisjoint(candidate['added']), 'MPV config class collision')
            missing = audit(src, seen | candidate['added'], {'androidx.media3.ui.R'})
            resolved = {'androidx.media3.mpvplayer.MpvConfigFileInspector'}
            require(resolved <= set(before) and missing == {k:v for k,v in before.items() if k not in resolved},
                    'HOST_MPV_CONFIG_IMPORT_INVENTORY_DELTA')
        except Exception:
            require(digest(backup)==prior['shas']['lib-mpvplayer'] and
                    all(digest(path)==prior['shas'][name]
                        for name,path in aars.items() if name!='lib-mpvplayer'),
                    'cannot recover reviewed host diagnostic AAR set')
            shutil.copyfile(backup,mpv)
            require(prior['shas']=={name:digest(path) for name,path in aars.items()},
                    'MPV config diagnostic rollback bytes drift')
            print('MPV_CONFIG_ADOPTION_ROLLBACK_PRIOR_AAR_DIAGNOSTIC_ONLY_NO_APK',flush=True)
            raise
        finally:
            backup.unlink()
        mpv_config_state.update(candidate)
        seen.update(candidate['added'])
        print('PASS_FULL_HOST_MPV_CONFIG_IMPORT_DELTA',len(before),len(missing),
              'EXPLICIT_IMPORTS_ONLY_NOT_NATIVE_OR_HOST_COMPILE',flush=True)

    def adopt_mpv_decoder():
        prior = mpv_config_state
        require(prior and prior['shas']=={name:digest(path) for name,path in aars.items()},
                'same-run MPV config AAR bytes changed before decoder adoption')
        before = audit(src, seen, {'androidx.media3.ui.R'})
        names = ('lib-common', 'lib-mpvplayer')
        backups = {name: work / ('mpv-decoder-prior-' + name + '.aar') for name in names}
        require(not any(p.exists() for p in backups.values()), 'MPV decoder rollback collision')
        for name, backup in backups.items():
            shutil.copyfile(aars[name], backup)
            require(digest(backup)==prior['shas'][name], 'MPV decoder rollback input drift')
        try:
            candidate = mpv_decoder(src)['adopt'](
                src, root, work, aars, env, deadline, producer, libass_position(src), prior)
            require(seen.isdisjoint(candidate['added']), 'MPV decoder class collision')
            missing = audit(src, seen | candidate['added'], {'androidx.media3.ui.R'})
            resolved = {'androidx.media3.common.DecoderMode', 'androidx.media3.mpvplayer.MpvDecoderMode'}
            require(resolved <= set(before) and missing == {k:v for k,v in before.items() if k not in resolved},
                    'HOST_MPV_DECODER_IMPORT_INVENTORY_DELTA')
        except Exception:
            require(all(digest(p)==prior['shas'][name] for name,p in backups.items()) and
                    all(digest(p)==prior['shas'][name] for name,p in aars.items() if name not in names),
                    'cannot recover reviewed MPV decoder diagnostic AAR set')
            for name, backup in backups.items():
                shutil.copyfile(backup, aars[name])
            require(prior['shas']=={name:digest(path) for name,path in aars.items()},
                    'MPV decoder diagnostic rollback bytes drift')
            print('MPV_DECODER_ADOPTION_ROLLBACK_PRIOR_AAR_DIAGNOSTIC_ONLY_NO_APK',flush=True)
            raise
        finally:
            for backup in backups.values():
                backup.unlink()
        mpv_decoder_state.update(candidate)
        seen.update(candidate['added'])
        print('PASS_FULL_HOST_MPV_DECODER_IMPORT_DELTA',len(before),len(missing),
              'EXPLICIT_IMPORTS_ONLY_NOT_NATIVE_OR_HOST_COMPILE',flush=True)

    def adopt_mpv_offset():
        prior = mpv_decoder_state
        require(prior and prior['shas']=={name:digest(path) for name,path in aars.items()},
                'same-run MPV decoder AAR bytes changed before subtitle offset adoption')
        before = audit(src, seen, {'androidx.media3.ui.R'})
        name = 'lib-mpvplayer'
        backup = work / 'mpv-offset-prior.aar'
        require(not backup.exists(), 'MPV offset rollback collision')
        shutil.copyfile(aars[name], backup)
        require(digest(backup)==prior['shas'][name], 'MPV offset rollback input drift')
        try:
            candidate = mpv_offset(src)['adopt'](
                src, root, work, aars, env, deadline, producer, libass_position(src), prior)
            require(seen.isdisjoint(candidate['added']), 'MPV offset class collision')
            require(audit(src, seen | candidate['added'], {'androidx.media3.ui.R'}) == before,
                    'HOST_MPV_OFFSET_IMPORT_INVENTORY_UNCHANGED')
        except Exception:
            require(digest(backup)==prior['shas'][name] and
                    all(digest(p)==prior['shas'][n] for n,p in aars.items() if n != name),
                    'cannot recover reviewed MPV decoder diagnostic AAR set')
            shutil.copyfile(backup, aars[name])
            require(prior['shas']=={n:digest(p) for n,p in aars.items()},
                    'MPV offset diagnostic rollback bytes drift')
            print('MPV_OFFSET_ADOPTION_ROLLBACK_PRIOR_AAR_DIAGNOSTIC_ONLY_NO_APK',flush=True)
            raise
        finally:
            backup.unlink()
        mpv_offset_state.update(candidate)
        seen.update(candidate['added'])
        print('PASS_FULL_HOST_MPV_OFFSET_IMPORT_INVENTORY_UNCHANGED',len(before),
              'EXPLICIT_IMPORTS_ONLY_NOT_NATIVE_OR_HOST_COMPILE',flush=True)

    def adopt_mpv_owner():
        prior = mpv_offset_state
        require(prior and prior['shas']=={name:digest(path) for name,path in aars.items()},
                'same-run MPV offset AAR bytes changed before file owner adoption')
        before = audit(src, seen, {'androidx.media3.ui.R'})
        name = 'lib-mpvplayer'
        backup = work / 'mpv-owner-prior.aar'
        require(not backup.exists(), 'MPV owner rollback collision')
        shutil.copyfile(aars[name], backup)
        require(digest(backup)==prior['shas'][name], 'MPV owner rollback input drift')
        try:
            candidate = mpv_owner(src)['adopt'](
                src, root, work, aars, env, deadline, producer, libass_position(src), prior)
            require(seen.isdisjoint(candidate['added']), 'MPV owner class collision')
            require(audit(src, seen | candidate['added'], {'androidx.media3.ui.R'}) == before,
                    'HOST_MPV_OWNER_IMPORT_INVENTORY_UNCHANGED')
        except Exception:
            require(digest(backup)==prior['shas'][name] and
                    all(digest(p)==prior['shas'][n] for n,p in aars.items() if n != name),
                    'cannot recover reviewed MPV decoder diagnostic AAR set')
            shutil.copyfile(backup, aars[name])
            require(prior['shas']=={n:digest(p) for n,p in aars.items()},
                    'MPV owner diagnostic rollback bytes drift')
            print('MPV_OWNER_ADOPTION_ROLLBACK_PRIOR_AAR_DIAGNOSTIC_ONLY_NO_APK',flush=True)
            raise
        finally:
            backup.unlink()
        mpv_owner_state.update(candidate)
        seen.update(candidate['added'])
        print('PASS_FULL_HOST_MPV_OWNER_IMPORT_INVENTORY_UNCHANGED',len(before),
              'EXPLICIT_IMPORTS_ONLY_NOT_NATIVE_OR_HOST_COMPILE',flush=True)

    def adopt_mpv_gpu_output():
        prior = mpv_owner_state
        require(prior and prior['shas']=={name:digest(path) for name,path in aars.items()},
                'same-run MPV owner AAR bytes changed before GPU output adoption')
        before = audit(src, seen, {'androidx.media3.ui.R'})
        name = 'lib-mpvplayer'
        backup = work / 'mpv-gpu-output-prior.aar'
        require(not backup.exists(), 'MPV GPU output rollback collision')
        shutil.copyfile(aars[name], backup)
        require(digest(backup)==prior['shas'][name], 'MPV GPU output rollback input drift')
        try:
            candidate = mpv_gpu_output(src)['adopt'](
                src, root, work, aars, env, deadline, producer, libass_position(src), prior)
            require(seen.isdisjoint(candidate['added']), 'MPV GPU output class collision')
            missing = audit(src, seen | candidate['added'], {'androidx.media3.ui.R'})
            resolved = {'androidx.media3.mpvplayer.MpvPlayer.VideoOutputOption'}
            require(resolved <= set(before) and missing == {k:v for k,v in before.items() if k not in resolved},
                    'HOST_MPV_GPU_OUTPUT_IMPORT_INVENTORY_DELTA')
        except Exception:
            require(digest(backup)==prior['shas'][name] and
                    all(digest(p)==prior['shas'][n] for n,p in aars.items() if n != name),
                    'cannot recover reviewed MPV owner diagnostic AAR set')
            shutil.copyfile(backup, aars[name])
            require(prior['shas']=={n:digest(p) for n,p in aars.items()},
                    'MPV GPU output diagnostic rollback bytes drift')
            print('MPV_GPU_OUTPUT_ADOPTION_ROLLBACK_PRIOR_AAR_DIAGNOSTIC_ONLY_NO_APK',flush=True)
            raise
        finally:
            backup.unlink()
        mpv_gpu_output_state.update(candidate)
        seen.update(candidate['added'])
        print('PASS_FULL_HOST_MPV_GPU_OUTPUT_IMPORT_DELTA',len(before),len(missing),
              'EXPLICIT_IMPORTS_ONLY_NOT_NATIVE_RUNTIME_OR_HOST_COMPILE',flush=True)

    def adopt_mpv_surface_target():
        prior = mpv_gpu_output_state
        require(prior and prior['shas']=={name:digest(path) for name,path in aars.items()},
                'same-run MPV GPU output AAR bytes changed before surface target adoption')
        before = audit(src, seen, {'androidx.media3.ui.R'})
        name = 'lib-mpvplayer'
        backup = work / 'mpv-surface-target-prior.aar'
        require(not backup.exists(), 'MPV surface target rollback collision')
        shutil.copyfile(aars[name], backup)
        require(digest(backup)==prior['shas'][name], 'MPV surface target rollback input drift')
        try:
            candidate = mpv_surface_target(src)['adopt'](
                src, root, work, aars, env, deadline, producer, libass_position(src), prior)
            require(seen.isdisjoint(candidate['added']), 'MPV surface target class collision')
            missing = audit(src, seen | candidate['added'], {'androidx.media3.ui.R'})
            require(missing == before, 'HOST_MPV_SURFACE_TARGET_IMPORT_INVENTORY_UNCHANGED')
        except Exception:
            require(digest(backup)==prior['shas'][name] and
                    all(digest(p)==prior['shas'][n] for n,p in aars.items() if n != name),
                    'cannot recover reviewed MPV GPU output diagnostic AAR set')
            shutil.copyfile(backup, aars[name])
            require(prior['shas']=={n:digest(p) for n,p in aars.items()},
                    'MPV surface target diagnostic rollback bytes drift')
            print('MPV_SURFACE_TARGET_ADOPTION_ROLLBACK_PRIOR_AAR_DIAGNOSTIC_ONLY_NO_APK',flush=True)
            raise
        finally:
            backup.unlink()
        mpv_surface_target_state.update(candidate)
        seen.update(candidate['added'])
        print('PASS_FULL_HOST_MPV_SURFACE_TARGET_IMPORT_DELTA',len(before),len(missing),
              'EXPLICIT_IMPORTS_ONLY_NOT_NATIVE_RUNTIME_OR_HOST_COMPILE',flush=True)

    def adopt_mpv_surface_attachment():
        prior = mpv_surface_target_state
        require(prior and prior['shas']=={name:digest(path) for name,path in aars.items()},
                'same-run MPV surface target AAR bytes changed before surface attachment adoption')
        before = audit(src, seen, {'androidx.media3.ui.R'})
        name = 'lib-mpvplayer'
        backup = work / 'mpv-surface-attachment-prior.aar'
        require(not backup.exists(), 'MPV surface attachment rollback collision')
        shutil.copyfile(aars[name], backup)
        require(digest(backup)==prior['shas'][name], 'MPV surface attachment rollback input drift')
        try:
            candidate = mpv_surface_attachment(src)['adopt'](
                src, root, work, aars, env, deadline, producer, libass_position(src), prior)
            require(seen.isdisjoint(candidate['added']), 'MPV surface attachment class collision')
            missing = audit(src, seen | candidate['added'], {'androidx.media3.ui.R'})
            require(missing == before, 'HOST_MPV_SURFACE_ATTACHMENT_IMPORT_INVENTORY_UNCHANGED')
        except Exception:
            require(digest(backup)==prior['shas'][name] and
                    all(digest(p)==prior['shas'][n] for n,p in aars.items() if n != name),
                    'cannot recover reviewed MPV surface target diagnostic AAR set')
            shutil.copyfile(backup, aars[name])
            require(prior['shas']=={n:digest(p) for n,p in aars.items()},
                    'MPV surface attachment diagnostic rollback bytes drift')
            print('MPV_SURFACE_ATTACHMENT_ADOPTION_ROLLBACK_PRIOR_AAR_DIAGNOSTIC_ONLY_NO_APK',flush=True)
            raise
        finally:
            backup.unlink()
        mpv_surface_attachment_state.update(candidate)
        seen.update(candidate['added'])
        print('PASS_FULL_HOST_MPV_SURFACE_ATTACHMENT_IMPORT_DELTA',len(before),len(missing),
              'EXPLICIT_IMPORTS_ONLY_NOT_NATIVE_RUNTIME_OR_HOST_COMPILE',flush=True)

    def adopt_mpv_owned_frame():
        prior = mpv_surface_attachment_state
        require(prior and prior['shas']=={name:digest(path) for name,path in aars.items()},
                'same-run MPV surface attachment AAR bytes changed before surface attachment adoption')
        before = audit(src, seen, {'androidx.media3.ui.R'})
        name = 'lib-mpvplayer'
        backup = work / 'mpv-owned-frame-prior.aar'
        require(not backup.exists(), 'MPV owned frame rollback collision')
        shutil.copyfile(aars[name], backup)
        require(digest(backup)==prior['shas'][name], 'MPV owned frame rollback input drift')
        try:
            candidate = mpv_owned_frame(src)['adopt'](
                src, root, work, aars, env, deadline, producer, libass_position(src), prior)
            require(seen.isdisjoint(candidate['added']), 'MPV owned frame class collision')
            missing = audit(src, seen | candidate['added'], {'androidx.media3.ui.R'})
            require(missing == before, 'HOST_MPV_OWNED_FRAME_IMPORT_INVENTORY_UNCHANGED')
        except Exception:
            require(digest(backup)==prior['shas'][name] and
                    all(digest(p)==prior['shas'][n] for n,p in aars.items() if n != name),
                    'cannot recover reviewed MPV surface attachment diagnostic AAR set')
            shutil.copyfile(backup, aars[name])
            require(prior['shas']=={n:digest(p) for n,p in aars.items()},
                    'MPV owned frame diagnostic rollback bytes drift')
            print('MPV_OWNED_FRAME_ADOPTION_ROLLBACK_PRIOR_AAR_DIAGNOSTIC_ONLY_NO_APK',flush=True)
            raise
        finally:
            backup.unlink()
        mpv_owned_frame_state.update(candidate)
        seen.update(candidate['added'])
        print('PASS_FULL_HOST_MPV_OWNED_FRAME_IMPORT_DELTA',len(before),len(missing),
              'EXPLICIT_IMPORTS_ONLY_NOT_NATIVE_RUNTIME_OR_HOST_COMPILE',flush=True)

    def adopt_subtitle_content():
        prior = mpv_owned_frame_state
        require(prior and prior['shas']=={name:digest(path) for name,path in aars.items()},
                'same-run MPV owned frame AAR bytes changed before subtitle content adoption')
        before = audit(src, seen, {'androidx.media3.ui.R'})
        names = ('lib-common', 'lib-exoplayer', 'lib-mpvplayer')
        backups = {name: work / ('subtitle-content-prior-' + name + '.aar') for name in names}
        require(not any(p.exists() for p in backups.values()), 'subtitle content rollback collision')
        for name, backup in backups.items():
            shutil.copyfile(aars[name], backup)
            require(digest(backup)==prior['shas'][name], 'subtitle content rollback input drift')
        try:
            candidate = subtitle_content(src)['adopt'](
                src, root, work, aars, env, deadline, producer, libass_position(src), prior)
            require(seen.isdisjoint(candidate['added']), 'subtitle content class collision')
            missing = audit(src, seen | candidate['added'], {'androidx.media3.ui.R'})
            resolved = {'androidx.media3.common.text.SubtitleContent',
                        'androidx.media3.exoplayer.text.DefaultSubtitleContentLoader',
                        'androidx.media3.mpvplayer.MpvSubtitleContentLoader'}
            require(resolved <= set(before) and missing == {k:v for k,v in before.items() if k not in resolved},
                    'HOST_SUBTITLE_CONTENT_IMPORT_INVENTORY_DELTA')
        except Exception:
            require(all(digest(p)==prior['shas'][name] for name,p in backups.items()) and
                    all(digest(p)==prior['shas'][name] for name,p in aars.items() if name not in names),
                    'cannot recover reviewed subtitle content diagnostic AAR set')
            for name, backup in backups.items():
                shutil.copyfile(backup, aars[name])
            require(prior['shas']=={name:digest(path) for name,path in aars.items()},
                    'subtitle content diagnostic rollback bytes drift')
            print('SUBTITLE_CONTENT_ADOPTION_ROLLBACK_PRIOR_AAR_DIAGNOSTIC_ONLY_NO_APK',flush=True)
            raise
        finally:
            for backup in backups.values():
                backup.unlink()
        subtitle_content_state.update(candidate)
        seen.update(candidate['added'])
        print('PASS_FULL_HOST_SUBTITLE_CONTENT_IMPORT_DELTA',len(before),len(missing),
              'EXPLICIT_IMPORTS_ONLY_NOT_TRANSCRIPT_SESSION_OR_HOST_COMPILE',flush=True)

    def adopt_subtitle_transcript():
        prior = subtitle_content_state
        require(prior and prior['shas']=={name:digest(path) for name,path in aars.items()},
                'same-run content AAR bytes changed before transcript adoption')
        before = audit(src, seen, {'androidx.media3.ui.R'})
        name = 'lib-exoplayer'
        backup = work / 'subtitle-transcript-prior-lib-exoplayer.aar'
        require(not backup.exists(), 'subtitle transcript rollback collision')
        shutil.copyfile(aars[name], backup)
        require(digest(backup)==prior['shas'][name], 'subtitle transcript rollback input drift')
        try:
            candidate = subtitle_transcript(src)['adopt'](
                src, root, work, aars, env, deadline, producer, libass_position(src), prior)
            require(seen.isdisjoint(candidate['added']), 'subtitle transcript class collision')
            missing = audit(src, seen | candidate['added'], {'androidx.media3.ui.R'})
            resolved = {'androidx.media3.exoplayer.text.SubtitleTranscript',
                        'androidx.media3.exoplayer.text.SubtitleTranscriptParserFactory',
                        'androidx.media3.exoplayer.text.SubtitleTranscriptSession'}
            require(resolved <= set(before) and missing == {k:v for k,v in before.items() if k not in resolved},
                    'HOST_SUBTITLE_TRANSCRIPT_IMPORT_INVENTORY_DELTA')
        except Exception:
            require(digest(backup)==prior['shas'][name] and
                    all(digest(p)==prior['shas'][n] for n,p in aars.items() if n != name),
                    'cannot recover reviewed transcript diagnostic AAR set')
            shutil.copyfile(backup, aars[name])
            require(prior['shas']=={n:digest(p) for n,p in aars.items()},
                    'subtitle transcript diagnostic rollback bytes drift')
            print('SUBTITLE_TRANSCRIPT_ADOPTION_ROLLBACK_PRIOR_AAR_DIAGNOSTIC_ONLY_NO_APK',flush=True)
            raise
        finally:
            backup.unlink()
        subtitle_transcript_state.update(candidate)
        seen.update(candidate['added'])
        print('PASS_FULL_HOST_SUBTITLE_TRANSCRIPT_IMPORT_DELTA',len(before),len(missing),
              'EXPLICIT_IMPORTS_ONLY_NOT_EMBEDDED_TRANSCRIPT_OR_HOST_COMPILE',flush=True)

    def adopt_content_type():
        prior = subtitle_transcript_state
        require(prior and prior['shas']=={name:digest(path) for name,path in aars.items()},
                'same-run transcript AAR bytes changed before content type adoption')
        before = audit(src, seen, {'androidx.media3.ui.R'})
        name = 'lib-exoplayer'
        backup = work / 'content-type-prior-lib-exoplayer.aar'
        require(not backup.exists(), 'content type rollback collision')
        shutil.copyfile(aars[name], backup)
        require(digest(backup)==prior['shas'][name], 'content type rollback input drift')
        try:
            candidate = content_type(src)['adopt'](
                src, root, work, aars, env, deadline, producer, libass_position(src), prior)
            require(seen.isdisjoint(candidate['added']), 'content type class collision')
            missing = audit(src, seen | candidate['added'], {'androidx.media3.ui.R'})
            resolved = {'androidx.media3.exoplayer.source.ContentTypeResolvingMediaSource'}
            require(resolved <= set(before) and missing == {k:v for k,v in before.items() if k not in resolved},
                    'HOST_CONTENT_TYPE_IMPORT_INVENTORY_DELTA')
        except Exception:
            require(digest(backup)==prior['shas'][name] and
                    all(digest(p)==prior['shas'][n] for n,p in aars.items() if n != name),
                    'cannot recover reviewed content type diagnostic AAR set')
            shutil.copyfile(backup, aars[name])
            require(prior['shas']=={n:digest(p) for n,p in aars.items()},
                    'content type diagnostic rollback bytes drift')
            print('CONTENT_TYPE_ADOPTION_ROLLBACK_PRIOR_AAR_DIAGNOSTIC_ONLY_NO_APK',flush=True)
            raise
        finally:
            backup.unlink()
        content_type_state.update(candidate)
        seen.update(candidate['added'])
        print('PASS_FULL_HOST_CONTENT_TYPE_IMPORT_DELTA',len(before),len(missing),
              'EXPLICIT_IMPORTS_ONLY_NOT_REAL_PLAYBACK_OR_HOST_COMPILE',flush=True)

    def adopt_embedded_transcript():
        prior = content_type_state
        require(prior and prior['shas']=={name:digest(path) for name,path in aars.items()},
                'same-run content type AAR bytes changed before embedded adoption')
        before = audit(src, seen, {'androidx.media3.ui.R'})
        names = ('lib-common', 'lib-exoplayer')
        backups = {name:work / ('embedded-transcript-prior-' + name + '.aar') for name in names}
        for name, backup in backups.items():
            require(not backup.exists(), 'embedded transcript rollback collision')
            shutil.copyfile(aars[name], backup)
            require(digest(backup)==prior['shas'][name], 'embedded rollback input drift')
        try:
            candidate = embedded_transcript(src)['adopt'](
                src, root, work, aars, env, deadline, producer, libass_position(src), prior, backups)
            require(seen.isdisjoint(candidate['added']), 'embedded transcript class collision')
            require(audit(src, seen | candidate['added'], {'androidx.media3.ui.R'}) == before,
                    'HOST_EMBEDDED_TRANSCRIPT_IMPORT_INVENTORY_UNCHANGED')
        except Exception:
            require(all(digest(p)==prior['shas'][n] for n,p in backups.items()) and
                    all(digest(p)==prior['shas'][n] for n,p in aars.items() if n not in names),
                    'cannot recover reviewed embedded diagnostic AAR set')
            for name, backup in backups.items():
                shutil.copyfile(backup, aars[name])
            require(prior['shas']=={n:digest(p) for n,p in aars.items()},
                    'embedded diagnostic rollback bytes drift')
            print('EMBEDDED_TRANSCRIPT_ADOPTION_ROLLBACK_PRIOR_AAR_DIAGNOSTIC_ONLY_NO_APK',flush=True)
            raise
        finally:
            for backup in backups.values():
                backup.unlink()
        embedded_transcript_state.update(candidate)
        seen.update(candidate['added'])
        print('PASS_FULL_HOST_EMBEDDED_TRANSCRIPT_IMPORT_INVENTORY_UNCHANGED',len(before),
              'NO_JAVAC_DIAGNOSTIC_REDUCTION',flush=True)

    def adopt_libass_route():
        prior = embedded_transcript_state
        require(prior and prior['shas']=={n:digest(p) for n,p in aars.items()},
                'same-run embedded AAR bytes changed before libass route')
        before = audit(src, seen, {'androidx.media3.ui.R'})
        name = 'lib-exoplayer'
        backup = work / 'libass-route-prior-exoplayer.aar'
        require(not backup.exists(), 'libass route rollback collision')
        shutil.copyfile(aars[name], backup)
        require(digest(backup)==prior['shas'][name], 'libass route rollback input drift')
        try:
            candidate = libass_route(src)['adopt'](
                src, root, work, aars, env, deadline, producer, libass_position(src), prior)
            require(seen.isdisjoint(candidate['added']) and candidate['removed'] <= seen,
                    'libass route class inventory')
            require(audit(src, (seen - candidate['removed']) | candidate['added'], {'androidx.media3.ui.R'}) == before,
                    'HOST_LIBASS_ROUTE_IMPORT_INVENTORY_UNCHANGED')
        except Exception:
            require(digest(backup)==prior['shas'][name] and
                    all(digest(p)==prior['shas'][n] for n,p in aars.items() if n != name),
                    'cannot recover exact prior libass route AARs')
            shutil.copyfile(backup, aars[name])
            require(prior['shas']=={n:digest(p) for n,p in aars.items()}, 'libass route rollback drift')
            print('LIBASS_ROUTE_ADOPTION_ROLLBACK_PRIOR_AAR_DIAGNOSTIC_ONLY_NO_APK', flush=True)
            raise
        finally:
            backup.unlink()
        libass_route_state.update(candidate)
        seen.difference_update(candidate['removed'])
        seen.update(candidate['added'])
        print('PASS_FULL_HOST_LIBASS_ROUTE_IMPORT_INVENTORY_UNCHANGED',len(before),
              'NO_JAVAC_DIAGNOSTIC_REDUCTION',flush=True)

    def adopt_subtitle_presentation():
        prior = libass_route_state
        require(prior and prior['shas']=={n:digest(p) for n,p in aars.items()},
                'same-run libass route AAR bytes changed before subtitle presentation')
        before = audit(src, seen, {'androidx.media3.ui.R'})
        name = 'lib-exoplayer'
        backup = work / 'subtitle-presentation-prior-exoplayer.aar'
        require(not backup.exists(), 'subtitle presentation rollback collision')
        shutil.copyfile(aars[name], backup)
        require(digest(backup)==prior['shas'][name], 'subtitle presentation rollback input drift')
        try:
            candidate = subtitle_presentation(src)['adopt'](
                src, root, work, aars, env, deadline, producer, libass_position(src), prior)
            require(seen.isdisjoint(candidate['added']), 'subtitle presentation class inventory')
            require(audit(src, seen | candidate['added'], {'androidx.media3.ui.R'}) == before,
                    'HOST_SUBTITLE_PRESENTATION_IMPORT_INVENTORY_UNCHANGED')
        except Exception:
            require(digest(backup)==prior['shas'][name] and
                    all(digest(p)==prior['shas'][n] for n,p in aars.items() if n != name),
                    'cannot recover exact prior subtitle presentation AARs')
            shutil.copyfile(backup, aars[name])
            require(prior['shas']=={n:digest(p) for n,p in aars.items()}, 'subtitle presentation rollback drift')
            print('SUBTITLE_PRESENTATION_ADOPTION_ROLLBACK_PRIOR_AAR_DIAGNOSTIC_ONLY_NO_APK', flush=True)
            raise
        finally:
            backup.unlink()
        subtitle_presentation_state.update(candidate)
        seen.update(candidate['added'])
        print('PASS_FULL_HOST_SUBTITLE_PRESENTATION_IMPORT_INVENTORY_UNCHANGED',len(before),
              'NO_JAVAC_DIAGNOSTIC_REDUCTION',flush=True)

    def adopt_ordinary_cue():
        prior = subtitle_presentation_state
        require(prior and prior['shas']=={n:digest(p) for n,p in aars.items()},
                'same-run subtitle presentation AAR bytes changed before ordinary cue')
        before = audit(src, seen, {'androidx.media3.ui.R'})
        name = 'lib-exoplayer'
        backup = work / 'ordinary-cue-prior-exoplayer.aar'
        require(not backup.exists(), 'ordinary cue rollback collision')
        shutil.copyfile(aars[name], backup)
        require(digest(backup)==prior['shas'][name], 'ordinary cue rollback input drift')
        try:
            candidate = ordinary_cue(src)['adopt'](
                src, root, work, aars, env, deadline, producer, libass_position(src), prior)
            require(seen.isdisjoint(candidate['added']), 'ordinary cue class inventory')
            require(audit(src, seen | candidate['added'], {'androidx.media3.ui.R'}) == before,
                    'HOST_ORDINARY_CUE_IMPORT_INVENTORY_UNCHANGED')
        except Exception:
            require(digest(backup)==prior['shas'][name] and
                    all(digest(p)==prior['shas'][n] for n,p in aars.items() if n != name),
                    'cannot recover exact prior ordinary cue AARs')
            shutil.copyfile(backup, aars[name])
            require(prior['shas']=={n:digest(p) for n,p in aars.items()}, 'ordinary cue rollback drift')
            print('ORDINARY_CUE_ADOPTION_ROLLBACK_PRIOR_AAR_DIAGNOSTIC_ONLY_NO_APK', flush=True)
            raise
        finally:
            backup.unlink()
        ordinary_cue_state.update(candidate)
        seen.update(candidate['added'])
        print('PASS_FULL_HOST_ORDINARY_CUE_IMPORT_INVENTORY_UNCHANGED',len(before),
              'NO_JAVAC_DIAGNOSTIC_REDUCTION',flush=True)

    def adopt_libass_view():
        prior = ordinary_cue_state
        require(prior and prior['shas']=={n:digest(p) for n,p in aars.items()},
                'same-run ordinary cue AAR bytes changed before view')
        before = audit(src, seen, {'androidx.media3.ui.R'})
        name = 'lib-ui'
        backup = work / 'libass-view-prior-ui.aar'
        require(not backup.exists(), 'libass view rollback collision')
        shutil.copyfile(aars[name], backup)
        require(digest(backup)==prior['shas'][name], 'libass view rollback input drift')
        try:
            candidate = libass_view(src)['adopt'](
                src, root, work, aars, env, deadline, producer, libass_position(src), prior)
            require(seen.isdisjoint(candidate['added']), 'libass view class inventory')
            resolved = {'androidx.media3.ui.libass.LibassPlayerViewController'}
            require(resolved <= set(before) and
                    audit(src, seen | candidate['added'], {'androidx.media3.ui.R'}) ==
                    {k: v for k, v in before.items() if k not in resolved},
                    'HOST_LIBASS_VIEW_IMPORT_INVENTORY_DELTA')
        except Exception:
            require(digest(backup)==prior['shas'][name] and
                    all(digest(p)==prior['shas'][n] for n,p in aars.items() if n != name),
                    'cannot recover exact prior libass view AARs')
            shutil.copyfile(backup, aars[name])
            require(prior['shas']=={n:digest(p) for n,p in aars.items()}, 'libass view rollback drift')
            print('LIBASS_VIEW_ADOPTION_ROLLBACK_PRIOR_AAR_DIAGNOSTIC_ONLY_NO_APK', flush=True)
            raise
        finally:
            backup.unlink()
        libass_view_state.update(candidate)
        seen.update(candidate['added'])
        print('PASS_FULL_HOST_LIBASS_VIEW_IMPORT_DELTA',len(before),len(before)-1,
              'EXPLICIT_IMPORTS_ONLY_NOT_APP_COMPILE',flush=True)

    def adopt_backend_image():
        prior = libass_view_state
        require(prior and prior['shas']=={n:digest(p) for n,p in aars.items()},
                'same-run view AAR bytes changed before backend image')
        before = audit(src, seen, {'androidx.media3.ui.R'})
        name = 'lib-ui'
        backup = work / 'backend-image-prior-ui.aar'
        require(not backup.exists(), 'backend image rollback collision')
        shutil.copyfile(aars[name], backup)
        require(digest(backup)==prior['shas'][name], 'backend image rollback input drift')
        try:
            candidate = backend_image(src)['adopt'](
                src, root, work, aars, env, deadline, producer, libass_position(src), prior)
            require(seen.isdisjoint(candidate['added']), 'backend image class collision')
            require(audit(src, seen | candidate['added'], {'androidx.media3.ui.R'}) == before,
                    'HOST_BACKEND_IMAGE_IMPORT_INVENTORY_UNCHANGED')
        except Exception:
            require(digest(backup)==prior['shas'][name] and
                    all(digest(p)==prior['shas'][n] for n,p in aars.items() if n != name),
                    'cannot recover exact prior backend image AARs')
            shutil.copyfile(backup, aars[name])
            require(prior['shas']=={n:digest(p) for n,p in aars.items()}, 'backend image rollback drift')
            print('BACKEND_IMAGE_ADOPTION_ROLLBACK_PRIOR_AAR_DIAGNOSTIC_ONLY_NO_APK', flush=True)
            raise
        finally:
            backup.unlink()
        backend_image_state.update(candidate)
        seen.update(candidate['added'])
        print('PASS_FULL_HOST_BACKEND_IMAGE_IMPORT_INVENTORY_UNCHANGED',len(before),
              'EXPLICIT_IMPORTS_ONLY_NOT_APP_COMPILE',flush=True)

    def adopt_iso_disc_preparation():
        # Independent of the later UI adaptations, but after the last Exo source projection.
        prior = backend_image_state or libass_view_state or ordinary_cue_state
        require(prior and prior['shas']=={n:digest(p) for n,p in aars.items()},
                'same-run reviewed AAR bytes changed before ISO disc preparation')
        before = audit(src, seen, {'androidx.media3.ui.R'})
        name = 'lib-exoplayer'
        backup = work / 'iso-disc-preparation-prior.aar'
        require(not backup.exists(), 'ISO disc preparation rollback collision')
        shutil.copyfile(aars[name], backup)
        require(digest(backup)==prior['shas'][name], 'ISO disc preparation rollback input drift')
        try:
            candidate = iso_disc_preparation(src)['adopt'](
                src, root, work, aars, env, deadline, producer, libass_position(src), prior)
            require(seen.isdisjoint(candidate['added']) and
                    'androidx/media3/exoplayer/source/iso/IsoDiscPreparation.class' in candidate['added'],
                    'ISO disc preparation class collision or relocated class absent')
            missing = audit(src, seen | candidate['added'], {'androidx.media3.ui.R'})
            resolved = {'androidx.media3.exoplayer.iso.IsoDiscPreparation'}
            require(resolved <= set(before) and missing == {k:v for k,v in before.items() if k not in resolved},
                    'HOST_ISO_DISC_PREPARATION_IMPORT_INVENTORY_DELTA')
        except Exception:
            require(digest(backup)==prior['shas'][name] and
                    all(digest(p)==prior['shas'][n] for n,p in aars.items() if n != name),
                    'cannot recover exact prior ISO disc preparation AARs')
            shutil.copyfile(backup, aars[name])
            require(prior['shas']=={n:digest(p) for n,p in aars.items()}, 'ISO disc preparation rollback drift')
            print('ISO_DISC_PREPARATION_ROLLBACK_PRIOR_AAR_DIAGNOSTIC_ONLY_NO_APK', flush=True)
            raise
        finally:
            backup.unlink()
        iso_disc_preparation_state.update(candidate)
        seen.update(candidate['added'])
        print('PASS_FULL_HOST_ISO_DISC_PREPARATION_IMPORT_DELTA',len(before),len(missing),
              'EXPLICIT_IMPORTS_ONLY_NOT_DISC_NAVIGATION_OR_APP_COMPILE',flush=True)

    def adopt_exo_decoder():
        prior = iso_disc_preparation_state
        require(prior and prior['shas']=={n:digest(p) for n,p in aars.items()},
                'same-run reviewed AAR bytes changed before Exo decoder adoption')
        before = audit(src, seen, {'androidx.media3.ui.R'})
        name = 'lib-exoplayer'
        backup = work / 'exo-decoder-prior.aar'
        require(not backup.exists(), 'Exo decoder rollback collision')
        shutil.copyfile(aars[name], backup)
        require(digest(backup)==prior['shas'][name], 'Exo decoder rollback input drift')
        try:
            candidate = exo_decoder(src)['adopt'](
                src, root, work, aars, env, deadline, producer, libass_position(src), prior)
            require(seen.isdisjoint(candidate['added']), 'Exo decoder class collision')
            missing = audit(src, seen | candidate['added'], {'androidx.media3.ui.R'})
            resolved = {'androidx.media3.exoplayer.DecoderManager', 'androidx.media3.exoplayer.DecoderMode'}
            require(resolved <= set(before) and missing == {k:v for k,v in before.items() if k not in resolved},
                    'HOST_EXO_DECODER_IMPORT_INVENTORY_DELTA')
        except Exception:
            require(digest(backup)==prior['shas'][name] and
                    all(digest(p)==prior['shas'][n] for n,p in aars.items() if n != name),
                    'cannot recover exact prior Exo decoder AARs')
            shutil.copyfile(backup, aars[name])
            require(prior['shas']=={n:digest(p) for n,p in aars.items()}, 'Exo decoder rollback drift')
            print('EXO_DECODER_ROLLBACK_PRIOR_AAR_DIAGNOSTIC_ONLY_NO_APK', flush=True)
            raise
        finally:
            backup.unlink()
        exo_decoder_state.update(candidate)
        seen.update(candidate['added'])
        print('PASS_FULL_HOST_EXO_DECODER_IMPORT_DELTA',len(before),len(missing),
              'EXPLICIT_IMPORTS_ONLY_NOT_CODEC_RUNTIME_OR_APP_COMPILE',flush=True)

    def adopt_mpv_geometry():
        prior = hdmv_state or exo_decoder_state
        require(prior and prior['shas']=={n:digest(p) for n,p in aars.items()},
                'same-run reviewed AAR bytes changed before MPV geometry adoption')
        before = audit(src, seen, {'androidx.media3.ui.R'})
        names = ('lib-common', 'lib-mpvplayer', 'lib-ui')
        backups = {n:work / ('mpv-geometry-prior-'+n+'.aar') for n in names}
        require(all(not p.exists() for p in backups.values()), 'MPV geometry rollback collision')
        for n,p in backups.items():
            shutil.copyfile(aars[n],p)
            require(digest(p)==prior['shas'][n], 'MPV geometry rollback input drift')
        try:
            candidate = mpv_owned_geometry(src)['adopt'](
                src, root, work, aars, env, deadline, producer, libass_position(src), prior)
            require(seen.isdisjoint(candidate['added']), 'MPV geometry class collision')
            missing = audit(src, seen | candidate['added'], {'androidx.media3.ui.R'})
            require(missing==before, 'MPV geometry explicit import inventory drift')
        except Exception:
            require(all(digest(p)==prior['shas'][n] for n,p in backups.items()) and
                    all(digest(p)==prior['shas'][n] for n,p in aars.items() if n not in names),
                    'cannot recover exact prior MPV geometry AARs')
            for n,p in backups.items(): shutil.copyfile(p,aars[n])
            require(prior['shas']=={n:digest(p) for n,p in aars.items()}, 'MPV geometry rollback drift')
            print('MPV_GEOMETRY_ROLLBACK_PRIOR_AAR_DIAGNOSTIC_ONLY_NO_APK',flush=True)
            raise
        finally:
            for p in backups.values(): p.unlink()
        mpv_geometry_state.update(candidate)
        seen.update(candidate['added'])
        print('PASS_FULL_HOST_MPV_GEOMETRY_IMPORT_INVENTORY',len(before),len(missing),
              'EXPLICIT_IMPORTS_ONLY_NOT_DEVICE_GEOMETRY',flush=True)

    def adopt_mpv_disc_stream():
        prior = mpv_geometry_state
        require(prior and prior['shas']=={n:digest(p) for n,p in aars.items()},
                'same-run reviewed AAR bytes changed before MPV disc stream adoption')
        before = audit(src, seen, {'androidx.media3.ui.R'})
        names = ('lib-datasource', 'lib-mpvplayer')
        backups = {n:work / ('mpv-disc-prior-'+n+'.aar') for n in names}
        require(all(not p.exists() for p in backups.values()), 'MPV disc rollback collision')
        for n,p in backups.items():
            shutil.copyfile(aars[n],p)
            require(digest(p)==prior['shas'][n], 'MPV disc rollback input drift')
        try:
            candidate = mpv_disc_stream(src)['adopt'](
                src, root, work, aars, env, deadline, producer, libass_position(src), prior)
            require(seen.isdisjoint(candidate['added']), 'MPV disc class collision')
            missing = audit(src, seen | candidate['added'], {'androidx.media3.ui.R'})
            require(missing==before, 'MPV disc explicit import inventory drift')
        except Exception:
            require(all(digest(p)==prior['shas'][n] for n,p in backups.items()) and
                    all(digest(p)==prior['shas'][n] for n,p in aars.items() if n not in names),
                    'cannot recover exact prior MPV disc AARs')
            for n,p in backups.items(): shutil.copyfile(p,aars[n])
            require(prior['shas']=={n:digest(p) for n,p in aars.items()}, 'MPV disc rollback drift')
            print('MPV_DISC_ROLLBACK_PRIOR_AAR_DIAGNOSTIC_ONLY_NO_APK',flush=True)
            raise
        finally:
            for p in backups.values(): p.unlink()
        mpv_disc_state.update(candidate)
        seen.update(candidate['added'])
        print('PASS_FULL_HOST_MPV_DISC_IMPORT_INVENTORY',len(before),len(missing),
              'EXPLICIT_IMPORTS_ONLY_NOT_DEVICE_DISC_PLAYBACK',flush=True)

    def adopt_mpv_dynamic():
        prior = mpv_disc_state
        require(prior and prior['shas'] == {n:digest(p) for n,p in aars.items()},
                'same-run reviewed AAR bytes changed before dynamic normalization adoption')
        before = audit(src, seen, {'androidx.media3.ui.R'})
        name = 'lib-mpvplayer'
        backup = work / 'mpv-dynamic-prior.aar'
        require(not backup.exists(), 'MPV dynamic rollback collision')
        shutil.copyfile(aars[name], backup)
        require(digest(backup) == prior['shas'][name], 'MPV dynamic rollback input drift')
        try:
            candidate = mpv_dynamic(src)['adopt'](
                src, root, work, aars, env, deadline, producer, libass_position(src), prior)
            require(not candidate['added'] and audit(src, seen, {'androidx.media3.ui.R'}) == before,
                    'MPV dynamic explicit import inventory drift')
        except Exception:
            require(digest(backup) == prior['shas'][name] and
                    all(digest(p) == prior['shas'][n] for n,p in aars.items() if n != name),
                    'cannot recover exact prior MPV dynamic AAR')
            shutil.copyfile(backup, aars[name])
            require(prior['shas'] == {n:digest(p) for n,p in aars.items()}, 'MPV dynamic rollback drift')
            print('MPV_DYNAMIC_ROLLBACK_PRIOR_AAR_DIAGNOSTIC_ONLY_NO_APK', flush=True)
            raise
        finally:
            backup.unlink()
        mpv_dynamic_state.update(candidate)
        print('PASS_FULL_HOST_MPV_DYNAMIC_IMPORT_INVENTORY', len(before),
              'EXPLICIT_IMPORTS_ONLY_NOT_DEVICE_AUDIO', flush=True)

    def adopt_mpv_subtitle_layout():
        prior = mpv_dynamic_state
        require(prior and prior['shas'] == {n:digest(p) for n,p in aars.items()},
                'same-run reviewed AAR bytes changed before MPV subtitle layout adoption')
        before = audit(src, seen, {'androidx.media3.ui.R'})
        name = 'lib-mpvplayer'
        backup = work / 'mpv-subtitle-layout-prior.aar'
        require(not backup.exists(), 'MPV subtitle layout rollback collision')
        shutil.copyfile(aars[name], backup)
        require(digest(backup) == prior['shas'][name], 'MPV subtitle layout rollback input drift')
        try:
            candidate = mpv_subtitle_layout(src)['adopt'](
                src, root, work, aars, env, deadline, producer, libass_position(src), prior)
            require(not candidate['added'] and audit(src, seen, {'androidx.media3.ui.R'}) == before,
                    'MPV subtitle layout explicit import inventory drift')
        except Exception:
            require(digest(backup) == prior['shas'][name] and
                    all(digest(p) == prior['shas'][n] for n,p in aars.items() if n != name),
                    'cannot recover exact prior MPV subtitle layout AAR')
            shutil.copyfile(backup, aars[name])
            require(prior['shas'] == {n:digest(p) for n,p in aars.items()}, 'MPV subtitle layout rollback drift')
            print('MPV_SUBTITLE_LAYOUT_ROLLBACK_PRIOR_AAR_DIAGNOSTIC_ONLY_NO_APK', flush=True)
            raise
        finally:
            backup.unlink()
        mpv_subtitle_layout_state.update(candidate)
        print('PASS_FULL_HOST_MPV_SUBTITLE_LAYOUT_IMPORT_INVENTORY', len(before),
              'EXPLICIT_IMPORTS_ONLY_NOT_DEVICE_SUBTITLE_RENDERING', flush=True)

    def adopt_mpv_subtitle_session():
        prior = mpv_subtitle_layout_state
        require(prior and prior['shas']=={n:digest(p) for n,p in aars.items()},
                'same-run reviewed AAR bytes changed before MPV subtitle session adoption')
        before = audit(src, seen, {'androidx.media3.ui.R'})
        names = ('lib-exoplayer', 'lib-mpvplayer')
        backups = {n:work / ('mpv-subtitle-session-prior-'+n+'.aar') for n in names}
        require(all(not p.exists() for p in backups.values()), 'MPV subtitle session rollback collision')
        for n,p in backups.items():
            shutil.copyfile(aars[n],p)
            require(digest(p)==prior['shas'][n], 'MPV subtitle session rollback input drift')
        try:
            candidate = mpv_subtitle_session(src)['adopt'](
                src, root, work, aars, env, deadline, producer, libass_position(src), prior)
            require(seen.isdisjoint(candidate['added']), 'MPV subtitle session class collision')
            missing = audit(src, seen | candidate['added'], {'androidx.media3.ui.R'})
            require(missing==before, 'MPV subtitle session explicit import inventory drift')
        except Exception:
            require(all(digest(p)==prior['shas'][n] for n,p in backups.items()) and
                    all(digest(p)==prior['shas'][n] for n,p in aars.items() if n not in names),
                    'cannot recover exact prior MPV subtitle session AARs')
            for n,p in backups.items(): shutil.copyfile(p,aars[n])
            require(prior['shas']=={n:digest(p) for n,p in aars.items()}, 'MPV subtitle session rollback drift')
            print('MPV_SUBTITLE_SESSION_ROLLBACK_PRIOR_AAR_DIAGNOSTIC_ONLY_NO_APK',flush=True)
            raise
        finally:
            for p in backups.values(): p.unlink()
        mpv_subtitle_session_state.update(candidate)
        seen.update(candidate['added'])
        print('PASS_FULL_HOST_MPV_SUBTITLE_SESSION_IMPORT_INVENTORY',len(before),len(missing),
              'EXPLICIT_IMPORTS_ONLY_NOT_DEVICE_SUBTITLE_SELECTION',flush=True)

    def adopt_mpv_log_mode():
        prior = mpv_subtitle_session_state
        require(prior and prior['shas']=={n:digest(p) for n,p in aars.items()},
                'same-run reviewed AAR bytes changed before MPV log mode adoption')
        before = audit(src, seen, {'androidx.media3.ui.R'})
        name = 'lib-mpvplayer'
        backup = work / 'mpv-log-mode-prior.aar'
        require(not backup.exists(), 'MPV log mode rollback collision')
        shutil.copyfile(aars[name],backup)
        require(digest(backup)==prior['shas'][name], 'MPV log mode rollback input drift')
        try:
            candidate = mpv_log_mode(src)['adopt'](
                src, root, work, aars, env, deadline, producer, libass_position(src), prior)
            require(not candidate['added'] and audit(src, seen, {'androidx.media3.ui.R'})==before,
                    'MPV log mode explicit import inventory drift')
        except Exception:
            require(digest(backup)==prior['shas'][name] and
                    all(digest(p)==prior['shas'][n] for n,p in aars.items() if n!=name),
                    'cannot recover exact prior MPV log mode AAR')
            shutil.copyfile(backup,aars[name])
            require(prior['shas']=={n:digest(p) for n,p in aars.items()}, 'MPV log mode rollback drift')
            print('MPV_LOG_MODE_ROLLBACK_PRIOR_AAR_DIAGNOSTIC_ONLY_NO_APK',flush=True)
            raise
        finally:
            backup.unlink()
        mpv_log_mode_state.update(candidate)
        print('PASS_FULL_HOST_MPV_LOG_MODE_IMPORT_INVENTORY',len(before),
              'EXPLICIT_IMPORTS_ONLY_NOT_DEVICE_LOGGING',flush=True)

    def adopt_mpv_deferred_seek():
        prior = mpv_log_mode_state
        require(prior and prior['shas']=={n:digest(p) for n,p in aars.items()},
                'same-run reviewed AAR bytes changed before MPV deferred seek adoption')
        before = audit(src, seen, {'androidx.media3.ui.R'})
        name = 'lib-mpvplayer'
        backup = work / 'mpv-deferred-seek-prior.aar'
        require(not backup.exists(), 'MPV deferred seek rollback collision')
        shutil.copyfile(aars[name],backup)
        require(digest(backup)==prior['shas'][name], 'MPV deferred seek rollback input drift')
        try:
            candidate = mpv_deferred_seek(src)['adopt'](
                src, root, work, aars, env, deadline, producer, libass_position(src), prior)
            require(not candidate['added'] and audit(src, seen, {'androidx.media3.ui.R'})==before,
                    'MPV deferred seek explicit import inventory drift')
        except Exception:
            require(digest(backup)==prior['shas'][name] and
                    all(digest(p)==prior['shas'][n] for n,p in aars.items() if n!=name),
                    'cannot recover exact prior MPV deferred seek AAR')
            shutil.copyfile(backup,aars[name])
            require(prior['shas']=={n:digest(p) for n,p in aars.items()}, 'MPV deferred seek rollback drift')
            print('MPV_DEFERRED_SEEK_ROLLBACK_PRIOR_AAR_DIAGNOSTIC_ONLY_NO_APK',flush=True)
            raise
        finally:
            backup.unlink()
        mpv_deferred_seek_state.update(candidate)
        print('PASS_FULL_HOST_MPV_DEFERRED_SEEK_IMPORT_INVENTORY',len(before),
              'EXPLICIT_IMPORTS_ONLY_NOT_DEVICE_SEEK',flush=True)

    def adopt_mpv_disc_menu_state():
        prior = mpv_deferred_seek_state
        require(prior and prior['shas']=={n:digest(p) for n,p in aars.items()},
                'same-run reviewed AAR bytes changed before menu state adoption')
        before = audit(src, seen, {'androidx.media3.ui.R'})
        names = ('lib-common', 'lib-mpvplayer', 'lib-ui')
        backups = {n: work / ('menu-state-prior-' + n + '.aar') for n in names}
        for name, backup in backups.items():
            require(not backup.exists(), 'menu state rollback collision')
            shutil.copyfile(aars[name], backup)
            require(digest(backup)==prior['shas'][name], 'menu state rollback identity')
        try:
            candidate = mpv_disc_menu_state(src)['adopt'](
                src, root, work, aars, env, deadline, producer, libass_position(src), prior)
            resolved = {'androidx.media3.common.DiscMenuState', 'androidx.media3.common.DiscMenuController'}
            require(resolved <= set(before) and seen.isdisjoint(candidate['added'])
                    and audit(src, seen | candidate['added'], {'androidx.media3.ui.R'})
                        == {k:v for k,v in before.items() if k not in resolved},
                    'menu state exact import inventory')
        except Exception:
            require(all(digest(backups[n])==prior['shas'][n] for n in names)
                    and all(digest(p)==prior['shas'][n] for n,p in aars.items() if n not in names),
                    'cannot recover exact prior menu state AAR set')
            for n, backup in backups.items():
                shutil.copyfile(backup, aars[n])
            require(prior['shas']=={n:digest(p) for n,p in aars.items()}, 'menu state rollback drift')
            print('MPV_DISC_MENU_STATE_ROLLBACK_DIAGNOSTIC_ONLY_NO_APK', flush=True)
            raise
        finally:
            for backup in backups.values():
                backup.unlink()
        mpv_disc_menu_state_result.update(candidate)
        seen.update(candidate['added'])
        print('PASS_FULL_HOST_MPV_DISC_MENU_STATE_COMMAND_IMPORT_DELTA', len(before), len(before)-2,
              'NOT_DEVICE_MENU_OR_EXO_NAVIGATION', flush=True)

    def adopt_hdmv_transport():
        # Use the independently witnessed Exo stage before later MPV builds.
        prior = exo_decoder_state
        helper = android_hdmv(src)
        require(prior and seen.isdisjoint(helper['CLASSES']) and
                all(('exoplayer', abi, helper['LIB']) not in expected for abi in ABIS),
                'HDMV prior AAR/class/native ownership')
        # No TV consumer import is claimed resolved by adding a transport.
        require(audit(src, seen | helper['CLASSES'], {'androidx.media3.ui.R'}) ==
                audit(src, seen, {'androidx.media3.ui.R'}), 'HDMV transport import boundary')
        candidate = helper['adopt'](src, root, work, aars, env, deadline, producer,
                                   libass_position(src), prior, native_disc)
        hdmv_state.update(candidate)
        seen.update(candidate['added'])
        expected.update(candidate['expected'])

    def compile_host():
        # The copied app also consumes the exact live-danmaku overlay; do
        # not compile against an unreviewed or partially adopted AAR set.
        reviewed = mpv_disc_menu_state_result or mpv_deferred_seek_state or mpv_log_mode_state or mpv_subtitle_session_state or mpv_subtitle_layout_state or mpv_dynamic_state or mpv_disc_state or mpv_geometry_state or hdmv_state or exo_decoder_state or iso_disc_preparation_state or backend_image_state or libass_view_state or ordinary_cue_state or subtitle_presentation_state or libass_route_state or embedded_transcript_state or content_type_state or subtitle_transcript_state or subtitle_content_state or mpv_owned_frame_state or mpv_surface_attachment_state or mpv_surface_target_state or mpv_gpu_output_state or mpv_owner_state or mpv_offset_state or mpv_decoder_state or mpv_config_state or ass_state or vod_state or video_state
        require(reviewed and reviewed['shas']=={name:digest(path) for name,path in aars.items()},
                'same-run structurally reviewed AAR bytes changed before host compile')
        if failures:
            print('HOST_ACTUAL_COMPILE_DIAGNOSTIC_ONLY_UNCLOSED_GATES',
                  ','.join(failures), 'NO_HOST_APK_APPROVAL', flush=True)
        compile_deadline = host_deadline
        if not host_javac and not failures:
            budget = runpy.run_path(str(fixed(src, 'migration/host-javac-scope.py', HOST_JAVAC_POLICY)))
            compile_deadline = budget['host_compile_window'](host_deadline, time.monotonic())
        if scoped_gradle is not None:
            scoped_gradle.stop()
        if host_javac:
            complete = not failures and bool(mpv_disc_menu_state_result) and bool(hdmv_state)
            print('HOST_JAVAC_SCOPE_INPUTS', 'COMPLETE_STRUCTURAL_CHAIN' if complete else
                  'PARTIAL_REVIEWED_AARS_DIAGNOSTIC_ONLY', flush=True)
            if not complete and not failures:
                failures.append('HOST_JAVAC_SCOPE_INCOMPLETE_STRUCTURAL_CHAIN')
        host_state['root']=compile_host_candidate(src, work, host, aars, retained, env, compile_deadline, producer,
                                                   native_route_ready=bool(libass_route_state),
                                                   native_view_ready=bool(libass_view_state),
                                                    menu_state_ready=bool(mpv_disc_menu_state_result),
                                                    iso_route_ready=bool(iso_disc_preparation_state),
                                                    host_javac=host_javac,
                                                    startup_api=mpv_disc_menu_state_result.get('startup_api'),
                                                    qualify_native_inputs=not failures and not host_javac,
                                                    readelf=readelf)
        if not host_javac and not failures:
            producer['budget_timeout'](compile_deadline, 120, 'full-host-actual-compile', completed=True)

    def scoped_support(label):
        # Preserve non-Robolectric work from the two combined validation gates.
        before = {n: digest(p) for n, p in aars.items()}
        if label == 'AUDIO_EFFECTS_ADOPTION':
            jar = work / 'verified-pcm-common.jar'
            require(before['lib-common'] == '2018d2a01368eded120ea87665df0499e283a03d8a2d350ae13a04fb33725292'
                    and jar.read_bytes() == audio_adoption(src)['archive'](aars['lib-common'])[0],
                    'scoped PCM host contract input drift')
            audio_effects(src)['host_contract'](src, work, jar, env, deadline, producer)
        elif label == 'ISO_URI_SDR_SOURCE_ADOPTION':
            require(ports_state['shas'] == before and not ports_state['independent_failures'],
                    'scoped ISO/SDR independent source gates unclosed')
            media_ports(src)['compile_host_video'](src, root, work, aars, env, deadline, producer)
        else:
            raise RuntimeError('unknown scoped support gate')
        require(before == {n: digest(p) for n, p in aars.items()}, 'scoped support AAR drift')
        print('HOST_JAVAC_SCOPE_SUPPORT_PASS', label, 'NON_ROBOLECTRIC_ONLY', flush=True)

    gates = (
        ('MPV_UNSIGNED_APK', lambda: build_mpv_apks(src, work, host, expected, env, deadline, producer, readelf)),
        ('PUBLIC_MEDIA_EXTENSION', lambda: extend_media(src, root, work, aars, seen, env, deadline, media, producer)),
        ('AUDIO_SOURCE_ADOPTION', lambda: audio_adoption(src)['adopt'](
            src, root, work, aars, seen, env, deadline, media, producer)),
        ('AUDIO_EFFECTS_AAR_REPRODUCTION', lambda: audio_effects(src)['adopt_full'](
            src, root, work, aars, seen, env, deadline, media, producer)),
        ('AUDIO_EFFECTS_ADOPTION', lambda: audio_effects(src)['verify_full'](
            src, root, work, aars, env, deadline, producer)),
        ('ISO_URI_SDR_AAR_REPRODUCTION', reproduce_ports),
        ('ISO_URI_SDR_SOURCE_ADOPTION', lambda: media_ports(src)['verify_full'](
            src, root, work, aars, env, deadline, producer, ports_state)),
        ('AUDIO_EQUALIZER_SOURCE_ADOPTION',adopt_equalizer),
        ('ISO_SUBTITLE_AAR_REPRODUCTION',adopt_iso_subtitle),
        ('ISO_SUBTITLE_ADOPTION',lambda:iso_subtitle(src)['verify'](
            src,root,work,aars,env,deadline,producer,iso_subtitle_state)),
        ('LIBASS_FONT_CONFIG_ADOPTION', adopt_libass_font),
        ('LIBASS_POSITION_ADOPTION', adopt_libass_position),
        ('LIBASS_SESSION_ADOPTION', adopt_libass_session),
        ('SECONDARY_TEXT_ANDROID_JUNIT', lambda: libass_position(src)['selection_helper'](src)['verify'](
            src, root, work, aars, env, deadline, producer, libass_position(src), session_state)),
        ('LIBASS_SESSION_ANDROID_JUNIT', lambda: libass_session(src)['verify'](
            src, root, work, aars, env, deadline, producer, libass_position(src), session_state)),
        ('HOST_UI_ADOPTION', adopt_host_ui),
        ('HOST_UI_ANDROID_JUNIT', lambda: host_ui(src)['verify'](
            src, root, work, aars, env, deadline, producer, libass_position(src), ui_state)),
        ('HOST_TRACK_SELECTION_ADOPTION', adopt_host_track),
        ('HOST_TRACK_SELECTION_ANDROID_JUNIT', lambda: host_track(src)['verify'](
            src, root, work, aars, env, deadline, producer, libass_position(src), track_state)),
        ('HOST_VIDEO_TRANSFORM_ADOPTION', adopt_host_video),
        ('HOST_VIDEO_TRANSFORM_ANDROID_JUNIT', lambda: host_video(src)['verify'](
            src, root, work, aars, env, deadline, producer, libass_position(src), video_state)),
        ('HOST_VOD_SOURCE_ADOPTION', adopt_host_vod),
        ('HOST_VOD_SOURCE_ANDROID_JUNIT', lambda: host_vod(src)['verify'](
            src, root, work, aars, env, deadline, producer, libass_position(src), vod_state)),
        ('HOST_ANDROID_LIBASS_ADOPTION', adopt_android_libass),
        ('HOST_MPV_CONFIG_ADOPTION', adopt_mpv_config),
        ('HOST_MPV_DECODER_ADOPTION', adopt_mpv_decoder),
        ('HOST_MPV_OFFSET_ADOPTION', adopt_mpv_offset),
        ('HOST_MPV_OWNER_ADOPTION', adopt_mpv_owner),
        ('HOST_MPV_GPU_OUTPUT_ADOPTION', adopt_mpv_gpu_output),
        ('HOST_MPV_SURFACE_TARGET_ADOPTION', adopt_mpv_surface_target),
        ('HOST_MPV_SURFACE_ATTACHMENT_ADOPTION', adopt_mpv_surface_attachment),
        ('HOST_MPV_OWNED_FRAME_ADOPTION', adopt_mpv_owned_frame),
        ('HOST_SUBTITLE_CONTENT_ADOPTION', adopt_subtitle_content),
        ('HOST_SUBTITLE_CONTENT_ANDROID_JUNIT', lambda: subtitle_content(src)['verify'](
            src, root, work, aars, env, deadline, producer, libass_position(src), subtitle_content_state)),
        ('HOST_SUBTITLE_TRANSCRIPT_ADOPTION', adopt_subtitle_transcript),
        ('HOST_SUBTITLE_TRANSCRIPT_ANDROID_JUNIT', lambda: subtitle_transcript(src)['verify'](
            src, root, work, aars, env, deadline, producer, libass_position(src), subtitle_transcript_state)),
        ('HOST_CONTENT_TYPE_ADOPTION', adopt_content_type),
        ('HOST_CONTENT_TYPE_ANDROID_JUNIT', lambda: content_type(src)['verify'](
            src, root, work, aars, env, deadline, producer, libass_position(src), content_type_state)),
        ('HOST_EMBEDDED_TRANSCRIPT_ADOPTION', adopt_embedded_transcript),
        ('HOST_EMBEDDED_TRANSCRIPT_ANDROID_JUNIT', lambda: embedded_transcript(src)['verify'](
            src, root, work, aars, env, deadline, producer, libass_position(src), embedded_transcript_state)),
        ('HOST_LIBASS_ROUTE_ADOPTION', adopt_libass_route),
        ('HOST_LIBASS_ROUTE_REAL_JNI', lambda: libass_route(src)['verify_native'](
            src, work, aars, env, deadline, producer, libass_position(src), libass_route_state)),
        ('HOST_LIBASS_ROUTE_ANDROID_JUNIT', lambda: libass_route(src)['verify'](
            src, root, work, aars, env, deadline, producer, libass_position(src), libass_route_state)),
        ('HOST_SUBTITLE_PRESENTATION_ADOPTION', adopt_subtitle_presentation),
        ('HOST_SUBTITLE_OFFSET_ANDROID_JUNIT', lambda: subtitle_presentation(src)['verify'](
            src, root, work, aars, env, deadline, producer, libass_position(src), subtitle_presentation_state)),
        ('HOST_ORDINARY_CUE_ADOPTION', adopt_ordinary_cue),
        ('HOST_ORDINARY_CUE_ANDROID_JUNIT', lambda: ordinary_cue(src)['verify'](
            src, root, work, aars, env, deadline, producer, libass_position(src), ordinary_cue_state)),
        ('HOST_LIBASS_VIEW_ADOPTION', adopt_libass_view),
        ('HOST_LIBASS_VIEW_ANDROID_JUNIT', lambda: libass_view(src)['verify'](
            src, root, work, aars, env, deadline, producer, libass_position(src), libass_view_state)),
        ('HOST_BACKEND_IMAGE_ADOPTION', adopt_backend_image),
        ('HOST_ISO_DISC_PREPARATION_ADOPTION', adopt_iso_disc_preparation),
        ('HOST_ISO_DISC_PREPARATION_ANDROID_JUNIT', lambda: iso_disc_preparation(src)['verify'](
            src, root, work, aars, env, deadline, producer, libass_position(src), iso_disc_preparation_state)),
        ('HOST_EXO_DECODER_ADOPTION', adopt_exo_decoder),
        ('HOST_EXO_DECODER_ANDROID_JUNIT', lambda: exo_decoder(src)['verify'](
            src, root, work, aars, env, deadline, producer, libass_position(src), exo_decoder_state)),
        ('HOST_EXO_HDMV_TRANSPORT_ADOPTION', adopt_hdmv_transport),
        ('HOST_MPV_GEOMETRY_ADOPTION', adopt_mpv_geometry),
        ('HOST_MPV_DISC_STREAM_ADOPTION', adopt_mpv_disc_stream),
        ('HOST_MPV_DYNAMIC_NORMALIZATION_ADOPTION', adopt_mpv_dynamic),
        ('HOST_MPV_SUBTITLE_LAYOUT_ADOPTION', adopt_mpv_subtitle_layout),
        ('HOST_MPV_SUBTITLE_SESSION_ADOPTION', adopt_mpv_subtitle_session),
        ('HOST_MPV_LOG_MODE_ADOPTION', adopt_mpv_log_mode),
        ('HOST_MPV_DEFERRED_SEEK_ADOPTION', adopt_mpv_deferred_seek),
        ('HOST_MPV_DISC_MENU_STATE_ADOPTION', adopt_mpv_disc_menu_state),
        ('HOST_ACTUAL_COMPILE', compile_host),
        ('HOST_UNSIGNED_CANDIDATE', lambda: package_host_candidate(host_state['root'], work, aars,
            retained, expected, env, host_deadline, producer, readelf)),
    )
    prerequisites = {
            'AUDIO_SOURCE_ADOPTION': ('PUBLIC_MEDIA_EXTENSION',),
            'AUDIO_EFFECTS_AAR_REPRODUCTION': ('PUBLIC_MEDIA_EXTENSION', 'AUDIO_SOURCE_ADOPTION'),
            'AUDIO_EFFECTS_ADOPTION': ('PUBLIC_MEDIA_EXTENSION', 'AUDIO_SOURCE_ADOPTION',
                                       'AUDIO_EFFECTS_AAR_REPRODUCTION'),
            'ISO_URI_SDR_AAR_REPRODUCTION': ('PUBLIC_MEDIA_EXTENSION', 'AUDIO_SOURCE_ADOPTION',
                                            'AUDIO_EFFECTS_AAR_REPRODUCTION'),
            'ISO_URI_SDR_SOURCE_ADOPTION': structural,
            # Real host javac is an independent diagnostic on structurally
            # checked same-run AARs, even if Android JUnit/GL gates are red.
            'AUDIO_EQUALIZER_SOURCE_ADOPTION': structural,
            'ISO_SUBTITLE_AAR_REPRODUCTION': (*structural,'AUDIO_EQUALIZER_SOURCE_ADOPTION'),
            'ISO_SUBTITLE_ADOPTION': (*structural,'AUDIO_EQUALIZER_SOURCE_ADOPTION','ISO_SUBTITLE_AAR_REPRODUCTION'),
            'LIBASS_FONT_CONFIG_ADOPTION': (*structural,'AUDIO_EQUALIZER_SOURCE_ADOPTION','ISO_SUBTITLE_AAR_REPRODUCTION'),
            'LIBASS_POSITION_ADOPTION': (*structural,'AUDIO_EQUALIZER_SOURCE_ADOPTION','ISO_SUBTITLE_AAR_REPRODUCTION','LIBASS_FONT_CONFIG_ADOPTION'),
            'LIBASS_SESSION_ADOPTION': (*structural,'AUDIO_EQUALIZER_SOURCE_ADOPTION','ISO_SUBTITLE_AAR_REPRODUCTION','LIBASS_FONT_CONFIG_ADOPTION','LIBASS_POSITION_ADOPTION'),
            'SECONDARY_TEXT_ANDROID_JUNIT': (*structural,'AUDIO_EQUALIZER_SOURCE_ADOPTION','ISO_SUBTITLE_AAR_REPRODUCTION','LIBASS_FONT_CONFIG_ADOPTION','LIBASS_POSITION_ADOPTION','LIBASS_SESSION_ADOPTION'),
            # A selector assertion failure must not suppress the independent
            # session test. It still requires the actual shared module model;
            # both test gates remain mandatory for host packaging.
            'LIBASS_SESSION_ANDROID_JUNIT': ('LIBASS_SESSION_ADOPTION',),
            'HOST_UI_ADOPTION': (*structural,'AUDIO_EQUALIZER_SOURCE_ADOPTION','ISO_SUBTITLE_AAR_REPRODUCTION','LIBASS_FONT_CONFIG_ADOPTION','LIBASS_POSITION_ADOPTION','LIBASS_SESSION_ADOPTION'),
            'HOST_UI_ANDROID_JUNIT': ('HOST_UI_ADOPTION',),
            'HOST_TRACK_SELECTION_ADOPTION': ('HOST_UI_ADOPTION',),
            'HOST_TRACK_SELECTION_ANDROID_JUNIT': ('HOST_TRACK_SELECTION_ADOPTION',),
            'HOST_VIDEO_TRANSFORM_ADOPTION': ('HOST_TRACK_SELECTION_ADOPTION',),
            'HOST_VIDEO_TRANSFORM_ANDROID_JUNIT': ('HOST_VIDEO_TRANSFORM_ADOPTION',),
            'HOST_VOD_SOURCE_ADOPTION': ('HOST_VIDEO_TRANSFORM_ADOPTION',),
            'HOST_VOD_SOURCE_ANDROID_JUNIT': ('HOST_VOD_SOURCE_ADOPTION',),
            'HOST_ANDROID_LIBASS_ADOPTION': ('HOST_VOD_SOURCE_ADOPTION',),
            'HOST_MPV_CONFIG_ADOPTION': ('HOST_VIDEO_TRANSFORM_ADOPTION',),
            'HOST_MPV_DECODER_ADOPTION': ('HOST_MPV_CONFIG_ADOPTION',),
            'HOST_MPV_OFFSET_ADOPTION': ('HOST_MPV_DECODER_ADOPTION',),
            'HOST_MPV_OWNER_ADOPTION': ('HOST_MPV_OFFSET_ADOPTION',),
            'HOST_MPV_GPU_OUTPUT_ADOPTION': ('HOST_MPV_OWNER_ADOPTION',),
            'HOST_MPV_SURFACE_TARGET_ADOPTION': ('HOST_MPV_GPU_OUTPUT_ADOPTION',),
            'HOST_MPV_SURFACE_ATTACHMENT_ADOPTION': ('HOST_MPV_SURFACE_TARGET_ADOPTION',),
            'HOST_MPV_OWNED_FRAME_ADOPTION': ('HOST_MPV_SURFACE_ATTACHMENT_ADOPTION',),
            'HOST_SUBTITLE_CONTENT_ADOPTION': ('HOST_MPV_OWNED_FRAME_ADOPTION',),
            'HOST_SUBTITLE_CONTENT_ANDROID_JUNIT': ('HOST_SUBTITLE_CONTENT_ADOPTION',),
            'HOST_SUBTITLE_TRANSCRIPT_ADOPTION': ('HOST_SUBTITLE_CONTENT_ADOPTION',),
            'HOST_SUBTITLE_TRANSCRIPT_ANDROID_JUNIT': ('HOST_SUBTITLE_TRANSCRIPT_ADOPTION',),
            'HOST_CONTENT_TYPE_ADOPTION': ('HOST_SUBTITLE_TRANSCRIPT_ADOPTION',),
            'HOST_CONTENT_TYPE_ANDROID_JUNIT': ('HOST_CONTENT_TYPE_ADOPTION',),
            'HOST_EMBEDDED_TRANSCRIPT_ADOPTION': ('HOST_CONTENT_TYPE_ADOPTION',),
            'HOST_EMBEDDED_TRANSCRIPT_ANDROID_JUNIT': ('HOST_EMBEDDED_TRANSCRIPT_ADOPTION','HOST_SUBTITLE_CONTENT_ANDROID_JUNIT','HOST_SUBTITLE_TRANSCRIPT_ANDROID_JUNIT'),
            'HOST_LIBASS_ROUTE_ADOPTION': ('HOST_EMBEDDED_TRANSCRIPT_ADOPTION',),
            'HOST_LIBASS_ROUTE_REAL_JNI': ('HOST_LIBASS_ROUTE_ADOPTION','LIBASS_POSITION_ADOPTION'),
            'HOST_LIBASS_ROUTE_ANDROID_JUNIT': ('HOST_LIBASS_ROUTE_ADOPTION','LIBASS_SESSION_ANDROID_JUNIT','HOST_EMBEDDED_TRANSCRIPT_ANDROID_JUNIT'),
            'HOST_SUBTITLE_PRESENTATION_ADOPTION': ('HOST_LIBASS_ROUTE_ADOPTION',),
            'HOST_SUBTITLE_OFFSET_ANDROID_JUNIT': ('HOST_SUBTITLE_PRESENTATION_ADOPTION','LIBASS_SESSION_ANDROID_JUNIT'),
            'HOST_ORDINARY_CUE_ADOPTION': ('HOST_SUBTITLE_PRESENTATION_ADOPTION',),
            'HOST_ORDINARY_CUE_ANDROID_JUNIT': ('HOST_ORDINARY_CUE_ADOPTION','SECONDARY_TEXT_ANDROID_JUNIT','LIBASS_SESSION_ANDROID_JUNIT'),
            'HOST_LIBASS_VIEW_ADOPTION': ('HOST_ORDINARY_CUE_ADOPTION',),
            'HOST_LIBASS_VIEW_ANDROID_JUNIT': ('HOST_LIBASS_VIEW_ADOPTION','HOST_UI_ANDROID_JUNIT','HOST_VIDEO_TRANSFORM_ANDROID_JUNIT'),
            'HOST_BACKEND_IMAGE_ADOPTION': ('HOST_LIBASS_VIEW_ADOPTION',),
            'HOST_ISO_DISC_PREPARATION_ADOPTION': ('HOST_ORDINARY_CUE_ADOPTION',),
            'HOST_ISO_DISC_PREPARATION_ANDROID_JUNIT': ('HOST_ISO_DISC_PREPARATION_ADOPTION',),
            'HOST_EXO_DECODER_ADOPTION': ('HOST_ISO_DISC_PREPARATION_ADOPTION','HOST_MPV_DECODER_ADOPTION'),
            'HOST_EXO_DECODER_ANDROID_JUNIT': ('HOST_EXO_DECODER_ADOPTION',),
            'HOST_MPV_GEOMETRY_ADOPTION': ('HOST_EXO_DECODER_ADOPTION','HOST_BACKEND_IMAGE_ADOPTION','HOST_MPV_OWNED_FRAME_ADOPTION'),
            'HOST_MPV_DISC_STREAM_ADOPTION': ('HOST_MPV_GEOMETRY_ADOPTION','ISO_SUBTITLE_ADOPTION'),
            'HOST_MPV_DYNAMIC_NORMALIZATION_ADOPTION': ('HOST_MPV_DISC_STREAM_ADOPTION',),
            'HOST_MPV_SUBTITLE_LAYOUT_ADOPTION': ('HOST_MPV_DYNAMIC_NORMALIZATION_ADOPTION',),
            'HOST_MPV_SUBTITLE_SESSION_ADOPTION': ('HOST_MPV_SUBTITLE_LAYOUT_ADOPTION','HOST_SUBTITLE_TRANSCRIPT_ADOPTION','HOST_EMBEDDED_TRANSCRIPT_ADOPTION','HOST_MPV_OWNER_ADOPTION'),
            'HOST_MPV_LOG_MODE_ADOPTION': ('HOST_MPV_SUBTITLE_SESSION_ADOPTION',),
            'HOST_MPV_DEFERRED_SEEK_ADOPTION': ('HOST_MPV_LOG_MODE_ADOPTION',),
            'HOST_MPV_DISC_MENU_STATE_ADOPTION': ('HOST_MPV_DEFERRED_SEEK_ADOPTION',),
            # HDMV consumes the same-run decoder and Android Libass AARs plus
            # native_disc (validated by adopt); selector JUnit is an independent
            # mandatory full-package gate, not an AAR production prerequisite.
            'HOST_EXO_HDMV_TRANSPORT_ADOPTION': ('HOST_EXO_DECODER_ADOPTION','HOST_ANDROID_LIBASS_ADOPTION'),
            'HOST_ACTUAL_COMPILE': (*structural,'AUDIO_EQUALIZER_SOURCE_ADOPTION','ISO_SUBTITLE_AAR_REPRODUCTION','LIBASS_FONT_CONFIG_ADOPTION','LIBASS_POSITION_ADOPTION','LIBASS_SESSION_ADOPTION','HOST_UI_ADOPTION','HOST_TRACK_SELECTION_ADOPTION','HOST_VIDEO_TRANSFORM_ADOPTION'),
            'HOST_UNSIGNED_CANDIDATE': (*structural, 'MPV_UNSIGNED_APK', 'AUDIO_EFFECTS_ADOPTION',
                                        'ISO_URI_SDR_SOURCE_ADOPTION', 'AUDIO_EQUALIZER_SOURCE_ADOPTION',
                                        'ISO_SUBTITLE_AAR_REPRODUCTION','ISO_SUBTITLE_ADOPTION',
                                        'LIBASS_FONT_CONFIG_ADOPTION','LIBASS_POSITION_ADOPTION','LIBASS_SESSION_ADOPTION',
                                        'SECONDARY_TEXT_ANDROID_JUNIT','LIBASS_SESSION_ANDROID_JUNIT',
                                        'HOST_UI_ADOPTION','HOST_UI_ANDROID_JUNIT',
                                        'HOST_TRACK_SELECTION_ADOPTION','HOST_TRACK_SELECTION_ANDROID_JUNIT',
                                        'HOST_VIDEO_TRANSFORM_ADOPTION','HOST_VIDEO_TRANSFORM_ANDROID_JUNIT',
                                        'HOST_VOD_SOURCE_ADOPTION','HOST_VOD_SOURCE_ANDROID_JUNIT','HOST_ANDROID_LIBASS_ADOPTION','HOST_MPV_CONFIG_ADOPTION','HOST_MPV_DECODER_ADOPTION','HOST_MPV_OFFSET_ADOPTION','HOST_MPV_OWNER_ADOPTION','HOST_MPV_GPU_OUTPUT_ADOPTION','HOST_MPV_SURFACE_TARGET_ADOPTION','HOST_MPV_SURFACE_ATTACHMENT_ADOPTION','HOST_MPV_OWNED_FRAME_ADOPTION','HOST_SUBTITLE_CONTENT_ADOPTION','HOST_SUBTITLE_CONTENT_ANDROID_JUNIT','HOST_SUBTITLE_TRANSCRIPT_ADOPTION','HOST_SUBTITLE_TRANSCRIPT_ANDROID_JUNIT','HOST_CONTENT_TYPE_ADOPTION','HOST_CONTENT_TYPE_ANDROID_JUNIT','HOST_EMBEDDED_TRANSCRIPT_ADOPTION','HOST_EMBEDDED_TRANSCRIPT_ANDROID_JUNIT','HOST_LIBASS_ROUTE_ADOPTION','HOST_LIBASS_ROUTE_REAL_JNI','HOST_LIBASS_ROUTE_ANDROID_JUNIT','HOST_SUBTITLE_PRESENTATION_ADOPTION','HOST_SUBTITLE_OFFSET_ANDROID_JUNIT','HOST_ORDINARY_CUE_ADOPTION','HOST_ORDINARY_CUE_ANDROID_JUNIT','HOST_LIBASS_VIEW_ADOPTION','HOST_LIBASS_VIEW_ANDROID_JUNIT','HOST_BACKEND_IMAGE_ADOPTION','HOST_ISO_DISC_PREPARATION_ADOPTION','HOST_ISO_DISC_PREPARATION_ANDROID_JUNIT','HOST_EXO_DECODER_ADOPTION','HOST_EXO_DECODER_ANDROID_JUNIT','HOST_MPV_GEOMETRY_ADOPTION','HOST_MPV_DISC_STREAM_ADOPTION','HOST_MPV_DYNAMIC_NORMALIZATION_ADOPTION','HOST_MPV_SUBTITLE_LAYOUT_ADOPTION','HOST_MPV_SUBTITLE_SESSION_ADOPTION','HOST_MPV_LOG_MODE_ADOPTION','HOST_MPV_DEFERRED_SEEK_ADOPTION','HOST_MPV_DISC_MENU_STATE_ADOPTION','HOST_EXO_HDMV_TRANSPORT_ADOPTION','HOST_ACTUAL_COMPILE'),
    }
    active_prerequisites = policy['plan']((label for label, _ in gates), prerequisites) if host_javac else prerequisites
    prefix = 'HOST_JAVAC_SCOPE_GATE' if host_javac else 'FULL_CANDIDATE_GATE'
    for label, action in gates:
        if host_javac and label in policy['DEFERRED']:
            print(prefix + '_NOT_RUN', label, 'FULL_VALIDATION_REQUIRED', flush=True)
            if label in ('AUDIO_EFFECTS_ADOPTION', 'ISO_URI_SDR_SOURCE_ADOPTION'):
                try:
                    require(len(aars) == 18 and not any(p in failures for p in prerequisites[label])
                            and time.monotonic() < deadline, 'scoped support prerequisite or budget')
                    scoped_support(label)
                except Exception:
                    traceback.print_exc()
                    failures.append('HOST_JAVAC_SCOPE_SUPPORT_' + label)
                    print('HOST_JAVAC_SCOPE_SUPPORT_FAILED', label, flush=True)
            continue
        if reserve and label not in ('HOST_ACTUAL_COMPILE', 'HOST_UNSIGNED_CANDIDATE') and time.monotonic() >= deadline:
            print(prefix + '_NOT_RUN', label, 'HOST_COMPILE_RESERVED_BUDGET', flush=True)
            failures.append(label)
            continue
        if label in prerequisites and (len(aars) != 18 or any(p in failures for p in active_prerequisites[label])):
            print(prefix + '_NOT_RUN', label, 'SAME_RUN_MEDIA_SOURCE_ADOPTION_INCOMPLETE', flush=True)
            if label == 'HOST_UNSIGNED_CANDIDATE':
                print('HOST_UNSIGNED_APK_NOT_RUN_MANDATORY_GATES_UNCLOSED',flush=True)
            failures.append(label)
            continue
        try:
            active_deadline = host_deadline if label in ('HOST_ACTUAL_COMPILE', 'HOST_UNSIGNED_CANDIDATE') else deadline
            print('FULL_GATE_BUDGET', label, max(0, int(active_deadline - time.monotonic())), flush=True)
            action()
            if label == 'PUBLIC_MEDIA_EXTENSION':
                original_missing = audit(src, seen, {'androidx.media3.ui.R'})
            if label == 'AUDIO_SOURCE_ADOPTION':
                missing = audit(src, seen, {'androidx.media3.ui.R'})
                resolved = {'androidx.media3.common.audio.AudioChannelMix',
                            'androidx.media3.common.audio.AudioChannelMode'}
                require(original_missing is not None and resolved <= set(original_missing) and
                        missing == {k: v for k, v in original_missing.items() if k not in resolved},
                        'AUDIO_ADOPTION_IMPORT_INVENTORY_DELTA')
                channel_missing = missing
                print('PASS_FULL_AUDIO_IMPORT_DELTA', len(original_missing), len(missing),
                      'EXPLICIT_IMPORTS_ONLY_NOT_APP_COMPILE', flush=True)
            if label == 'AUDIO_EFFECTS_AAR_REPRODUCTION':
                missing = audit(src, seen, {'androidx.media3.ui.R'})
                resolved = {'androidx.media3.common.audio.AudioEffectParameters',
                            'androidx.media3.common.audio.AudioEffectProcessor'}
                require(channel_missing is not None and resolved <= set(channel_missing) and
                        missing == {k: v for k, v in channel_missing.items() if k not in resolved},
                        'AUDIO_EFFECTS_IMPORT_INVENTORY_DELTA')
                pcm_missing = missing
                print('PASS_FULL_AUDIO_EFFECTS_IMPORT_DELTA', len(channel_missing), len(missing),
                      'STRUCTURAL_AAR_ONLY_TESTS_STILL_REQUIRED_NOT_APP_COMPILE', flush=True)
            if label == 'ISO_URI_SDR_AAR_REPRODUCTION':
                missing = audit(src, seen, {'androidx.media3.ui.R'})
                resolved = {'androidx.media3.datasource.IsoUri', 'androidx.media3.effect.VideoAdjustment',
                            'androidx.media3.effect.ColorToneAdjustEffect', 'androidx.media3.effect.DetailAdjustEffect'}
                require(pcm_missing is not None and resolved <= set(pcm_missing) and
                        missing == {k: v for k, v in pcm_missing.items() if k not in resolved},
                        'ISO_URI_SDR_IMPORT_INVENTORY_DELTA')
                iso_missing=missing
                print('PASS_FULL_ISO_URI_SDR_IMPORT_DELTA', len(pcm_missing), len(missing),
                      'STRUCTURAL_AAR_ONLY_TESTS_STILL_REQUIRED_NOT_APP_COMPILE', flush=True)
            if label == 'AUDIO_EQUALIZER_SOURCE_ADOPTION':
                missing=audit(src,seen,{'androidx.media3.ui.R'})
                resolved={'androidx.media3.exoplayer.audio.AudioEqualizerController'}
                require(iso_missing is not None and resolved<=set(iso_missing) and
                        missing=={k:v for k,v in iso_missing.items() if k not in resolved},
                        'EQUALIZER_IMPORT_INVENTORY_DELTA')
                eq_missing=missing
                print('PASS_FULL_EQUALIZER_IMPORT_DELTA',len(iso_missing),len(missing),
                      'REAL_AAR_NO_ANDROID_AUDIO_SESSION_NOT_APP_COMPILE',flush=True)
            if label == 'ISO_SUBTITLE_AAR_REPRODUCTION':
                missing=audit(src,seen,{'androidx.media3.ui.R'})
                resolved={'androidx.media3.datasource.ProgressiveIsoCache',
                          'androidx.media3.common.text.SubtitleOffsets'}
                require(eq_missing is not None and resolved<=set(eq_missing) and
                        missing=={k:v for k,v in eq_missing.items() if k not in resolved},
                        'ISO_SUBTITLE_IMPORT_INVENTORY_DELTA')
                iso_subtitle_missing=missing
                print('PASS_FULL_ISO_SUBTITLE_IMPORT_DELTA',len(eq_missing),len(missing),
                      'EXPLICIT_IMPORTS_ONLY_NOT_APP_COMPILE_OR_RENDERING',flush=True)
            if label == 'LIBASS_FONT_CONFIG_ADOPTION':
                missing=audit(src,seen,{'androidx.media3.ui.R'})
                resolved={'androidx.media3.exoplayer.libass.LibassFontConfig'}
                require(iso_subtitle_missing is not None and resolved<=set(iso_subtitle_missing) and
                        missing=={k:v for k,v in iso_subtitle_missing.items() if k not in resolved},
                        'LIBASS_FONT_CONFIG_IMPORT_INVENTORY_DELTA')
                font_missing = missing
                print('PASS_FULL_LIBASS_FONT_IMPORT_DELTA',len(iso_subtitle_missing),len(missing),
                      'EXPLICIT_IMPORTS_ONLY_NOT_APP_COMPILE_OR_RENDERING',flush=True)
            if label == 'LIBASS_POSITION_ADOPTION':
                missing=audit(src,seen,{'androidx.media3.ui.R'})
                resolved={'androidx.media3.exoplayer.libass.LibassConfiguration',
                          'androidx.media3.common.text.SubtitleSelectionState',
                          'androidx.media3.exoplayer.text.SecondaryTextOutput',
                          'androidx.media3.exoplayer.trackselection.SecondaryTextTrackSelector'}
                require(font_missing is not None and resolved<=set(font_missing) and
                        missing=={k:v for k,v in font_missing.items() if k not in resolved},
                        'LIBASS_POSITION_SECONDARY_TEXT_IMPORT_INVENTORY_DELTA')
                print('PASS_FULL_LIBASS_POSITION_SECONDARY_TEXT_IMPORT_DELTA',len(font_missing),len(missing),
                      'EXPLICIT_IMPORTS_ONLY_LINUX_JNI_NOT_ANDROID_PLAYER',flush=True)
        except Exception:
            traceback.print_exc()
            print(prefix + '_FAILED', label, flush=True)
            failures.append(label)
        else:
            print(prefix + '_PASS', label, flush=True)
    require(not failures, prefix + 'S_FAILED ' + ','.join(failures))
    if host_javac:
        require(mpv_disc_menu_state_result and hdmv_state and host_state.get('root'), 'complete scoped host input chain absent')
        print('PASS_HOST_JAVAC_SCOPE_ALL_STRUCTURAL_GATES_AND_ACTUAL_COMPILE',
              len(active_prerequisites), 'FULL_VALIDATION_REQUIRED_NO_APK_NO_UPLOAD', flush=True)
    else:
        print('FULL_UNSIGNED_BUILD_VALIDATION_ONLY; SIGNER_UPGRADE_DEVICE_DISTRIBUTION_NOT_RUN', flush=True)
