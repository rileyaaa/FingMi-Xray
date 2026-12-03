#!/usr/bin/env python3
"""Build the matched upstream AVIF JNI source, never impersonating its Maven AAR."""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import time
import xml.etree.ElementTree as ET
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ABIS = {'arm64-v8a': ('aarch64', 'aarch64-linux-android21'),
        'armeabi-v7a': ('arm', 'armv7a-linux-androideabi21')}
SO = 'libavif_android.so'
NDK = '25.2.9519653'
CMAKE = '3.22.1'
# Upstream 841110fd CMake CI path, not the different README libyuv shell pin.
SOURCES = {
    'libavif': {
        'url': 'https://github.com/AOMediaCodec/libavif.git',
        'ref': '841110fd8723abd0d5439cbb2cfb8e9cfa11f808',
        'commit': '841110fd8723abd0d5439cbb2cfb8e9cfa11f808',
        'tree': '3bb2d2881955b20a1b6a005e73a9acfbfe210169',
        'notices': {'LICENSE': '350eb9d15ce1553438b09b8cd14c803e86da316b'},
    },
    'dav1d': {
        'url': 'https://code.videolan.org/videolan/dav1d.git',
        'ref': 'refs/tags/1.5.1',
        'commit': '42b2b24fb8819f1ed3643aa9cf2a62f03868e3aa',
        'tree': '6d53a2a26291449a43244e2f3163e56ddecfe79e',
        'notices': {'COPYING': '875b138ecf6f2b2b8e402c51ea541d7740246504'},
    },
    'libyuv': {
        'url': 'https://chromium.googlesource.com/libyuv/libyuv',
        'ref': '4db2af62dab48895226be6b52737247e898ebe36',
        'commit': '4db2af62dab48895226be6b52737247e898ebe36',
        'tree': '367f7f4bb46934d03b5fd00afe3978a144bf8bf8',
        'notices': {'LICENSE': 'c911747a6b53f063503992c3903d932f54cf6c57',
                    'PATENTS': '64aa5c90d8fd97484876870a6722163468e9c0e7'},
    },
}
OFFICIAL_SHA = 'd2e3e0ac5ca2512b12527027b3bf815c54afdb3a2261855ed0f1ca8d06ab0c97'
GROUP = 'org.aomedia.avif.android'
PREFIX = '1.3.0.841110fd-fingmi16k-'
ORIGIN = 'FINGMI_SOURCE_REBUILD_NOT_MAVEN_OFFICIAL'
JNI_SOURCE = 'android_jni/avifandroidjni/src/main/jni'
JNI_CMAKE_BLOB = 'da944b3638200b4884d2282bf882b3db4e05aec2'
ROOT_CMAKE_BLOB = '558761e6bc597c8878012e0ea9667bd98a0349b6'


def require(ok, reason):
    if not ok:
        raise RuntimeError('AVIF source rebuild: ' + reason)


def blob(raw):
    return hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def sdk_identity(path, package, revision):
    props = path / 'source.properties'
    meta = path / 'package.xml'
    require(props.is_file() and meta.is_file(), 'missing exact SDK package ' + package)
    require(re.search(r'(?m)^Pkg\.Revision\s*=\s*' + re.escape(revision) + r'\s*$', props.read_text()),
            'SDK revision drift ' + package)
    local = [item for item in ET.parse(meta).getroot().iter() if item.tag.rsplit('}', 1)[-1] == 'localPackage']
    require(len(local) == 1 and local[0].get('path') == package, 'SDK package path drift ' + package)
    return {'revision': revision, 'package_xml_sha256': digest(meta), 'properties_sha256': digest(props)}


def licenses(sdk):
    root = sdk / 'licenses'
    require(root.is_dir() and not root.is_symlink(), 'preaccepted SDK license directory absent')
    files = sorted(root.iterdir())
    require(files and all(p.is_file() and not p.is_symlink() for p in files), 'unexpected SDK license directory')
    return {p.name: digest(p) for p in files}


