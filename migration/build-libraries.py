#!/usr/bin/env python3
"""Fixed candidate validation. Full scope adds separate unsigned APK checks only."""
import hashlib
import os
from pathlib import Path
import re
import runpy
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import traceback
import xml.etree.ElementTree as ET
import zipfile

GRADLE_SHA = 'acd53f1edaf02f1a8ff99879f8a34b302661a057d9b063ae9e35b552f804d20a'
SDK_SHA = 'bf1b4387cc7ca94fc6ef684f040d9d16fbf16248e181819f020736ea2053f177'
NODE_SHA = {
    'arm64-v8a': '2c591838e691f3d0f18f4c5e4232a75f467a08cea33d8637aa6ea5a8d47bc416',
    'armeabi-v7a': 'e9a2f2e6489398fb8968134f75ed385e27563ff2c56ec614b224d354e298511b',
}


def require(ok, why):
    if not ok:
        raise RuntimeError(why)


def git_blob(data):
    return hashlib.sha1(b'blob ' + str(len(data)).encode('ascii') + b'\0' + data).hexdigest()


NDK_VERSION = '28.2.13676358'
CMAKE_VERSION = '3.22.1'


def sdk_license_snapshot(sdk):
    root = sdk / 'licenses'
    require(root.is_dir() and not root.is_symlink(), 'preaccepted SDK licenses absent')
    entries = sorted(root.iterdir())
    require(entries and all(p.is_file() and not p.is_symlink() for p in entries),
            'unexpected SDK license directory')
    return {p.name: digest(p) for p in entries}


def verify_sdk_package(directory, package, version):
    props = directory / 'source.properties'
    metadata = directory / 'package.xml'
    require(props.is_file() and metadata.is_file(), 'exact SDK package metadata missing: ' + package)
    revision = re.search(r'(?m)^Pkg\.Revision[ \t]*=[ \t]*([^\r\n]+)$',
                         props.read_text(encoding='utf-8'))
    require(revision and revision.group(1).strip() == version, 'exact SDK package revision drift: ' + package)
    packages = [e for e in ET.parse(metadata).getroot().iter()
                if e.tag.rsplit('}', 1)[-1] == 'localPackage']
    require(len(packages) == 1 and packages[0].get('path') == package,
            'exact SDK package path drift: ' + package)
    print('NODE_EXACT_SDK_PACKAGE', package, digest(metadata), flush=True)


def select_node_toolchain(sdk, env):
    ndk = sdk / 'ndk' / NDK_VERSION
    cmake = sdk / 'cmake' / CMAKE_VERSION
    packages = ((ndk, 'ndk;' + NDK_VERSION), (cmake, 'cmake;' + CMAKE_VERSION))
    missing = [package for path, package in packages if not path.exists()]
    if missing:
        print('NODE_EXACT_TOOLCHAIN_MISSING', flush=True)
        manager = sdk / 'cmdline-tools/latest/bin/sdkmanager'
        require(manager.is_file() and os.access(manager, os.X_OK), 'official SDK manager unavailable')
        licenses = sdk_license_snapshot(sdk)
        print('NODE_EXACT_SDK_INSTALL_ONCE', flush=True)
        try:
            subprocess.run([str(manager), '--sdk_root=' + str(sdk), '--channel=0',
                            '--install', *missing], env=env, stdin=subprocess.DEVNULL,
                           check=True, timeout=900)
        finally:
            require(sdk_license_snapshot(sdk) == licenses, 'SDK license state changed')
    verify_sdk_package(ndk, packages[0][1], NDK_VERSION)
    verify_sdk_package(cmake, packages[1][1], CMAKE_VERSION)
    clang = ndk / 'toolchains/llvm/prebuilt/linux-x86_64/bin/clang++'
    executable = cmake / 'bin/cmake'
    require(clang.is_file() and os.access(clang, os.X_OK), 'exact Node NDK clang++ missing')
    require(executable.is_file() and os.access(executable, os.X_OK), 'exact Node CMake missing')
    print(subprocess.check_output([str(clang), '--version'], text=True).splitlines()[0], flush=True)
    version = subprocess.check_output([str(executable), '--version'], text=True)
    first_line = version.splitlines()[0] if version.splitlines() else ''
    print('NODE_CMAKE_EXECUTABLE_VERSION', repr(first_line[:160]), flush=True)
    # SDK CMake can include a Google build git hash. The package revision/path
    # were already checked exactly; reject preview or different numeric versions.
    require(re.fullmatch(r'cmake version ' + re.escape(CMAKE_VERSION)
                         + r'(?:-g[0-9a-f]{7,40})?', first_line),
            'Node CMake version drift')
    print('NODE_TOOLCHAIN_PROFILE exact', NDK_VERSION, CMAKE_VERSION, flush=True)
    return 'exact', NDK_VERSION, CMAKE_VERSION


def install_repository_policy(src, home, env, create):
    # Only the freshly owned full/host-javac home; never ~/.gradle or a cache
    # restored from a different run. Both ordinary phases and detached Gradle
    # projects inherit the same init policy through GRADLE_USER_HOME.
    require(home.is_dir() and home.resolve() == home and home.name == 'full-gradle-home',
            'repository policy home drift')
    source = src / 'migration/gradle-repositories.init.gradle'
    require(source.is_file() and source.resolve() == source and
            git_blob(source.read_bytes()) == 'feb5861c870f35a37844ea6c1643a9219a0d455f', 'repository policy source drift')
    folder = home / 'init.d'
    target = folder / 'fingmi-repositories.init.gradle'
    if create:
        require(not folder.exists() and not folder.is_symlink(), 'repository policy init collision')
        folder.mkdir(mode=0o700)
        with target.open('xb') as stream:
            stream.write(source.read_bytes())
        target.chmod(0o600)
    require(folder.is_dir() and folder.resolve() == folder and
            {p.name for p in folder.iterdir()} == {target.name} and
            target.is_file() and target.resolve() == target and
            target.stat().st_nlink == 1 and target.read_bytes() == source.read_bytes(),
            'repository policy installed identity drift')
    env['FINGMI_REPOSITORY_POLICY_HOME'] = str(home)
    print('PASS_OWNED_REPOSITORY_POLICY_INSTALLED_NO_RESOLUTION', flush=True)


def dependency_helper(src):
    path = src / 'migration/prepare-gradle-deps.py'
    require(path.is_file() and path.resolve() == path and
            git_blob(path.read_bytes()) == '02a03f5239703db8b409c385840d5252410f7052', 'fixed dependency helper drift')
    return runpy.run_path(str(path))


def throttle_maven(env):
    logdir = env.get('FINGMI_CI_LOG_DIR')
    if not logdir:
        return
    path = Path(logdir) / 'ac-run.log'
    counter = path.with_name('ac-run.count')
    try:
        count = int(counter.read_text(encoding='ascii')) if counter.is_file() and not counter.is_symlink() else -1
    except (OSError, ValueError):
        count = -1
    # The bounded rolling log cannot erase either original stop condition.
    if (not path.is_file() or path.is_symlink() or path.stat().st_size >= 16 * 1024 * 1024
            or count < 0 or count >= 16 * 1024 * 1024 or path.with_name('ac-run.limit').exists()):
        env['FINGMI_GRADLE_OFFLINE'] = '1'
        print('GRADLE_OFFLINE_AFTER_LOG_LIMIT', flush=True)
    elif (path.with_name('ac-run.rate').exists() or
          re.search(rb"Received status code 429\b|HTTP (?:status )?429\b|(?m:^GRADLE_OFFLINE_AFTER_RATE_LIMIT$)",
                    path.read_bytes())):
        env['FINGMI_GRADLE_OFFLINE'] = '1'
        print('GRADLE_OFFLINE_AFTER_RATE_LIMIT', flush=True)


