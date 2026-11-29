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
import time

NDK = '30.0.16248370'
CLANG = 'r574158c'
PACKAGE_NOTICE = (777125, '6b8633011d874b75629180e60de13ebfd546a10e56dc7d0380a35f6609f30617')
REFERENCE = {
    'arm64-v8a': ('aarch64-linux-android', 'aarch64-linux-android24', 9485032,
                 '7466ed097631a564ed6bff0b47768caa76bf03270d2047b5a65c03f497b824df'),
    'armeabi-v7a': ('arm-linux-androideabi', 'armv7a-linux-androideabi24', 7567040,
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
    print('CXX_RUNTIME_ABI_DELTA', len(missing), len(extra), len(changed), len(new_imports),
          json.dumps(dict(missing=missing[:12], extra=extra[:12],
                          changed=changed[:12], new_imports=new_imports[:12])), flush=True)
    require(not (missing or extra or changed or new_imports), 'public dynamic ABI mismatch')
    require(bool(before), 'empty reference export table')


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
                good + '  4: 00005000 4 OBJECT GLOBAL DEFAULT 9 _Z5extra\n'):
        try:
            compare_abi(ref, symbols(bad))
        except RuntimeError:
            rejected += 1
    require(rejected == 5, 'ABI negative controls failed')
    print('PASS_CXX_RUNTIME_ABI_SELFTEST 6', flush=True)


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


def select_runtime(ndk, abi, installed, work, notices, consumers, env, producer, deadline):
    """Return an explicitly qualified scratch candidate, or fail closed."""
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
    old = inspect(installed, abi, readelf, output, env, 'ndk-build-output')
    require(identity(installed) == (old_size, old_sha), 'previous ndk-build runtime identity drift')
    method = 'byte-identical'
    if identity(original) != identity(installed):
        # Fixed NDK add-application.mk uses --strip-unneeded by default.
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
    for name in ('AndroidVersion.txt', 'clang_source_info.md'):
        path = tc / name
        if path.is_file():
            require(0 < path.stat().st_size <= 256 * 1024, 'oversized toolchain source metadata')
            metadata[name] = dict(size=path.stat().st_size, sha256=digest(path))
            shutil.copyfile(path, license_dir / (abi + '-' + name))
    require(CLANG in banner or any(CLANG in (tc / name).read_text(encoding='utf-8')
                                   for name in metadata), 'fixed Clang revision not established')
    print('CXX_RUNTIME_TOOLCHAIN', abi, banner.splitlines()[0], json.dumps(metadata), flush=True)
    result = dict(ndk=NDK, clang=CLANG, packager=PACKAGER, manifest=MANIFEST,
                  driver_target=target, ndk_input=dict(size=orig['size'], sha256=orig['sha256'],
                  loads=orig['loads']), ndk_build_output=dict(size=old['size'], sha256=old['sha256'],
                  loads=old['loads']), origin_method=method, notice_sha256=PACKAGE_NOTICE[1],
                  clang_notice_sha256=digest(clang_notice), source_metadata=metadata,
                  distribution_approved=False, device_execution=False)

    selected = installed
    if not old['aligned']:
        require(abi == 'armeabi-v7a', 'unexpected unaligned non-ARMv7 runtime')
        # Same revision, shipped PIC static archives; this is a relink, not a
        # source rebuild. The static variant is not assumed ABI-equivalent.
        archives = []
        for name in ('libc++_static.a', 'libc++abi.a'):
            path = libdir / name
            require(path.resolve().is_relative_to(tc.resolve()) and
                    Path(output([*command, '-print-file-name=' + name], scratch, env)).resolve()
                    == path.resolve(), 'archive is not the fixed driver input ' + name)
            size, sha = identity(path)
            with path.open('rb') as stream:
                require(stream.read(8) == b'!<arch>\n', 'non-regular/thin archive ' + name)
            members = output([tc / 'bin/llvm-ar', 't', path], scratch, env).splitlines()
            require(bool(members), 'empty static archive ' + name)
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
        candidate = scratch / 'libc++_shared.so'
        link_command = [*command, '-shared', '-nostdlib++', '--rtlib=compiler-rt', '--unwindlib=libunwind',
                  '-Wl,-soname,libc++_shared.so', '-Wl,-z,max-page-size=16384',
                  '-Wl,-z,common-page-size=16384', '-Wl,-z,relro,-z,now,-z,noexecstack',
                  '-Wl,--no-undefined,--no-undefined-version,--fatal-warnings',
                  '-Wl,--version-script=' + str(version_script),
                  '-Wl,-Map=' + str(scratch / 'link.map'), '-Wl,--trace',
                  '-Wl,--whole-archive', *archives, '-Wl,--no-whole-archive',
                  '-Wl,--no-as-needed', '-ldl', '-lm', '-lc', '-o', candidate]
        preview = output([*link_command, '-###'], scratch, env)
        invocations = [shlex.split(line.strip()) for line in preview.splitlines()
                       if line.lstrip().startswith('"')]
        require(len(invocations) == 1 and
                Path(invocations[0][0]).resolve() == (tc / 'bin/ld.lld').resolve(),
                'unexpected/foreign linker command')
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
        (scratch / 'link-plan.txt').write_text(preview + '\n', encoding='utf-8')
        result['link_plan_sha256'] = digest(scratch / 'link-plan.txt')
        print('CXX_RUNTIME_LINKER_INPUTS', abi, json.dumps(inputs, sort_keys=True), flush=True)
        run_step('cxx-' + abi + '-relink', link_command,
                 scratch, env, work / 'logs', deadline, 180)
        trace_log = work / 'logs' / ('cxx-' + abi + '-relink.log')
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
        result['linker_traced_inputs'] = traced
        print('CXX_RUNTIME_LINKER_TRACE', abi, json.dumps(traced, sort_keys=True), flush=True)
        new = inspect(candidate, abi, readelf, output, env, 'relinked-candidate')
        require(new['aligned'] and new['flags'] == old['flags'] and new['needed'] == old['needed'],
                'relinked runtime alignment/ABI flags/dependencies mismatch')
        compare_abi(old['symbols'], new['symbols'])
        selected = candidate
        result['mode'] = 'same-NDK-archive-relink-candidate'
        result['export_map_sha256'] = digest(version_script)
        result['link_map_sha256'] = digest(scratch / 'link.map')
        result['selected'] = dict(size=new['size'], sha256=new['sha256'], loads=new['loads'])
        selected_abi = new['symbols'][0]
    else:
        result['mode'] = 'original-NDK-shared'
        result['selected'] = dict(size=old['size'], sha256=old['sha256'], loads=old['loads'])
        selected_abi = old['symbols'][0]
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
