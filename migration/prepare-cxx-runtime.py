#!/usr/bin/env python3
"""Runner-local NDK r30 C++ runtime provenance and strict relink experiment.

A successful relink is a native packaging candidate, not a source rebuild,
device ABI proof or distribution approval. Never patch an ELF program header
or modify the SDK. Preserve the original shared runtime as the ABI oracle.
"""
import hashlib
import json
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import time

NDK = '30.0.16248370'
CLANG = 'r574158c'
LLVM_BASE = '9f872551d3c681d06fd303b36f16ed5c274735eb'
SOURCE_METADATA = {
    'AndroidVersion.txt': (112, '50f8283fa70fe63736cf031db7ebba878de94c8c43f02a40fea0d87ba1f6c4f5'),
    'clang_source_info.md': (13235, '22a60039318372c44c09b6bbb5aa5acb770a006ed3a2efaa372434e5ba4be0b2'),
}
ARM_ARCHIVES = {
    'libc++_static.a': (19656292, '2ca186461b4b7f7082f58507f9673fea30f4070bf86144ad492c1065321b4433', 54),
    'libc++abi.a': (3693598, '1396acbfa2d2f52a37d259a9a1a3b8e1a9c706adb98ebd42e374d384a360859c', 18),
}
ARM_LINK_SUPPORT = {
    'lib/clang/21/lib/linux/arm/libunwind.a': (57056, '9b6f606b1983a05c31b6d5eeacb7aab46d03cbe6ab09eb04c7f270d9bf12e92c'),
    'lib/clang/21/lib/linux/libclang_rt.builtins-arm-android.a': (229430, '17fc923d63128640de8b4d4c7bf14074ce8694d00be97b138628c54796e490b1'),
}
PRIOR_IMPORT_DELTA = (
    '__aeabi_memclr4', '__aeabi_memclr8', '__aeabi_memclr', '__aeabi_memcpy4',
    '__aeabi_memcpy', '__aeabi_memmove4', '__aeabi_memmove', '__aeabi_memset',
    '__cxa_thread_atexit_impl', '__register_atfork', 'calloc',
)


class AbiMismatch(RuntimeError):
    pass
PACKAGE_NOTICE = (777125, '6b8633011d874b75629180e60de13ebfd546a10e56dc7d0380a35f6609f30617')
REFERENCE = {
    'arm64-v8a': ('aarch64-linux-android', 'aarch64-linux-android24', 9485032,
                 '7466ed097631a564ed6bff0b47768caa76bf03270d2047b5a65c03f497b824df'),
    'armeabi-v7a': ('arm-linux-androideabi', 'armv7a-linux-androideabi21', 7567040,
                   '2ee592c9ba3372da027384deb1070def5ae76f3ea2246bd447360faa73ac22f4'),
}
PACKAGER = 'https://github.com/aosp-mirror-neo/platform_ndk/blob/c0a0a3e6712eeb645090766058cda091da0fdf70/ndk/checkbuild.py'
MANIFEST = 'https://github.com/aosp-mirror-neo/platform_manifest/blob/7ffdb791d72810a49e610459736c68a09fc94789/default.xml'


def require(ok, why):
    if not ok:
        raise RuntimeError('C++ runtime: ' + why)


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def identity(path):
    require(path.is_file() and 0 < path.stat().st_size <= 256 * 1024 * 1024,
            'missing/oversized input ' + path.name)
    return (path.stat().st_size, digest(path))


def normalized_notice(path):
    require(path.is_file() and 0 < path.stat().st_size <= 16 * 1024 * 1024,
            'missing/oversized notice ' + path.name)
    text = path.read_text(encoding='utf-8').replace('\r\n', '\n').strip()
    require(bool(text), 'empty notice ' + path.name)
    return text