def verify_recovered_coordinate(src, env, coordinate):
    # Reuse only the pinned cache-byte verifier, not its HTTP probe.
    helper = src / 'migration/probe-fixed-dependencies.py'
    require(helper.is_file() and helper.resolve() == helper and
            git_blob(helper.read_bytes()) == 'cd7f3e59249073bba178cafb77a564b47c1790d9',
            'fixed dependency identity verifier drift')
    verifier = runpy.run_path(str(helper))
    row, = (row for row in verifier['ROWS'] if row[0] == coordinate)
    require(row[2] is not None and row[3] is not None, 'independent dependency pin absent')
    cache = Path(env['GRADLE_USER_HOME']) / 'caches/modules-2/files-2.1'
    require(verifier['cache_file'](cache, row, 'pom') and
            verifier['cache_file'](cache, row, 'jar'), 'fixed recovered dependency identity mismatch ' + coordinate)
    if coordinate == 'org.apache.commons:commons-compress:1.28.0':
        group, artifact, version = coordinate.split(':')
        jars = list((cache / group / artifact / version).glob('*/commons-compress-1.28.0.jar'))
        require(len(jars) == 1 and verifier['file_hash'](jars[0], 'sha512') ==
                'f1f140f4f40ab3cf3265919db9dbb95a631a29aa784e305f291de4e68876bb711d9217d62d7937cddddd393982decdf71a608b4b3ab7f4e6375cf28af2893d7f',
                'commons-compress independent SHA512 mismatch')
    print('PASS_RECOVERED_FIXED_POM_JAR_IDENTITY', coordinate, flush=True)


def stop_full_after_limit(env):
    throttle_maven(env)
    if env.get('FINGMI_FULL_DEPENDENCY_RECOVERY') == '1' and env.get('FINGMI_GRADLE_OFFLINE') == '1':
        print('FULL_RECOVERY_NETWORK_STOP_REMAINING_ONLINE_GATES_NOT_RUN', flush=True)
        print('BUILD FAILED', flush=True)
        raise SystemExit(1)


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def run(project, *tasks, env):
    offline = ['--offline'] if env.get('FINGMI_GRADLE_OFFLINE') == '1' else []
    subprocess.run(['bash', 'gradlew', '--no-daemon', '--no-configuration-cache', *offline,
                    '--console=plain', '--stacktrace',
                    '-Dorg.gradle.java.home=' + env['JAVA_HOME'], *tasks],
                   cwd=project, env=env, check=True)


def tests(project, module, expected=None):
    reports = sorted((project / module / 'build/test-results/testDebugUnitTest').glob('TEST-*.xml'))
    require(reports, 'no real JUnit reports: ' + module)
    total = 0
    for path in reports:
        suite = ET.parse(path).getroot()
        count = int(suite.get('tests', '0'))
        require(count > 0 and all(int(suite.get(k, '0')) == 0
                                  for k in ('errors', 'failures', 'skipped')), str(path))
        total += count
        print('JUNIT_SUITE', module, suite.get('name'), count, flush=True)
    if expected is not None:
        require(total == expected, 'unexpected JUnit count: ' + module)
    print('PASS_ANDROID_LIBRARY_JUNIT', module, total, flush=True)


def verify_elf_abi(header, abi, why):
    require(abi in NODE_SHA, why + ': unknown ABI')
    cls, machine = ('ELF64', 'AArch64') if abi == 'arm64-v8a' else ('ELF32', 'ARM')
    require(re.search(r'^\s*Class:\s+' + cls + r'\s*$', header, re.M)
            and re.search(r'^\s*Machine:\s+' + machine + r'\s*$', header, re.M)
            and re.search(r'^\s*Data:\s+2.s complement, little endian\s*$', header, re.M)
            and re.search(r'^\s*Type:\s+DYN\b', header, re.M), why)


def verify_elf_16k(loads, why):
    require(bool(loads), why + ': no LOAD segments')
    for fields in loads:
        try:
            require(len(fields) >= 8 and fields[0] == 'LOAD', why + ': malformed LOAD')
            offset, address = int(fields[1], 16), int(fields[2], 16)
            file_size, memory_size = int(fields[4], 16), int(fields[5], 16)
            alignment = int(fields[-1], 16)
        except (ValueError, IndexError) as exc:
            raise RuntimeError(why + ': malformed LOAD numbers') from exc
        require(alignment >= 16384 and alignment & (alignment - 1) == 0
                and offset >= 0 and address >= 0 and 0 <= file_size <= memory_size
                and offset % alignment == address % alignment, why)


def verify_node_native_inventory(names):
    expected = {f'jni/{abi}/{lib}' for abi in NODE_SHA
                for lib in ('libnode.so', 'libnodebridge.so')}
    # Inspect ALL native members, not only the two expected basenames. The
    # previous filtered set silently ignored a third library or misplaced SO.
    require({p for p in names if p.endswith('.so')} == expected,
            'missing/extra Node ABI entries')


def check_node(project):
    archive = project / 'nodejs/build/outputs/aar/nodejs-debug.aar'
    require(archive.is_file(), 'missing real nodejs-debug.aar')
    print('NODE_AAR', archive.stat().st_size, digest(archive), flush=True)
    with zipfile.ZipFile(archive) as z:
        names = z.namelist()
        require(len(names) == len(set(names)) and z.testzip() is None, 'bad Node AAR archive')
        verify_node_native_inventory(names)
        for abi, sha in NODE_SHA.items():
            original = z.read(f'jni/{abi}/libnode.so')
            actual = hashlib.sha256(original).hexdigest()
            print('NODE_AAR_ORIGINAL', abi, len(original), actual, flush=True)
            require(actual == sha, 'Node AAR changed fixed libnode.so: ' + abi)
            bridge = project / ('inspect-' + abi + '-libnodebridge.so')
            bridge.write_bytes(z.read(f'jni/{abi}/libnodebridge.so'))
            header = subprocess.check_output(['readelf', '-hW', str(bridge)], text=True)
            verify_elf_abi(header, abi, 'bridge ELF ABI: ' + abi)
            dynamic = subprocess.check_output(['readelf', '-dW', str(bridge)], text=True)
            require('Shared library: [libnode.so]' in dynamic, 'bridge not linked to real Node')
            sym = subprocess.check_output(['readelf', '--dyn-syms', '-W', str(bridge)], text=True)
            require(any(len(c) >= 8 and c[3] == 'FUNC' and c[4] in ('GLOBAL', 'WEAK')
                        and c[6] != 'UND' and c[7].split('@')[0] ==
                        'Java_com_fongmi_nodejs_NodeService_startNodeWithArguments'
                        for c in (line.split() for line in sym.splitlines())), 'missing Node JNI export')
            loads = [line.split() for line in subprocess.check_output(
                     ['readelf', '-lW', str(bridge)], text=True).splitlines()
                     if line.lstrip().startswith('LOAD ')]
            verify_elf_16k(loads, 'bridge project 16KiB gate: ' + abi)
            print('PASS_NODE_BRIDGE_AAR', abi, bridge.stat().st_size, digest(bridge), flush=True)
    print('NODE_LICENSE_AND_DEVICE_RUNTIME_NOT_PROVEN; NO_APK_NO_UPLOAD', flush=True)


CATVOD_BUILD_BLOB = '1a401c03e62cb84b2c5f14cf63578681386eccc7'
PROXY_TEST_BLOB = 'fd7bafd2683b279e7790b16ba941cca15f94337a'


def isolate_proxy_junit(project):
    # The existing targeted test is plain JUnit with real OkHttp and sockets.
    # Do not change the candidate, product dependencies, or any test body.
    module = project / 'catvod'
    gradle = module / 'build.gradle'
    test = module / 'src/test/java/com/github/catvod/net/OkProxySelectorTest.java'
    require(not (module / 'test.gradle').exists(), 'unexpected Catvod test Gradle override')
    test_roots = sorted(p for p in (module / 'src').iterdir() if p.name.startswith('test'))
    require(test_roots == [module / 'src/test'], 'unexpected Catvod test source sets')
    entries = sorted(p for p in test_roots[0].rglob('*') if p.is_file() or p.is_symlink())
    require(entries == [test] and not test.is_symlink() and
            git_blob(test.read_bytes()) == PROXY_TEST_BLOB, 'Catvod targeted JUnit source drift')
    data = gradle.read_bytes()
    require(git_blob(data) == CATVOD_BUILD_BLOB, 'Catvod isolated Gradle source drift')
    anchor = b"    testImplementation 'org.robolectric:robolectric:4.16'\n"
    require(data.count(anchor) == 1, 'Catvod Robolectric dependency anchor drift')
    gradle.write_bytes(data.replace(anchor, b'', 1))
    print('CATVOD_TARGETED_JUNIT_NO_UNUSED_ROBOLECTRIC', flush=True)


