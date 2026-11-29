#!/usr/bin/env python3
"""Real AGP library builds on a fixed candidate; never an APK/release build."""
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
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


def throttle_maven(env):
    logdir = env.get('FINGMI_CI_LOG_DIR')
    if not logdir:
        return
    path = Path(logdir) / 'ac-run.log'
    if not path.is_file() or path.is_symlink() or path.stat().st_size >= 16 * 1024 * 1024:
        env['FINGMI_GRADLE_OFFLINE'] = '1'
        print('GRADLE_OFFLINE_AFTER_LOG_LIMIT', flush=True)
    elif re.search(rb"Could not GET 'https://repo\.maven\.apache\.org/maven2/[^'\r\n]+'\. Received status code 429",
                   path.read_bytes()):
        env['FINGMI_GRADLE_OFFLINE'] = '1'
        print('GRADLE_OFFLINE_AFTER_RATE_LIMIT', flush=True)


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


def check_node(project):
    archive = project / 'nodejs/build/outputs/aar/nodejs-debug.aar'
    require(archive.is_file(), 'missing real nodejs-debug.aar')
    print('NODE_AAR', archive.stat().st_size, digest(archive), flush=True)
    with zipfile.ZipFile(archive) as z:
        names = z.namelist()
        require(len(names) == len(set(names)) and z.testzip() is None, 'bad Node AAR archive')
        expected = {f'jni/{abi}/{lib}' for abi in NODE_SHA
                    for lib in ('libnode.so', 'libnodebridge.so')}
        found = {p for p in names if p.startswith('jni/') and p.endswith('.so')
                 and p.rsplit('/', 1)[-1] in ('libnode.so', 'libnodebridge.so')}
        require(found == expected, 'missing/extra Node ABI entries')
        for abi, sha in NODE_SHA.items():
            original = z.read(f'jni/{abi}/libnode.so')
            actual = hashlib.sha256(original).hexdigest()
            print('NODE_AAR_ORIGINAL', abi, len(original), actual, flush=True)
            require(actual == sha, 'Node AAR changed fixed libnode.so: ' + abi)
            bridge = project / ('inspect-' + abi + '-libnodebridge.so')
            bridge.write_bytes(z.read(f'jni/{abi}/libnodebridge.so'))
            header = subprocess.check_output(['readelf', '-hW', str(bridge)], text=True)
            cls, machine = ('ELF64', 'AArch64') if abi == 'arm64-v8a' else ('ELF32', 'ARM')
            require(re.search(r'^\s*Class:\s+' + cls + r'\s*$', header, re.M)
                    and re.search(r'^\s*Machine:\s+' + machine + r'\s*$', header, re.M)
                    and re.search(r'^\s*Type:\s+DYN\b', header, re.M), 'bridge ELF ABI: ' + abi)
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
            require(loads and all(int(c[-1], 16) >= 16384 and
                    int(c[1], 16) % 16384 == int(c[2], 16) % 16384 for c in loads),
                    'bridge project 16KiB gate: ' + abi)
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


def main():
    require(len(sys.argv) == 4, 'usage: build-libraries.py <candidate> <new-project> recovery|node')
    src, dst = [Path(p).resolve() for p in sys.argv[1:3]]
    mode = sys.argv[3]
    require(mode in ('recovery', 'node') and not dst.exists(), 'invalid project target')
    env = dict(os.environ)
    java = Path(env['JAVA_HOME_21_X64'])
    env['JAVA_HOME'] = str(java)
    env['PATH'] = str(java / 'bin') + os.pathsep + env['PATH']
    version = subprocess.check_output([str(java / 'bin/javac'), '-version'],
                                      text=True, stderr=subprocess.STDOUT)
    require(re.search(r'\bjavac 21(?:\.|\s|$)', version), 'JDK21 absent')
    sdk = Path(env['ANDROID_HOME'])
    jar = sdk / 'platforms/android-37.0/android.jar'
    require(jar.is_file() and digest(jar) == SDK_SHA, 'fixed SDK37 jar absent/drift')
    modules = ('catvod', 'tv-recovery') if mode == 'recovery' else ('catvod', 'nodejs')
    if mode == 'node':
        throttle_maven(env)
        node_profile, ndk_version, cmake_version = select_node_toolchain(sdk, env)
    dst.mkdir()
    for path in ('gradle', *modules):
        shutil.copytree(src / path, dst / path)
    for path in ('gradlew', 'gradle.properties', 'build.gradle'):
        shutil.copyfile(src / path, dst / path)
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
        run(dst, ':catvod:assembleDebug', ':tv-recovery:assembleDebug',
            ':tv-recovery:testDebugUnitTest', env=env)
        tests(dst, 'tv-recovery')
        isolate_proxy_junit(dst)
        run(dst, ':catvod:testDebugUnitTest', '--tests',
            'com.github.catvod.net.OkProxySelectorTest', env=env)
        tests(dst, 'catvod', 16)
    else:
        run(dst, ':nodejs:assembleDebug', env=env)
        check_node(dst)
        if node_profile != 'exact':
            raise RuntimeError('exact Node toolchain not verified; alternate diagnostic only')
        print('NODE_EXACT_TOOLCHAIN_VERIFIED', flush=True)


if __name__ == '__main__':
    main()
