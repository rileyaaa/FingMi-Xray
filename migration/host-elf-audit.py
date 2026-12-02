"""Read-only, exhaustive ARM ELF audit; no binary rewriting or APK approval."""
import hashlib
import json
import re
import struct
import subprocess
import tempfile
import contextlib
from pathlib import Path
from io import StringIO
from zipfile import ZipFile, BadZipFile

ABIS = {'arm64-v8a': (2, 183), 'armeabi-v7a': (1, 40)}
MAX_SO = 128 * 1024 * 1024


def elf(data, abi):
    report = {'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest(),
              'header': {}, 'loads': [], 'errors': []}
    errors = report['errors']
    if not 16 <= len(data) <= MAX_SO or data[:4] != b'\x7fELF':
        errors.append('ELF_MAGIC_OR_SIZE')
        return report
    cls, endian, ident_version = data[4:7]
    report['header'].update(class_id=cls, data_encoding=endian, ident_version=ident_version,
                            osabi=data[7], abi_version=data[8])
    if cls not in (1, 2) or endian != 1:
        errors.append('ELF_CLASS_OR_ENDIAN')
        return report
    eh = struct.Struct('<16sHHIIIIIHHHHHH' if cls == 1 else '<16sHHIQQQIHHHHHH')
    ph = struct.Struct('<IIIIIIII' if cls == 1 else '<IIQQQQQQ')
    if len(data) < eh.size:
        errors.append('ELF_TRUNCATED_HEADER')
        return report
    _, kind, machine, version, entry, phoff, shoff, flags, ehsize, phsize, phnum, shsize, shnum, shstr = eh.unpack_from(data)
    report['header'].update(type=kind, machine=machine, version=version, entry=hex(entry),
                            phoff=phoff, phentsize=phsize, phnum=phnum, flags=hex(flags),
                            ehsize=ehsize, shoff=shoff, shentsize=shsize, shnum=shnum, shstrndx=shstr)
    if ABIS.get(abi) != (cls, machine) or kind != 3 or version != 1 or ident_version != 1:
        errors.append('ELF_ABI_TYPE_OR_VERSION')
    if ehsize != eh.size or phsize != ph.size or not 0 < phnum < 65535 or phoff < eh.size or phoff + phsize * phnum > len(data):
        errors.append('ELF_PROGRAM_HEADER_TABLE')
        return report
    for i in range(phnum):
        row = ph.unpack_from(data, phoff + i * phsize)
        if cls == 1:
            typ, off, va, pa, fs, ms, fl, al = row
        else:
            typ, fl, off, va, pa, fs, ms, al = row
        if typ != 1:
            continue
        problems = []
        if al < 0x4000 or al & (al - 1):
            problems.append('PT_LOAD_ALIGN')
        if (va - off) % 0x4000 or (al and (va - off) % al):
            problems.append('PT_LOAD_CONGRUENCE')
        if fs > ms or off + fs > len(data):
            problems.append('PT_LOAD_FILE_RANGE')
        report['loads'].append({'index': i, 'offset': hex(off), 'vaddr': hex(va),
                                'paddr': hex(pa), 'filesz': hex(fs), 'memsz': hex(ms),
                                'flags': hex(fl), 'align': hex(al), 'errors': problems})
        errors.extend(f'{reason}[{i}]' for reason in problems)
    if not report['loads']:
        errors.append('ELF_NO_PT_LOAD')
    return report


