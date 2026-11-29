#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Verify and independently link the real same-run Motion SDK, never enable playback."""
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tempfile
import time

MPV = 'f964d1495355d5c6626df3de1d3eeb90ddee2aba'
PLACEBO = 'dc98e2fceb82233b3bb75e9c6249e581c57f3f2d'
ABIS = {'arm64-v8a': ('arm64', 'ELF64', 'AArch64', 'aarch64-linux-android24'),
        'armeabi-v7a': ('armv7l', 'ELF32', 'ARM', 'armv7a-linux-androideabi24')}
BASE = 'migration/motion-sdk/'
SOURCES = {'video/out/gpu_next/motion.c': 'b078f6c6c200c42dabc5a6c4af7b179bb9f3e402',
           'video/out/gpu_next/motion.h': '496976cec08a30dd64aaaac89b69441d1b000dd7',
           'video/out/gpu_next/motion_clock.h': '8b41b4e039e6207911cad6ca57da86995b38e88c',
           'test/motion_clock.c': 'c3903f7164f2cc4ecb7fa3e2a6b7fe97eae6740b',
           'LICENSE.LGPL': 'd35234e4098a1401c1b730aeede8d091d458815e'}
PROBE_FILES = {'clock-contract.c': '26ef0585ace0245856fda187f7ecb6ac50896bb4',
               'sdk-link-contract.c': '3fdc4975db9ad837bf3282aa7394456a8dbbbd78'}
API = {'mp_motion_' + name for name in (
    'supported', 'hdr_supported', 'create', 'destroy', 'reset', 'get_stats',
    'capture_supported', 'capture_frame', 'prepare_view', 'render_views',
    'render_frames_owned', 'shader_supported', 'append_view_shader',
    'append_single_view_shader')}
ARCHIVES = ('libmpv-motion.a', 'libplacebo.a', 'libshaderc.a')
LINK_LIBS = 'shaderc,vulkan,android,mediandk,log,dl,m,c++'


def require(condition, message):
    if not condition:
        raise RuntimeError('motion SDK: ' + message)


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def file(root, name):
    relative = PurePosixPath(name)
    require(not relative.is_absolute() and '..' not in relative.parts and
            relative.as_posix() == name, 'unsafe relative path: ' + name)
    p = root / name
    require(p.is_file() and p.resolve() == p and p.stat().st_size > 0,
            'missing or non-owned input: ' + name)
    return p


def fixed(root, name, oid):
    p = file(root, name)
    raw = p.read_bytes()
    require(hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest() == oid,
            'fixed source drift: ' + name)
    return p


def properties(path):
    result = {}
    for line in path.read_text(encoding='utf-8').splitlines():
        key, sep, value = line.partition('=')
        require(sep and key and value and key not in result, 'invalid property: ' + key)
        result[key] = value
    return result


def manifest(root, manifest_path, names, dotted=False):
    expected = set(names)
    actual = set()
    for line in manifest_path.read_text(encoding='utf-8').splitlines():
        match = re.fullmatch(r'([0-9a-f]{64})  (.+)', line)
        require(match is not None, 'invalid manifest row')
        sha, name = match.groups()
        if dotted:
            require(name.startswith('./'), 'missing manifest root prefix')
            name = name[2:]
        require(name in expected and name not in actual, 'unexpected/duplicate manifest input: ' + name)
        require(digest(file(root, name)) == sha, 'manifest hash drift: ' + name)
        actual.add(name)
    require(actual == expected, 'manifest inventory incomplete')


def names_under(root, pattern='*'):
    return {p.relative_to(root).as_posix() for p in root.rglob(pattern) if p.is_file() or p.is_symlink()}


def run(cmd, cwd=None, env=None, timeout=45):
    return subprocess.run(list(map(str, cmd)), cwd=cwd, env=env, timeout=timeout,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, check=True).stdout