def symbols(text):
    """Exact public dynamic ABI; function code sizes/addresses may change."""
    definitions, undefined = {}, {}
    for line in text.splitlines():
        fields = line.split()
        if len(fields) < 8 or not re.fullmatch(r'\d+:', fields[0]):
            continue
        _, _, size, kind, binding, vis, index, name = fields[:8]
        if binding not in ('GLOBAL', 'WEAK', 'UNIQUE', 'GNU_UNIQUE'):
            continue
        if vis not in ('DEFAULT', 'PROTECTED'):
            continue
        table = undefined if index == 'UND' else definitions
        sig = (kind, binding, vis, int(size, 0) if size.startswith('0x') else int(size))
        if index == 'UND' or kind in ('FUNC', 'IFUNC', 'GNU_IFUNC'):
            sig = sig[:3]
        require(name not in table or table[name] == sig, 'ambiguous dynamic symbol ' + name)
        table[name] = sig
    return definitions, undefined


def compare_abi(reference, candidate):
    before, before_und = reference
    after, after_und = candidate
    missing = sorted(before.keys() - after.keys())
    extra = sorted(after.keys() - before.keys())
    changed = sorted(k for k in before.keys() & after.keys() if before[k] != after[k])
    new_imports = sorted(k for k, sig in after_und.items() if before_und.get(k) != sig)
    removed_imports = sorted(k for k, sig in before_und.items() if after_und.get(k) != sig)
    print('CXX_RUNTIME_ABI_DELTA', len(missing), len(extra), len(changed), len(new_imports),
          json.dumps(dict(missing=missing[:64], extra=extra[:64],
                          changed=changed[:64], new_imports=new_imports[:64],
                          removed_or_changed_imports=removed_imports[:64],
                          removed_or_changed_import_count=len(removed_imports),
                          new_import_signatures={k: after_und[k] for k in new_imports[:64]},
                          old_import_signatures={k: before_und[k] for k in removed_imports[:64]}),
                     sort_keys=True), flush=True)
    if missing or extra or changed or new_imports:
        raise AbiMismatch('C++ runtime: public dynamic ABI mismatch')
    require(bool(before), 'empty reference export table')


def by_base(table, name):
    return {k: v for k, v in table.items() if k.split('@', 1)[0] == name}


def audit_api_stubs(tc, libdir, orig, readelf, output, env):
    meta = tc.parents[3] / 'meta/platforms.json'
    # tc = ndk/toolchains/llvm/prebuilt/linux-x86_64
    require(meta.is_file() and meta.resolve().is_relative_to(tc.parents[3].resolve()),
            'NDK platform metadata missing')
    platforms = json.loads(meta.read_text(encoding='utf-8'))
    require(platforms.get('min') == 21 and platforms.get('max', 0) >= 24,
            'fixed NDK API range drift')
    evidence = {}
    for api in (21, 24):
        defined = {}
        files = {}
        for name in ('libc.so', 'libdl.so', 'libm.so'):
            path = libdir / str(api) / name
            require(path.resolve().is_relative_to(tc.resolve()), 'foreign API stub')
            size, sha = identity(path)
            files[name] = dict(size=size, sha256=sha)
            defined[name] = symbols(output([readelf, '--dyn-syms', '-W', path],
                                           path.parent, env))[0]
        evidence[str(api)] = dict(files=files, symbols={
            name: {lib: by_base(table, name) for lib, table in defined.items()
                   if by_base(table, name)} for name in PRIOR_IMPORT_DELTA})
    print('CXX_RUNTIME_API_STUB_IDENTITIES', json.dumps({
        k: v['files'] for k, v in evidence.items()}, sort_keys=True), flush=True)
    for name in PRIOR_IMPORT_DELTA:
        print('CXX_RUNTIME_API_STUB_DELTA', name, json.dumps({
            'original_imports': by_base(orig['symbols'][1], name),
            'api21': evidence['21']['symbols'][name],
            'api24': evidence['24']['symbols'][name]}, sort_keys=True), flush=True)
    return evidence