def native_inventory(path, scope, abi=None):
    """APK: audit every .so, even after another .so fails. AAR/JAR: both ARM ABIs."""
    rows, errors = [], []
    try:
        with ZipFile(path) as archive:
            infos = [info for info in archive.infolist() if info.filename.lower().endswith('.so')]
            names = [info.filename for info in infos]
            if len(names) != len(set(names)):
                errors.append('DUPLICATE_NATIVE_MEMBERS')
            for info in infos:
                name = info.filename
                parts = name.split('/')
                member_abi = parts[1] if len(parts) == 3 else None
                if abi is None and member_abi not in ABIS:
                    continue
                if not (len(parts) == 3 and parts[0] in (('lib',) if abi else ('jni', 'lib')) and
                        member_abi in ABIS and re.fullmatch(r'[A-Za-z0-9_.+-]+\.so', parts[-1]) and
                        (abi is None or member_abi == abi)):
                    errors.append('NATIVE_MEMBER_PATH_OR_ABI ' + repr(name))
                if not 0 < info.file_size <= MAX_SO:
                    result = {'bytes': info.file_size, 'header': {}, 'loads': [], 'errors': ['ELF_SIZE_LIMIT']}
                else:
                    try:
                        result = elf(archive.read(info), abi or member_abi)
                    except (BadZipFile, OSError, RuntimeError, NotImplementedError):
                        result = {'header': {}, 'loads': [], 'errors': ['NATIVE_MEMBER_READ_FAILED']}
                result.update(member=name, abi=abi or member_abi)
                rows.append(result)
                print('HOST_NATIVE_ELF_REPORT', scope, json.dumps(result, sort_keys=True), flush=True)
                errors.extend(name + ' ' + reason for reason in result['errors'])
    except (BadZipFile, OSError, RuntimeError, NotImplementedError) as exc:
        errors.append('NATIVE_ARCHIVE_READ_FAILED ' + type(exc).__name__)
    if abi is not None and not rows:
        errors.append('APK_NO_NATIVE_MEMBERS')
    print('HOST_NATIVE_INVENTORY', scope, len(rows), json.dumps(errors, sort_keys=True), flush=True)
    return rows, errors


def selftest():
    # Minimal ELF table fixtures; the real linked ARM ELF check is separate.
    count = 0
    for abi, (cls, machine) in ABIS.items():
        eh = struct.Struct('<16sHHIIIIIHHHHHH' if cls == 1 else '<16sHHIQQQIHHHHHH')
        ph = struct.Struct('<IIIIIIII' if cls == 1 else '<IIQQQQQQ')
        def make(align=0x4000, va=0x4000, filesz=0x80, memsz=0x80, kind=3, typ=1):
            ident = b'\x7fELF' + bytes((cls, 1, 1)) + bytes(9)
            h = eh.pack(ident, kind, machine, 1, 0, eh.size, 0, 0, eh.size, ph.size, 2, 0, 0, 0)
            def row(off, addr, size, memory, alignment):
                values = ((typ, off, addr, addr, size, memory, 5, alignment) if cls == 1 else
                          (typ, 5, off, addr, addr, size, memory, alignment))
                return ph.pack(*values)
            raw = h + row(0, 0, 0x80, 0x80, 0x4000) + row(0x4000, va, filesz, memsz, align)
            return raw.ljust(0x4080, b'\0')
        good = make()
        assert not elf(good, abi)['errors'] and len(elf(good, abi)['loads']) == 2
        count += 1
        cases = ((make(align=0x1000), 'PT_LOAD_ALIGN'), (make(align=0x5000), 'PT_LOAD_ALIGN'),
                 (make(align=0x10000, va=0x8000), 'PT_LOAD_CONGRUENCE'),
                 (make(filesz=0x81), 'PT_LOAD_FILE_RANGE'), (make(filesz=0x81, memsz=0x81), 'PT_LOAD_FILE_RANGE'),
                 (make(kind=2), 'ELF_ABI_TYPE_OR_VERSION'), (make(typ=2), 'ELF_NO_PT_LOAD'),
                 (good[:eh.size+ph.size], 'ELF_PROGRAM_HEADER_TABLE'))
        for data, reason in cases:
            assert any(e.startswith(reason) for e in elf(data, abi)['errors']), (abi, reason)
            count += 1
        other = next(a for a in ABIS if a != abi)
        assert 'ELF_ABI_TYPE_OR_VERSION' in elf(good, other)['errors']
        count += 1
    print('PASS_HOST_NATIVE_ELF_TABLE_SELFTEST', count, 'SYNTHETIC_NOT_PRODUCT', flush=True)




MEDIA_REQUIRED = ('libc++_shared.so', 'libffmpeg.so', 'libffmpegJNI.so', 'libgojni.so',
                  'libmedia3ass.so', 'libfingmi_disc.so')
AVIF_SO = 'libavif_android.so'


