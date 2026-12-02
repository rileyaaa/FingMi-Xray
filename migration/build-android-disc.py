#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Build and adopt the real HDMV transport, without activating ISO routing."""
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shlex
import shutil
import tempfile
from zipfile import ZipFile

BASE = 'migration/exo-disc-navigation/'
SOURCES = {
    'native/disc_jni.cpp': '0f45dc81d1c7bcd0951fa68640513cef8a84d721',
    'java/HdmvNavigationSession.java': 'a71ff0d1648700b0b0a449bb873702f7a8c1cf38',
    'java/HdmvNavigationDataSource.java': '1d37ec2377cb1b985fc6f3683706883e0969d152',
    'java/M2tsPacketReader.java': '3b318084274b692bcbd112ac23b9a05f428af03a',
    'native/ig_plane.h': '3f3563435135619261e583fec5220ffecef2602e',
    'java/HdmvMenuFrame.java': '1a1c8474000fb963022c81802eac3a367bd927e8',
    'java/HdmvMenuCanvas.java': '06fbb232803116efc342696e62af89610d1af614',
    'java/HdmvNavigationOwner.java': '0c2ff257ff227b20b2cf3f9f969a3a3ae2108f95',
    'java/HdmvPeriodMediaSource.java': '96e375e5f023a58b96dd4550e587be43bca5a032',
    'java/HdmvSourceClock.java': '1702f47013deec6c5de8d1139e3332750777f9b5',
    'licenses/GPL-3.0.txt': 'f288702d2fa16d3cdf0035b15a9fcbc552cd88e7',
}
COMPILER_TEST = 'a8a8423111630c8e74d158e10a147547e08552c0'
RUNTIME = '46707ac2725283b7eb78762b9c77db3e4adc84d6'
PROVIDERS = '2c6e81c0b308185a6caed2afa1658f6b8786f2ef'
ABIS = ('arm64-v8a', 'armeabi-v7a')
LIB = 'libfingmi_disc.so'
PACKAGE = 'androidx.media3.exoplayer.source.iso.'
CLASS_PATH = PACKAGE.replace('.', '/')
METHODS = {'version0': '()Ljava/lang/String;', 'open0': '([B)J',
           'read0': '(J[BI[I)I', 'action0': '(JIJ)Z', 'close0': '(J)V',
           'menuFrame0': '(JJ)[I', 'clock0': '(JJ)V', 'pointer0': '(JJIIZ)Z',
           'discardPresentation0': '(J)V', 'seek0': '(JJ)Z'}
EXPORTS = {'Java_' + PACKAGE.replace('.', '_') + 'HdmvNavigationSession_' + n for n in METHODS}
CLASSES = {CLASS_PATH + n + '.class' for n in (
    'HdmvNavigationSession', 'HdmvNavigationSession$Action', 'HdmvNavigationSession$ReadResult',
    'HdmvNavigationDataSource', 'HdmvNavigationDataSource$EventSink',
    'HdmvNavigationDataSource$DiscontinuityException', 'M2tsPacketReader',
    'HdmvMenuFrame', 'HdmvMenuFrame$Matrix', 'HdmvMenuCanvas',
    'HdmvNavigationOwner', 'HdmvNavigationOwner$Transition', 'HdmvNavigationOwner$EventListener',
    'HdmvPeriodMediaSource', 'HdmvPeriodMediaSource$NoReplayPolicy', 'HdmvSourceClock')}
ARCHIVES = {'bluray': 'libbluray', 'udfread': 'libbluray/libudfread', 'freetype': 'freetype2',
            'harfbuzz': 'harfbuzz', 'bz2': 'bzip2', 'lzma': 'xz', 'zstd': 'zstd',
            'iconv': 'libiconv', 'charset': 'libiconv'}
REQUIRED = {'bluray', 'udfread', 'freetype'}
SYSTEM = {'c', 'm', 'dl', 'z', 'log', 'android', 'atomic'}
DYNAMIC = {'lib' + n + '.so' for n in SYSTEM - {'atomic'}} | {'libc++_shared.so'}
NOTICE_DIR = 'META-INF/fingmi-hdmv-transport/'
RULES = '\n# HDMV JNI names and descriptors (not an ISO routing switch).\n-keep class ' + PACKAGE + 'HdmvNavigationSession {\n    private static native <methods>;\n}\n'