XRAY_ASSETS = {
    'official.zip': ('https://github.com/XTLS/libXray/releases/download/v26.7.28/libxray-android.zip', 95743748, '28b7dc9d6cc8455fcca5cbd56e387003a7bfb558128651a64899dc3a8ccff666'),
    'v7.apk': ('https://github.com/rileyaaa/FingMi-Xray/releases/download/v5.6.0-xray.5/FongMi-Xray-TV-v5.6.0-xray.5-armeabi-v7a.apk', 129871795, 'cacc7a90ce082adf955fc80a444b54f8cc86d5b5c3ac7acb13d1392b59928bda'),
    'v8.apk': ('https://github.com/rileyaaa/FingMi-Xray/releases/download/v5.6.0-xray.5/FongMi-Xray-TV-v5.6.0-xray.5-arm64-v8a.apk', 145354377, 'b5ac05193c1e19809fc7ffb3048f7d75aaa2124eace9953d669f4a81a477c21d'),
    'jadx.zip': ('https://github.com/skylot/jadx/releases/download/v1.5.6/jadx-1.5.6.zip', 72646741, '545ea2be9c242511bc145755cf4bda2485ade42966e096f8b4d3da2a230e8974'),
}
XRAY_AAR_SHA = '4708a361a74f7e955635dbe3661cefb459bdc867423c3b1826a2c5a6ea4ac77d'
XRAY_CORE = 'v1.260327.1-0.20260728075948-5ca6f4b7d4dc'
XRAY_JNI_SHA = {
    'armeabi-v7a': '6f01f219fe4087790cd8e647394de9dbefc61e0d750d927924b93f120b06fb7e',
    'arm64-v8a': '40b08a399871973ba6ad5898ca7097961337d7aeddb4b3378b153a66679eeece',
}


def validate_asset(path, size, sha):
    require(path.is_file() and not path.is_symlink() and path.stat().st_size == size
            and digest(path) == sha, 'retained Xray asset size/hash drift: ' + path.name)


def fetch_xray_asset(path, url, size, sha, env):
    require(not path.exists(), 'retained Xray asset destination already exists')
    subprocess.run(['curl', '--fail', '--silent', '--show-error', '--location',
                    '--proto', '=https', '--proto-redir', '=https', '--connect-timeout', '15',
                    '--max-time', '240', '--max-filesize', str(size), '--output', str(path), url],
                   env=env, check=True)
    validate_asset(path, size, sha)
    print('XRAY_FIXED_RELEASE_ASSET', path.name, size, sha, flush=True)


def extract_jadx(archive, dst):
    with zipfile.ZipFile(archive) as z:
        members = z.infolist()
        require(len(members) <= 4096 and len({i.filename for i in members}) == len(members)
                and sum(i.file_size for i in members) <= 256 * 1024 * 1024,
                'JADX ZIP expansion or entry count')
        for item in members:
            name = item.filename.rstrip('/')
            require(name and not name.startswith('/') and '\\' not in name
                    and all(p not in ('', '.', '..') for p in name.split('/'))
                    and not stat.S_ISLNK(item.external_attr >> 16), 'unsafe JADX ZIP entry')
        require(not dst.exists(), 'JADX destination exists')
        dst.mkdir()
        z.extractall(dst)
    executable = dst / 'bin/jadx'
    require(executable.is_file() and not executable.is_symlink(), 'JADX entry absent')
    executable.chmod(0o700)
    return executable


def extract_official_xray(archive, dst):
    with zipfile.ZipFile(archive) as z:
        names = z.namelist()
        found = [i for i in z.infolist() if i.filename.rsplit('/', 1)[-1] == 'libXray.aar']
        require(len(names) == len(set(names)) and len(found) == 1
                and 0 < found[0].file_size <= 256 * 1024 * 1024, 'official libXray ZIP contract')
        with z.open(found[0]) as source, dst.open('xb') as out:
            shutil.copyfileobj(source, out)
    require(digest(dst) == XRAY_AAR_SHA, 'official libXray AAR hash drift')


def check_retained_xray_aar(archive, work, env):
    with zipfile.ZipFile(archive) as z:
        names = z.namelist()
        require(len(names) == len(set(names)) and z.testzip() is None, 'invalid restored Xray AAR')
        native = {name for name in names if name.endswith('.so')}
        allowed = {f'jni/{abi}/libgojni.so' for abi in ('armeabi-v7a', 'arm64-v8a', 'x86', 'x86_64')}
        require(native <= allowed and {f'jni/{abi}/libgojni.so' for abi in XRAY_JNI_SHA} <= native,
                'unexpected native payload in restored Xray AAR')
        classes = work / 'inspect-xray-classes.jar'
        classes.write_bytes(z.read('classes.jar'))
        api = subprocess.check_output(['javap', '-classpath', str(classes), '-s', 'libXray.LibXray'], env=env, text=True)
        require(re.search(r'public static native java\.lang\.String invoke\(java\.lang\.String\);\s*descriptor: \(Ljava/lang/String;\)Ljava/lang/String;', api),
                'restored API v2 invoke descriptor missing')
        for abi, sha in XRAY_JNI_SHA.items():
            native_file = work / ('inspect-' + abi + '-libgojni.so')
            native_file.write_bytes(z.read(f'jni/{abi}/libgojni.so'))
            require(digest(native_file) == sha, 'restored Xray JNI hash drift: ' + abi)
            header = subprocess.check_output(['readelf', '-hW', str(native_file)], text=True)
            verify_elf_abi(header, abi, 'Xray ELF ABI: ' + abi)
            loads = [line.split() for line in subprocess.check_output(
                     ['readelf', '-lW', str(native_file)], text=True).splitlines()
                     if line.lstrip().startswith('LOAD ')]
            verify_elf_16k(loads, 'Xray project 16KiB gate: ' + abi)
            go = subprocess.check_output(['go', 'version', '-m', str(native_file)], env=env, text=True)
            require(f'dep\tgithub.com/xtls/xray-core\t{XRAY_CORE}' in go
                    and 'libXray-final' in go, 'retained custom Xray core identity: ' + abi)
            print('PASS_RETAINED_XRAY_JNI', abi, native_file.stat().st_size, sha, flush=True)
    print('PASS_RETAINED_XRAY_AAR', archive.stat().st_size, digest(archive), flush=True)


def validate_retained_xray(src, recovery, env, jar, golden, retained_output=None):
    builder = src / 'migration/build-published-libxray-aar.py'
    require(builder.is_file() and git_blob(builder.read_bytes()) == '53be6168ee484548549ef99ff558b6dc2cd3dfb2',
            'retained published libXray builder drift')
    with tempfile.TemporaryDirectory(prefix='fingmi-xray-', dir=recovery.parent) as tmp:
        work = Path(tmp)
        for name, (url, size, sha) in XRAY_ASSETS.items():
            if name not in ('v7.apk', 'v8.apk'):
                fetch_xray_asset(work / name, url, size, sha, env)
        official = work / 'official.aar'
        extract_official_xray(work / 'official.zip', official)
        jadx = extract_jadx(work / 'jadx.zip', work / 'jadx-tool')
        project = work / 'project'
        project.mkdir()
        for name in ('xray', 'libxray'):
            shutil.copytree(src / name, project / name)
        shutil.copytree(recovery / 'gradle', project / 'gradle')
        for name in ('gradlew', 'gradle.properties', 'build.gradle', 'local.properties'):
            shutil.copyfile(recovery / name, project / name)
        settings = (recovery / 'settings.gradle').read_text(encoding='utf-8')
        settings, count = re.subn(r"(?m)^include ':(?:catvod|tv-recovery)'\n", '', settings)
        require(count == 2 and not re.search(r'(?m)^include ', settings), 'retained Xray settings drift')
        (project / 'settings.gradle').write_text(settings + "\ninclude ':libxray'\ninclude ':xray'\n", encoding='utf-8')
        aar = project / 'libxray/libs/libXray.aar'
        require(not aar.exists() and not (project / 'app').exists(), 'retained Xray build scope drift')
        aar.parent.mkdir(exist_ok=True)
        subprocess.run([sys.executable, str(builder), '--official-aar', str(official),
                        '--v7-apk', str(golden / 'v7.apk'), '--v8-apk', str(golden / 'v8.apk'),
                        '--jadx', str(jadx), '--android-jar', str(jar), '--work-dir', str(work / 'bindings'),
                        '--to', str(aar)], env=env, check=True, timeout=360)
        check_retained_xray_aar(aar, work, env)
        run(project, ':xray:assembleDebug', ':xray:testDebugUnitTest', env=env)
        tests(project, 'xray', 3)
        if retained_output is not None:
            require(not retained_output.exists() and retained_output.is_relative_to(recovery),
                    'retained Xray full-candidate output collision')
            retained_output.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(aar, retained_output)
            require(digest(retained_output) == digest(aar), 'retained Xray same-run copy drift')
            print('PASS_RETAINED_XRAY_FULL_CANDIDATE_INPUT', retained_output.stat().st_size,
                  digest(retained_output), flush=True)
        print('RETAINED_XRAY_LIBRARY_ONLY_NO_NATIVE_EXECUTION_NO_APK_NO_UPLOAD', flush=True)