def link_command(lines, abi, export_map, cwd, archives):
    matches = []
    for line in lines.splitlines():
        clean = re.sub(r'^\[\d+/\d+\]\s*', '', line.strip())
        if '-shared' not in clean or SO not in clean:
            continue
        args = shlex.split(clean)
        if '-o' in args and Path(args[args.index('-o') + 1]).name == SO and '-shared' in args:
            matches.append((clean, args))
    require(len(matches) == 1, 'expected one avif_android final shared link ' + abi)
    command, args = matches[0]
    page_sizes = re.findall(r'(?:^|[,=\s])max-page-size=(0x[0-9a-fA-F]+|[0-9]+)(?=[,\s]|$)', command)
    require(page_sizes and int(page_sizes[-1], 0) == 16384,
            'final avif_android linker max-page-size missing or overridden ' + abi)
    require(any(x.startswith('-Wl,--version-script=') and x.split('=', 1)[1] == str(export_map) for x in args),
            'official JNI version export map not passed to link ' + abi)
    require(args.count('-Wl,-t') == 1, 'actual linker trace not requested ' + abi)
    # The pinned upstream avif target is libavif_internal.a; the separate
    # merged installation archive libavif.a is not the JNI target input.
    names = {'libavif.a', 'libavif_internal.a', 'libdav1d.a', 'libyuv.a'}
    expected = set(archives.values())
    candidates = [x for x in args if Path(x).name in names]
    require(len(candidates) == len(expected) and
            {(cwd / x).resolve() for x in candidates} == expected and
            all(Path(x).name == (cwd / x).resolve().name for x in candidates) and
            not any(re.search(r'(?:^|,)-l(?:avif(?:_internal)?|dav1d|yuv)(?:$|,)', x) for x in args),
            'wrong AVIF static dependency link ' + abi + ': ' + repr(candidates))
    require(any(x.startswith('--target=') and ('aarch64' if abi == 'arm64-v8a' else 'armv7') in x for x in args),
            'wrong AVIF compiler target ' + abi)
    return command, page_sizes


def link_trace(lines, abi, cwd, archives):
    """Require actual LLD -t input rows, not planned compiler argv."""
    kinds = {'libavif_internal.a': 'avif', 'libavif.a': 'avif',
             'libdav1d.a': 'dav1d', 'libyuv.a': 'yuv'}
    observed = {key: set() for key in archives}
    trace_rows = {key: [] for key in archives}
    # LLD prints archive paths and/or archive(member) rows. Ninja's verbose
    # compiler command is deliberately not accepted as trace evidence.
    pattern = re.compile(r'^\s*([^\s()]+\.a)(?:\(([^()\r\n]+)\))?\s*$')
    for line in lines.splitlines():
        match = pattern.fullmatch(line)
        if match is None:
            continue
        raw, member = match.groups()
        name = Path(raw).name
        if name not in kinds:
            continue
        kind = kinds[name]
        path = (cwd / raw).resolve()
        require(name == archives[kind].name and path == archives[kind],
                'unexpected actual linker archive ' + abi + ' ' + kind)
        observed[kind].add(path)
        trace_rows[kind].append((name, member or ''))
    require(all(observed[k] == {p} for k, p in archives.items()),
            'actual linker trace archive closure missing ' + abi)
    return {k: {'archive': p.name, 'trace_rows': len(trace_rows[k]),
                'member_rows': sum(bool(member) for _, member in trace_rows[k]),
                'trace_sha256': hashlib.sha256(json.dumps(trace_rows[k], separators=(',', ':')).encode()).hexdigest()}
            for k, p in archives.items()}