def selftest():
    good = """
  1: 00001000 20 FUNC GLOBAL DEFAULT 8 _Z3foov
  2: 00002000  4 OBJECT WEAK DEFAULT 9 _Z3bar
  3: 00000000  0 FUNC GLOBAL DEFAULT UND free@LIBC (2)
"""
    ref = symbols(good)
    compare_abi(ref, symbols(good.replace('00001000 20', '00004000 32')))
    rejected = 0
    for bad in (good.replace('_Z3foov', '_Z3bazv'),
                good.replace('4 OBJECT', '8 OBJECT'),
                good.replace('OBJECT WEAK', 'OBJECT GLOBAL'),
                good.replace('free@LIBC', 'malloc@LIBC'),
                good.replace('GLOBAL DEFAULT UND free', 'WEAK DEFAULT UND free'),
                good.replace('free@LIBC', 'free@LIBC_N'),
                good + '  4: 00005000 4 OBJECT GLOBAL DEFAULT 9 _Z5extra\n'):
        try:
            compare_abi(ref, symbols(bad))
        except RuntimeError:
            rejected += 1
    require(rejected == 7, 'ABI negative controls failed')
    compare_abi(ref, symbols(good.replace('  3: 00000000  0 FUNC GLOBAL DEFAULT UND free@LIBC (2)', '')))
    print('PASS_CXX_RUNTIME_ABI_SELFTEST 9', flush=True)


def inspect(path, abi, readelf, output, env, label):
    header = output([readelf, '-hW', path], path.parent, env)
    cls, machine = ('ELF64', 'AArch64') if abi == 'arm64-v8a' else ('ELF32', 'ARM')
    require(re.search(r'(?m)^\s*Class:\s+' + cls + r'\s*$', header)
            and re.search(r'(?m)^\s*Machine:\s+' + machine + r'\s*$', header)
            and re.search(r'(?m)^\s*Type:\s+DYN\b', header), 'wrong ELF identity ' + label)
    flags = re.search(r'(?m)^\s*Flags:\s*(.*)$', header)
    require(flags is not None, 'missing ELF flags ' + label)
    ph = output([readelf, '-lW', path], path.parent, env)
    require(len(ph) <= 16384, 'unexpected program header output ' + label)
    print('CXX_RUNTIME_PROGRAM_HEADERS', abi, label, '\n' + ph, flush=True)
    loads = [line.split() for line in ph.splitlines() if line.lstrip().startswith('LOAD ')]
    aligned = bool(loads) and all(int(row[-1], 16) >= 16384 and
                                 int(row[1], 16) % 16384 == int(row[2], 16) % 16384
                                 for row in loads)
    require(loads and len(loads) <= 16, 'invalid PT_LOAD inventory ' + label)
    for row in loads:
        print('CXX_RUNTIME_PT_LOAD', abi, label, ' '.join(row), flush=True)
        require(not ('W' in ''.join(row[6:-1]) and 'E' in ''.join(row[6:-1])),
                'writable executable load ' + label)
    dynamic = output([readelf, '-dW', path], path.parent, env)
    needed = sorted(re.findall(r'\(NEEDED\).*\[([^\]]+)\]', dynamic))
    require(needed == ['libc.so', 'libdl.so', 'libm.so']
            and re.search(r'\(SONAME\).*\[libc\+\+_shared\.so\]', dynamic)
            and not re.search(r'\((?:RPATH|RUNPATH|TEXTREL)\)', dynamic),
            'runtime dependency/SONAME drift ' + label)
    sig = symbols(output([readelf, '--dyn-syms', '-W', path], path.parent, env))
    require(bool(sig[0]), 'empty dynamic ABI ' + label)
    size, sha = identity(path)
    print('CXX_RUNTIME_ELF', abi, label, size, sha, 'ELF_16K=' + str(aligned),
          'exports=' + str(len(sig[0])), 'imports=' + str(len(sig[1])),
          'NEEDED=' + ','.join(needed), flush=True)
    return dict(size=size, sha256=sha, aligned=aligned, loads=loads,
                flags=flags.group(1), needed=needed, symbols=sig)