def require(ok, reason):
    if not ok:
        raise RuntimeError('Android HDMV: ' + reason)


def blob(data):
    return hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def fixed(root, name, oid):
    path = root / name
    require(path.is_file() and path.resolve() == path and blob(path.read_bytes()) == oid,
            'fixed input drift ' + name)
    return path


def preflight(src):
    for name, oid in SOURCES.items():
        fixed(src, BASE + name, oid)
    fixed(src, BASE + 'tests/verify_compiler_inventory.py', COMPILER_TEST)
    fixed(src, 'migration/prepare-cxx-runtime.py', RUNTIME)
    fixed(src, 'migration/build-android-libass.py', PROVIDERS)


def link_inputs(prefix, cflags, libs):
    # pkg-config is allowed only to name this producer's absolute static inputs
    # and known NDK system libraries; never resolve a host library or arbitrary flag.
    includes = {prefix / 'include'}
    require((prefix / 'include').is_dir(), 'producer include root absent')
    threads = False
    for flag in shlex.split(cflags):
        if flag == '-pthread':
            threads = True
            continue
        require(flag.startswith('-I') and len(flag) > 2, 'unreviewed include flag')
        path = Path(flag[2:]).resolve()
        require(path.is_dir() and path.is_relative_to(prefix / 'include'), 'foreign include')
        includes.add(path)
    archives, system = {}, []
    for flag in shlex.split(libs):
        if flag.startswith('-L') and len(flag) > 2:
            require(Path(flag[2:]).resolve() == prefix / 'lib', 'foreign library search path')
        elif flag.startswith('-l') and flag[2:] in ARCHIVES:
            name = flag[2:]
            path = prefix / 'lib' / ('lib' + name + '.a')
            require(path.is_file() and path.resolve() == path and path.stat().st_size > 8,
                    'missing/foreign static archive ' + name)
            archives[name] = path
        elif flag == '-pthread' or flag.startswith('-l') and flag[2:] in SYSTEM:
            if flag not in system:
                system.append(flag)
        else:
            raise RuntimeError('Android HDMV: unreviewed static link flag')
    require(REQUIRED <= set(archives), 'incomplete libbluray/UDF/font closure')
    return sorted(includes), archives, system, threads


def verify_added_members(old, new, additions, label):
    # Existing members must be byte-identical, and the only extra directories
    # are empty ancestors of exact new files. No global resource/native waiver.
    require(set(old).isdisjoint(additions) and all(new.get(n) == h for n, h in old.items()),
            label + ' prior member drift/collision')
    require(all(new.get(n) == h for n, h in additions.items()), label + ' added member drift')
    dirs = {str(p).replace(os.sep, '/') + '/' for n in additions for p in Path(n).parents if str(p) != '.'}
    extra = set(new) - set(old) - set(additions)
    require(extra <= dirs and all(new[n] == sha(b'') for n in extra), label + ' unexpected member')


def compiler_inventory(module, aar, label):
    """Actual Release Javac output, never infer an AAR class from its source name."""
    result = {}
    # Same actual buildout/Javac location used by the existing AGP phase proof.
    base = aar.parent.parent.parent / 'intermediates/javac/release/compileReleaseJavaWithJavac/classes'
    require(base.is_relative_to(module), 'foreign Javac output directory')
    if not base.is_dir() or base.resolve() != base:
        print('HDMV_COMPILER_INVENTORY_UNAVAILABLE', label, flush=True)
        return result
    for p in base.rglob('*.class'):
        if p.is_symlink() or p.resolve() != p:
            continue
        name = p.relative_to(base).as_posix()
        if re.fullmatch(r'(?:[A-Za-z0-9_$]+/)*[A-Za-z0-9_$]+\.class', name):
            result.setdefault(name, []).append(sha(p.read_bytes()))
    print('HDMV_COMPILER_INVENTORY', label, len(result), flush=True)
    return {n: sorted(hashes) for n, hashes in result.items()}