def elf_headers(raw, abi, typ):
    _, cls, machine, _ = ABIS[abi]
    classes = re.findall(r'(?m)^\s*Class:\s*(\S+)\s*$', raw)
    machines = re.findall(r'(?m)^\s*Machine:\s*(.*?)\s*$', raw)
    types = re.findall(r'(?m)^\s*Type:\s*(\S+)', raw)
    require(classes and len(classes) == len(machines) == len(types) and
            all(x == cls for x in classes) and all(x == machine for x in machines) and
            all(x == typ for x in types), 'wrong ELF class/machine/type: ' + abi)
    return len(classes)


def defined_functions(raw, expected, global_only):
    counts = {name: 0 for name in expected}
    for line in raw.splitlines():
        fields = line.split()
        # Num, Value, Size, Type, Bind, Vis, Ndx, Name
        if len(fields) < 8 or not re.fullmatch(r'\d+:', fields[0]):
            continue
        name = fields[7]
        if name in counts and fields[3] == 'FUNC' and fields[6].isdigit() and (
                not global_only or fields[4] == 'GLOBAL'):
            counts[name] += 1
    require(all(n == 1 for n in counts.values()), 'missing/duplicate defined API: ' +
            ','.join(name for name, n in sorted(counts.items()) if n != 1))


def verify_archive(archive, abi, readelf, expected=API, env=None):
    count = elf_headers(run([readelf, '-hW', archive], env=env), abi, 'REL')
    defined_functions(run([readelf, '-sW', archive], env=env), expected, True)
    return count


def verify_executable(exe, abi, readelf, env):
    require(elf_headers(run([readelf, '-hW', exe], env=env), abi, 'DYN') == 1,
            'probe is not a single PIE')
    segments = [line.split() for line in run([readelf, '-lW', exe], env=env).splitlines()
                if line.lstrip().startswith('LOAD ')]
    require(segments and all(int(s[-1], 16) >= 16384 and
            int(s[1], 16) % 16384 == int(s[2], 16) % 16384 for s in segments), 'probe 16 KiB gate')
    # Only the full symbol table: avoid counting a dynsym definition twice.
    raw = run([readelf, '-sW', exe], env=env)
    tables = re.split(r"(?m)^Symbol table '", raw)
    symtab = [t for t in tables if t.startswith('.symtab\'')]
    require(len(symtab) == 1, 'probe symbol table absent')
    defined_functions(symtab[0], API, False)
    dynamic = run([readelf, '-dW', exe], env=env)
    needed = set(re.findall(r'\(NEEDED\).*\[([^\]]+)\]', dynamic))
    require(not any(n.startswith(('libmpv', 'libplacebo', 'libshaderc', 'libav', 'libsw', 'libffmpeg'))
                    for n in needed), 'probe did not consume isolated static SDK')
    return sorted(needed)