def audit_node_input(src, abi, reference, readelf, output, env, expected_sha):
    # Read-only audit of the fixed upstream binary, not a new Node build or
    # proof of its producer/source license or cross-toolchain runtime semantics.
    path = src / 'nodejs/src/main/jniLibs' / abi / 'libnode.so'
    require(path.is_file() and not path.is_symlink() and
            path.resolve().is_relative_to(src.resolve()) and digest(path) == expected_sha,
            'fixed Node input identity drift ' + abi)
    needed = sorted(re.findall(r'\(NEEDED\).*\[([^\]]+)\]',
                              output([readelf, '-dW', path], path.parent, env)))
    definitions, imports = symbols(output([readelf, '--dyn-syms', '-W', path], path.parent, env))
    old_exports = reference['symbols'][0]
    matched = sorted(set(imports) & set(old_exports))
    overlap = sorted(set(definitions) & set(old_exports))
    ndk_unmatched = sorted(k for k in imports if '__ndk1' in k and k not in old_exports)
    info = dict(sha256=expected_sha, needed=needed,
                shared_runtime_needed='libc++_shared.so' in needed,
                matched_runtime_imports=len(matched), overlapping_runtime_definitions=len(overlap),
                unmatched_ndk1_imports=len(ndk_unmatched),
                unmatched_ndk1_sample=ndk_unmatched[:16],
                bridge_built=False, device_execution=False, distribution_approved=False)
    print('CXX_RUNTIME_FIXED_NODE_INPUT_AUDIT_NO_BRIDGE_NO_DEVICE', abi,
          json.dumps(info, sort_keys=True), flush=True)
    return info