def independent_gate(label, action):
    # Preserve a real failing exit status. Other isolated gates still run.
    try:
        action()
    except Exception as exc:
        traceback.print_exc()
        rc = exc.returncode if isinstance(exc, subprocess.CalledProcessError) else 1
        rc = rc if rc > 0 else 128 - rc
        print(label + '_EXIT', rc, flush=True)
        return rc
    print(label + '_EXIT', 0, flush=True)
    return 0


def validate_recovery(dst, env):
    run(dst, ':catvod:assembleDebug', ':tv-recovery:assembleDebug',
        ':tv-recovery:testDebugUnitTest', env=env)
    tests(dst, 'tv-recovery')
    isolate_proxy_junit(dst)
    run(dst, ':catvod:testDebugUnitTest', '--tests',
        'com.github.catvod.net.OkProxySelectorTest', env=env)
    tests(dst, 'catvod', 16)


def fetch_golden(work, env):
    for name in ('v7.apk', 'v8.apk'):
        url, size, sha = XRAY_ASSETS[name]
        fetch_xray_asset(work / name, url, size, sha, env)


def isolate_library_root(dst):
    # This root is a temporary copy only. Do not resolve an unused app plugin.
    root = dst / 'build.gradle'
    data = root.read_bytes()
    require(git_blob(data) == 'e75bf126cf8e166daf53b2e7605b812cb5987275',
            'fixed upstream root Gradle drift')
    anchor = b'    alias libs.plugins.android.application apply false\n'
    require(data.count(anchor) == 1 and
            data.count(b'    alias libs.plugins.android.library apply false\n') == 1,
            'fixed root plugin declaration drift')
    root.write_bytes(data.replace(anchor, b'', 1))
    print('ISOLATED_LIBRARY_ONLY_ROOT_AGP_9_5_1', flush=True)



def validation_scope(src):
    # The immutable workflow invokes only these two ordinary entry modes.
    # A scoped push requires a fixed marker shape, genuine event/repo/ref, and
    # the trigger commit's actual parent, not a caller-supplied command.
    if os.environ.get('GITHUB_EVENT_NAME') != 'push':
        return 'full'
    sha = os.environ.get('GITHUB_SHA', '')
    require(os.environ.get('GITHUB_REPOSITORY') == 'rileyaaa/FingMi-Xray' and
            os.environ.get('GITHUB_REF') == 'refs/heads/FingMi-Xray_5.9.0-adapted' and
            re.fullmatch(r'[0-9a-f]{40}', sha), 'unexpected push validation context')
    marker = subprocess.check_output(['git', '-C', str(src), 'show', sha + ':.ac-trigger'])
    require(marker == (src / '.ac-trigger').read_bytes() and len(marker) <= 1024,
            'trigger marker identity drift')
    fields = {}
    for line in marker.decode('ascii').splitlines():
        key, sep, value = line.partition('=')
        require(sep and key not in fields and key in ('utc', 'target', 'purpose', 'scope'),
                'invalid trigger marker field')
        fields[key] = value
    require(set(fields) in ({'utc', 'target', 'purpose'}, {'utc', 'target', 'purpose', 'scope'})
            and re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z', fields['utc'])
            and re.fullmatch(r'[0-9a-f]{40}', fields['target'])
            and 1 <= len(fields['purpose']) <= 240
            and all(32 <= ord(c) < 127 for c in fields['purpose']),
            'invalid trigger marker value')
    commit = subprocess.check_output(['git', '-C', str(src), 'cat-file', '-p', sha], text=True)
    parents = re.findall(r'(?m)^parent ([0-9a-f]{40})$', commit.partition('\n\n')[0])
    require(parents == [fields['target']], 'marker target is not the trigger commit parent')
    scope = fields.get('scope', 'full')
    require(scope in ('full', 'full-sdk-cache-only', 'native-media', 'host-source', 'audio-effects',
                      'java-media-effects', 'libass-font', 'libass-position', 'host-ui', 'host-android',
                      'dependency-probe', 'iso-library', 'exo-decoder-library', 'content-type-library',
                      'host-javac'),
            'unknown validation scope')
    return scope


def native_media(src, dst, env, full=False, retained=None, host_javac=False, recovery_started=None):
    command = [sys.executable, str(src / 'migration/build-native-producer.py'),
               str(src), str(dst.parent)]
    require(not host_javac or full and retained is not None, 'scoped host compile input absent')
    if full:
        command.extend(('--host-javac' if host_javac else '--full-candidate',
                        str(retained) if retained is not None else 'none'))
    env = dict(env)
    env.pop('FINGMI_FULL_NATIVE_DEADLINE', None)
    timeout = 3000
    if recovery_started is not None:
        require(full and not host_javac and env.get('FINGMI_FULL_DEPENDENCY_RECOVERY') == '1',
                'full native budget context drift')
        policy = src / 'migration/host-javac-scope.py'
        require(policy.is_file() and policy.resolve() == policy and
                git_blob(policy.read_bytes()) == 'b0de3043c1b4235c6a8a9e8fdb70f18279b8fd28', 'full native budget policy identity')
        now = time.monotonic()
        timeout, deadline = runpy.run_path(str(policy))['full_native_window'](recovery_started, now)
        env['FINGMI_FULL_NATIVE_DEADLINE'] = repr(deadline)
        print('FULL_NATIVE_ADMISSION_SECONDS', round(now - recovery_started, 1),
              round(timeout, 1), round(deadline - now, 1),
              'PREPARATION_OUTER_INNER', flush=True)
    try:
        subprocess.run(command, env=env, check=True, timeout=timeout)
    except subprocess.CalledProcessError as exc:
        print('NATIVE_MEDIA_TERMINAL', 'COMMAND_EXIT', exc.returncode, flush=True)
        # The frozen CI receipt accepts this generic, truthful build-failure
        # label only. Detailed redacted native diagnostics remain in the job log.
        print('BUILD FAILED', flush=True)
        raise
    except (subprocess.TimeoutExpired, OSError) as exc:
        print('NATIVE_MEDIA_TERMINAL',
              'TIMEOUT' if isinstance(exc, subprocess.TimeoutExpired) else 'LAUNCH_FAILED', flush=True)
        print('BUILD FAILED', flush=True)
        raise