def verify_export(source_root, renderer, states):
    source_root, renderer = source_root.resolve(), renderer.resolve()
    src = {name: fixed(source_root, name, oid) for name, oid in SOURCES.items()}
    require(run(['git', '-C', source_root, 'rev-parse', 'HEAD']).strip() == MPV,
            'motion source commit drift')
    manifest(renderer, file(renderer, 'files.sha256'), names_under(renderer) - {'files.sha256'}, True)
    fixed(renderer, 'LICENSE', '20fb9c7da21cb5a29e10f614a03661a935181652')
    p = properties(file(renderer, 'provenance.properties'))
    require(p.get('schema.version') == '3' and p.get('manifest.kind') == 'renderer-sdk-producer' and
            p.get('libplacebo.commit') == PLACEBO and p.get('libplacebo.source.dirty') == 'false' and
            p.get('libplacebo.opengl') == p.get('libplacebo.vulkan') == 'true' and
            p.get('mpv-motion.commit') == MPV and p.get('mpv-motion.source.dirty') == 'false' and
            p.get('mpv-motion.repository') in ('https://github.com/FongMi/mpv', 'https://github.com/FongMi/mpv.git') and
            p.get('mpv-motion.source.path') == 'video/out/gpu_next/motion.c' and
            p.get('mpv-motion.header.source.path') == 'video/out/gpu_next/motion.h' and
            p.get('mpv-motion.source.sha256') == digest(src['video/out/gpu_next/motion.c']) and
            p.get('mpv-motion.header.sha256') == digest(src['video/out/gpu_next/motion.h']) and
            p.get('mpv-motion.license.sha256') == digest(src['LICENSE.LGPL']) and
            digest(file(renderer, 'LICENSE.mpv-motion')) == digest(src['LICENSE.LGPL']) and
            p.get('renderer-sdk.abi.list') == 'armeabi-v7a,arm64-v8a' and
            p.get('android.ndk.version') == '30.0.16248370' and
            p.get('renderer-sdk.link.libraries') == LINK_LIBS and
            p.get('renderer-sdk.cflags') == '-DPL_STATIC -pthread' and
            set(states) == set(ABIS), 'fixed SDK provenance drift')
    for abi, (_, arch, prefix) in states.items():
        require(arch == ABIS[abi][0], 'producer architecture label drift')
        prefix, sdk = prefix.resolve(), (renderer / abi).resolve()
        receipt = file(sdk, 'motion-build.properties')
        require(digest(receipt) == digest(file(prefix, 'share/mpv-motion/provenance.properties')),
                'producer receipt copy drift: ' + abi)
        props = properties(receipt)
        require(props.get('schema.version') == '1' and props.get('mpv-motion.arch') == arch and
                props.get('mpv-motion.commit') == MPV and
                props.get('mpv-motion.source.sha256') == p['mpv-motion.source.sha256'] and
                props.get('mpv-motion.header.sha256') == p['mpv-motion.header.sha256'], 'receipt mismatch: ' + abi)
        header = file(sdk, 'include/mpv-motion/motion.h')
        require(digest(header) == digest(file(prefix, 'include/mpv-motion/motion.h')) ==
                p['mpv-motion.header.sha256'], 'motion header drift: ' + abi)
        for archive in ARCHIVES:
            path = 'lib/' + archive
            require(digest(file(sdk, path)) == digest(file(prefix, path)), 'archive copy drift: ' + abi + '/' + archive)
        require(props.get('mpv-motion.archive.sha256') == digest(file(sdk, 'lib/libmpv-motion.a')) and
                props.get('libplacebo.archive.sha256') == digest(file(sdk, 'lib/libplacebo.a')) and
                props.get('libplacebo.headers.sha256') == digest(file(sdk, 'headers.sha256')),
                'archive/header receipt hash drift: ' + abi)
        inc = sdk / 'include'
        headers = {'libplacebo/' + n for n in names_under(inc / 'libplacebo')}
        manifest(inc, file(sdk, 'headers.sha256'), headers)
        require(headers == {'libplacebo/' + n for n in names_under(prefix / 'include/libplacebo')} and
                all(digest(file(inc, n)) == digest(file(prefix / 'include', n)) for n in headers),
                'same-run libplacebo headers drift: ' + abi)