def audit_host_packages(root, apks, aars, expected, retained, env, deadline, producer, readelf,
                        common, verify_media, verify_avif, candidate, verify_r8):
    """No export call here. Finish independent checks before rejecting the batch."""
    failures, packages, before = [], {}, {}
    expected_names = {device + '-' + abi.replace('-', '_') + '.apk'
                      for device in ('leanback', 'mobile') for abi in ABIS}
    if len(apks) != 4 or {p.name for p in apks} != expected_names:
        failures.append('HOST_UNSIGNED_APK_COUNT_OR_SPLIT')
    if not candidate:
        failures.append('AVIF_CANDIDATE_NOT_QUALIFIED')
    caught = (RuntimeError, subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError, BadZipFile)

    def check(errors, label, action):
        try:
            return True, action()
        except caught as exc:
            reason = str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__
            errors.append(label + ': ' + reason)
            print('HOST_UNSIGNED_APK_CHECK_FAILED', label, reason, flush=True)
            return False, None

    # First visit every actual expected APK and all its .so members. The
    # more expensive package/strip/R8 checks cannot hide later ELF failures.
    for device in ('leanback', 'mobile'):
        for abi in ABIS:
            name = device + '-' + abi.replace('-', '_') + '.apk'
            files = [p for p in apks if p.name == name]
            state = {'abi': abi, 'device': device, 'elf_rows': 0, 'errors': []}
            packages[name] = state
            errors = state['errors']
            if len(files) != 1:
                errors.append('HOST_UNSIGNED_APK_SPLIT_MISSING_OR_AMBIGUOUS')
                continue
            apk = files[0]
            def snapshot():
                if not apk.is_file() or apk.is_symlink() or apk.resolve() != apk:
                    raise RuntimeError('unsafe APK input')
                return (hashlib.file_digest(apk.open('rb'), 'sha256').hexdigest(), apk.stat().st_size)
            snapshot_ok, initial = check(errors, 'APK_INITIAL_IDENTITY', snapshot)
            if snapshot_ok:
                before[name] = initial
            def scan():
                producer['budget_timeout'](deadline, 120, 'apk-verification')
                return native_inventory(apk, name, abi)
            ok, result = check(errors, 'ELF_INVENTORY', scan)
            if ok:
                rows, native_errors = result
                state['elf_rows'] = len(rows)
                errors.extend(native_errors)

    for name, state in packages.items():
        errors = state['errors']
        files = [p for p in apks if p.name == name]
        if len(files) != 1:
            continue
        apk = files[0]
        abi, device = state['abi'], state['device']
        ok, native = check(errors, 'APK_COMMON', lambda: common(
            apk, 'com.fongmi.android.tv', abi, env, producer, deadline=deadline))
        if ok:
            prefix = 'lib/' + abi + '/'
            required = {prefix + n for n in (*MEDIA_REQUIRED, AVIF_SO)}
            if not required.issubset(native) or any(prefix + n in native for n in ('libmpv.so', 'libplayer.so', 'libnode.so')):
                errors.append('HOST_APK_MODULE_BOUNDARY')
            inspect = root / ('inspect-' + device + '-' + abi)
            inspect.mkdir()
            with ZipFile(apk) as z:
                for name_so in (*MEDIA_REQUIRED, AVIF_SO):
                    member = prefix + name_so
                    if member not in native:
                        continue
                    lib = inspect / name_so
                    def extract():
                        producer['budget_timeout'](deadline, 120, 'apk-verification')
                        if not 0 < z.getinfo(member).file_size <= MAX_SO:
                            raise RuntimeError('native size limit')
                        lib.write_bytes(z.read(member))
                    extracted, _ = check(errors, 'EXTRACT ' + name_so, extract)
                    if not extracted:
                        continue
                    if name_so == AVIF_SO:
                        if candidate:
                            check(errors, 'AVIF_EXACT_INPUT', lambda: verify_avif(lib, abi, candidate, env, producer, deadline))
                        continue
                    check(errors, 'EXACT_INPUT ' + name_so, lambda: verify_media(
                        lib, abi, aars, expected, env, producer, retained, deadline=deadline))
                    if name_so != 'libgojni.so':
                        check(errors, 'NATIVE_CONTRACT ' + name_so, lambda: producer['verify_elf'](
                            lib, abi, env, readelf, name_so.endswith('JNI.so'), deadline=deadline))
        else:
            errors.append('EXACT_INPUT_CHECKS_NOT_RUN_APK_COMMON_FAILED')
        good, sha = check(errors, 'APK_SHA256', lambda: hashlib.file_digest(apk.open('rb'), 'sha256').hexdigest())
        if good:
            state['sha256'] = sha
            state['bytes'] = apk.stat().st_size
            if before.get(name) != (sha, state['bytes']):
                errors.append('APK_CONTENT_CHANGED_DURING_AUDIT')
        state['status'] = 'FAIL' if errors else 'PASS' if candidate else 'DIAGNOSTIC_ONLY'
        if state['status'] == 'PASS':
            print('PASS_UNSIGNED_TV_HOST_VALIDATION_APK', device, abi, state['bytes'], sha,
                  'NO_SIGNER_NO_INSTALL_NO_DISTRIBUTION', flush=True)
        else:
            print('HOST_UNSIGNED_APK_AUDIT_' + state['status'], name, json.dumps(errors), flush=True)
    for name, state in packages.items():
        if 'status' not in state:
            state['status'] = 'FAIL'
        failures.extend(name + ': ' + issue for issue in state['errors'])
    r8_ok, _ = check(failures, 'R8', lambda: verify_r8(root))
    print('HOST_UNSIGNED_APK_AUDIT_SUMMARY', json.dumps({'packages': packages, 'r8': 'PASS' if r8_ok else 'FAIL',
                                                        'failures': failures}, sort_keys=True), flush=True)
    producer['budget_timeout'](deadline, 120, 'apk-verification', completed=True)
    if failures or len(packages) != 4 or not all(p['status'] == 'PASS' for p in packages.values()):
        raise RuntimeError('HOST_UNSIGNED_APK_BATCH_REJECTED ' + str(len(failures)))
    # Return the exact approved content identities, not merely a green label.
    return {name: {'sha256': state['sha256'], 'bytes': state['bytes'], 'status': 'PASS_UNSIGNED'}
            for name, state in packages.items()}