def class_delta_receipt(before, after, module, compiled_before, compiled_after):
    old, new = before[0], after[0]
    added = set(new) - set(old)
    removed = set(old) - set(new)
    changed = {n for n in set(old) & set(new) if old[n] != new[n]}
    collisions = set(old) & CLASSES
    missing = CLASSES - added
    unexpected = added - CLASSES
    issues = added | removed | changed | missing | collisions
    print('HDMV_ACTUAL_CLASS_DELTA_COUNTS', json.dumps({
        'old': len(old), 'new': len(new), 'added': len(added),
        'removed': len(removed), 'changed': len(changed),
        'expected_collisions': sorted(collisions),
        'expected_added_missing': sorted(missing),
        'unexpected_added': len(unexpected), 'omitted': max(0, len(issues)-128),
    }, sort_keys=True), flush=True)
    for name in sorted(issues)[:128]:
        require(re.fullmatch(r'(?:[A-Za-z0-9_$]+/)*[A-Za-z0-9_$]+\.class', name),
                'unsafe class inventory name')
        family = name.removesuffix('.class').split('$', 1)[0]
        source = module / 'src/main/java' / (family + '.java')
        source_sha = (blob(source.read_bytes()) if source.is_file()
                      and source.resolve() == source else None)
        print('HDMV_ACTUAL_CLASS_DELTA', json.dumps({
            'member': name, 'before': old.get(name), 'after': new.get(name),
            'expected_new': name in CLASSES, 'source_blob': source_sha,
            'collision': name in collisions, 'missing_expected_add': name in missing,
            'unexpected_add': name in unexpected, 'removed': name in removed,
            'changed': name in changed,
            'javac_before': compiled_before.get(name, []),
            'javac_after': compiled_after.get(name, []),
        }, sort_keys=True), flush=True)
    # Evidence only: no delta is approved by this receipt.
    return {'added': added, 'removed': removed, 'changed': changed,
            'collisions': collisions, 'missing': missing, 'unexpected': unexpected}


def verify_aar_delta(before, after, native, resources, old_rules, new_rules):
    old_classes, old_meta, old_payload = before
    new_classes, new_meta, new_payload = after
    require(set(old_classes).isdisjoint(CLASSES) and set(new_classes) == set(old_classes) | CLASSES
            and all(new_classes[n] == h for n, h in old_classes.items()), 'exact HDMV class delta')
    verify_added_members(old_meta, new_meta, resources, 'classes.jar resources')
    require(old_payload.get('proguard.txt') == sha(old_rules)
            and new_payload.get('proguard.txt') == sha(new_rules), 'consumer rule member identity')
    def lines(data):
        return [line.strip() for line in data.splitlines() if line.strip()]
    require(lines(new_rules) == lines(old_rules) + lines(RULES.encode()), 'consumer rule delta')
    old_payload = dict(old_payload)
    new_payload = dict(new_payload)
    new_payload['proguard.txt'] = old_payload['proguard.txt']
    verify_added_members(old_payload, new_payload, native, 'AAR native payload')