def retained_jvm_regressions(src, env):
    # Same actual tests as the fixed-source preflight; JVM/test doubles are
    # not device or Android Binder evidence.
    scripts = {
        'test-tv-network-recovery-reentry.py': 'fecc20a2be97dd3c467e66b97a0344f1b765681f',
        'test-xray-normalizer-parity.py': '2d8dbe33e25fd31773cecdb0c3192ff6add4a77e',
        'test-xray-error-sanitizer.py': '13daaa28e96123d859a95ce38ed20a1b165675d5',
        'test-xray-session-races.py': '349cd0d6ead9288b0f6289c483eff8e123124890',
    }
    failures = []
    for name, sha in scripts.items():
        path = src / 'tests' / name
        require(path.is_file() and not path.is_symlink() and git_blob(path.read_bytes()) == sha,
                'retained regression input drift ' + name)
        failures.append(independent_gate('FULL_RETAINED_JVM_' + name, lambda:
            subprocess.run([sys.executable, str(path)], cwd=src, env=env, check=True, timeout=180)))
    require(not any(failures), 'retained JVM regression failure')
    print('PASS_FULL_RETAINED_JVM_REGRESSIONS_4_NO_DEVICE', flush=True)
    ownership = src / 'tests/test-xray-service-ownership.py'
    require(ownership.is_file() and ownership.resolve() == ownership and
            git_blob(ownership.read_bytes()) == '449b5751d25f8e49a9bd38e569b0e47f86bb642c',
            'actual Xray Service ownership regression identity')
    subprocess.run([sys.executable, str(ownership)], cwd=src, env=env, check=True, timeout=180)
    pin_store = src / 'tests/test-xray-pin-store.py'
    require(pin_store.is_file() and pin_store.resolve() == pin_store and
            git_blob(pin_store.read_bytes()) == '3acb9dfdf43aaa4d99e106ea0257b5f8df05d1f1',
            'actual Xray pin store regression identity')
    subprocess.run([sys.executable, str(pin_store)], cwd=src, env=env, check=True, timeout=180)
    stop = src / 'tests/test-xray-stop-after-error.py'
    require(stop.is_file() and stop.resolve() == stop and
            git_blob(stop.read_bytes()) == '9b08c3530e3f8db478daa54dc931e6135004537c',
            'explicit stop regression identity')
    subprocess.run([sys.executable, str(stop)], cwd=src, env=env, check=True, timeout=180)
    # Actual retained bridge/security Java; the fixture deliberately does not
    # claim Core/JNI, AndroidKeyStore, real JSON parsing or network handshakes.
    probe = src / 'tests/test-xray-probe-trust-boundary.py'
    require(probe.is_file() and probe.resolve() == probe and
            git_blob(probe.read_bytes()) == '1da5bd7dd8cb6f67d497ccddf9797f4a20f97f09',
            'retained probe trust regression identity')
    subprocess.run([sys.executable, str(probe)], cwd=src, env=env, check=True, timeout=180)