def archive_identity(path, owner, abi, toolbin, output):
    require(path.is_file() and path.resolve() == path and path.is_relative_to(owner),
            'ABI-owned static archive absent ' + abi + ' ' + path.name)
    with path.open('rb') as stream:
        magic = stream.read(8)
    require(magic in (b'!<arch>\n', b'!<thin>\n'), 'not a static archive ' + path.name)
    members = output([toolbin / 'llvm-ar', 't', path.name], path.parent).splitlines()
    header = output([toolbin / 'llvm-readelf', '-h', path.name], path.parent)
    elf_class, machine = ('ELF64', 'AArch64') if abi == 'arm64-v8a' else ('ELF32', 'ARM')
    require(members and re.findall(r'(?m)^\s*Class:\s*(\S+)\s*$', header) == [elf_class] * len(members)
            and re.findall(r'(?m)^\s*Machine:\s*(.*?)\s*$', header) == [machine] * len(members)
            and len(re.findall(r'(?m)^\s*Type:\s*REL\b', header)) == len(members),
            'static archive member ABI mismatch ' + abi + ' ' + path.name)
    thin = []
    if magic == b'!<thin>\n':
        for name in members:
            raw = path.parent / name
            member = raw.resolve()
            require(member.is_relative_to(owner) and member.is_file() and not raw.is_symlink(),
                    'thin archive member outside ABI-owned build ' + abi)
            thin.append((str(member.relative_to(owner)), digest(member)))
    return {'sha256': digest(path), 'members': len(members), 'class': elf_class,
            'machine': machine, 'thin_members': thin}


def selftest():
    # Command parsing only, not an executed NDK link.
    path = Path('/owned/exports.map')
    cwd = Path('/owned/jni-armv7')
    archives = {'avif': cwd / 'build/libavif_internal.a',
                'dav1d': Path('/owned/dav-armv7/src/libdav1d.a'),
                'yuv': Path('/owned/yuv-armv7/libyuv.a')}
    row = 'clang++ --target=armv7-none-linux-androideabi21 -shared -Wl,-z,max-page-size=4096 -Wl,-z,max-page-size=16384 -Wl,--version-script=/owned/exports.map -Wl,-t -o libavif_android.so build/libavif_internal.a ../dav-armv7/src/libdav1d.a ../yuv-armv7/libyuv.a'
    assert link_command(row, 'armeabi-v7a', path, cwd, archives)[1] == ['4096', '16384']
    absolute = row.replace('build/libavif_internal.a', str(archives['avif'])).replace('../dav-armv7/src/libdav1d.a', str(archives['dav1d'])).replace('../yuv-armv7/libyuv.a', str(archives['yuv']))
    assert link_command('[1/1] ' + absolute, 'armeabi-v7a', path, cwd, archives)[1][-1] == '16384'
    for bad in (row + ' -Wl,-z,max-page-size=4096', row.replace('16384', '4096'),
                row.replace('libdav1d.a', 'libdav1d.so'), row.replace('armv7-none-linux-androideabi21', 'aarch64-none-linux-android21'),
                row.replace('-Wl,--version-script=/owned/exports.map', ''), row + '\n' + row,
                row.replace('libavif_internal.a', 'libavif.a'),
                row.replace('../dav-armv7/', '../dav-arm64/'),
                row.replace('../yuv-armv7/', '../other/'),
                row + ' ../other/libavif_internal.a', row + ' -ldav1d',
                row.replace(' -Wl,-t', '')):
        try:
            link_command(bad, 'armeabi-v7a', path, cwd, archives)
        except RuntimeError:
            pass
        else:
            raise AssertionError('accepted invalid AVIF link command fixture')
    print('PASS_AVIF_REBUILD_LINK_COMMAND_FIXTURES 2 positive 12 negative NO_ANDROID_NO_LINK', flush=True)
    trace = 'build/libavif_internal.a(avif.c.o)\n../dav-armv7/src/libdav1d.a(decode.c.o)\n../yuv-armv7/libyuv.a(scale.cc.o)'
    expected = link_trace(trace, 'armeabi-v7a', cwd, archives)
    require(set(expected) == set(archives) and all(r['trace_rows'] == 1 for r in expected.values()),
            'trace fixture closure')
    absolute_trace = '\n'.join(str(p) for p in archives.values())
    require(all(r['trace_rows'] == 1 for r in link_trace(row + '\n' + absolute_trace,
            'armeabi-v7a', cwd, archives).values()), 'absolute archive trace fixture')
    for bad in (row, '\n'.join(trace.splitlines()[:2]),
                trace.replace('dav-armv7', 'dav-arm64'),
                trace.replace('../yuv-armv7/', '../other/'),
                trace + '\n../other/libavif_internal.a(extra.o)',
                trace + '\nbuild/libavif.a(extra.o)',
                trace + '\n../other/libdav1d.a',
                trace + '\n../other/libyuv.a(extra.o)'):
        try:
            link_trace(bad, 'armeabi-v7a', cwd, archives)
        except RuntimeError:
            pass
        else:
            raise AssertionError('accepted invalid actual linker trace fixture')
    print('PASS_AVIF_REBUILD_LINK_TRACE_FIXTURES 2 positive 8 negative NO_ANDROID_NO_LINK', flush=True)
    require(rebuild_window(348, 0) == 150, 'observed slow full run AVIF window')
    require(rebuild_window(210, 0) == 90, 'exact AVIF admission')
    try:
        rebuild_window(209, 0)
    except RuntimeError as exc:
        require('native build deadline before avif-rebuild-admission' in str(exc), 'AVIF rejection reason')
    else:
        raise AssertionError('AVIF borrowed downstream host reserve')
    print('PASS_AVIF_REBUILD_BUDGET_FIXTURES 2 positive 1 negative NO_ANDROID_NO_LINK', flush=True)