def selftest():
    with tempfile.TemporaryDirectory(prefix='hdmv-adoption-') as tmp:
        p = Path(tmp).resolve()
        (p/'include').mkdir(); (p/'lib').mkdir()
        (p/'usr').symlink_to('.', target_is_directory=True)
        for n in REQUIRED:
            (p/'lib'/('lib'+n+'.a')).write_bytes(b'fixture-only')
        cf = '-I'+str(p/'usr/include')+' -pthread'
        lf = '-L'+str(p/'usr/lib')+' '+' '.join('-l'+n for n in sorted(REQUIRED))+' -ldl'
        inc, arc, system, threads = link_inputs(p, cf, lf)
        require(inc == [p/'include'] and set(arc) == REQUIRED and system == ['-ldl'] and threads,
                'static input positive control')
        old_rules = b'-keep class existing.Type\n'
        new_rules = old_rules + RULES.encode()
        old = ({'existing.class': 'old'}, {'old.resource': 'old'}, {'proguard.txt': sha(old_rules), 'jni/arm64-v8a/libmedia3ass.so': 'ass'})
        native = {'jni/'+a+'/'+LIB: 'bytes-'+a for a in ABIS}
        res = {NOTICE_DIR+'NOTICE.txt': sha(b'notice')}
        new = (dict(old[0], **{n: 'new' for n in CLASSES}), dict(old[1], **res), dict(old[2], **native))
        new[2]['proguard.txt'] = sha(new_rules)
        new[2]['jni/armeabi-v7a/'] = sha(b'')
        verify_aar_delta(old, new, native, res, old_rules, new_rules)
        negatives = [lambda: link_inputs(p, '-I/usr/include', lf), lambda: link_inputs(p, cf, lf+' -L/usr/lib'),
                     lambda: link_inputs(p, cf, lf+' -lunknown'), lambda: link_inputs(p, cf, lf+' -Wl,-rpath,/tmp'),
                     lambda: link_inputs(p, cf, lf.replace('-ludfread', ''))]
        collision = sorted(CLASSES)[0]
        def old_collision():
            mutant = tuple(dict(m) for m in old)
            mutant[0][collision] = new[0][collision]
            verify_aar_delta(mutant, new, native, res, old_rules, new_rules)
        negatives.append(old_collision)
        for idx, key, value in ((0, 'existing.class', 'changed'), (0, 'existing.class', None),
                                (0, CLASS_PATH+'Unexpected.class', 'extra'), (0, collision, None),
                                (1, 'unexpected', 'extra'), (2, 'jni/arm64-v8a/libmedia3ass.so', 'changed'),
                                (2, 'jni/arm64-v8a/'+LIB, 'foreign'), (2, 'jni/arm64-v8a/extra.so', 'extra'),
                                (2, 'jni/armeabi-v7a/', 'nonempty'), (2, 'proguard.txt', 'changed')):
            def bad(idx=idx, key=key, value=value):
                mutant = tuple(dict(m) for m in new)
                if value is None: mutant[idx].pop(key)
                else: mutant[idx][key] = value
                verify_aar_delta(old, mutant, native, res, old_rules, new_rules)
            negatives.append(bad)
        for reject in negatives:
            try: reject()
            except RuntimeError: continue
            raise RuntimeError('Android HDMV: negative packaging fixture accepted')
        print('PASS_HDMV_LINK_AND_AAR_POLICY_LOCAL', 2, len(negatives), 'NO_ANDROID_BUILD', flush=True)