def probe(src, source_root, renderer, states, ndk, work, env, deadline, readelf, step):
    # This probe is independent of the existing ordinary decoder and MPV gates.
    # All output remains inside the existing disposable runner directory.
    src, renderer = src.resolve(), renderer.resolve()
    source = fixed(src, BASE + 'sdk-link-contract.c', PROBE_FILES['sdk-link-contract.c'])
    verify_export(source_root, renderer, states)
    tools = (ndk / 'toolchains/llvm/prebuilt/linux-x86_64/bin').resolve()
    root = work / 'motion-sdk-link-probe'
    root.mkdir()
    completed = {}
    for abi, (_, _, _, triple) in ABIS.items():
        try:
            require(time.monotonic() < deadline, 'probe deadline expired')
            sdk = renderer / abi
            members = verify_archive(file(sdk, 'lib/libmpv-motion.a'), abi, readelf, env=env)
            cc, cxx = tools / (triple + '-clang'), tools / (triple + '-clang++')
            require(cc.is_file() and cxx.is_file(), 'fixed NDK compiler missing')
            scratch = root / abi
            scratch.mkdir()
            obj, exe = scratch / 'contract.o', scratch / 'motion-sdk-contract'
            step(abi + '-motion-sdk-consumer-compile', [cc, '-std=c11', '-DPL_STATIC', '-pthread',
                 '-Wall', '-Wextra', '-Werror', '-fPIE', '-I', sdk / 'include', '-c', source, '-o', obj],
                 scratch, env, work / 'logs', deadline, 60)
            step(abi + '-motion-sdk-consumer-link', [cxx, '-pie', '-pthread',
                 '-Wl,--no-undefined', '-Wl,-z,max-page-size=16384', '-o', exe, obj,
                 '-Wl,--start-group', *(sdk / 'lib' / n for n in ARCHIVES), '-Wl,--end-group',
                 '-lvulkan', '-landroid', '-lmediandk', '-llog', '-ldl', '-lm'],
                 scratch, env, work / 'logs', deadline, 120)
            needed = verify_executable(exe, abi, readelf, env)
            completed[abi] = {'archive_members': members, 'archive_sha256': digest(sdk / 'lib/libmpv-motion.a'),
                              'linked_sha256': digest(exe), 'needed': needed, 'defined_api': len(API),
                              'runtime': 'NOT_RUN'}
            print('PASS_MOTION_SDK_REAL_ANDROID_LINK_ONLY', abi, json.dumps(completed[abi], sort_keys=True),
                  'NO_GPU_NO_DEVICE_NO_PLAYBACK', flush=True)
        except Exception as error:
            print('MOTION_SDK_CONSUMER_LINK_NOT_READY', abi, type(error).__name__, str(error), flush=True)
    print('MOTION_SDK_CONSUMER_LINK_SUMMARY', len(completed), 'of', len(ABIS),
          'NO_HOST_MOTION_API_OR_PLAYBACK_APPROVAL', flush=True)
    return completed


