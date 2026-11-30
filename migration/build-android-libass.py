#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Link the reviewed media3ass JNI against only same-run Android producer inputs.

This does not execute Android JNI or approve distribution. The real AAR and
minified-host keep rules are adopted later, after the existing class gates.
"""
import hashlib
import json
from pathlib import Path
import re
import runpy
import shlex
import shutil
import tempfile
from zipfile import ZipFile

JNI = 'migration/libass-position/media3ass.c'
JNI_BLOB = '1abed9d1725001876b78459fd70fa98054eb55fb'
LIBASS_COMMIT = 'a6613d2554daff9e1b5ddf2dbfb3fc31b61b9448'
PATCH_BLOB = '274dd89668537313da66d2fba8ef9449f5a37456'
RUNTIME = '46707ac2725283b7eb78762b9c77db3e4adc84d6'
ABIS = ('arm64-v8a', 'armeabi-v7a')
SOURCE_PINS = {
    JNI: JNI_BLOB,
    'migration/libass-position/LibassNative.java': 'd9f37369021a56acea9534c72550b005b1d7eab8',
    'migration/libass-position/LibassFrame.java': '30a11db43ba12733a635b2f87520717cb930ef46',
    'migration/libass-position/LibassImage.java': '14f38c97175d3afea7bdc473121b46022d6ba08d',
    'migration/libass-session/LibassLibrary.java': '210a7073e8e8064414a5543fd0ee2d2f73a87b19',
    'migration/prepare-cxx-runtime.py': RUNTIME,
}
REQUIRED = {'ass', 'freetype', 'fribidi', 'harfbuzz', 'unibreak', 'fontconfig'}
ARCHIVES = {
    'ass': 'libass', 'freetype': 'freetype2', 'fribidi': 'fribidi',
    'harfbuzz': 'harfbuzz', 'unibreak': 'unibreak', 'fontconfig': 'fontconfig',
    'xml2': 'libxml2', 'iconv': 'libiconv', 'charset': 'libiconv',
    'bz2': 'bzip2', 'lzma': 'xz', 'zstd': 'zstd',
}
SYSTEM = {'c', 'm', 'dl', 'z', 'log', 'android', 'atomic'}
DYNAMIC = {'libc.so', 'libm.so', 'libdl.so', 'libz.so', 'liblog.so',
           'libandroid.so', 'libc++_shared.so'}
EXPORTS = {'JNI_OnLoad', 'JNI_OnUnload'}
MODULE = 'libraries/exoplayer'
PKG = 'androidx.media3.exoplayer.libass.'
PROGUARD_BASE = '857367ffa9e37ac2df6684e7ea40867618eaacc3'
RULES = """
# Fixed media3ass RegisterNatives and JNI constructor descriptors.
-keep class androidx.media3.exoplayer.libass.LibassNative {
    public static native <methods>;
}
-keep class androidx.media3.exoplayer.libass.LibassFrame {
    <init>(int, androidx.media3.exoplayer.libass.LibassImage[]);
}
-keep class androidx.media3.exoplayer.libass.LibassImage {
    <init>(int, int, int, int, int, int, byte[]);
}
"""
METHODS = {
    'nativeCreate': '(Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;)J',
    'nativeRelease': '(J)V',
    'nativeAddFont': '(JLjava/lang/String;[B)V',
    'nativeProcessCodecPrivate': '(J[BII)V',
    'nativeProcessData': '(J[BII)V',
    'nativeProcessChunk': '(J[BIIJJ)V',
    'nativeFlushEvents': '(J)V',
    'nativeSetFrameSize': '(JII)V',
    'nativeSetStorageSize': '(JII)V',
    'nativeSetFontScale': '(JF)V',
    'nativeSetCacheLimits': '(JII)V',
    'nativeRenderFrame': '(JJ)Landroidx/media3/exoplayer/libass/LibassFrame;',
}


def require(ok, why):
    if not ok:
        raise RuntimeError('Android libass: ' + why)


def blob(data):
    return hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()


def fixed(root, name, oid):
    p = root / name
    require(p.is_file() and p.resolve() == p and blob(p.read_bytes()) == oid,
            'fixed source drift ' + name)
    return p


def preflight(src):
    for path, oid in SOURCE_PINS.items():
        fixed(src, path, oid)
    code = (src / JNI).read_text(encoding='utf-8')
    methods = dict(re.findall(r'\{"(native\w+)",\s*"([^"]+)"', code))
    require(methods == METHODS and 'Permission is hereby granted' in code and
            'RegisterNatives' in code and 'android/log.h' in code,
            'fixed native source/registration/license contract')
    require('new LibraryLoader("media3ass")' in
            (src / 'migration/libass-session/LibassLibrary.java').read_text(encoding='utf-8'),
            'fixed Java load identity')
    selftest()
    print('PASS_ANDROID_LIBASS_FIXED_JNI_SOURCE_PREFLIGHT', len(METHODS), flush=True)


def link_inputs(prefix, cflags, libs):
    # Resolve every package-provided archive to a real absolute path. Never
    # search the host library path or accept arbitrary flags from a .pc file.
    includes = set()
    for token in shlex.split(cflags):
        if token=='-pthread':
            continue  # permitted only for the fixed target, never host linking
        require(token.startswith('-I') and len(token)>2,
                'unsupported pkg-config C flag '+token)
        path=Path(token[2:]).resolve()
        require(path.is_dir() and path.is_relative_to(prefix/'include'),
                'non-producer include '+token)
        includes.add(path)
    require(prefix/'include' in includes, 'libass header directory absent')
    names=[]
    system=[]
    for token in shlex.split(libs):
        if token.startswith('-L') and len(token)>2:
            require(Path(token[2:]).resolve()==prefix/'lib', 'non-producer library directory '+token)
        elif token.startswith('-l') and token[2:] in ARCHIVES:
            if token[2:] not in names:
                names.append(token[2:])
        elif token.startswith('-l') and token[2:] in SYSTEM:
            if token not in system:
                system.append(token)
        elif token=='-pthread':
            if token not in system:
                system.append(token)
        else:
            raise RuntimeError('Android libass: unreviewed pkg-config link flag '+token)
    require(REQUIRED<=set(names), 'incomplete libass/font/shaping static closure')
    archives={}
    for name in names:
        p=prefix/'lib'/('lib'+name+'.a')
        require(p.is_file() and p.resolve()==p and p.stat().st_size>8,
                'missing/non-owned static archive '+name)
        archives[name]=p
    return sorted(includes),archives,system


def selftest():
    with tempfile.TemporaryDirectory(prefix='libass-link-selftest-') as tmp:
        p=Path(tmp).resolve()
        (p/'lib').mkdir()
        (p/'include').mkdir()
        (p/'usr').symlink_to('.',target_is_directory=True)
        (p/'local').symlink_to('.',target_is_directory=True)
        for name in REQUIRED:
            (p/'lib'/('lib'+name+'.a')).write_bytes(b'fixture-not-elf')
        flags='-I'+str(p/'usr/local/include')
        libs='-L'+str(p/'usr/local/lib')+' '+' '.join('-l'+n for n in sorted(REQUIRED))+' -lm'
        includes,archives,system=link_inputs(p,flags,libs)
        require(includes==[p/'include'] and set(archives)==REQUIRED and system==['-lm'],
                'owned prefix flag selftest')
        negatives=[('-I/usr/include',libs),(flags,libs+' -L/usr/lib'),
                   (flags,libs+' -lunknown'),(flags,libs+' -Wl,-rpath,/tmp'),
                   (flags,libs.replace('-lass','')),(flags,libs+' -lxml2')]
        for a,b in negatives:
            try:
                link_inputs(p,a,b)
            except RuntimeError:
                continue
            raise RuntimeError('Android libass: accepted invalid static input fixture')
        print('PASS_ANDROID_LIBASS_LINK_INPUT_SELFTEST',1,len(negatives),flush=True)


def export_matches(name, exports):
    # ELF versioned imports name@VERSION bind that version, including the
    # provider's default name@@VERSION spelling. An unversioned import may
    # bind only an unversioned/default definition, never a nondefault version.
    if '@' in name:
        base, version = name.split('@', 1)
        require(base and version and '@' not in version, 'invalid versioned import '+name)
        return {n for n in (base+'@'+version, base+'@@'+version) if n in exports}
    return {n for n in exports if n == name or n.startswith(name+'@@')}


def system_imports(imports, providers):
    resolved, weak, missing = {}, {}, {}
    for name, signature in sorted(imports.items()):
        matches = {lib: sorted(found) for lib, exports in providers.items()
                   if (found := export_matches(name, exports))}
        if matches:
            resolved[name] = matches
        elif signature[1] == 'WEAK' and name == 'memfd_create':
            # Preserve only the existing Android optional API reference;
            # never convert a strong undefined symbol into an allowed one.
            weak[name] = signature
        else:
            missing[name] = signature
    return resolved, weak, missing


def import_selftest():
    fn = ('FUNC', 'GLOBAL', 'DEFAULT')
    weak = ('NOTYPE', 'WEAK', 'DEFAULT')
    exports = {'f@@LIBC':fn, 'g@OLD':fn, 'plain':fn}
    require(export_matches('f@LIBC',exports)=={'f@@LIBC'}
            and export_matches('f',exports)=={'f@@LIBC'}
            and export_matches('g@OLD',exports)=={'g@OLD'}
            and export_matches('plain',exports)=={'plain'}, 'ELF version positive control')
    require(not export_matches('f@OTHER',exports) and not export_matches('g',exports)
            and not export_matches('plain@LIBC',exports), 'ELF version negative control')
    resolved, optional, missing = system_imports(
        {'f@LIBC':fn,'memfd_create':weak}, {'libc.so':exports})
    require(set(resolved)=={'f@LIBC'} and set(optional)=={'memfd_create'} and not missing,
            'optional weak API control')
    for name, signature in (('f@OTHER',fn),('memfd_create',fn),('unexpected_weak',weak)):
        _, _, missing = system_imports({name:signature},{'libc.so':exports})
        require(missing=={name:signature},'undefined import negative control '+name)
    print('PASS_ANDROID_LIBASS_VERSION_PROVIDER_SELFTEST',5,6,flush=True)


def build(src,work,states,native,notices,env,deadline,producer,readelf):
    preflight(src)
    import_selftest()
    require(set(states)==set(ABIS), 'same-run producer ABI closure')
    plan=producer['read_plan'](src)
    deps={row['name']:row for row in plan['dependencies']}
    require(deps['libass']['commit']==LIBASS_COMMIT, 'fixed libass producer version')
    runtime=runpy.run_path(str(fixed(src,'migration/prepare-cxx-runtime.py',RUNTIME)))
    sdk=Path(env['ANDROID_HOME']).resolve()
    ndk=sdk/'ndk/30.0.16248370'
    require(re.search(r'(?m)^Pkg\.Revision\s*=\s*30\.0\.16248370\s*$',
                      (ndk/'source.properties').read_text()), 'fixed Android toolchain drift')
    tc=ndk/'toolchains/llvm/prebuilt/linux-x86_64'
    require(readelf==tc/'bin/llvm-readelf','readelf identity drift')
    out=work/'android-libass'
    out.mkdir()
    version=out/'exports.map'
    version.write_text('{ global: JNI_OnLoad; JNI_OnUnload; local: *; };\n',encoding='ascii')
    result={}
    failures=[]
    import traceback
    for abi in ABIS:
        try:
            scripts,arch,prefix=states[abi]
            require(prefix==scripts/'prefix'/arch and prefix.resolve()==prefix and
                    prefix.is_relative_to(work), 'producer prefix ownership')
            fixed(scripts,'patches/libass-font-size-em.patch',PATCH_BLOB)
            require(producer['git'](scripts/'deps/libass',env,'rev-parse','HEAD')==LIBASS_COMMIT,
                    'actual libass source identity drift')
            pcenv=dict(env,PKG_CONFIG_SYSROOT_DIR=str(prefix),
                       PKG_CONFIG_LIBDIR=str(prefix/'lib/pkgconfig'),PKG_CONFIG_PATH='',
                       PKG_CONFIG_SYSTEM_LIBRARY_PATH='',PKG_CONFIG_SYSTEM_INCLUDE_PATH='')
            pc=shutil.which('pkg-config',path=env['PATH'])
            require(pc is not None,'pkg-config missing')
            output=producer['output']
            cflags=output([pc,'--static','--cflags','libass'],prefix,pcenv)
            libs=output([pc,'--static','--libs','libass'],prefix,pcenv)
            includes,archives,system=link_inputs(prefix,cflags,libs)
            records={}
            for name,p in archives.items():
                label=ARCHIVES[name]
                lic={}
                for row in deps[label]['licenses']:
                    path=fixed(notices/label,row['path'],row['blob'])
                    lic[row['path']]=producer['digest'](path)
                records[name]={'archive_sha256':producer['digest'](p),'bytes':p.stat().st_size,
                               'producer':label,'licenses':lic}
            print('ANDROID_LIBASS_STATIC_LINK_INPUTS',abi,json.dumps(records,sort_keys=True),flush=True)
            directory=out/abi
            directory.mkdir()
            target={'arm64-v8a':'aarch64-linux-android24',
                    'armeabi-v7a':'armv7a-linux-androideabi24'}[abi]
            cc=tc/'bin'/(target+'-clang')
            cxx=tc/'bin'/(target+'-clang++')
            require(cc.is_file() and cxx.is_file(),'target compiler absent')
            obj=directory/'media3ass.o'
            so=directory/'libmedia3ass.so'
            step=producer['run_step']
            step('android-libass-compile-'+abi,
                 [cc,'-std=gnu11','-O2','-fPIC','-fvisibility=hidden',
                  *('-I'+str(p) for p in includes),
                  *(['-pthread'] if '-pthread' in shlex.split(cflags) else []),
                  '-c',src/JNI,'-o',obj],
                 directory,env,work/'logs',deadline,120)
            # Same real archives, object, SONAME and strict linker flags as
            # the prior failing build. The only production change is the C
            # link driver: do not add its C++ counterpart's unused runtime.
            link = ['-shared','-Wl,-soname,libmedia3ass.so','-Wl,-z,max-page-size=16384',
                    '-Wl,-z,defs','-Wl,--exclude-libs,ALL','-Wl,--version-script='+str(version),
                    obj,'-Wl,--start-group',*archives.values(),'-Wl,--end-group',
                    *system,'-llog','-lm','-ldl']
            baseline_dir=directory/'cxx-driver-baseline'
            baseline_dir.mkdir()
            baseline=baseline_dir/'libmedia3ass.so'
            step('android-libass-cxx-driver-control-'+abi,
                 [cxx,*link,'-o',baseline],directory,env,work/'logs',deadline,180)
            old_needed=producer['verify_elf'](baseline,abi,env,readelf)
            require(old_needed<=DYNAMIC and {'liblog.so','libc.so','libc++_shared.so'}<=old_needed,
                    'prior C++ driver NEEDED control drift '+str(sorted(old_needed)))
            def dynsym(path):
                return runtime['symbols'](output([readelf,'--dyn-syms','-W',path],directory,env))
            old_definitions,old_imports=dynsym(baseline)
            require(set(old_definitions)==EXPORTS and all(v[:3]==('FUNC','GLOBAL','DEFAULT')
                    for v in old_definitions.values()),'unexpected prior JNI dynamic exports')
            triple,_,size,sha=runtime['REFERENCE'][abi]
            original=tc/'sysroot/usr/lib'/triple/'libc++_shared.so'
            selected=native/abi/'libc++_shared.so'
            require(runtime['identity'](original)==(size,sha),'C++ reference drift')
            orig=dynsym(original)[0]
            chosen=dynsym(selected)[0]
            require(bool(orig) and chosen==orig,'selected runtime complete export ABI drift')
            cpp={n:sorted(matches) for n in old_imports if (matches:=export_matches(n,orig))}
            print('ANDROID_LIBASS_CXX_DRIVER_CONTROL',abi,json.dumps({
                'imports':len(old_imports),'original_exports':len(orig),'selected_exports':len(chosen),
                'version_aware_cpp_imports':cpp,'old_needed':sorted(old_needed),
                'original_sha256':producer['digest'](original),
                'selected_sha256':producer['digest'](selected)},sort_keys=True),flush=True)
            # The old exact check failed on an empty set; prove emptiness
            # with correct ELF version semantics and a strict real relink.
            # If real C++ imports emerge, do not use this C-only lane.
            require(old_imports and not cpp,'actual C++ runtime imports require a different reviewed link')
            step('android-libass-c-driver-link-'+abi,
                 [cc,*link,'-o',so],directory,env,work/'logs',deadline,180)
            needed=producer['verify_elf'](so,abi,env,readelf)
            definitions,imports=dynsym(so)
            print('ANDROID_LIBASS_C_DRIVER_DELTA',abi,json.dumps({
                'old_needed':sorted(old_needed),'new_needed':sorted(needed),
                'added_imports':sorted(set(imports)-set(old_imports)),
                'removed_imports':sorted(set(old_imports)-set(imports)),
                'changed_imports':sorted(n for n in set(old_imports)&set(imports)
                                         if old_imports[n]!=imports[n]),
                'same_jni_exports':definitions==old_definitions},sort_keys=True),flush=True)
            require(needed==old_needed-{'libc++_shared.so'} and definitions==old_definitions
                    and imports==old_imports,'C link changed more than redundant C++ DT_NEEDED')
            # All actual remaining imports must resolve in the actual
            # fixed API24 NDK stubs with correct symbol versions. Report
            # the one unchanged weak optional API separately, not as a
            # strong provider or device-runtime approval.
            libdir=tc/'sysroot/usr/lib'/triple/'24'
            providers={}
            provider_hashes={}
            for lib in sorted(needed):
                path=libdir/lib
                require(path.is_file() and path.resolve().is_relative_to(tc/'sysroot/usr/lib'/triple),
                        'fixed API24 provider absent '+lib)
                providers[lib]=dynsym(path)[0]
                require(bool(providers[lib]),'empty API24 provider exports '+lib)
                provider_hashes[lib]=producer['digest'](path)
            resolved,weak,missing=system_imports(imports,providers)
            versions=output([readelf,'--version-info','-W',so],directory,env)
            require(len(versions)<=64*1024 and 'libc++_shared.so' not in versions,
                    'C++ symbol version requirement survived C link')
            print('ANDROID_LIBASS_ACTUAL_IMPORT_PROVIDERS',abi,json.dumps({
                'api':24,'resolved':resolved,'optional_weak_absent':weak,
                'unresolved':missing,'provider_sha256':provider_hashes,
                'elf_version_info':versions},sort_keys=True),flush=True)
            require(not missing and len(resolved)+len(weak)==len(imports),
                    'unresolved Android libass API24 system imports '+str(sorted(missing)))
            print('PASS_ANDROID_LIBASS_CXX_DRIVER_REDUNDANT_DEPENDENCY_REMOVED',abi,
                  len(imports),len(resolved),len(weak),'NO_DEVICE',flush=True)
            require(all(producer['digest'](p)==records[n]['archive_sha256'] for n,p in archives.items()),
                    'static input bytes changed during link')
            sha=producer['digest'](so)
            result[abi]={'path':so,'sha256':sha,'bytes':so.stat().st_size}
            print('PASS_ANDROID_LIBASS_NATIVE_LINK',abi,so.stat().st_size,sha,
                  'JNI_EXPORTS_2_NO_DEVICE',flush=True)
        except Exception:
            failures.append(abi)
            traceback.print_exc()
            print('ANDROID_LIBASS_NATIVE_LINK_FAILED',abi,flush=True)
    require(not failures and set(result)==set(ABIS),
            'dual ABI native producer incomplete '+','.join(failures))
    print('PASS_ANDROID_LIBASS_DUAL_ABI_NATIVE_NO_DEVICE_NO_AAR',flush=True)
    return result


def adopt(src,root,work,aars,env,deadline,producer,position,prior,native):
    require(set(native)==set(ABIS), 'dual ABI native producer not established')
    sha=position['sha']
    require(prior['shas']=={n:sha(p) for n,p in aars.items()},'reviewed same-run AAR drift')
    font=position['font_helper'](src)
    ops=font['helper'](src,font['OPS'],font['OPS_BLOB'])
    aar=aars['lib-exoplayer']
    before=ops['archive'](aar)
    others={n:sha(p) for n,p in aars.items() if n!='lib-exoplayer'}
    rules=fixed(root,MODULE+'/proguard-rules.txt',PROGUARD_BASE)
    convention=fixed(root,'build-logic/src/main/kotlin/media3.android-library.gradle.kts',
                     '2e4759eb6a109e676a9a0cc65113b2e56038d359')
    require('consumerProguardFiles(it)' in convention.read_text(encoding='utf-8'),
            'actual consumer keep-rule wiring absent')
    with ZipFile(aar) as z:
        require('proguard.txt' in z.namelist() and not any(n.startswith('jni/') for n in z.namelist()),
                'prior AAR native/keep-rule shape')
        old_rules=z.read('proguard.txt')
    jni=root/MODULE/'src/main/jniLibs'
    require(not jni.exists(),'native Exoplayer source directory collision')
    with rules.open('a',encoding='utf-8') as f:
        f.write(RULES)
    gradle=root/MODULE/'build.gradle.kts'
    model=gradle.read_text(encoding='utf-8')
    require('android.packaging.jniLibs.keepDebugSymbols.add("**/libmedia3ass.so")' not in model,
            'duplicate libass native keepDebugSymbols wiring')
    with gradle.open('a',encoding='utf-8') as f:
        f.write('\nandroid.packaging.jniLibs.keepDebugSymbols.add("**/libmedia3ass.so")\n')
    for abi,row in native.items():
        p=row['path']
        require(p.is_file() and p.resolve()==p and p.is_relative_to(work/'android-libass')
                and sha(p)==row['sha256'] and p.stat().st_size==row['bytes'],
                'same-run native output drift '+abi)
        target=jni/abi/'libmedia3ass.so'
        target.parent.mkdir(parents=True)
        shutil.copyfile(p,target)
        require(sha(target)==row['sha256'],'native input copy drift '+abi)
    command=font['command'](env)
    if '--offline' not in command:
        command.append('--offline')
    producer['run_step']('android-libass-real-exoplayer-aar',
                         command+[':lib-exoplayer:assembleRelease'],
                         root,env,work/'logs',deadline,600)
    outputs=[p for p in (root/MODULE).rglob('lib-exoplayer-release.aar') if 'outputs' in p.parts]
    require(outputs==[aar],'real Android libass AAR output identity')
    after=ops['archive'](aar)
    new_payload=dict(after[1][2])
    allowed_dirs={'jni/',*('jni/'+abi+'/' for abi in ABIS)}
    wanted={'jni/'+abi+'/libmedia3ass.so':row['sha256'] for abi,row in native.items()}
    def nonempty_lines(raw):
        return [line.strip() for line in raw.splitlines() if line.strip()]
    with ZipFile(aar) as z:
        for name,digest in wanted.items():
            require(new_payload.pop(name,None)==digest and z.getinfo(name).file_size==
                    native[name.split('/')[1]]['bytes'],'actual AAR native identity '+name)
        for name in allowed_dirs&set(new_payload):
            require(z.getinfo(name).is_dir() and z.getinfo(name).file_size==0,
                    'nonempty JNI directory member '+name)
            del new_payload[name]
        require(nonempty_lines(z.read('proguard.txt'))==
                nonempty_lines(old_rules)+nonempty_lines(RULES.encode()),
                'actual AAR consumer keep-rule delta')
    new_payload['proguard.txt']=before[1][2]['proguard.txt']
    ops['delta'](before[1],(after[1][0],after[1][1],new_payload),set(),set())
    require(others=={n:sha(p) for n,p in aars.items() if n!='lib-exoplayer'},
            'unrelated AAR drift')
    jar=work/'android-libass-actual-exoplayer.jar'
    jar.write_bytes(after[0])
    producer['run_step']('android-libass-actual-java-jni-abi',
        [Path(env['JAVA_HOME'])/'bin/javap','-classpath',jar,'-s','-p',
         *(PKG+n for n in ('LibassNative','LibassFrame','LibassImage'))],
        work,env,work/'logs',deadline,60)
    log=(work/'logs/android-libass-actual-java-jni-abi.log').read_text(encoding='utf-8')
    methods=dict(re.findall(r'\bnative\s+[^\n;]+?\s+(native\w+)\([^\n]*\);\s+descriptor:\s*(\S+)',log))
    require(methods==METHODS and
            'descriptor: (I[Landroidx/media3/exoplayer/libass/LibassImage;)V' in log and
            'descriptor: (IIIIII[B)V' in log,'actual Java JNI descriptors drift')
    print('PASS_ANDROID_LIBASS_REAL_AAR_NATIVE_AND_R8_RULES',len(wanted),len(METHODS),
          'NO_ANDROID_LOAD_OR_DEVICE',flush=True)
    return {'shas':{n:sha(p) for n,p in aars.items()},
            'expected':{('exoplayer',abi,'libmedia3ass.so'):row['sha256'] for abi,row in native.items()}}