def build(src, work, states, native, notices, env, deadline, producer, readelf):
    preflight(src)
    selftest()
    producer['run_step']('hdmv-javac-inventory',
        [shutil.which('python3') or 'python3', src/BASE/'tests/verify_compiler_inventory.py'],
        work, env, work/'logs', deadline, 60)
    require(set(states) == set(ABIS), 'dual ABI producer prefix absent')
    plan = producer['read_plan'](src)
    deps = {row['name']: row for row in plan['dependencies']}
    bluray = deps['libbluray']
    require(bluray['hash'] == '76b5dc40097f28dca4ebb009c98ed51321b2927453f75cc72cf74acd09b9f449',
            'fixed libbluray source identity')
    udf, = bluray['embedded']
    require(udf['name'] == 'libudfread' and udf['commit'] == '139a2194525f2745b98a98e4d8fa627d07440176',
            'fixed UDF dependency identity')
    deps['libbluray/libudfread'] = udf
    runtime = runpy.run_path(str(fixed(src, 'migration/prepare-cxx-runtime.py', RUNTIME)))
    providers = runpy.run_path(str(fixed(src, 'migration/build-android-libass.py', PROVIDERS)))
    ndk = Path(env['ANDROID_HOME']).resolve() / 'ndk/30.0.16248370'
    require(re.search(r'(?m)^Pkg\.Revision\s*=\s*30\.0\.16248370\s*$',
                      (ndk/'source.properties').read_text()), 'fixed NDK identity')
    tc = ndk/'toolchains/llvm/prebuilt/linux-x86_64'
    require(readelf == tc/'bin/llvm-readelf', 'fixed readelf identity')
    output, digest, step = (producer[n] for n in ('output', 'digest', 'run_step'))
    out = work/'android-hdmv'
    out.mkdir()
    exports = out/'exports.map'
    exports.write_text('{ global: '+ '; '.join(sorted(EXPORTS))+'; local: *; };\n', encoding='ascii')
    results = {}
    failures = []
    for abi in ABIS:
        try:
            scripts, arch, prefix = states[abi]
            require(prefix == scripts/'prefix'/arch and prefix.resolve() == prefix and prefix.is_relative_to(work),
                    'same-run prefix ownership')
            for row in plan['producer']['recipes']:
                if row['path'].startswith('buildscripts/patches/libbluray-') or row['path'] in (
                        'buildscripts/scripts/libbluray.sh', 'buildscripts/include/patch-libbluray.sh'):
                    fixed(scripts, row['path'].removeprefix('buildscripts/'), row['blob'])
            headers = {}
            for name in ('bluray.h', 'keys.h', 'overlay.h'):
                installed = prefix/'include/libbluray'/name
                source = scripts/'deps/libbluray/src/libbluray'/('decoders/overlay.h' if name == 'overlay.h' else name)
                require(installed.is_file() and installed.resolve() == installed and installed.read_bytes() == source.read_bytes(),
                        'installed libbluray header differs from patched same-run source '+name)
                headers[name] = digest(installed)
            pc = shutil.which('pkg-config', path=env['PATH'])
            require(pc is not None, 'pkg-config missing')
            pcenv = dict(env, PKG_CONFIG_SYSROOT_DIR=str(prefix), PKG_CONFIG_LIBDIR=str(prefix/'lib/pkgconfig'),
                         PKG_CONFIG_PATH='', PKG_CONFIG_SYSTEM_LIBRARY_PATH='', PKG_CONFIG_SYSTEM_INCLUDE_PATH='')
            require(output([pc, '--modversion', 'libbluray'], prefix, pcenv) == '1.4.1', 'actual libbluray version')
            inc, archives, system, threads = link_inputs(prefix,
                output([pc, '--static', '--cflags', 'libbluray'], prefix, pcenv),
                output([pc, '--static', '--libs', 'libbluray'], prefix, pcenv))
            records, licenses = {}, {}
            for name, path in archives.items():
                label = ARCHIVES[name]
                lic = {}
                for row in deps[label]['licenses']:
                    notice = notices/label/row['path']
                    require(notice.is_file() and notice.resolve() == notice and notice.stat().st_size > 0,
                            'missing producer license '+label+'/'+row['path'])
                    if row['blob']:
                        fixed(notices/label, row['path'], row['blob'])
                    lic[row['path']] = digest(notice)
                    licenses[label+'/'+row['path']] = notice
                records[name] = {'sha256': digest(path), 'bytes': path.stat().st_size, 'source': label, 'licenses': lic}
            directory = out/abi
            directory.mkdir()
            target = {'arm64-v8a': 'aarch64-linux-android24', 'armeabi-v7a': 'armv7a-linux-androideabi24'}[abi]
            cxx = tc/'bin'/(target+'-clang++')
            triple, _, size, expected = runtime['REFERENCE'][abi]
            original = tc/'sysroot/usr/lib'/triple/'libc++_shared.so'
            selected = native/abi/'libc++_shared.so'
            require(runtime['identity'](original) == (size, expected), 'fixed C++ link oracle identity')
            def symbols(path):
                return runtime['symbols'](output([readelf, '--dyn-syms', '-W', path], directory, env))
            chosen_sha = digest(selected)
            original_exports, _ = symbols(original)
            chosen_exports, _ = symbols(selected)
            require(original_exports and original_exports == chosen_exports, 'paired host C++ ABI mismatch')
            obj, so = directory/'disc_jni.o', directory/LIB
            source = fixed(src, BASE+'native/disc_jni.cpp', SOURCES['native/disc_jni.cpp'])
            step('hdmv-compile-'+abi, [cxx, '-std=c++17', '-O2', '-Wall', '-Wextra', '-Werror', '-fPIC',
                 '-fvisibility=hidden', *('-I'+str(p) for p in inc), *(['-pthread'] if threads else []),
                 '-c', source, '-o', obj], directory, env, work/'logs', deadline, 120)
            step('hdmv-link-'+abi, [cxx, '-shared', '-nostdlib++', '-Wl,-soname,'+LIB,
                 '-Wl,-z,max-page-size=16384', '-Wl,-z,defs', '-Wl,--no-undefined-version',
                 '-Wl,--exclude-libs,ALL', '-Wl,--version-script='+str(exports), obj,
                 '-Wl,--start-group', *archives.values(), '-Wl,--end-group', original,
                 *system, '-ldl', '-lm', '-llog', '-o', so], directory, env, work/'logs', deadline, 180)
            needed = producer['verify_elf'](so, abi, env, readelf)
            require({'libc.so', 'libc++_shared.so'} <= needed <= DYNAMIC, 'unexpected HDMV dependency set')
            definitions, imports = symbols(so)
            require(set(definitions) == EXPORTS and all(v == ('FUNC', 'GLOBAL', 'DEFAULT') for v in definitions.values()),
                    'exact JNI symbol exports')
            provider_paths = {name: (selected if name == 'libc++_shared.so' else tc/'sysroot/usr/lib'/triple/'24'/name)
                              for name in needed}
            actual = {name: symbols(path)[0] for name, path in provider_paths.items()}
            resolved, weak, missing = providers['system_imports'](imports, actual)
            require(not missing and bool(imports) and any('libc++_shared.so' in v for v in resolved.values()),
                    'unresolved API24/paired runtime imports '+str(sorted(missing)))
            require(runtime['identity'](original) == (size, expected) and digest(selected) == chosen_sha,
                    'C++ provider bytes changed during link')
            require(all(digest(path) == records[n]['sha256'] for n, path in archives.items()), 'link input drift')
            require(all(digest(prefix/'include/libbluray'/n) == h for n,h in headers.items()), 'header drift')
            for name, oid in SOURCES.items():
                if name.startswith('native/'):
                    fixed(src, BASE+name, oid)
            receipt = {'abi': abi, 'ndk': '30.0.16248370', 'api': 24, 'libbluray': '1.4.1',
                       'archive_source_sha256': bluray['hash'], 'udf_commit': udf['commit'], 'headers': headers,
                       'archives': records, 'object_sha256': digest(obj), 'jni_source_blob': SOURCES['native/disc_jni.cpp'],
                       'ig_plane_source_blob': SOURCES['native/ig_plane.h'],
                       'exports': sorted(definitions), 'needed': sorted(needed), 'imports': len(imports),
                       'optional_weak_absent': sorted(weak), 'providers': {n: digest(p) for n,p in provider_paths.items()},
                       'sha256': digest(so), 'bytes': so.stat().st_size,
                       'scope': 'same-run Android link only; corresponding source/relink and release acceptance still required'}
            results[abi] = {'path': so, 'receipt': receipt, 'licenses': licenses}
            print('PASS_ANDROID_HDMV_NATIVE_LINK', abi, json.dumps(receipt, sort_keys=True), flush=True)
        except Exception:
            import traceback
            traceback.print_exc()
            failures.append(abi)
            print('ANDROID_HDMV_NATIVE_LINK_FAILED', abi, flush=True)
    require(not failures and set(results) == set(ABIS), 'dual ABI link incomplete '+','.join(failures))
    return results