# The caller has already reserved 665 seconds for package/guard/audit.
# Run 47011209463 rebuilt both ABIs in 37s (including SDK installation);
# selected runtime + real Javac then took about 55s. Preserve 120s for
# that handoff and compilation, and bound the separate rebuild to 150s.
AVIF_REBUILD_MIN_SECONDS = 90
AVIF_REBUILD_CAP_SECONDS = 150
POST_AVIF_HOST_RESERVE_SECONDS = 120


def rebuild_window(deadline, now):
    require(math.isfinite(deadline) and math.isfinite(now), 'invalid rebuild clock')
    end = min(deadline - POST_AVIF_HOST_RESERVE_SECONDS, now + AVIF_REBUILD_CAP_SECONDS)
    remaining = math.floor(end - now)
    print('HOST_AVIF_REBUILD_ADMISSION', 'available_s', remaining,
          'minimum_s', AVIF_REBUILD_MIN_SECONDS, 'cap_s', AVIF_REBUILD_CAP_SECONDS,
          'host_after_s', POST_AVIF_HOST_RESERVE_SECONDS,
          'compile_window_s', math.floor(deadline - now), flush=True)
    require(remaining >= AVIF_REBUILD_MIN_SECONDS, 'native build deadline before avif-rebuild-admission')
    return end