def main():
    recovery_started = time.monotonic()
    require(len(sys.argv) == 4, 'usage: build-libraries.py <candidate> <new-project> recovery|node')
    src, dst = [Path(p).resolve() for p in sys.argv[1:3]]
    mode = sys.argv[3]
    require(mode in ('recovery', 'node') and not dst.exists(), 'invalid project target')
    scope = validation_scope(src)
    print('CANDIDATE_VALIDATION_SCOPE', scope, mode, flush=True)
    full_budget = None
    if scope == 'full' and mode == 'recovery':
        budget_policy = src / 'migration/host-javac-scope.py'
        require(budget_policy.is_file() and budget_policy.resolve() == budget_policy and
                git_blob(budget_policy.read_bytes()) == 'b0de3043c1b4235c6a8a9e8fdb70f18279b8fd28',
                'full opening budget policy identity')
        full_budget = runpy.run_path(str(budget_policy))
        print('FULL_BUDGET_OPEN', 'job_seconds', full_budget['CANDIDATE_JOB_SECONDS'],
              'stage_allowance', full_budget['STAGE_ALLOWANCE_SECONDS'],
              'node_tail', full_budget['NODE_TAIL_ALLOWANCE_SECONDS'],
              'native_limit', full_budget['NATIVE_LIMIT_SECONDS'],
              'native_outer_limit', full_budget['NATIVE_OUTER_LIMIT_SECONDS'],
              'native_cleanup', full_budget['NATIVE_CLEANUP_ALLOWANCE_SECONDS'],
              'host_reserve', full_budget['FULL_RESERVE_SECONDS'],
              'compile_allowance', full_budget['HOST_COMPILE_ALLOWANCE_SECONDS'],
              'avif_rebuild_allowance', full_budget['HOST_AVIF_REBUILD_ALLOWANCE_SECONDS'],
              'guard_allowance', full_budget['HOST_GUARD_ALLOWANCE_SECONDS'],
              'assembly_handoff', full_budget['HOST_ASSEMBLY_HANDOFF_SECONDS'],
              'assembly_min', full_budget['HOST_ASSEMBLY_MIN_SECONDS'],
              'assembly_cap', full_budget['HOST_ASSEMBLY_CAP_SECONDS'],
              'audit_reserve', full_budget['HOST_APK_AUDIT_SECONDS'], flush=True)

    def budget_remaining(label):
        if full_budget is not None:
            remaining = full_budget['CANDIDATE_JOB_SECONDS'] - full_budget['STAGE_ALLOWANCE_SECONDS'] - full_budget['NODE_TAIL_ALLOWANCE_SECONDS'] - (time.monotonic() - recovery_started)
            print('FULL_BUDGET_REMAIN', label, max(0, int(remaining)), flush=True)
    if scope == 'dependency-probe':
        if mode == 'node':
            print('SCOPE_DEPENDENCY_PROBE_NODE_NOT_RUN_FULL_VALIDATION_REQUIRED', flush=True)
            return
        # The existing scoped marker is already validated against the real
        # trigger parent. A fixed purpose selects only this public archive.
        if b'purpose=mbedtls-3.6.7 official release single runner archive identity probe' in (src / '.ac-trigger').read_bytes().splitlines():
            helper = src / 'migration/native-source-transport.py'
            require(helper.is_file() and helper.resolve() == helper and
                    git_blob(helper.read_bytes()) == 'f181fe5b99d2aa0d910529edd2ea39edc08332d9',
                    'fixed mbedtls diagnostic helper drift')
            result = independent_gate('SCOPED_MBEDTLS_ARCHIVE_PROBE', lambda: subprocess.run(
                [sys.executable, str(helper), '--probe-mbedtls', str(src), str(dst.parent)],
                check=True, timeout=270))
            if result:
                print('BUILD FAILED', flush=True)
                raise SystemExit(result)
            print('SCOPE_DEPENDENCY_PROBE_ONLY_FULL_VALIDATION_REQUIRED_NO_APK_NO_UPLOAD', flush=True)
            return
        # Metadata/cache triage for the currently observed AGP and NanoHTTPD
        # failure. Reuse the previously reviewed bounded POM probe; do not
        # transfer a large SDK28 JAR merely to test a different coordinate.
        helper = src / 'migration/probe-fixed-dependencies.py'
        require(helper.is_file() and helper.resolve() == helper and
                git_blob(helper.read_bytes()) == 'cd7f3e59249073bba178cafb77a564b47c1790d9',
                'fixed dependency probe helper drift')
        result = independent_gate('SCOPED_DEPENDENCY_PROBE', lambda: subprocess.run(
            [sys.executable, str(helper), str(src), str(dst.parent)], check=True, timeout=180))
        if result:
            print('BUILD FAILED', flush=True)
            raise SystemExit(result)
        print('SCOPE_DEPENDENCY_PROBE_ONLY_FULL_VALIDATION_REQUIRED_NO_APK_NO_UPLOAD', flush=True)
        return
    host_javac = scope == 'host-javac'
    owned_full = scope in ('full', 'host-javac')
    if host_javac and mode == 'node':
        print('HOST_JAVAC_SCOPE_NODE_NOT_RUN_FULL_VALIDATION_REQUIRED', flush=True)
        return
    if owned_full:
        regression = src / 'migration/test-host-javac-scope.py'
        require(regression.is_file() and regression.resolve() == regression and
                git_blob(regression.read_bytes()) == 'c69b2c9d10a1561d60594a44775e45ef282c0fd8', 'scoped scheduler regression identity')
        runpy.run_path(str(regression))['verify'](dst.parent)
    env = dict(os.environ)
    if owned_full:
        # Both frozen workflow phases share the same runner-local scratch root.
        # Never seed cache contents or assume a preceding run can supply them.
        home = dst.parent / 'full-gradle-home'
        if mode == 'recovery':
            home.mkdir(mode=0o700)
        require(home.is_dir() and home.resolve() == home, 'full owned Gradle home absent/drift')
        env['GRADLE_USER_HOME'] = str(home)
        env['FINGMI_FULL_DEPENDENCY_RECOVERY'] = '1'
        install_repository_policy(src, home, env, create=(mode == 'recovery'))
        print('FULL_OWNED_GRADLE_HOME', mode, flush=True)
        if mode == 'node':
            stop_full_after_limit(env)
            verify_recovered_coordinate(src, env, 'org.nanohttpd:nanohttpd:2.3.1')
    java = Path(env['JAVA_HOME_21_X64'])
    env['JAVA_HOME'] = str(java)
    env['PATH'] = str(java / 'bin') + os.pathsep + env['PATH']
    version = subprocess.check_output([str(java / 'bin/javac'), '-version'],
                                      text=True, stderr=subprocess.STDOUT)
    require(re.search(r'\bjavac 21(?:\.|\s|$)', version), 'JDK21 absent')
    sdk = Path(env['ANDROID_HOME'])
    jar = sdk / 'platforms/android-37.0/android.jar'
    require(jar.is_file() and digest(jar) == SDK_SHA, 'fixed SDK37 jar absent/drift')
    if scope == 'content-type-library':
        if mode == 'node':
            print('SCOPED_CONTENT_TYPE_NODE_NOT_RUN_FULL_VALIDATION_REQUIRED', flush=True)
            return
        helper = src / 'migration/verify-content-type-library.py'
        require(helper.is_file() and helper.resolve() == helper and not helper.is_symlink()
                and git_blob(helper.read_bytes()) == '56a301648c20d58f3eeeb836fef9f5610f38ae03',
                'scoped ContentType helper identity drift')
        throttle_maven(env)
        rc = independent_gate('SCOPED_CONTENT_TYPE_LIBRARY', lambda: subprocess.run(
            [sys.executable, str(helper), str(src), str(dst.parent)],
            env=env, check=True, timeout=1700))
        if rc:
            print('BUILD FAILED', flush=True)
            raise SystemExit(rc)
        print('SCOPED_CONTENT_TYPE_LIBRARY_ONLY_FULL_VALIDATION_REQUIRED_NO_APK_NO_UPLOAD', flush=True)
        return
    if scope == 'exo-decoder-library':
        if mode == 'node':
            print('SCOPED_EXO_DECODER_NODE_NOT_RUN_FULL_VALIDATION_REQUIRED', flush=True)
            return
        helper = src / 'migration/verify-exo-decoder-library.py'
        require(helper.is_file() and helper.resolve() == helper and not helper.is_symlink()
                and git_blob(helper.read_bytes()) == 'fdf65db8f50932b62295b28c43facae9a0eab79c',
                'scoped Exo decoder helper identity drift')
        throttle_maven(env)
        rc = independent_gate('SCOPED_EXO_DECODER_LIBRARY', lambda: subprocess.run(
            [sys.executable, str(helper), str(src), str(dst.parent)],
            env=env, check=True, timeout=2300))
        if rc:
            print('BUILD FAILED', flush=True)
            raise SystemExit(rc)
        print('SCOPED_EXO_DECODER_LIBRARY_ONLY_FULL_VALIDATION_REQUIRED_NO_APK_NO_UPLOAD', flush=True)
        return
    if scope == 'iso-library':
        if mode == 'node':
            print('SCOPED_ISO_LIBRARY_NODE_NOT_RUN_FULL_VALIDATION_REQUIRED', flush=True)
            return
        helper = src / 'migration/verify-iso-library.py'
        require(helper.is_file() and helper.resolve() == helper and not helper.is_symlink()
                and git_blob(helper.read_bytes()) == '81eddf434fd001ebaf938814b7864fa26b0a3bd3',
                'scoped ISO library helper identity drift')
        throttle_maven(env)
        rc = independent_gate('SCOPED_ISO_LIBRARY', lambda: subprocess.run(
            [sys.executable, str(helper), str(src), str(dst.parent)],
            env=env, check=True, timeout=1900))
        if rc:
            print('BUILD FAILED', flush=True)
            raise SystemExit(rc)
        print('SCOPED_ISO_LIBRARY_ONLY_FULL_VALIDATION_REQUIRED_NO_APK_NO_UPLOAD', flush=True)
        return
    if scope in ('host-ui', 'host-android'):
        if mode == 'node':
            print('SCOPE_HOST_UI_NODE_NOT_RUN_PRIOR_REAL_PASS_FULL_VALIDATION_REQUIRED',flush=True)
            return
        helper=src/'migration/adopt-host-ui.py'
        require(helper.is_file() and not helper.is_symlink() and
                git_blob(helper.read_bytes())=='a8d983c111144773083251387306b303bf6b49e6',
                'scoped host UI helper identity drift')
        throttle_maven(env)
        command = [sys.executable, str(helper), str(src), str(dst.parent)]
        if scope == 'host-android':
            command.append('--android-ownership')
        label = 'SCOPED_HOST_ANDROID' if scope == 'host-android' else 'SCOPED_HOST_UI'
        result=independent_gate(label,lambda:subprocess.run(
            command,env=env,check=True,timeout=2200))
        if result:
            print('BUILD FAILED',flush=True)
            raise SystemExit(result)
        print(label + '_ONLY_FULL_VALIDATION_REQUIRED_NO_APK_NO_UPLOAD',flush=True)
        return
    if scope == 'libass-position':
        if mode == 'node':
            print('SCOPE_LIBASS_POSITION_NODE_NOT_RUN_PRIOR_REAL_PASS_FULL_VALIDATION_REQUIRED',flush=True)
            return
        helper=src/'migration/adopt-libass-position.py'
        require(helper.is_file() and not helper.is_symlink() and
                git_blob(helper.read_bytes())=='3d36848838166a888c6202cd88a9dc89a9fec599',
                'scoped libass position helper identity drift')
        result=independent_gate('SCOPED_LIBASS_POSITION',lambda:subprocess.run(
            [sys.executable,str(helper),str(src),str(dst.parent)],env=env,check=True,timeout=1600))
        if result:
            print('BUILD FAILED',flush=True)
            raise SystemExit(result)
        print('SCOPE_SECONDARY_TEXT_ONLY_FULL_VALIDATION_REQUIRED_NO_APK_NO_UPLOAD',flush=True)
        return
    if scope == 'libass-font':
        if mode == 'node':
            print('SCOPE_LIBASS_FONT_NODE_NOT_RUN_PRIOR_REAL_PASS_FULL_VALIDATION_REQUIRED',flush=True)
            return
        helper=src/'migration/adopt-libass-font.py'
        require(helper.is_file() and not helper.is_symlink() and
                git_blob(helper.read_bytes())=='046c9c3ede0908113c7d201580b2851cd769c286',
                'scoped libass font helper identity drift')
        result=independent_gate('SCOPED_LIBASS_FONT_CONFIG',lambda:subprocess.run(
            [sys.executable,str(helper),str(src),str(dst.parent)],env=env,check=True,timeout=1600))
        if result:
            print('BUILD FAILED',flush=True)
            raise SystemExit(result)
        print('SCOPE_LIBASS_FONT_ONLY_FULL_VALIDATION_REQUIRED_NO_APK_NO_UPLOAD',flush=True)
        return
    if scope == 'java-media-effects':
        if mode == 'node':
            print('SCOPE_JAVA_MEDIA_EFFECTS_NODE_NOT_RUN_PRIOR_REAL_PASS_FULL_VALIDATION_REQUIRED',flush=True)
            return
        helper=src/'migration/verify-java-media-effects.py'
        require(helper.is_file() and not helper.is_symlink() and
                git_blob(helper.read_bytes())=='80b6663adb35b60af42ec6a95f11a12bf904cb8a',
                'scoped Java media effects helper identity drift')
        result=independent_gate('SCOPED_JAVA_MEDIA_EFFECTS',lambda:subprocess.run(
            [sys.executable,str(helper),str(src),str(dst.parent)],env=env,check=True,timeout=1900))
        if result:
            print('BUILD FAILED',flush=True)
            raise SystemExit(result)
        print('SCOPE_JAVA_MEDIA_EFFECTS_ONLY_FULL_VALIDATION_REQUIRED_NO_APK_NO_UPLOAD',flush=True)
        return
    if scope == 'native-media':
        if mode == 'node':
            print('SCOPE_NATIVE_MEDIA_NODE_NOT_RUN; FULL_VALIDATION_REQUIRED', flush=True)
            return
        native_media(src, dst, env)
        print('SCOPE_NATIVE_MEDIA_ONLY; FULL_VALIDATION_REQUIRED; NO_APK_NO_UPLOAD', flush=True)
        return
    if scope == 'audio-effects':
        if mode == 'node':
            print('SCOPE_AUDIO_EFFECTS_NODE_NOT_RUN_PRIOR_VERIFIED_FULL_RUN_REQUIRED', flush=True)
            return
        deps = dependency_helper(src)
        deps['selftest']()
        owned = dst.parent / 'fixed-gradle-deps'
        owned.mkdir()
        prep_rc = independent_gate('ROBOLECTRIC_DEPENDENCY_PREPARATION', lambda:
            deps['prepare_robolectric'](src, env, owned))
        if prep_rc:
            print('BUILD FAILED', flush=True)
            raise SystemExit(prep_rc)
        helper = src / 'migration/verify-audio-effects.py'
        require(helper.is_file() and not helper.is_symlink() and
                git_blob(helper.read_bytes()) == 'e901bdc95295c353831af73c9d9b29f63dd5f323',
                'audio effects helper identity drift')
        result = independent_gate('AUDIO_EFFECTS_SOURCE_AND_PCM', lambda: subprocess.run(
            [sys.executable, str(helper), str(src), str(dst.parent)],
            env=env, check=True, timeout=1500))
        if result:
            print('BUILD FAILED', flush=True)
            raise SystemExit(result)
        print('SCOPE_AUDIO_EFFECTS_ONLY_FULL_VALIDATION_REQUIRED_NO_APK_NO_UPLOAD', flush=True)
        return
    if scope == 'host-source':
        if mode == 'node':
            print('SCOPE_HOST_SOURCE_NODE_NOT_RUN_PRIOR_VERIFIED_FULL_RUN_REQUIRED', flush=True)
            return
        failures = [
            independent_gate('CURRENT_PORT_HOST_JVM', lambda: subprocess.run(
                [sys.executable, str(src / 'migration/verify-ported-host.py'),
                 str(src), str(dst.parent)], env=env, check=True, timeout=360)),
            independent_gate('AUDIO_SAME_SOURCE_PORT', lambda: subprocess.run(
                [sys.executable, str(src / 'migration/verify-audio-source-port.py'),
                 str(src), str(dst.parent)], env=env, check=True, timeout=1500)),
        ]
        if any(failures):
            print('HOST_SOURCE_INDEPENDENT_GATES_FAILED', failures, flush=True)
            raise SystemExit(next(rc for rc in failures if rc))
        print('SCOPE_HOST_SOURCE_ONLY_FULL_VALIDATION_REQUIRED_NO_APK_NO_UPLOAD', flush=True)
        return
    modules = ('catvod', 'tv-recovery') if mode == 'recovery' else ('catvod', 'nodejs')
    if mode == 'node':
        throttle_maven(env)
        node_profile, ndk_version, cmake_version = select_node_toolchain(sdk, env)
    if owned_full:
        for path, sha in (
                ('gradlew', '4f906e0c811fc9e230eb44819f509cd0627f2600'),
                ('gradle/wrapper/gradle-wrapper.jar', 'e708b1c023ec8b20f512888fe07c5bd3ff77bb8f'),
                ('gradle/wrapper/gradle-wrapper.properties', 'b5720b64300eaa3fe50d7f0548e9da82ce067a24')):
            source = src / path
            require(source.is_file() and source.resolve() == source and
                    git_blob(source.read_bytes()) == sha, 'fixed TV wrapper input drift ' + path)
        print('FULL_FIXED_WRAPPER_DISTRIBUTION_SHA256', GRADLE_SHA, flush=True)
    dst.mkdir()
    for path in ('gradle', *modules):
        shutil.copytree(src / path, dst / path)
    for path in ('gradlew', 'gradle.properties', 'build.gradle'):
        shutil.copyfile(src / path, dst / path)
    isolate_library_root(dst)
    # Only this disposable library project uses the already verified runner JDK21.
    # Keep the fixed upstream JetBrains daemon criteria intact in the source tree.
    daemon = dst / 'gradle/gradle-daemon-jvm.properties'
    require(daemon.is_file() and git_blob(daemon.read_bytes()) ==
            '5c34300fa6dcc608b3e326737a7a19e54a1910fd',
            'upstream daemon criteria drift')
    daemon.unlink()
    print('ISOLATED_GRADLE_DAEMON_JDK21', version.strip(), flush=True)
    if mode == 'node':
        gradle = dst / 'nodejs/build.gradle'
        data = gradle.read_bytes()
        require(git_blob(data) == 'ce351d5dea5828a387bad7b61e9c52ffcc5912d1',
                'upstream Node Gradle drift')
        text = data.decode('utf-8')
        sdk_anchor = '    compileSdk libs.versions.compileSdk.get().toInteger()\n'
        cmake_anchor = "            version = '3.22.1'\n"
        require(text.count(sdk_anchor) == 1 and text.count(cmake_anchor) == 1,
                'Node isolated toolchain anchors drift')
        text = text.replace(sdk_anchor, sdk_anchor + "\n    ndkVersion = '" + ndk_version + "'\n", 1)
        text = text.replace(cmake_anchor, "            version = '" + cmake_version + "'\n", 1)
        gradle.write_text(text, encoding='utf-8')
    settings = (src / 'settings.gradle').read_text(encoding='utf-8')
    settings, removed = re.subn(r'(?m)^include [^\n]+\n', '', settings)
    require(removed == 9, 'unexpected settings include count')
    (dst / 'settings.gradle').write_text(settings + '\n' +
        ''.join(f"include ':{name}'\n" for name in modules), encoding='utf-8')
    props = dst / 'gradle.properties'
    with props.open('a', encoding='utf-8') as f:
        f.write('\nandroid.builder.sdkDownload=false\norg.gradle.java.installations.auto-download=false\n'
                'org.gradle.java.installations.auto-detect=false\n'
                'org.gradle.java.installations.paths=' + str(java) + '\n')
    wrapper = dst / 'gradle/wrapper/gradle-wrapper.properties'
    text = wrapper.read_text(encoding='utf-8')
    require('gradle-9.7.1-bin.zip' in text and 'distributionSha256Sum=' not in text,
            'unexpected upstream wrapper')
    with wrapper.open('a', encoding='utf-8') as f:
        f.write('\ndistributionSha256Sum=' + GRADLE_SHA + '\n')
    local = 'sdk.dir=' + str(sdk) + '\n'
    if mode == 'node':
        local += 'cmake.dir=' + str(sdk / 'cmake' / cmake_version) + '\n'
    (dst / 'local.properties').write_text(local, encoding='utf-8')
    require(not (dst / 'app').exists(), 'independent project must not configure app signing')
    if mode == 'recovery':
        failures = [independent_gate('RETAINED_JVM_REGRESSIONS',
                                     lambda: retained_jvm_regressions(src, env))]
        failures.append(independent_gate('CURRENT_PORT_HOST_JVM', lambda: subprocess.run(
            [sys.executable, str(src / 'migration/verify-ported-host.py'), str(src), str(dst.parent)],
            env=env, check=True, timeout=360)))
        budget_remaining('recovery-catvod')
        recovery_rc = independent_gate('RECOVERY_CATVOD', lambda: validate_recovery(dst, env))
        failures.append(recovery_rc)
        if owned_full:
            stop_full_after_limit(env)
            if recovery_rc == 0:
                failures.append(independent_gate('FULL_ACTUAL_AGP_OFFLINE_REPLAY', lambda:
                    run(dst, 'help', env=dict(env, FINGMI_GRADLE_OFFLINE='1'))))
        # Install the already approved exact Node/AGP SDK packages once if
        # absent, before the independent unsigned packaging targets; the
        # frozen node step verifies and reuses them later.
        if host_javac:
            print('HOST_JAVAC_SCOPE_NODE_TOOLCHAIN_NOT_RUN', flush=True)
        else:
            budget_remaining('exact-sdk')
            failures.append(independent_gate('FULL_EXACT_SDK_TOOLCHAIN', lambda:
                select_node_toolchain(sdk, env)))
        throttle_maven(env)
        # Prepare both known cold Maven dependency lanes before the expensive
        # native graph. Use the exact wrappers and normal shared Gradle cache.
        deps = dependency_helper(src)
        deps['selftest']()
        owned = dst.parent / 'fixed-gradle-deps'
        owned.mkdir()
        if owned_full:
            stop_full_after_limit(env)
        def node_preparation():
            deps['prepare_node'](src, dst, env, owned)
            if owned_full:
                verify_recovered_coordinate(src, env, 'org.nanohttpd:nanohttpd:2.3.1')
        node_prep = 0
        if host_javac:
            print('HOST_JAVAC_SCOPE_NODE_DEPENDENCY_NOT_RUN', flush=True)
        else:
            budget_remaining('node-dependencies')
            node_prep = independent_gate('NODE_DEPENDENCY_PREPARATION', node_preparation)
            failures.append(node_prep)
        throttle_maven(env)
        if owned_full:
            stop_full_after_limit(env)
        if scope == 'full' and node_prep == 0 and recovery_rc == 0:
            budget_remaining('avif-fixed-origins')
            def avif_preparation():
                helper = src / 'migration/host-native-inputs.py'
                require(helper.is_file() and helper.resolve() == helper and
                        git_blob(helper.read_bytes()) == '24c87d7c8b85873a046676c043f7b7def5e0e1c7',
                        'AVIF fixed origin helper identity')
                origin = runpy.run_path(str(helper))
                origin['selftest_origin_cache']()
                # This early lane is charged to actual preparation, never to
                # the reserved host packaging or audit windows.
                deadline = min(time.monotonic() + origin['ORIGIN_PREPARATION_SECONDS'],
                               recovery_started + full_budget['CANDIDATE_JOB_SECONDS']
                               - full_budget['STAGE_ALLOWANCE_SECONDS']
                               - full_budget['NODE_TAIL_ALLOWANCE_SECONDS']
                               - full_budget['NATIVE_CLEANUP_ALLOWANCE_SECONDS']
                               - full_budget['FULL_RESERVE_SECONDS'])
                origin['prepare_origins'](src, dst, env, owned, deps, deadline)
            avif_rc = independent_gate('AVIF_FIXED_ORIGIN_PREPARATION', avif_preparation)
            if avif_rc:
                print('FULL_CANDIDATE_NOT_RUN_AVIF_FIXED_ORIGINS_UNCLOSED', flush=True)
                print('BUILD FAILED', flush=True)
                raise SystemExit(avif_rc)
            stop_full_after_limit(env)
        retained = dst / 'full-inputs/libXray.aar'
        retained_ready = False
        with tempfile.TemporaryDirectory(prefix='fingmi-golden-', dir=dst.parent) as tmp:
            golden = Path(tmp)
            budget_remaining('golden-assets')
            golden_rc = independent_gate('GOLDEN_ASSETS', lambda: fetch_golden(golden, env))
            failures.append(golden_rc)
            if golden_rc == 0:
                # The official runtime mismatch is an already established
                # rejection, not an input to this candidate. Keep its prior
                # evidence; no redundant official APK audit/download.
                print('OFFICIAL_MPV_REJECTED_NOT_ADOPTED_USE_SAME_RUN_SOURCE', flush=True)
                if recovery_rc == 0:
                    budget_remaining('retained-xray')
                    print('RETAINED_XRAY_LIBRARY_BEGIN', flush=True)
                    xray_rc = independent_gate('RETAINED_XRAY_LIBRARY', lambda:
                        validate_retained_xray(src, dst, env, jar, golden, retained))
                    failures.append(xray_rc)
                    retained_ready = xray_rc == 0
                else:
                    print('RETAINED_XRAY_LIBRARY_NOT_RUN_RECOVERY_AGP_GATE_FAILED', flush=True)
            else:
                print('XRAY_NOT_RUN_GOLDEN_ASSET_GATE_FAILED', flush=True)
        throttle_maven(env)
        if owned_full:
            stop_full_after_limit(env)
        env.pop('FINGMI_ROBOLECTRIC_SDK_DIR',None)
        cache_only = scope == 'full-sdk-cache-only'
        if cache_only:
            print('FULL_FIXED_ROBOLECTRIC_SDK_CACHE_ONLY_NO_ONLINE_DOWNLOAD',flush=True)
        media_prep = 0
        if host_javac:
            print('HOST_JAVAC_SCOPE_FIXED_ROBOLECTRIC_SDK_NOT_RUN_FULL_VALIDATION_REQUIRED', flush=True)
        else:
            budget_remaining('robolectric-dependencies')
            media_prep = independent_gate('ROBOLECTRIC_DEPENDENCY_PREPARATION', lambda:
                deps['prepare_robolectric'](src, env, owned, cache_only=cache_only))
            failures.append(media_prep)
        if media_prep:
            env.pop('FINGMI_ROBOLECTRIC_SDK_DIR',None)
            print('MANDATORY_ROBOLECTRIC_TEST_DEPENDENCY_GATE_UNCLOSED',flush=True)
        throttle_maven(env)
        try:
            if owned_full:
                stop_full_after_limit(env)
            if owned_full and (node_prep or recovery_rc or (host_javac and not retained_ready)):
                print('FULL_CANDIDATE_NOT_RUN_AGP_OR_FIXED_NODE_DEPENDENCIES_UNAVAILABLE', flush=True)
                print('BUILD FAILED', flush=True)
            elif media_prep and not cache_only:
                print('FULL_CANDIDATE_NOT_RUN_FIXED_TEST_DEPENDENCIES_UNAVAILABLE', flush=True)
                print('BUILD FAILED', flush=True)
            else:
                if media_prep:
                    print('FULL_INDEPENDENT_MEDIA_BUILD_CONTINUES_MANDATORY_JUNIT_UNCLOSED_NO_HOST_APK',flush=True)
                budget_remaining('native-admission')
                failures.append(independent_gate('FULL_CANDIDATE_PRODUCER_CONSUMER', lambda:
                    native_media(src, dst, env, full=True, retained=retained if retained_ready else None,
                                 host_javac=host_javac,
                                 recovery_started=recovery_started if scope == 'full' else None)))
        finally:
            if retained.is_file() and not retained.is_symlink():
                retained.unlink()
            if retained.parent.is_dir() and not any(retained.parent.iterdir()):
                retained.parent.rmdir()
        if any(failures):
            print('INDEPENDENT_LIBRARY_MEDIA_GATES_FAILED', failures, flush=True)
            raise SystemExit(next(rc for rc in failures if rc))
    else:
        deps = dependency_helper(src)
        # A full candidate prepares NanoHTTPD in the earlier recovery lane.
        # Always resolve the actual Node project offline, even without a
        # rate-limit event, and verify the exact consumed artifact.
        deps['configure_node_verification'](dst, dst.parent / 'fixed-gradle-deps', env)
        env['FINGMI_GRADLE_OFFLINE'] = '1'
        print('NODE_ACTUAL_GRADLE_OFFLINE_REQUIRED', flush=True)
        run(dst, ':nodejs:fingmiVerifyPreparedNanohttpd', ':nodejs:assembleDebug', env=env)
        check_node(dst)
        if node_profile != 'exact':
            raise RuntimeError('exact Node toolchain not verified; alternate diagnostic only')
        print('NODE_EXACT_TOOLCHAIN_VERIFIED', flush=True)


if __name__ == '__main__':
    runner = None
    if len(sys.argv) == 4 and sys.argv[3] in ('recovery', 'node'):
        try:
            helper = Path(__file__).with_name('ci-diagnostics.py')
            if not helper.is_symlink() and git_blob(helper.read_bytes()) == '64fdfb1570403141ddfdd62a4f276da0a62343df':
                runner = runpy.run_path(str(helper))['run_build']
        except Exception:
            # Diagnostic setup must not prevent the original build.
            runner = None
    if runner is None:
        main()
    else:
        # A started child is never retried; preserve its actual exit status.
        raise SystemExit(runner(Path(__file__).resolve(), sys.argv[1:]))
