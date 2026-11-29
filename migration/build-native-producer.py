#!/usr/bin/env python3
"""Rebuild the author's full native producer graph from pinned, licensed source.

Only runner-local libraries and AAR candidates. Never use official APK binaries,
old native caches, signing, uploads or an AV3A-bearing FFmpeg target archive.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import time

DEPENDENCIES_BLOB = '055faca35e755982341b3752045eb0b787b38f9a'
ABIS = (('arm64-v8a', 'arm64'), ('armeabi-v7a', 'armv7l'))
SPLIT = {'lib' + x + '.so' for x in
         ('avcodec', 'avdevice', 'avfilter', 'avformat', 'avutil', 'swresample', 'swscale')}


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def blob(data):
    return hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()


def digest(path, algorithm='sha256'):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, algorithm).hexdigest()


def clean_env():
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')
           and k not in ('GH_TOKEN', 'GITHUB_TOKEN', 'ANDROID_SIGNING_KEY',
                         'ANDROID_SIGNING_ALIAS', 'LIBPLACEBO_DESTDIR',
                         'CC', 'CXX', 'CFLAGS', 'CXXFLAGS', 'CPPFLAGS', 'LDFLAGS',
                         'CPATH', 'LIBRARY_PATH', 'C_INCLUDE_PATH', 'CPLUS_INCLUDE_PATH',
                         'PKG_CONFIG_PATH', 'PKG_CONFIG_LIBDIR', 'PKG_CONFIG_SYSROOT_DIR')}
    env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull,
               GIT_TERMINAL_PROMPT='0', GIT_ASKPASS='/bin/false',
               LC_ALL='C.UTF-8', cores=str(min(4, os.cpu_count() or 2)))
    return env


def output(command, cwd, env, timeout=120):
    return subprocess.check_output([str(x) for x in command], cwd=cwd, env=env,
                                   stderr=subprocess.STDOUT, text=True, timeout=timeout).strip()


def run_step(label, command, cwd, env, logs, deadline, timeout=900):
    remaining = int(deadline - time.monotonic())
    require(remaining > 0, 'native build deadline before ' + label)
    started = time.monotonic()
    log = logs / (label + '.log')
    print('NATIVE_STEP_BEGIN', label, flush=True)
    try:
        with log.open('xb') as stream:
            result = subprocess.Popen([str(x) for x in command], cwd=cwd, env=env,
                                      stdout=stream, stderr=subprocess.STDOUT, start_new_session=True)
            try:
                rc = result.wait(timeout=min(timeout, remaining))
            except subprocess.TimeoutExpired:
                os.killpg(result.pid, signal.SIGKILL)
                result.wait()
                rc = 124
    except OSError:
        raise
    with log.open('rb') as stream:
        stream.seek(max(0, log.stat().st_size - (16000 if rc else 2400)))
        tail = stream.read().decode('utf-8', errors='replace')
    if tail:
        print(tail, flush=True)
    print('NATIVE_STEP_EXIT', label, rc, round(time.monotonic() - started, 1), flush=True)
    require(rc == 0, 'native step failed: ' + label)


def safe(path):
    return (bool(path) and '\\' not in path and
            all(p not in ('', '.', '..', '.git') for p in path.split('/')) and
            not re.search(r'arcdav3a|avs3a', path, re.I) and
            not any(ord(c) < 32 or ord(c) == 127 for c in path))


def git(root, env, *args, timeout=180):
    return output(['git', '-c', 'credential.helper=', '-c', 'http.followRedirects=false',
                   '-c', 'core.hooksPath=/dev/null', '-c', 'protocol.file.allow=never',
                   '-c', 'core.autocrlf=false', '-c', 'fetch.recurseSubmodules=false',
                   '-c', 'submodule.recurse=false', '-C', root, *args], root, env, timeout)


def copy_licenses(root, row, dest, label):
    require(row['licenses'], 'source license list absent: ' + label)
    for item in row['licenses']:
        path = item['path']
        require(safe(path), 'unsafe license path')
        source = root / path
        require(source.is_file() and not source.is_symlink() and
                0 < source.stat().st_size <= 2 * 1024 * 1024,
                'source license absent: ' + label + '/' + path)
        if item.get('blob'):
            require(blob(source.read_bytes()) == item['blob'], 'source license blob drift: ' + label)
        target = dest / label / path
        target.parent.mkdir(parents=True, exist_ok=True)
        require(not target.exists(), 'duplicate source license')
        shutil.copyfile(source, target)
        print('NATIVE_SOURCE_LICENSE', label, path, digest(source), flush=True)


def clone_fixed(row, root, env, notices, label):
    require(re.fullmatch(r'[\w.-]+/[\w.-]+', row['repository']) and
            re.fullmatch(r'[0-9a-f]{40}', row['commit']) and
            re.fullmatch(r'[0-9a-f]{40}', row['tree']), 'invalid fixed Git source')
    root.mkdir(parents=True, exist_ok=True)
    require(not any(root.iterdir()), 'Git source destination not empty')
    git(root, env, 'init', '-q', '--template=')
    git(root, env, 'remote', 'add', 'origin', 'https://github.com/' + row['repository'] + '.git')
    git(root, env, 'fetch', '-q', '--depth=1', '--no-tags', '--no-recurse-submodules',
        'origin', row['commit'], timeout=240)
    require(git(root, env, 'rev-parse', 'FETCH_HEAD') == row['commit'] and
            git(root, env, 'rev-parse', 'FETCH_HEAD^{tree}') == row['tree'],
            'fixed Git source identity drift: ' + label)
    links = {}
    for entry in git(root, env, 'ls-tree', '-r', '-z', 'FETCH_HEAD').split('\0'):
        if not entry:
            continue
        meta, path = entry.split('\t', 1)
        require(safe(path), 'forbidden Git source path: ' + label)
        mode, kind, oid = meta.split()
        if kind == 'commit':
            require(mode == '160000', 'unexpected Git link mode')
            links[path] = oid
    subs = row.get('submodules', [])
    require(links == {s['path']: s['commit'] for s in subs}, 'Git submodule scope drift: ' + label)
    git(root, env, 'checkout', '-q', '--detach', 'FETCH_HEAD')
    require(git(root, env, 'rev-parse', 'HEAD^{tree}') == row['tree'],
            'Git checkout tree drift: ' + label)
    copy_licenses(root, row, notices, label)
    for sub in subs:
        if sub.get('omitted'):
            require(not any((root / sub['path']).iterdir()) if (root / sub['path']).exists() else True,
                    'omitted Git submodule unexpectedly populated')
            print('NATIVE_SOURCE_SUBMODULE_OMITTED', label, sub['path'], flush=True)
            continue
        clone_fixed(sub, root / sub['path'], env, notices, label + '/' + sub['path'])
    print('PASS_NATIVE_GIT_SOURCE', label, row['commit'], row['tree'], flush=True)


def archive_fixed(row, root, env, notices, downloads):
    require(row['url'].startswith('https://') and row['hash_algorithm'] in ('sha256', 'sha512')
            and re.fullmatch(r'[0-9a-f]{64}' if row['hash_algorithm'] == 'sha256' else r'[0-9a-f]{128}',
                             row['hash']), 'invalid pinned source archive')
    archive = downloads / (row['name'] + '.tar')
    require(not archive.exists() and not root.exists(), 'archive destination already exists')
    limit = row.get('bytes', 128 * 1024 * 1024)
    subprocess.run(['curl', '--fail', '--silent', '--show-error', '--location',
                    '--proto', '=https', '--proto-redir', '=https', '--connect-timeout', '20',
                    '--max-time', '240', '--max-filesize', str(limit),
                    '--output', str(archive), row['url']], env=env, check=True, timeout=250)
    require(archive.stat().st_size <= limit and
            ('bytes' not in row or archive.stat().st_size == row['bytes']) and
            digest(archive, row['hash_algorithm']) == row['hash'],
            'source archive size/hash drift: ' + row['name'])
    temp = downloads / (row['name'] + '-unpack')
    temp.mkdir()
    with tarfile.open(archive, 'r:*') as package:
        members = package.getmembers()
        names = [m.name.rstrip('/') for m in members]
        require(0 < len(names) <= 100000 and len(names) == len(set(names)) and
                len({n.split('/')[0] for n in names}) == 1 and
                all(safe(n) for n in names) and
                sum(m.size for m in members if m.isfile()) <= 768 * 1024 * 1024,
                'unsafe source archive layout: ' + row['name'])
        require(all(m.isfile() or m.isdir() or m.issym() or m.islnk() for m in members),
                'unexpected source archive entry: ' + row['name'])
        package.extractall(temp, members=members, filter='data')
    top = temp / names[0].split('/')[0]
    require(top.is_dir() and not top.is_symlink(), 'invalid source archive root')
    top.rename(root)
    temp.rmdir()
    copy_licenses(root, row, notices, row['name'])
    print('PASS_NATIVE_ARCHIVE_SOURCE', row['name'], archive.stat().st_size,
          row['hash_algorithm'], row['hash'], flush=True)
    archive.unlink()


def acquire(row, root, env, notices, downloads):
    if row['kind'] == 'git':
        clone_fixed(row, root, env, notices, row['name'])
    elif row['kind'] == 'archive':
        archive_fixed(row, root, env, notices, downloads)
    else:
        raise RuntimeError('unknown native input kind')


def read_plan(src):
    raw = (src / 'migration/native-media-dependencies.json').read_bytes()
    require(blob(raw) == DEPENDENCIES_BLOB, 'native dependency manifest drift')
    plan = json.loads(raw)
    p = plan['producer']
    require(plan['schema'] == 1 and p['repository'] == 'FongMi/mpv-android' and
            p['commit'] == '1bf892e3271e73d8649f2d209027f1fb17515d15' and
            p['ffmpeg_source_tree'] == '7ea728c5d575ad2aad9524cb67a5fa025233c5ff' and
            p['recipe_count'] == len(p['recipes']) == 71 and
            len({r['path'] for r in p['recipes']}) == 71 and
            len(plan['dependencies']) == len({d['name'] for d in plan['dependencies']}) == 25 and
            set(d['name'] for d in plan['dependencies']) ==
            (set(plan['ffmpeg_order']) | set(plan['mpv_order'])) - {'ffmpeg', 'shaderc'},
            'native dependency graph identity drift')
    return plan


def recipe_sources(src, plan, prepare, root, work):
    p = plan['producer']
    deadline = time.monotonic() + 360
    for row in p['recipes']:
        path = row['path']
        require(safe(path) and row['mode'] in ('100644', '100755') and
                0 < row['bytes'] <= 100000 and
                re.fullmatch(r'[0-9a-f]{40}', row['blob']) and
                (path == 'LICENSE' or path.startswith(('buildscripts/', 'app/src/main/jni/'))),
                'native recipe source scope')
        data = prepare['fixed_raw'](work, p['repository'], p['commit'],
                                    path, row['bytes'], row['blob'], deadline)
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        target.chmod(0o755 if row['mode'] == '100755' else 0o644)
    overlay = (src / 'migration/ffmpeg-no-av3a.sh').read_bytes()
    require(blob(overlay) == p['overlay_blob'], 'native FFmpeg overlay drift')
    target = root / 'buildscripts/scripts/ffmpeg.sh'
    require(blob(target.read_bytes()) == '90e6de21643a374285a90fdde3a1369b32311451',
            'native FFmpeg recipe base drift')
    target.write_bytes(overlay)
    print('PASS_NATIVE_PRODUCER_RECIPE_SOURCE', p['recipe_count'], p['commit'], flush=True)


def verify_elf(path, abi, env, readelf, require_unified=False):
    require(path.is_file() and 0 < path.stat().st_size <= 128 * 1024 * 1024,
            'native ELF absent/oversized: ' + path.name)
    cls, machine = ('ELF64', 'AArch64') if abi == 'arm64-v8a' else ('ELF32', 'ARM')
    header = output([readelf, '-hW', path], path.parent, env)
    require(re.search(r'(?m)^\s*Class:\s+' + cls + r'\s*$', header) and
            re.search(r'(?m)^\s*Machine:\s+' + machine + r'\s*$', header) and
            re.search(r'(?m)^\s*Type:\s+DYN\b', header), 'native ELF ABI mismatch: ' + path.name)
    dynamic = output([readelf, '-dW', path], path.parent, env)
    needed = set(re.findall(r'\(NEEDED\).*\[([^\]]+)\]', dynamic))
    require(not needed.intersection(SPLIT) and
            re.search(r'\(SONAME\).*\[' + re.escape(path.name) + r'\]', dynamic) and
            (not require_unified or 'libffmpeg.so' in needed) and
            not any(re.search(r'arcdav3a|avs3a', x, re.I) for x in needed),
            'native ELF unified dependency/SONAME mismatch: ' + path.name)
    segments = [l.split() for l in output([readelf, '-lW', path], path.parent, env).splitlines()
                if l.lstrip().startswith('LOAD ')]
    aligned = bool(segments) and all(int(l[-1], 16) >= 16384 and
                                    int(l[1], 16) % 16384 == int(l[2], 16) % 16384 for l in segments)
    print('NATIVE_ELF', abi, path.name, path.stat().st_size, digest(path),
          'ELF_16K=' + str(aligned), 'NEEDED=' + ','.join(sorted(needed)), flush=True)
    require(aligned, 'native ELF project 16 KiB gate: ' + abi + '/' + path.name)
    return needed


def copy_dep(seed, name, dst):
    require(not dst.exists(), 'native dependency target already exists')
    shutil.copytree(seed / name, dst, symlinks=True)


def prepare_abi(seed, root, sdk, ndk, names, env):
    shutil.copytree(seed / 'recipe', root, symlinks=True)
    scripts = root / 'buildscripts'
    (scripts / 'deps').mkdir()
    (scripts / 'sdk').mkdir()
    (scripts / 'sdk/android-ndk-r30').symlink_to(ndk, target_is_directory=True)
    (scripts / 'sdk/android-sdk-linux').symlink_to(sdk, target_is_directory=True)
    for name in names:
        copy_dep(seed / 'deps', name, scripts / 'deps' / name)
    return scripts


def verify_core(scripts, abi, arch, env, readelf):
    prefix = scripts / 'prefix' / arch
    build = scripts / 'deps/ffmpeg' / ('_build_' + arch)
    config = (build / 'config.h').read_text().splitlines()
    components = (build / 'config_components.h').read_text().splitlines()
    require(all('#define CONFIG_' + name + ' 1' in config for name in
                ('MBEDTLS', 'LIBDAV1D', 'LIBXML2', 'LIBARIBCAPTION', 'LIBUAVS3D')) and
            '#define CONFIG_LIBARCDAV3A 0' in config and
            '#define CONFIG_LIBARCDAV3A_DECODER 0' in components and
            all('#define CONFIG_' + name + ' 1' in components
                for name in ('TTML_DEMUXER', 'TTML_DECODER', 'LIBUAVS3D_DECODER')),
            'full FFmpeg native feature/configuration gate: ' + abi)
    require(not any((prefix / 'lib' / name).exists() for name in SPLIT) and
            not re.search(r'arcdav3a|avs3a', (build / 'ffmpeg-shared.libs').read_text(), re.I),
            'forbidden FFmpeg split/AV3A build inputs')
    library = prefix / 'lib/libffmpeg.so'
    verify_elf(library, abi, env, readelf)
    exports = output([readelf, '--dyn-syms', '--wide', library], prefix, env)
    for symbol in ('av_dovi_rpu_parser_alloc', 'av_dovi_rpu_parser_parse',
                   'av_dovi_rpu_parser_flush', 'av_dovi_rpu_parser_free',
                   'avcodec_version', 'avformat_version'):
        require(re.search(r'\b' + symbol + r'@@LIB[A-Z]+_[0-9]+\b', exports),
                'unified FFmpeg versioned API missing: ' + symbol)
    print('PASS_FFMPEG_NO_AV3A_NATIVE_PRODUCER', abi, library.stat().st_size,
          digest(library), digest(build / 'config.h'), digest(build / 'config_components.h'),
          flush=True)
    return prefix


def patches(scripts, env, logs, deadline, arch):
    deps = scripts / 'deps'
    run_step(arch + '-bluray-patch',
             ['bash', scripts / 'include/patch-libbluray.sh', deps / 'libbluray'],
             scripts, env, logs, deadline, 60)
    sequence = [
        ('libdvdread', 'libdvdread-7.0.1-iso9660.patch'),
        *[('libdvdnav', 'libdvdnav-7.0.0-' + x + '.patch') for x in
          ('go-up-hop', 'pgc-cell-duration', 'menu-availability', 'menu-audio-count',
           'title-chapter-duration', 'vm-copy-failure', 'time-search-floor',
           'active-logical-stream', 'title-scope', 'stream-attributes', 'preserve-stream-callbacks', 'block-replay')],
        ('libass', 'libass-font-size-em.patch')]
    for i, (name, filename) in enumerate(sequence):
        patch = scripts / 'patches' / filename
        cmd = ['patch', '--batch', '--forward', '--fuzz=0', '-d', deps / name, '-p1', '-i', patch]
        run_step(arch + '-patch-' + str(i) + '-check', cmd + ['--dry-run'],
                 scripts, env, logs, deadline, 60)
        run_step(arch + '-patch-' + str(i), cmd, scripts, env, logs, deadline, 60)


def build_producer(src, work, plan, deadline):
    env = clean_env()
    sdk = Path(os.environ['ANDROID_HOME']).resolve()
    ndk = sdk / 'ndk' / plan['toolchain']['ndk']
    cmake = sdk / 'cmake' / plan['toolchain']['cmake']
    require(re.search(r'(?m)^Pkg\.Revision\s*=\s*30\.0\.16248370\s*$',
                      (ndk / 'source.properties').read_text()) and
            re.search(r'(?m)^Pkg\.Revision\s*=\s*3\.31\.5\s*$',
                      (cmake / 'source.properties').read_text()), 'fixed NDK/CMake absent')
    toolbin = ndk / 'toolchains/llvm/prebuilt/linux-x86_64/bin'
    readelf = toolbin / 'llvm-readelf'
    require(readelf.is_file() and (ndk / 'ndk-build').is_file(), 'fixed native toolchain incomplete')
    logs = work / 'logs'
    notices = work / 'notices'
    seed = work / 'seed'
    for folder in (logs, notices, seed / 'deps', seed / 'recipe', work / 'downloads', work / 'projection'):
        folder.mkdir(parents=True)
    prepare = runpy.run_path(str(src / 'migration/prepare-ffmpeg-source.py'))
    projected = prepare['materialize'](src, work / 'projection')
    projected.rename(seed / 'deps/ffmpeg')
    copy_licenses(seed / 'deps/ffmpeg', {'licenses': [
        {'path': 'LICENSE.md', 'blob': '0e75dd3030844784ae339fb51300bd1a3b1e6207'},
        {'path': 'COPYING.GPLv3', 'blob': '94a9ed024d3859793618152ea559a168bbcbb5e2'}]}, notices, 'ffmpeg')
    recipe_sources(src, plan, prepare, seed / 'recipe', work / 'downloads')
    copy_licenses(seed / 'recipe', {'licenses': [{'path': 'LICENSE',
                  'blob': '81d2ff31ab3e434d6f67fa5ac1e15e345f175db6'}]}, notices, 'mpv-android')
    meson = work / 'meson'
    acquire(plan['toolchain']['meson'], meson, env, notices, work / 'downloads')
    bin_dir = work / 'bin'
    bin_dir.mkdir()
    wrapper = bin_dir / 'meson'
    wrapper.write_text('#!/bin/sh\nexec python3 "' + str(meson / 'meson.py') + '" "$@"\n')
    wrapper.chmod(0o755)
    env['PATH'] = str(bin_dir) + os.pathsep + str(cmake / 'bin') + os.pathsep + env['PATH']
    require(output(['meson', '--version'], work, env) == '1.12.1', 'fixed Meson version drift')
    packages = {'make': 'make', 'ninja': 'ninja-build', 'pkg-config': 'pkg-config', 'patch': 'patch',
                'autoconf': 'autoconf', 'automake': 'automake', 'libtoolize': 'libtool',
                'gperf': 'gperf', 'nasm': 'nasm'}
    missing = sorted({pkg for tool, pkg in packages.items() if not shutil.which(tool, path=env['PATH'])})
    if missing:
        print('NATIVE_RUNNER_MISSING_BUILD_TOOLS', ','.join(missing), flush=True)
        run_step('runner-build-tools-update', ['sudo', 'apt-get', 'update'], work, env, logs, deadline, 180)
        run_step('runner-build-tools-install', ['sudo', 'apt-get', 'install', '-y', '--no-install-recommends', *missing],
                 work, env, logs, deadline, 180)
    for tool in packages:
        require(shutil.which(tool, path=env['PATH']), 'required native build tool missing: ' + tool)
    for tool in ('meson', 'cmake', 'ninja', 'make', 'pkg-config'):
        print('NATIVE_BUILD_TOOL', tool, output([tool, '--version'], work, env).splitlines()[0], flush=True)
    shaderc = ndk / 'sources/third_party/shaderc'
    require(shaderc.is_dir(), 'fixed NDK shaderc sources missing')
    shader_notices = [p for p in shaderc.rglob('*') if p.is_file() and
                      re.match(r'(?i)^(LICENSE|COPYING|NOTICE)(?:[._-].*)?$', p.name)]
    require(shader_notices, 'NDK shaderc source license evidence missing')
    for path in shader_notices:
        rel = path.relative_to(shaderc)
        dest = notices / 'ndk-shaderc' / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, dest)
        print('NATIVE_SOURCE_LICENSE', 'ndk-shaderc', rel.as_posix(), digest(path), flush=True)
    deps = {d['name']: d for d in plan['dependencies']}
    core = plan['ffmpeg_order'][:-1]
    for name in core:
        acquire(deps[name], seed / 'deps' / name, env, notices, work / 'downloads')
    # Preserve independent dual-ABI full FFmpeg results before the larger MPV graph.
    states = {}
    for abi, arch in ABIS:
        scripts = prepare_abi(seed, work / arch, sdk, ndk, [*core, 'ffmpeg'], env)
        run_step(arch + '-ffmpeg', ['bash', scripts / 'buildall.sh', '--arch', arch, 'ffmpeg'],
                 scripts, env, logs, deadline, 1100)
        prefix = verify_core(scripts, abi, arch, env, readelf)
        states[abi] = (scripts, arch, prefix)
    print('PASS_DUAL_ABI_UNIFIED_FFMPEG_PRODUCER', flush=True)
    for name in plan['mpv_order']:
        if name == 'shaderc':
            (seed / 'deps/shaderc').mkdir()
        else:
            acquire(deps[name], seed / 'deps' / name, env, notices, work / 'downloads')
    native_out = work / 'native'
    native_out.mkdir()
    for abi, (scripts, arch, prefix) in states.items():
        for name in plan['mpv_order']:
            copy_dep(seed / 'deps', name, scripts / 'deps' / name)
        patches(scripts, env, logs, deadline, arch)
        for name in plan['mpv_order']:
            run_step(arch + '-' + name, ['bash', scripts / 'buildall.sh', '--arch', arch, '-n', name],
                     scripts, env, logs, deadline, 800)
        library = prefix / 'lib/libmpv.so'
        verify_elf(library, abi, env, readelf, True)
        # Actual author JNI sources, no mpv-android Gradle/signing branch.
        root = scripts.parent
        native_env = dict(env, ANDROID_NDK_ROOT=str(ndk),
                          PREFIX32=str(prefix) if arch == 'armv7l' else '',
                          PREFIX64=str(prefix) if arch == 'arm64' else '', PREFIX_X86='', PREFIX_X64='')
        out = root / 'native-out'
        run_step(arch + '-player-jni',
                 [ndk / 'ndk-build', '-C', root / 'app/src/main', '-j' + env['cores'],
                  'APP_PLATFORM=android-24', 'APP_LDFLAGS=-Wl,-z,max-page-size=16384',
                  'NDK_LIBS_OUT=' + str(out), 'NDK_OUT=' + str(root / 'native-obj')],
                 root, native_env, logs, deadline, 300)
        require({p.name for p in (out / abi).glob('*.so')} ==
                {'libffmpeg.so', 'libmpv.so', 'libplayer.so', 'libc++_shared.so'},
                'author native player package shape drift')
        actual = output([sys.executable, scripts / 'include/ffmpeg-shared.py', 'verify-package',
                         out / abi, '--readelf', readelf], root, env)
        print(actual, flush=True)
        dest = native_out / abi
        dest.mkdir()
        # Keep the one unified FFmpeg core and MPV bytes from this prefix.
        for name in ('libffmpeg.so', 'libmpv.so'):
            shutil.copyfile(prefix / 'lib' / name, dest / name)
        for name in ('libplayer.so', 'libc++_shared.so'):
            shutil.copyfile(out / abi / name, dest / name)
        for path in sorted(dest.glob('*.so')):
            needed = verify_elf(path, abi, env, readelf, path.name in ('libmpv.so', 'libplayer.so'))
            if path.name == 'libplayer.so':
                require('libmpv.so' in needed, 'libplayer does not depend on actual libmpv')
        print('PASS_MPV_NATIVE_PLAYER_PAIR', abi, flush=True)
    # Use the actual upstream renderer export and its motion provenance checks.
    export_root = work / 'export'
    shutil.copytree(seed / 'recipe', export_root, symlinks=True)
    scripts = export_root / 'buildscripts'
    (scripts / 'sdk').mkdir()
    (scripts / 'sdk/android-ndk-r30').symlink_to(ndk, target_is_directory=True)
    (scripts / 'prefix').mkdir()
    (scripts / 'deps').mkdir()
    (scripts / 'deps/mpv').symlink_to(seed / 'deps/mpv', target_is_directory=True)
    for _, arch, prefix in states.values():
        (scripts / 'prefix' / arch).symlink_to(prefix, target_is_directory=True)
    run_step('renderer-export', ['bash', scripts / 'export-renderer-sdk.sh'],
             export_root, dict(env, LIBPLACEBO_GIT_COMMIT='dc98e2fceb82233b3bb75e9c6249e581c57f3f2d'),
             logs, deadline, 120)
    renderer = export_root / 'build/renderer-sdk'
    require((renderer / 'provenance.properties').is_file() and (renderer / 'files.sha256').is_file(),
            'renderer SDK export absent')
    print('PASS_DUAL_ABI_NATIVE_MPV_RENDERER_PRODUCER', digest(renderer / 'files.sha256'), flush=True)
    return states, native_out, renderer, notices, readelf, env


def main():
    require(len(sys.argv) == 3, 'usage: build-native-producer.py <candidate> <scratch-parent>')
    src, scratch = (Path(p).resolve() for p in sys.argv[1:])
    plan = read_plan(src)
    deadline = time.monotonic() + 2820
    with tempfile.TemporaryDirectory(prefix='fingmi-native-media-', dir=scratch) as tmp:
        work = Path(tmp)
        states, native, renderer, notices, readelf, env = build_producer(src, work, plan, deadline)
        # Same scratch lifetime and exact producer outputs: no artifact transport,
        # pre-existing AAR or unrelated old renderer binaries.
        consumer = runpy.run_path(str(src / 'migration/build-native-consumers.py'))
        consumer['build_consumers'](src, work, states, native, renderer, notices, readelf, env, deadline)
    print('PASS_NATIVE_MEDIA_PRODUCER_CONSUMER_NO_APK_NO_UPLOAD', flush=True)


if __name__ == '__main__':
    main()