def prepare_runtime(ndk, abi, work, notices, env, producer, deadline, src, node_sha):
    """Early real link against the immutable NDK oracle; no consumer claims."""
    output, run_step = producer['output'], producer['run_step']
    readelf = ndk / 'toolchains/llvm/prebuilt/linux-x86_64/bin/llvm-readelf'
    tc = readelf.parent.parent
    clang = tc / 'bin/clang++'
    triple, target, old_size, old_sha = REFERENCE[abi]
    scratch = work / 'cxx-runtime' / abi
    scratch.mkdir(parents=True)
    require(time.monotonic() < deadline, 'deadline')
    require(re.search(r'(?m)^Pkg\.Revision\s*=\s*' + re.escape(NDK) + r'\s*$',
                      (ndk / 'source.properties').read_text()), 'NDK revision drift')
    libdir = tc / 'sysroot/usr/lib' / triple
    original = libdir / 'libc++_shared.so'
    # Prove the actual driver-selected file, not just a guessed basename.
    command = [clang, '--target=' + target, '--sysroot=' + str(tc / 'sysroot')]
    require(Path(output([*command, '-print-file-name=libc++_shared.so'], scratch, env)).resolve()
            == original.resolve(), 'driver-selected runtime differs from fixed sysroot')
    require(original.resolve().is_relative_to(tc.resolve()), 'runtime escaped fixed NDK')
    orig = inspect(original, abi, readelf, output, env, 'ndk-input')
    require(identity(original) == (old_size, old_sha), 'fixed NDK shared reference identity drift')
    old = orig
    print('PASS_CXX_RUNTIME_NDK_REFERENCE', abi, 'sysroot/usr/lib/' + triple + '/libc++_shared.so',
          orig['sha256'], flush=True)

    # All three NDK variants come from the same fixed Clang toolchain package.
    # Keep the exact official package and Clang notices, not a license label.
    package_notice = ndk / 'NOTICE.toolchain'
    clang_notice = tc / 'NOTICE'
    require(identity(package_notice) == PACKAGE_NOTICE, 'fixed NDK toolchain NOTICE drift')
    require(normalized_notice(clang_notice) in normalized_notice(package_notice),
            'full Clang NOTICE absent from package NOTICE')
    license_dir = notices / 'ndk-cxx-runtime'
    if not license_dir.exists():
        license_dir.mkdir()
        shutil.copyfile(package_notice, license_dir / 'NOTICE.toolchain')
        shutil.copyfile(clang_notice, license_dir / 'NOTICE.clang')
    else:
        require(identity(license_dir / 'NOTICE.toolchain') == identity(package_notice)
                and identity(license_dir / 'NOTICE.clang') == identity(clang_notice),
                'notice changed between ABIs')
    banner = output([clang, '--version'], scratch, env)
    metadata = {}
    for name, expected in SOURCE_METADATA.items():
        path = tc / name
        require(identity(path) == expected, 'fixed Clang source metadata drift ' + name)
        metadata[name] = dict(size=expected[0], sha256=expected[1])
        shutil.copyfile(path, license_dir / (abi + '-' + name))
    require(CLANG in banner and LLVM_BASE in banner, 'fixed Clang revision/base commit drift')
    print('CXX_RUNTIME_TOOLCHAIN', abi, banner.splitlines()[0], json.dumps(metadata), flush=True)
    result = dict(ndk=NDK, clang=CLANG, llvm_base_commit=LLVM_BASE,
                  packager=PACKAGER, manifest=MANIFEST, driver_target=target,
                  ndk_input=dict(size=orig['size'], sha256=orig['sha256'], loads=orig['loads']),
                  notice_sha256=PACKAGE_NOTICE[1], clang_notice_sha256=digest(clang_notice),
                  source_metadata=metadata, distribution_approved=False, device_execution=False)
    try:
        result['node_input_audit'] = audit_node_input(src, abi, orig, readelf, output, env, node_sha)
    except (RuntimeError, OSError, subprocess.SubprocessError, ValueError):
        # Node is a separately accepted module; an unavailable read-only
        # diagnostic must not block the media experiment or masquerade as a pass.
        result['node_input_audit'] = dict(status='REJECTED_OR_UNAVAILABLE',
                                          bridge_built=False, device_execution=False)
        print('CXX_RUNTIME_FIXED_NODE_INPUT_AUDIT_REJECTED_OR_UNAVAILABLE', abi, flush=True)
    selected = original
    if abi == 'armeabi-v7a':
        result['api_stub_evidence'] = audit_api_stubs(tc, libdir, orig, readelf, output, env)

    if not old['aligned']:
        require(abi == 'armeabi-v7a', 'unexpected unaligned non-ARMv7 runtime')
        # Same revision, shipped PIC static archives; this is a relink, not a
        # source rebuild. The static variant is not assumed ABI-equivalent.
        archives = []
        fat_lto = {}
        for name, expected in ARM_ARCHIVES.items():
            path = libdir / name
            require(path.resolve().is_relative_to(tc.resolve()) and
                    Path(output([*command, '-print-file-name=' + name], scratch, env)).resolve()
                    == path.resolve(), 'archive is not the fixed driver input ' + name)
            size, sha = identity(path)
            with path.open('rb') as stream:
                require(stream.read(8) == b'!<arch>\n', 'non-regular/thin archive ' + name)
            members = output([tc / 'bin/llvm-ar', 't', path], scratch, env).splitlines()
            require((size, sha, len(members)) == expected, 'fixed static archive drift ' + name)
            # No assumption that shipped archive members are fat LTO objects.
            # If the inspection is unsupported, native linking remains valid;
            # the second mode is forbidden without positive section evidence.
            try:
                sections = output([readelf, '-SW', path], scratch, env)
                require(len(sections) <= 16 * 1024 * 1024, 'oversized archive section inventory')
                fat_lto[name] = len(re.findall(r'(?m)^\s*\[\s*\d+\]\s+\.llvm\.lto\s', sections))
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
                fat_lto[name] = 0
                print('CXX_RUNTIME_ARCHIVE_LTO_INSPECTION_UNAVAILABLE', abi, name, flush=True)
            print('CXX_RUNTIME_ARCHIVE_LTO', abi, name, fat_lto[name], flush=True)
            archives.append(path)
            result.setdefault('archives', {})[name] = dict(size=size, sha256=sha, members=len(members))
            print('CXX_RUNTIME_ARCHIVE', abi, name, size, sha, len(members), flush=True)
        # The reference NDK driver may link additional compiler-rt/unwind inputs.
        # Record its own paths; never resolve against a host compiler or other NDK.
        resource = Path(output([*command, '-print-resource-dir'], scratch, env)).resolve()
        require(resource.is_dir() and resource.is_relative_to(tc.resolve()), 'foreign Clang resource directory')
        result['resource_dir'] = str(resource.relative_to(tc.resolve()))
        exports = sorted(old['symbols'][0])
        require(all(re.fullmatch(r'[A-Za-z_.$][A-Za-z0-9_.$]*', name) for name in exports),
                'versioned or unusual reference exports require exact source build, no guessed version map')
        version_script = scratch / 'exports.map'
        version_script.write_text('{\n  global:\n' +
                                  ''.join('    "' + name + '";\n' for name in exports) +
                                  '  local: *;\n};\n', encoding='utf-8')
        result['fat_lto_sections'] = fat_lto
        for name, expected in ARM_LINK_SUPPORT.items():
            require(identity(tc / name) == expected, 'fixed runtime support archive drift ' + name)
        # API 21 is the fixed NDK minimum, distinct from application API 24.
        # The historical Android NDK runtime builder uses API 21, --gc-sections
        # and ThinLTO. Try native archive sections first; only an actual ABI
        # mismatch permits the bounded second attempt with real embedded LTO.
        modes = [('api21-gc', [])]
        if all(fat_lto.values()):
            modes.append(('api21-gc-thinlto', ['-flto=thin', '-ffat-lto-objects']))
        result['relink_attempts'] = []
        for mode, flags in modes:
            attempt = scratch / mode
            attempt.mkdir()
            candidate = attempt / 'libc++_shared.so'
            link_command = [*command, *flags, '-shared', '-nostdlib++', '--rtlib=compiler-rt', '--unwindlib=libunwind',
                  '-Wl,--gc-sections',
                  '-Wl,-soname,libc++_shared.so', '-Wl,-z,max-page-size=16384',
                  '-Wl,-z,common-page-size=16384', '-Wl,-z,relro,-z,now,-z,noexecstack',
                  '-Wl,--no-undefined,--no-undefined-version,--fatal-warnings',
                  '-Wl,--version-script=' + str(version_script),
                  '-Wl,-Map=' + str(attempt / 'link.map'), '-Wl,--trace',
                  '-Wl,--whole-archive', *archives, '-Wl,--no-whole-archive',
                  '-Wl,--no-as-needed', '-ldl', '-lm', '-lc', '-o', candidate]
            preview = output([*link_command, '-###'], scratch, env)
            invocations = [shlex.split(line.strip()) for line in preview.splitlines()
                           if line.lstrip().startswith('"')]
            require(len(invocations) == 1 and
                    Path(invocations[0][0]).resolve() == (tc / 'bin/ld.lld').resolve(),
                    'unexpected/foreign linker command')
            require(('--fat-lto-objects' in invocations[0]) == bool(flags),
                    'driver fat-LTO mode drift')
            argv = invocations[0]
            inputs = {}
            for i, arg in enumerate(argv[1:], 1):
                if arg == '-L':
                    require(i + 1 < len(argv) and Path(argv[i + 1]).resolve().is_relative_to(tc.resolve()),
                            'foreign linker search directory')
                elif arg.startswith('-L'):
                    require(Path(arg[2:]).resolve().is_relative_to(tc.resolve()), 'foreign linker search directory')
                elif arg.startswith('/'):
                    path = Path(arg).resolve()
                    require(path.is_relative_to(tc.resolve()) or path.is_relative_to(scratch.resolve()),
                            'foreign absolute linker input/output')
                    if path.is_file() and path.is_relative_to(tc.resolve()):
                        size, sha = identity(path)
                        inputs[str(path.relative_to(tc.resolve()))] = dict(size=size, sha256=sha)
            require(all(str(path.resolve().relative_to(tc.resolve())) in inputs for path in archives),
                    'driver linker command omitted selected runtime archive')
            result['linker_sha256'] = digest(tc / 'bin/ld.lld')
            result['linker_absolute_inputs'] = inputs
            # Keep the exact linker plan for provenance. No secret inputs or SDK writes.
            (attempt / 'link-plan.txt').write_text(preview + '\n', encoding='utf-8')
            result['link_plan_sha256'] = digest(attempt / 'link-plan.txt')
            print('CXX_RUNTIME_LINKER_INPUTS', abi, json.dumps(inputs, sort_keys=True), flush=True)
            run_step('cxx-' + abi + '-' + mode, link_command,
                     scratch, env, work / 'logs', deadline, 180)
            trace_log = work / 'logs' / ('cxx-' + abi + '-' + mode + '.log')
            require(trace_log.stat().st_size <= 8 * 1024 * 1024, 'oversized linker trace')
            traced = {}
            for line in trace_log.read_text(encoding='utf-8', errors='strict').splitlines():
                token = line.strip().split('(', 1)[0]
                if token.startswith('/') and token.endswith(('.a', '.so', '.o')):
                    path = Path(token).resolve()
                    require(path.is_relative_to(tc.resolve()) and path.is_file(),
                            'foreign actual linker input')
                    key = str(path.relative_to(tc.resolve()))
                    if key not in traced:
                        size, sha = identity(path)
                        traced[key] = dict(size=size, sha256=sha)
            require(all(str(path.resolve().relative_to(tc.resolve())) in traced for path in archives),
                    'actual linker trace omitted selected runtime archive')
            require(all(name in traced and
                        (traced[name]['size'], traced[name]['sha256']) == expected
                        for name, expected in ARM_LINK_SUPPORT.items()),
                    'runtime support archives absent/drift in actual link trace')
            for name, expected in result['api_stub_evidence']['21']['files'].items():
                actual = str((libdir / '21' / name).resolve().relative_to(tc.resolve()))
                require(traced.get(actual) == expected, 'API21 stub absent/drift in actual link trace')
            result['linker_traced_inputs'] = traced
            print('CXX_RUNTIME_LINKER_TRACE', abi, json.dumps(traced, sort_keys=True), flush=True)
            new = inspect(candidate, abi, readelf, output, env, mode)
            require(new['aligned'] and new['flags'] == old['flags'] and new['needed'] == old['needed'],
                    'relinked runtime alignment/ABI flags/dependencies mismatch')
            attempt_info = dict(mode=mode, candidate_sha256=new['sha256'],
                                candidate_size=new['size'], link_map_sha256=digest(attempt / 'link.map'),
                                link_plan_sha256=result['link_plan_sha256'])
            result['relink_attempts'].append(attempt_info)
            try:
                compare_abi(old['symbols'], new['symbols'])
            except AbiMismatch:
                attempt_info['status'] = 'PUBLIC_DYNAMIC_ABI_MISMATCH'
                print('CXX_RUNTIME_ATTEMPT_REJECTED', abi, mode, 'PUBLIC_DYNAMIC_ABI_MISMATCH', flush=True)
                continue
            attempt_info['status'] = 'ABI_GATE_PASS'
            selected = candidate
            result['mode'] = 'same-NDK-' + mode + '-archive-relink-candidate'
            result['export_map_sha256'] = digest(version_script)
            result['link_map_sha256'] = attempt_info['link_map_sha256']
            result['selected'] = dict(size=new['size'], sha256=new['sha256'], loads=new['loads'])
            selected_abi = new['symbols'][0]
            break
        else:
            raise AbiMismatch('C++ runtime: all evidence-led relinks rejected by public dynamic ABI gate')
    else:
        result['mode'] = 'original-NDK-shared'
        result['selected'] = dict(size=old['size'], sha256=old['sha256'], loads=old['loads'])
        selected_abi = old['symbols'][0]
    producer['verify_elf'](selected, abi, env, readelf)
    print('PASS_CXX_RUNTIME_EARLY_LINK_NO_CONSUMER_NO_DEVICE', abi,
          result['mode'], digest(selected), flush=True)
    return dict(selected=selected, original=original, reference=orig, selected_abi=selected_abi,
                result=result, scratch=scratch, license_dir=license_dir)