def adopt(src, root, work, aars, env, deadline, producer, position, prior, native):
    preflight(src)
    require(set(native) == set(ABIS), 'same-run Android HDMV outputs absent')
    digest = producer['digest']
    require(prior['shas'] == {n:digest(p) for n,p in aars.items()}, 'reviewed AAR set drift')
    font = position['font_helper'](src)
    ops = font['helper'](src, font['OPS'], font['OPS_BLOB'])
    module = root/'libraries/exoplayer'
    aar = aars['lib-exoplayer']
    before = ops['archive'](aar)
    compiled_before = compiler_inventory(module, aar, 'pre-witness')
    aar_before_sha = digest(aar)
    other = {n:digest(p) for n,p in aars.items() if n != 'lib-exoplayer'}
    with ZipFile(aar) as z:
        old_rules = z.read('proguard.txt')
        require(all(z.namelist().count('jni/'+abi+'/libmedia3ass.so') == 1 for abi in ABIS),
                'prior Android libass payload absent')
    rules = module/'proguard-rules.txt'
    gradle = module/'build.gradle.kts'
    require(rules.is_file() and gradle.is_file() and rules.resolve() == rules and gradle.resolve() == gradle,
            'Exoplayer build input path drift')
    require('consumerProguardFiles(it)' in fixed(root, 'build-logic/src/main/kotlin/media3.android-library.gradle.kts',
                '2e4759eb6a109e676a9a0cc65113b2e56038d359').read_text(encoding='utf-8'), 'consumer keep-rule wiring')
    writes = {}
    for name, oid in SOURCES.items():
        if name.startswith('java/'):
            target = module/'src/main/java'/CLASS_PATH/Path(name).name
            writes[target] = fixed(src, BASE+name, oid).read_bytes()
    assets = {'NOTICE.txt': ('FingMi HDMV transport (GPL-3.0-only); libbluray 1.4.1 LGPL-2.1-or-later.\n'
             'No runtime distribution approval. See fixed producer source lock and per-ABI receipts;\n'
             'corresponding source, modifications and relink material must accompany distribution.\n').encode(),
              'GPL-3.0.txt': fixed(src, BASE+'licenses/GPL-3.0.txt', SOURCES['licenses/GPL-3.0.txt']).read_bytes(),
              'native-media-dependencies.json': (src/'migration/native-media-dependencies.json').read_bytes()}
    native_members = {}
    for abi, row in native.items():
        path, receipt = row['path'], row['receipt']
        require(path == work/'android-hdmv'/abi/LIB and path.resolve() == path and digest(path) == receipt['sha256']
                and path.stat().st_size == receipt['bytes'], 'same-run native output drift '+abi)
        target = module/'src/main/jniLibs'/abi/LIB
        require(target.parent.is_dir(), 'prior JNI directory absent')
        writes[target] = path.read_bytes()
        native_members['jni/'+abi+'/'+LIB] = receipt['sha256']
        assets[abi+'.json'] = (json.dumps(receipt, sort_keys=True, indent=2)+'\n').encode()
        for name, path in row['licenses'].items():
            raw = path.read_bytes()
            label, sub = next((label, name[len(label)+1:]) for label in sorted(ARCHIVES.values(), key=len, reverse=True)
                              if name.startswith(label+'/'))
            require(any(label == rec['source'] and rec['licenses'].get(sub) == sha(raw)
                        for rec in receipt['archives'].values()), 'same-run notice drift')
            key = 'licenses/'+name
            require(key not in assets or assets[key] == raw, 'cross-ABI license drift')
            assets[key] = raw
    resource_members = {NOTICE_DIR+n: sha(raw) for n,raw in assets.items()}
    for n, raw in assets.items():
        writes[module/'src/main/resources'/NOTICE_DIR/n] = raw
    require(RULES not in rules.read_text(encoding='utf-8') and LIB not in gradle.read_text(encoding='utf-8'), 'duplicate adoption')
    require(all(not p.exists() and not p.is_symlink() and p.resolve() == p for p in writes), 'new source/native/resource collision')
    backup = aar.read_bytes()
    originals = {p:p.read_bytes() for p in (rules, gradle)}
    created = []
    try:
        scratch = work/'hdmv-agp-phase'
        scratch.mkdir()
        proof = runpy.run_path(str(fixed(src, 'migration/libass-state/single-exo-proof.py',
            '55488fccd248290f06bf74e7ec96c6d039160959')))['load'](src, scratch)
        phases = runpy.run_path(str(fixed(src, 'migration/exo-decoder/verify-agp-phases.py',
            'd02fcd3d4fc1da14f274762b41451e642955cb6f')))
        owners = {'androidx/media3/exoplayer/PlaylistTimeline',
                  'androidx/media3/exoplayer/source/ProgressiveMediaSource'}
        command = font['command'](env)
        if '--offline' not in command: command.append('--offline')

        def observe(label):
            stage = scratch/label
            stage.mkdir()
            script, captures, phase, trace = phases['install'](root, stage, proof, owners)
            producer['run_step']('hdmv-agp-'+label, command+['--no-build-cache',
                '--init-script', script, '--init-script', phase,
                ':lib-exoplayer:compileReleaseJavaWithJavac', '--rerun',
                ':lib-exoplayer:syncReleaseLibJars', '--rerun', ':lib-exoplayer:assembleRelease'],
                root, env, work/'logs', deadline, 600)
            observed = json.loads(trace.read_text(encoding='utf-8'))
            require(observed['agp'] == '9.0.1'
                    and observed['javacTask'] == ':lib-exoplayer:compileReleaseJavaWithJavac'
                    and observed['packTask'] == ':lib-exoplayer:syncReleaseLibJars'
                    and observed['recipeTask'] == ':lib-exoplayer:extractReleaseAnnotations'
                    and observed['transformerClass'] == 'com.android.tools.lint.typedefs.TypedefRemover',
                    'HDMV actual AGP phase ownership')
            packed = ops['archive'](aar)
            config = proof['load_capture'](captures, 'lib-exoplayer', root, Path(env['ANDROID_HOME']))
            raw, _ = phases['raw_sibling_archive'](root, aar, config, observed, packed[1][0], label)
            return raw, packed, observed

        old_raw, baseline, old_phase = observe('baseline')
        # Compare the disputed families at the actual compiler and pack stages.
        names = {name for name in before[1][0]
                 if any(name == owner+'.class' or name.startswith(owner+'$') for owner in owners)}
        for name in sorted(names):
            print('HDMV_BASELINE_PHASE_WITNESS', json.dumps({
                'member': name, 'reviewed': before[1][0][name],
                'previous_raw': compiled_before.get(name, []), 'same_stage_raw': old_raw.get(name),
                'same_stage_transformed': old_phase['transformedAll'].get(name),
                'same_stage_packed': baseline[1][0].get(name),
            }, sort_keys=True), flush=True)
        require(prior['shas'] == {n:digest(p) for n,p in aars.items()},
                'HDMV same-stage reviewed baseline AAR byte drift')
        compiled_before = compiler_inventory(module, aar, 'before')
        for p, raw in writes.items():
            p.parent.mkdir(parents=True, exist_ok=True)
            with p.open('xb') as f: f.write(raw)
            created.append(p)
        rules.write_bytes(originals[rules]+RULES.encode())
        gradle.write_bytes(originals[gradle]+('\nandroid.packaging.jniLibs.keepDebugSymbols.add("**/'+LIB+'")\n').encode())
        new_raw, after, new_phase = observe('projected')
        require([p for p in module.rglob('lib-exoplayer-release.aar') if 'outputs' in p.parts] == [aar], 'actual AAR output identity')
        require(old_phase['recipeSha256'] == new_phase['recipeSha256']
                and old_phase['transformerClassSha256'] == new_phase['transformerClassSha256'],
                'HDMV actual recipe/transformer drift')
        require(CLASSES.isdisjoint(old_raw) and set(new_raw) == set(old_raw) | CLASSES,
                'HDMV raw compiler inventory is not the exact 16-class addition')
        phases['all_equal']('hdmv-raw-exact-additions', old_raw,
                           {n:v for n,v in new_raw.items() if n not in CLASSES})
        print('HDMV_ACTUAL_AAR_IDENTITIES', aar_before_sha, digest(aar),
              sha(before[0]), sha(after[0]), flush=True)
        class_delta_receipt(before[1], after[1], module, compiled_before,
                            compiler_inventory(module, aar, 'after'))
        with ZipFile(aar) as z:
            verify_aar_delta(before[1], after[1], native_members, resource_members, old_rules, z.read('proguard.txt'))
        require(other == {n:digest(p) for n,p in aars.items() if n != 'lib-exoplayer'}, 'unrelated AAR drift')
        require(all(p.read_bytes() == raw for p,raw in writes.items()), 'adopted source/native/resource drift')
        jar = work/'hdmv-actual-exoplayer.jar'
        jar.write_bytes(after[0])
        api = producer['output']([Path(env['JAVA_HOME'])/'bin/javap', '-p', '-s', '-classpath', jar,
                                 PACKAGE+'HdmvNavigationSession'], work, env)
        methods = dict(re.findall(r'\bnative\s+[^\n;]+?\s+(\w+)\([^\n]*\)[^\n;]*;\s+descriptor:\s*(\S+)', api))
        require(methods == METHODS, 'compiled Java JNI descriptors')
    except Exception:
        aar.write_bytes(backup)
        for p, raw in originals.items(): p.write_bytes(raw)
        for p in reversed(created): p.unlink()
        require(prior['shas'] == {n:digest(p) for n,p in aars.items()}, 'exact rollback drift')
        raise
    print('PASS_ANDROID_HDMV_REAL_EXOPLAYER_AAR', len(CLASSES), len(native_members),
          'NOT_ROUTED_NOT_DEVICE', flush=True)
    return {'added': CLASSES, 'shas': {n:digest(p) for n,p in aars.items()},
            'expected': {('exoplayer',abi,LIB): native[abi]['receipt']['sha256'] for abi in ABIS}}


if __name__ == '__main__':
    selftest()