def local_clock(src, upstream):
    src, upstream = src.resolve(), upstream.resolve()
    header = fixed(upstream, 'video/out/gpu_next/motion_clock.h', SOURCES['video/out/gpu_next/motion_clock.h'])
    test = fixed(upstream, 'test/motion_clock.c', SOURCES['test/motion_clock.c'])
    contract = fixed(src, BASE + 'clock-contract.c', PROBE_FILES['clock-contract.c'])
    with tempfile.TemporaryDirectory(prefix='motion-clock-') as tmp:
        root = Path(tmp)
        for path in (test, contract):
            exe = root / path.stem
            run(['cc', '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror', '-I', upstream, path, '-lm', '-o', exe])
            print(run([exe]).strip(), flush=True)
        mutants = {'raw-pts': ('return clock->output_pts;', 'return pts;'),
                   'backwards-seek': (' || pts < clock->input_pts', ''),
                   'target-change': (' || clock->fps != fps', ''),
                   'disabled-rate': ('fps <= 0', 'fps < 0')}
        target = root / 'video/out/gpu_next/motion_clock.h'
        target.parent.mkdir(parents=True)
        raw = header.read_text(encoding='utf-8')
        for name, (old, new) in mutants.items():
            require(raw.count(old) == 1, 'clock mutant anchor drift')
            target.write_text(raw.replace(old, new), encoding='utf-8')
            exe = root / name
            run(['cc', '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror', '-I', root, contract, '-lm', '-o', exe])
            p = subprocess.run([str(exe)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=10)
            require(p.returncode == 1 and 'clock contract line ' in p.stdout, 'clock mutant survived: ' + name)
            print('PASS_MOTION_CLOCK_NEGATIVE', name, p.stdout.strip(), flush=True)


def local_elf():
    # Real cross-target objects/archives, neutral fixture names only. No
    # product or GPU implementation is synthesized or accepted by this test.
    with tempfile.TemporaryDirectory(prefix='motion-sdk-elf-') as tmp:
        root = Path(tmp)
        expected = {'fixture_api'}
        source = root / 'fixture.c'
        source.write_text('void fixture_api(void) {}\n')
        archives, objects = {}, {}
        for abi, (_, _, _, triple) in ABIS.items():
            obj, archive = root / (abi + '.o'), root / (abi + '.a')
            run(['clang', '--target=' + triple, '-ffreestanding', '-c', source, '-o', obj])
            run(['llvm-ar', 'rcs', archive, obj])
            require(verify_archive(archive, abi, 'readelf', expected) == 1, 'local ELF positive')
            objects[abi], archives[abi] = obj, archive
            print('PASS_MOTION_ELF_FIXTURE', abi, 'REAL_OBJECT_NOT_SDK', flush=True)

        def rejects(label, action, message):
            try:
                action()
            except RuntimeError as error:
                require(message in str(error), 'wrong failure: ' + label)
                print('PASS_MOTION_ELF_NEGATIVE', label, flush=True)
                return
            raise RuntimeError('negative control accepted: ' + label)

        rejects('wrong-abi', lambda: verify_archive(archives['arm64-v8a'], 'armeabi-v7a', 'readelf', expected), 'wrong ELF')
        rejects('missing-api', lambda: verify_archive(archives['arm64-v8a'], 'arm64-v8a', 'readelf', {'missing_api'}), 'missing/duplicate')
        mixed = root / 'mixed.a'
        run(['llvm-ar', 'rcs', mixed, *objects.values()])
        rejects('mixed-abi', lambda: verify_archive(mixed, 'arm64-v8a', 'readelf', expected), 'wrong ELF')
        other = root / 'other.o'
        run(['clang', '--target=aarch64-linux-android24', '-ffreestanding', '-c', source, '-o', other])
        duplicate = root / 'duplicate.a'
        run(['llvm-ar', 'rcs', duplicate, objects['arm64-v8a'], other])
        rejects('duplicate-api', lambda: verify_archive(duplicate, 'arm64-v8a', 'readelf', expected), 'missing/duplicate')
        source.write_text('extern void fixture_api(void); void invoke(void) {fixture_api();}\n')
        undefined = root / 'undefined.a'
        run(['clang', '--target=aarch64-linux-android24', '-ffreestanding', '-c', source, '-o', other])
        run(['llvm-ar', 'rcs', undefined, other])
        rejects('undefined-api', lambda: verify_archive(undefined, 'arm64-v8a', 'readelf', expected), 'missing/duplicate')
        # The export format is exercised with a real manifest and file bytes.
        mf = root / 'files.sha256'
        name = 'arm64-v8a.a'
        row = digest(root / name) + '  ./' + name + '\n'
        mf.write_text(row)
        manifest(root, mf, {name}, True)
        print('PASS_MOTION_MANIFEST_FIXTURE', flush=True)
        mf.write_text(row + row)
        rejects('duplicate-manifest', lambda: manifest(root, mf, {name}, True), 'duplicate manifest')
        mf.write_text('0' * 64 + '  ./' + name + '\n')
        rejects('manifest-hash-drift', lambda: manifest(root, mf, {name}, True), 'manifest hash drift')


if __name__ == '__main__':
    require(len(sys.argv) == 4 and sys.argv[1] == '--local-clock',
            'usage: motion-sdk-contract.py --local-clock <repo-root> <fixed-mpv-source>')
    local_clock(Path(sys.argv[2]), Path(sys.argv[3]))
    local_elf()