def selftest_batch():
    # The collector is the production collector, but APK tool/byte checks are
    # explicit fixtures. Test multiple independent failing packages and R8.
    with tempfile.TemporaryDirectory(prefix='host-apk-audit-fixtures-') as tmp:
        root = Path(tmp)
        apks, called, r8_calls = [], [], []
        for device in ('leanback', 'mobile'):
            for abi in ABIS:
                apk = root / (device + '-' + abi.replace('-', '_') + '.apk')
                with ZipFile(apk, 'w') as z:
                    z.writestr('lib/' + abi + '/broken-' + device + '.so', b'not ELF')
                    for name in (*MEDIA_REQUIRED, AVIF_SO):
                        z.writestr('lib/' + abi + '/' + name, b'fixture')
                apks.append(apk)
        def common(apk, package, abi, env, producer, **kw):
            called.append(apk.name)
            with ZipFile(apk) as z:
                return z.namelist()
        def noop(*args, **kw):
            pass
        def r8(root):
            r8_calls.append(root)
            raise RuntimeError('fixture R8 failure')
        producer = {'budget_timeout': noop, 'verify_elf': noop}
        out = StringIO()
        with contextlib.redirect_stdout(out):
            try:
                audit_host_packages(root, apks, {}, {}, None, {}, 1, producer, 'readelf', common,
                                    noop, noop, {'fixture': True}, r8)
            except RuntimeError as exc:
                assert str(exc).startswith('HOST_UNSIGNED_APK_BATCH_REJECTED ')
            else:
                raise AssertionError('collector accepted multiple bad APKs')
        lines = out.getvalue().splitlines()
        summary, = [json.loads(l.split(' ', 1)[1]) for l in lines if l.startswith('HOST_UNSIGNED_APK_AUDIT_SUMMARY ')]
        assert len(called) == 4 and len(set(called)) == 4 and len(r8_calls) == 1
        assert len(summary['packages']) == 4 and summary['r8'] == 'FAIL'
        assert all(p['elf_rows'] == 8 and p['status'] == 'FAIL' for p in summary['packages'].values())
        assert len(summary['failures']) == 33
        assert not any(l.startswith('PASS_UNSIGNED_TV_HOST_VALIDATION_APK') for l in lines)
    print('PASS_HOST_APK_COLLECTOR_MULTI_FAILURE_FIXTURES 4 32 R8_REJECT_NO_EXPORT', flush=True)


if __name__ == '__main__':
    selftest()
    selftest_batch()