def build(official, folder, exports, env, producer, deadline):
    require(digest(official) == OFFICIAL_SHA and len(exports) == 11 and
            'JNI_OnLoad' in exports and all(re.fullmatch(r'JNI_OnLoad|Java_org_aomedia_avif_android_AvifDecoder_[A-Za-z0-9_]+', x)
                                             for x in exports), 'official baseline identity')
    folder.mkdir()
    logs = folder / 'logs'
    logs.mkdir()
    build_started = time.monotonic()
    build_deadline = rebuild_window(deadline, build_started)
    producer['budget_timeout'](build_deadline, 1, 'avif-rebuild-admission')
    env = dict(env)
    sdk = Path(env['ANDROID_HOME']).resolve()
    ndk = sdk / 'ndk' / NDK
    cmake_dir = sdk / 'cmake' / CMAKE

    def step(label, args, cwd, timeout=180):
        print('HOST_AVIF_REBUILD_STEP', label, flush=True)
        producer['run_step']('avif-rebuild-' + label, args, cwd, env, logs, build_deadline, timeout)

    def output(args, cwd, timeout=90):
        return producer['output'](args, cwd, env, timeout, deadline=build_deadline)

    packages = [(ndk, 'ndk;' + NDK, NDK), (cmake_dir, 'cmake;' + CMAKE, CMAKE)]
    missing = [pkg for directory, pkg, _ in packages if not directory.exists()]
    if missing:
        manager = sdk / 'cmdline-tools/latest/bin/sdkmanager'
        require(manager.is_file() and os.access(manager, os.X_OK), 'official sdkmanager unavailable')
        before = licenses(sdk)
        print('HOST_AVIF_REBUILD_SDK_INSTALL', ' '.join(missing), flush=True)
        try:
            step('sdk-install', [manager, '--sdk_root=' + str(sdk), '--channel=0', '--install', *missing], folder, 420)
        finally:
            require(licenses(sdk) == before, 'SDK license state changed')
    tools = {pkg: sdk_identity(directory, pkg, revision) for directory, pkg, revision in packages}
    toolbin = ndk / 'toolchains/llvm/prebuilt/linux-x86_64/bin'
    cmake = cmake_dir / 'bin/cmake'
    ninja = cmake_dir / 'bin/ninja'
    require((toolbin / 'clang++').is_file() and cmake.is_file() and ninja.is_file(), 'exact upstream toolchain incomplete')
    env['PATH'] = str(toolbin) + os.pathsep + str(cmake_dir / 'bin') + os.pathsep + env['PATH']
    tools['clang'] = output([toolbin / 'clang', '--version'], folder).splitlines()[0]
    tools['clang_sha256'] = digest(toolbin / 'clang')
    tools['cmake'] = output([cmake, '--version'], folder).splitlines()[0]
    tools['ninja'] = output([ninja, '--version'], folder)
    tools['meson'] = output(['meson', '--version'], folder)
    require(tools['meson'] == '1.12.1' and re.fullmatch(r'cmake version 3\.22\.1(?:-g[0-9a-f]{7,40})?', tools['cmake']),
            'fixed build tool identity')
    print('HOST_AVIF_REBUILD_TOOLCHAIN', json.dumps(tools, sort_keys=True), flush=True)

    base = folder / 'libavif'
    locations = {'libavif': base, 'dav1d': base / 'ext/dav1d', 'libyuv': base / 'ext/libyuv'}
    notices = {}
    for name, row in SOURCES.items():
        path = locations[name]
        path.mkdir()
        git = ['git', '-c', 'credential.helper=', '-c', 'http.followRedirects=false',
               '-c', 'core.hooksPath=/dev/null', '-c', 'protocol.file.allow=never',
               '-c', 'core.autocrlf=false', '-c', 'fetch.recurseSubmodules=false']
        print('HOST_AVIF_REBUILD_SOURCE', name, row['url'], row['ref'], row['commit'], row['tree'], flush=True)
        step(name + '-git-init', git + ['init', '-q'], path, 20)
        step(name + '-git-fetch', git + ['fetch', '--depth=1', '--no-tags', row['url'], row['ref']], path, 150)
        require(output(git + ['rev-parse', 'FETCH_HEAD^{commit}'], path) == row['commit'] and
                output(git + ['rev-parse', 'FETCH_HEAD^{tree}'], path) == row['tree'], 'source commit/tree drift ' + name)
        require(not any(line.startswith('160000 ') for line in output(git + ['ls-tree', '-r', 'FETCH_HEAD'], path).splitlines()),
                'unreviewed git submodule ' + name)
        step(name + '-git-checkout', git + ['checkout', '--detach', row['commit']], path, 45)
        require(output(git + ['rev-parse', 'HEAD^{tree}'], path) == row['tree'] and
                output(git + ['status', '--porcelain', '--untracked-files=all'], path) == '', 'source checkout drift ' + name)
        for rel, oid in row['notices'].items():
            file = path / rel
            require(file.is_file() and file.resolve() == file and blob(file.read_bytes()) == oid, 'source notice drift ' + name)
            notices['META-INF/fingmi-avif-rebuild/' + name + '/' + rel] = file.read_bytes()
    env['SOURCE_DATE_EPOCH'] = output(['git', 'show', '-s', '--format=%ct', 'HEAD'], base)
    require(env['SOURCE_DATE_EPOCH'].isdigit(), 'source epoch')
    jni = base / JNI_SOURCE
    src_cmake = jni / 'CMakeLists.txt'
    raw = src_cmake.read_bytes()
    require(blob((base / 'CMakeLists.txt').read_bytes()) == ROOT_CMAKE_BLOB, 'matched upstream root CMake target identity')
    require(blob(raw) == JNI_CMAKE_BLOB and raw.count(b'target_link_options(avif_android PRIVATE "-Wl,-z,max-page-size=16384")') == 1,
            'matched upstream JNI linker target drift')
    # Native linkage only: preserve the real official default symbol-version ABI.
    # This version script is derived from exact official dynamic exports, not a
    # replacement implementation or an edit to compiled ELF bytes.
    export_map = jni / 'fingmi-avif.exports'
    export_map.write_text('VERS_1.0 {\n  global:\n' + ''.join('    ' + name + ';\n' for name in exports)
                          + '  local: *;\n};\n', encoding='ascii')
    src_cmake.write_bytes(raw + b'\n# Preserve the verified published dynamic JNI ABI.\n'
                          b'target_link_options(avif_android PRIVATE "-Wl,--version-script=${CMAKE_CURRENT_SOURCE_DIR}/fingmi-avif.exports")\n'
                          b'target_link_libraries(avif_android "-Wl,-z,max-page-size=16384")\n'
                          b'target_link_options(avif_android PRIVATE "-Wl,-t")\n')
    common = ['-G', 'Ninja', '-DCMAKE_MAKE_PROGRAM=' + str(ninja),
              '-DCMAKE_TOOLCHAIN_FILE=' + str(ndk / 'build/cmake/android.toolchain.cmake'),
              '-DANDROID_PLATFORM=android-21', '-DANDROID_STL=c++_static',
              '-DCMAKE_BUILD_TYPE=Release', '-DCMAKE_POSITION_INDEPENDENT_CODE=ON',
              '-DFETCHCONTENT_FULLY_DISCONNECTED=ON', '-DCMAKE_DISABLE_FIND_PACKAGE_JPEG=TRUE']
    jobs = max(1, min(4, int(env.get('cores', '2'))))
    native = {}
    evidence = {}
    for abi, (arch, triple) in ABIS.items():
        require((toolbin / (triple + '-clang')).is_file(), 'pinned NDK cross compiler absent ' + abi)
        dav = locations['dav1d']
        dav_build = dav / 'build' / abi
        cross = dav / 'package/crossfiles' / (arch + '-android.meson')
        require(cross.is_file(), 'fixed dav1d cross file absent ' + abi)
        step(abi + '-dav1d-configure', ['meson', 'setup', '--wrap-mode=nodownload', '--default-library=static',
                                        '--buildtype=release', '--cross-file=' + str(cross),
                                        '-Denable_asm=true', '-Denable_tools=false', '-Denable_examples=false',
                                        '-Denable_tests=false', dav_build, dav], dav, 90)
        step(abi + '-dav1d-build', ['meson', 'compile', '-C', dav_build, '-j', str(jobs)], dav, 240)
        dav_archive = dav_build / 'src/libdav1d.a'
        require(dav_archive.is_file(), 'actual dav1d static archive absent ' + abi)
        yuv = locations['libyuv']
        yuv_build = yuv / 'build' / abi
        args = common + ['-DANDROID_ABI=' + abi]
        step(abi + '-yuv-configure', [cmake, '-S', yuv, '-B', yuv_build, *args, '-DUNIT_TEST=OFF', '-DBUILD_SHARED_LIBS=OFF'], yuv, 90)
        step(abi + '-yuv-build', [cmake, '--build', yuv_build, '--target', 'yuv', '--parallel', str(jobs)], yuv, 180)
        yuv_archive = yuv_build / 'libyuv.a'
        require(yuv_archive.is_file(), 'actual libyuv static archive absent ' + abi)
        out = folder / ('jni-' + abi)
        step(abi + '-jni-configure', [cmake, '-S', jni, '-B', out, *args,
                                      '-DAVIF_BUILD_TESTS=OFF', '-DAVIF_BUILD_APPS=OFF', '-DAVIF_BUILD_EXAMPLES=OFF',
                                      '-DAVIF_CODEC_AOM=OFF', '-DAVIF_CODEC_RAV1E=OFF', '-DAVIF_CODEC_SVT=OFF',
                                      '-DAVIF_CODEC_AVM=OFF', '-DAVIF_LIBSHARPYUV=OFF'], jni, 90)
        archives = {'avif': out / 'build/libavif_internal.a',
                    'dav1d': dav_archive, 'yuv': yuv_archive}
        owners = {'avif': out, 'dav1d': dav_build, 'yuv': yuv_build}
        plan_log = output([ninja, '-C', out, '-t', 'commands', 'avif_android'], out)
        # Preserve the actual final command even if its gate fails.
        for line in plan_log.splitlines():
            if '-shared' in line and SO in line:
                print('HOST_AVIF_REBUILD_LINK_PLAN_RAW', abi,
                      line.replace(str(folder), '<owned>').replace(str(ndk), '<ndk>'), flush=True)
        planned, sizes = link_command(plan_log, abi, export_map, out, archives)
        step(abi + '-avif-static', [cmake, '--build', out, '--target', 'avif',
                                  '--parallel', str(jobs)], out, 240)
        archive_inputs = {k: archive_identity(p, owners[k], abi, toolbin, output)
                          for k, p in archives.items()}
        print('HOST_AVIF_REBUILD_STATIC_INPUTS', abi,
              json.dumps({k: {**v, 'thin_members': len(v['thin_members'])}
                          for k, v in archive_inputs.items()}, sort_keys=True), flush=True)
        print('HOST_AVIF_REBUILD_LINK_PLAN', abi, json.dumps({'max_page_sizes': sizes, 'target': SO,
              'command': planned.replace(str(folder), '<owned>').replace(str(ndk), '<ndk>')}), flush=True)
        step(abi + '-jni-link', [cmake, '--build', out, '--target', 'avif_android', '--parallel', str(jobs), '--verbose'], out, 240)
        link_log = logs / ('avif-rebuild-' + abi + '-jni-link.log')
        require(link_log.stat().st_size <= 16 * 1024 * 1024, 'native verbose link log too large ' + abi)
        link_output = link_log.read_text(encoding='utf-8', errors='strict')
        actual, effective_sizes = link_command(link_output, abi, export_map, out, archives)
        require(actual == planned and sizes == effective_sizes, 'actual target link differs from verified plan ' + abi)
        actual_trace = link_trace(link_output, abi, out, archives)
        for key, path in archives.items():
            require(path.is_relative_to(folder), 'link trace archive outside owned rebuild ' + abi)
            actual_trace[key]['owned_path'] = path.relative_to(folder).as_posix()
        print('HOST_AVIF_REBUILD_ACTUAL_LINK_TRACE', abi, json.dumps(actual_trace, sort_keys=True), flush=True)
        require({k: archive_identity(p, owners[k], abi, toolbin, output) for k, p in archives.items()}
                == archive_inputs, 'static archive content changed during actual link ' + abi)
        so = out / SO
        require(so.is_file() and so.resolve() == so, 'real rebuilt native output absent ' + abi)
        native[abi] = so.read_bytes()
        evidence[abi] = {'sha256': digest(so), 'bytes': len(native[abi]),
                         'dav1d_sha256': digest(dav_archive), 'libyuv_sha256': digest(yuv_archive),
                         'static_archives': archive_inputs,
                         'actual_link_trace': actual_trace,
                         'page_sizes': effective_sizes,
                         'link_command_sha256': hashlib.sha256(actual.replace(str(folder), '<owned>').replace(str(ndk), '<ndk>').encode()).hexdigest()}
        print('HOST_AVIF_REBUILD_ACTUAL_LINK', abi, json.dumps(evidence[abi], sort_keys=True),
              actual.replace(str(folder), '<owned>').replace(str(ndk), '<ndk>'), flush=True)
    provenance = {'origin': ORIGIN, 'official_aar_sha256': OFFICIAL_SHA, 'sources': SOURCES,
                  'toolchain': tools, 'source_date_epoch': env['SOURCE_DATE_EPOCH'],
                  'root_cmake_original_blob': ROOT_CMAKE_BLOB,
                  'jni_cmake_original_blob': JNI_CMAKE_BLOB, 'jni_cmake_rebuild_blob': blob(src_cmake.read_bytes()),
                  'export_map_sha256': digest(export_map), 'native': evidence,
                  'notices': {k: hashlib.sha256(v).hexdigest() for k, v in notices.items()},
                  'non_arm_entries': 'official unchanged, outside this dual ARM qualification'}
    notices['META-INF/fingmi-avif-rebuild/provenance.json'] = (json.dumps(provenance, sort_keys=True, indent=2) + '\n').encode()
    temp_aar = folder / 'rebuilt.aar'
    targets = {'jni/' + abi + '/' + SO: data for abi, data in native.items()}
    with ZipFile(official) as original, ZipFile(temp_aar, 'x', compression=ZIP_DEFLATED, compresslevel=9) as rebuilt:
        names = original.namelist()
        require(len(names) == len(set(names)) and original.testzip() is None and set(targets) <= set(names) and
                not set(notices) & set(names), 'official AAR assembly inventory')
        require(all(not n.startswith('/') and '\\' not in n and '..' not in n.split('/') for n in names), 'unsafe official ZIP entry')
        for name in sorted(set(names) | set(notices)):
            info = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = ZIP_DEFLATED
            info.external_attr = original.getinfo(name).external_attr if name in names else 0o100644 << 16
            data = targets[name] if name in targets else notices[name] if name in notices else original.read(name)
            rebuilt.writestr(info, data, compress_type=ZIP_DEFLATED, compresslevel=9)
    with ZipFile(official) as original, ZipFile(temp_aar) as rebuilt:
        require(rebuilt.testzip() is None and set(rebuilt.namelist()) == set(original.namelist()) | set(notices) and
                all(rebuilt.read(name) == original.read(name) for name in original.namelist() if name not in targets) and
                all(rebuilt.read(name) == data for name, data in targets.items()), 'rebuilt AAR member identity')
    sha = digest(temp_aar)
    version = PREFIX + sha
    repository = folder / 'maven'
    artifact = repository / GROUP.replace('.', '/') / 'avif' / version
    artifact.mkdir(parents=True)
    aar = artifact / ('avif-' + version + '.aar')
    temp_aar.rename(aar)
    pom = artifact / ('avif-' + version + '.pom')
    pom.write_text('<?xml version="1.0" encoding="UTF-8"?>\n'
                   '<project xmlns="http://maven.apache.org/POM/4.0.0"><modelVersion>4.0.0</modelVersion>'
                   '<groupId>' + GROUP + '</groupId><artifactId>avif</artifactId><version>' + version + '</version>'
                   '<packaging>aar</packaging><name>FingMi source-rebuilt AVIF JNI (not official Maven artifact)</name>'
                   '<url>https://github.com/AOMediaCodec/libavif</url></project>\n', encoding='utf-8')
    producer['budget_timeout'](build_deadline, 1, 'avif-rebuild-complete', completed=True)
    require(set(native) == set(ABIS) == set(evidence), 'dual ABI rebuild incomplete')
    print('PASS_HOST_AVIF_REAL_REBUILD_BUDGET', 'elapsed_s', round(time.monotonic() - build_started, 1),
          'host_remaining_s', math.floor(deadline - time.monotonic()), 'ABIS', ','.join(ABIS), flush=True)
    print('HOST_AVIF_REBUILD_AAR', GROUP + ':avif:' + version, aar.stat().st_size, sha, digest(pom),
          json.dumps(provenance, sort_keys=True), flush=True)
    return {'origin': ORIGIN, 'coordinate': GROUP + ':avif:' + version, 'sha256': sha, 'aar': str(aar),
            'repository_aar': str(aar), 'repository': str(repository), 'pom_sha256': digest(pom),
            'native_sha256': {abi: row['sha256'] for abi, row in evidence.items()}}