def bind_runtime(ndk, abi, installed, prepared, work, consumers, env, producer, deadline):
    """Prove the actual ndk-build and all same-run consumer identities."""
    output, run_step = producer['output'], producer['run_step']
    tc = ndk / 'toolchains/llvm/prebuilt/linux-x86_64'
    readelf = tc / 'bin/llvm-readelf'
    triple, _, old_size, old_sha = REFERENCE[abi]
    original, selected, orig = (prepared[k] for k in ('original', 'selected', 'reference'))
    scratch, license_dir, result = (prepared[k] for k in ('scratch', 'license_dir', 'result'))
    selected_abi = prepared['selected_abi']
    require(identity(original) == (old_size, old_sha), 'NDK oracle changed after preflight')
    require(identity(selected) == (result['selected']['size'], result['selected']['sha256']),
            'preflight runtime changed before consumer binding')
    old = inspect(installed, abi, readelf, output, env, 'ndk-build-output')
    require(identity(installed) == (old_size, old_sha), 'previous ndk-build runtime identity drift')
    method = 'byte-identical'
    if identity(original) != identity(installed):
        stripped = scratch / 'reference-stripped.so'
        run_step('cxx-' + abi + '-reference-strip',
                 [tc / 'bin/llvm-strip', '--strip-unneeded', '-o', stripped, original],
                 scratch, env, work / 'logs', deadline, 60)
        require(identity(stripped) == identity(installed),
                'ndk-build runtime not attributable to NDK input')
        method = 'official-default-strip-unneeded'
    require(orig['loads'] == old['loads'] and orig['symbols'] == old['symbols'],
            'NDK install altered runtime program headers or ABI')
    print('PASS_CXX_RUNTIME_ORIGIN', abi, 'sysroot/usr/lib/' + triple + '/libc++_shared.so',
          method, flush=True)
    result['ndk_build_output'] = dict(size=old['size'], sha256=old['sha256'], loads=old['loads'])
    result['origin_method'] = method
    # Actual same-run media consumers were linked to the original runtime.
    # Require all their imports from that ABI to remain available.
    result['consumers'] = {}
    matched_total = 0
    for lib in consumers:
        require(lib.is_file(), 'missing same-run consumer ' + lib.name)
        dynamic = output([readelf, '-dW', lib], lib.parent, env)
        require(re.search(r'\(NEEDED\).*\[libc\+\+_shared\.so\]', dynamic),
                'consumer runtime dependency drift ' + lib.name)
        _, imports = symbols(output([readelf, '--dyn-syms', '-W', lib], lib.parent, env))
        needed = set(imports) & set(old['symbols'][0])
        require(needed <= selected_abi.keys(), 'consumer runtime imports not satisfied ' + lib.name)
        matched_total += len(needed)
        result['consumers'][lib.name] = dict(sha256=digest(lib), matched_exports=len(needed))
        print('PASS_CXX_RUNTIME_CONSUMER_IMPORTS', abi, lib.name, len(needed), flush=True)
    require(matched_total > 0, 'no same-run runtime imports were matched')
    producer['verify_elf'](selected, abi, env, readelf)
    (license_dir / (abi + '-provenance.json')).write_text(
        json.dumps(result, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    print('PASS_CXX_RUNTIME_CANDIDATE_NO_DEVICE_NO_DISTRIBUTION', abi,
          result['mode'], digest(selected), flush=True)
    return selected
