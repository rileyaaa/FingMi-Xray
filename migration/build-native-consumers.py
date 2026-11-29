#!/usr/bin/env python3
"""Build pinned Media3 JNI and MPV AARs from this run's native producer.
Never use published APK bytes or a previous run's native outputs.
"""
import concurrent.futures
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
import time
from io import BytesIO
from zipfile import ZipFile

SOURCE_BLOB = '81a7f4e07dfae4d373e865c1dcf7d20d51d76385'
OLD_SOURCE_BLOB = '60ab9031f281f04d805323e8f396603d3b02e3bb'
MODULES = ('common', 'database', 'datasource', 'datasource_okhttp', 'ui_danmaku',
           'container', 'decoder', 'extractor', 'exoplayer', 'decoder_ffmpeg', 'mpvplayer')
ABIS = ('arm64-v8a', 'armeabi-v7a')
NATIVE = {'decoder_ffmpeg': ('libffmpeg.so', 'libffmpegJNI.so'),
          'mpvplayer': ('libmpv.so', 'libplayer.so', 'libc++_shared.so')}


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise RuntimeError('consumer exact port anchor drift: ' + old[:100])
    return text.replace(old, new, 1)


def selected_source(src, root, media, deadline):
    require, blob = media['require'], media['git_blob']
    plan_data = (src / 'migration/native-media-source.json').read_bytes()
    old_data = (src / 'migration/media-java-source.json').read_bytes()
    require(blob(plan_data) == SOURCE_BLOB and blob(old_data) == OLD_SOURCE_BLOB,
            'native Media3 manifest drift')
    plan, old = json.loads(plan_data), json.loads(old_data)
    rows = plan['files']
    require(plan['repository'] == 'FongMi/media' and
            plan['commit'] == media['REF'] and plan['tree'] == old['tree'] and
            plan['patches'] == old['patches'] and plan['test_blob'] == old['test_blob'] and
            tuple(m['dir'] for m in plan['modules']) == MODULES and
            len(rows) == plan['source_count'] == 1278 and
            len({r['path'] for r in rows}) == len(rows) and
            sum(r['bytes'] for r in rows) == plan['source_bytes'] == 12468745,
            'native Media3 source graph drift')
    by_path = {r['path']: r for r in rows}
    require(all(by_path.get(r['path']) == r for r in old['files']), 'old source closure drift')
    old_paths = {r['path'] for r in old['files']}
    for row in rows:
        path = row['path']
        require(row['mode'] in ('100644', '100755') and
                0 <= row['bytes'] < 2 * 1024 * 1024 and
                re.fullmatch(r'[0-9a-f]{40}', row['blob']) and
                not any(p in ('', '.', '..', '.git') for p in path.split('/')) and
                '\\' not in path, 'invalid native source entry')
        if path not in old_paths:
            require(any(path.startswith('libraries/' + m + '/src/main/') or
                        path in ('libraries/' + m + '/build.gradle.kts',
                                 'libraries/' + m + '/proguard-rules.txt',
                                 'libraries/' + m + '/README.md')
                        for m in MODULES[5:]) and
                    not re.search(r'/src/main/(?:jniLibs|renderer-sdk|ffmpeg)/', path) and
                    not path.endswith(('.so', '.a', '.jar', '.aar', '.apk', '.dll', 'build_ffmpeg.sh')),
                    'unexpected native binary/source scope: ' + path)
    root.mkdir()
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        for i in range(0, len(rows), 8):
            require(time.monotonic() < deadline, 'Media3 source acquisition deadline')
            list(pool.map(lambda row: media['retrieve'](root, row), rows[i:i+8]))
    require({p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()} == set(by_path)
            and blob((root / 'LICENSE').read_bytes()) == plan['license_blob'],
            'native Media3 materialization/license drift')
    print('PASS_NATIVE_MEDIA_SELECTED_SOURCE', len(rows), plan['source_bytes'], flush=True)
    media['configure'](root, plan, src / 'migration/DanmakuTimelineSnapshotTest.java')
    return plan, old


def port_mpv_java(root, media):
    # The fixed July Media3 Java API predates the author's September native
    # long-result and ISO-stream callbacks. Port the real upstream Kotlin
    # contract (mpv-android@1bf892e... MPVLib.kt blob 58656ed...) to the
    # existing Java class, preserving its observer API and library loader.
    require, blob = media['require'], media['git_blob']
    path = root / 'libraries/mpvplayer/src/main/java/is/xyz/mpv/MPVLib.java'
    text = path.read_text()
    require(blob(text.encode()) == '36da8033843061ffbcbf560ed77566ffdca4dd98',
            'MPV Java bridge base drift')
    text = replace_once(text, 'import java.util.concurrent.CopyOnWriteArrayList;',
        'import java.nio.ByteBuffer;\nimport java.util.concurrent.ConcurrentHashMap;\n'
        'import java.util.concurrent.CopyOnWriteArrayList;\nimport java.util.function.Supplier;')
    text = replace_once(text, '  public static native void create(Context appctx);', '''
  public interface Stream {
    int read(ByteBuffer buffer);
    long seek(long position);
    long size();
    void cancel();
    void close();
  }

  private static final ConcurrentHashMap<String, Supplier<Stream>> STREAMS =
      new ConcurrentHashMap<>();

  public static void registerStream(String uri, Supplier<Stream> factory) {
    STREAMS.put(uri, factory);
  }

  public static void unregisterStream(String uri) {
    STREAMS.remove(uri);
  }

  @Nullable
  public static Stream openStream(String uri) {
    Supplier<Stream> factory = STREAMS.get(uri);
    return factory == null ? null : factory.get();
  }

  public static native void create(Context appctx);''')
    text = replace_once(text, '  public static native int enqueueCommand(long requestId, String[] cmd);',
        '  public static native int enqueueCommand(long requestId, String[] cmd);\n\n'
        '  public static native int enqueueCommandLongResult(long requestId, String resultKey, String[] cmd);')
    text = replace_once(text, '''  public static void eventCommandReply(long requestId, int error) {
    for (EventObserver observer : OBSERVERS) {
      observer.eventCommandReply(requestId, error);
    }
  }''', '''  public static void eventCommandReply(long requestId, int error) {
    eventCommandReply(requestId, error, 0);
  }

  public static void eventCommandReply(long requestId, int error, long result) {
    for (EventObserver observer : OBSERVERS) {
      observer.eventCommandReply(requestId, error, result);
    }
  }''')
    text = replace_once(text, '    default void eventCommandReply(long requestId, int error) {}',
        '    default void eventCommandReply(long requestId, int error) {}\n\n'
        '    default void eventCommandReply(long requestId, int error, long result) {\n'
        '      eventCommandReply(requestId, error);\n    }')
    path.write_text(text)
    print('MPV_JAVA_NATIVE_CONTRACT_PORT', '36da8033843061ffbcbf560ed77566ffdca4dd98',
          blob(path.read_bytes()), 'reference=58656ed251ddec0d07ac416149428cbb22524fc8',
          flush=True)


def port_ffmpeg_cmake(src, root, media):
    blob, require = media['git_blob'], media['require']
    plan_path = src / 'migration/ffmpeg-consumer-port.json'
    require(blob(plan_path.read_bytes()) == 'f49f6e2a091ff571380ef09ff2e21212a82b7e4b',
            'unified consumer port plan drift')
    port = json.loads(plan_path.read_bytes())
    path = root / port['path']
    media['patch_exact'](path, port)
    text = path.read_text()
    text = replace_once(text, 'set(ffmpeg_include "${decoder_ffmpeg_main}/ffmpeg/include")',
                        'set(ffmpeg_include "${decoder_ffmpeg_main}/ffmpeg/${ANDROID_ABI}/include")')
    text = replace_once(text, 'set(libplacebo_archive "${renderer_sdk}/lib/libplacebo.a")',
        'set(libplacebo_archive "${renderer_sdk}/lib/libplacebo.a")\n'
        'set(shaderc_archive "${renderer_sdk}/lib/libshaderc.a")')
    text = replace_once(text, 'find_library(android_log_lib log)', '''
if(NOT EXISTS "${shaderc_archive}")
    message(FATAL_ERROR "Missing same-run shaderc archive for ${ANDROID_ABI}")
endif()
add_library(shaderc STATIC IMPORTED)
set_target_properties(shaderc PROPERTIES IMPORTED_LOCATION "${shaderc_archive}")
find_library(android_log_lib log)'''.lstrip())
    text = replace_once(text, '                      PRIVATE libplacebo\n',
        '                      PRIVATE libplacebo\n                      PRIVATE shaderc\n'
        '                      PRIVATE vulkan\n                      PRIVATE mediandk\n')
    text = replace_once(text, '                    PRIVATE "-Wl,--exclude-libs,libplacebo.a"\n',
        '                    PRIVATE "-Wl,--exclude-libs,libplacebo.a"\n'
        '                    PRIVATE "-Wl,--exclude-libs,libshaderc.a"\n'
        '                    PRIVATE "-Wl,-z,max-page-size=16384"\n'
        '                    PRIVATE "-Wl,--no-undefined"\n')
    path.write_text(text)
    print('FFMPEG_RENDERER_CONSUMER_PORT', port['result'], blob(path.read_bytes()), flush=True)



def tree_digests(root, digest):
    if not root.is_dir():
        raise RuntimeError('same-run header/source tree missing')
    return {p.relative_to(root).as_posix(): digest(p) for p in root.rglob('*') if p.is_file()}


def build_early_ffmpeg_jni(src, work, states, notices, readelf, env, deadline):
    """True JNI build from the 13 reviewed native source files, before MPV.
    No substitute motion SDK or AAR. Outputs live only in this runner scratch.
    """
    media = runpy.run_path(str(src / 'migration/build-media-java.py'))
    producer = runpy.run_path(str(src / 'migration/build-native-producer.py'))
    require, blob, digest = producer['require'], producer['blob'], producer['digest']
    manifest = (src / 'migration/native-media-source.json').read_bytes()
    require(blob(manifest) == SOURCE_BLOB, 'FFmpeg JNI source manifest drift')
    plan = json.loads(manifest)
    require(plan['repository'] == 'FongMi/media' and plan['commit'] == media['REF'],
            'FFmpeg JNI source provenance drift')
    root = work / 'early-ffmpeg-jni'
    root.mkdir()
    main = 'libraries/decoder_ffmpeg/src/main/'
    rows = [r for r in plan['files'] if r['path'].startswith(main + 'jni/')]
    require(len(rows) == 13 and len({r['path'] for r in rows}) == 13 and
            all(re.fullmatch(r'libraries/decoder_ffmpeg/src/main/jni/[A-Za-z0-9_.-]+', r['path'])
                and r['mode'] == '100644' and 0 < r['bytes'] < 2 * 1024 * 1024 for r in rows),
            'FFmpeg JNI exact source scope drift')
    license_row = next(r for r in plan['files'] if r['path'] == 'LICENSE')
    require(license_row['blob'] == plan['license_blob'], 'FFmpeg JNI license source drift')
    try:
        for row in [license_row, *rows]:
            require(time.monotonic() < deadline, 'FFmpeg JNI source acquisition deadline')
            media['retrieve'](root, row)
        producer['copy_licenses'](root, {'licenses': [{'path': 'LICENSE', 'blob': plan['license_blob']}]},
                                  notices, 'media3-native-jni')
        port_ffmpeg_cmake(src, root, media)
    except Exception:
        import traceback
        traceback.print_exc()
        print('FFMPEG_JNI_SOURCE_EXIT', 1, flush=True)
        return None
    print('FFMPEG_JNI_SOURCE_EXIT', 0, flush=True)
    ff = root / main
    ndk = Path(env['ANDROID_HOME']) / 'ndk/30.0.16248370'
    cmake = Path(env['ANDROID_HOME']) / 'cmake/3.31.5/bin/cmake'
    require(cmake.is_file() and (ndk / 'build/cmake/android.toolchain.cmake').is_file(),
            'fixed consumer toolchain absent')
    step, verify = producer['run_step'], producer['verify_elf']
    failures = []
    for abi in ABIS:
        try:
            _, _, prefix = states[abi]
            includes = ff / 'ffmpeg' / abi / 'include'
            includes.mkdir(parents=True)
            for name in ('libavcodec', 'libavdevice', 'libavfilter', 'libavformat',
                         'libavutil', 'libswresample', 'libswscale'):
                shutil.copytree(prefix / 'include' / name, includes / name)
            sdk = ff / 'renderer-sdk' / abi
            (sdk / 'lib').mkdir(parents=True)
            (sdk / 'include').mkdir()
            shutil.copytree(prefix / 'include/libplacebo', sdk / 'include/libplacebo')
            for name in ('libplacebo.a', 'libshaderc.a'):
                shutil.copyfile(prefix / 'lib' / name, sdk / 'lib' / name)
            directory = ff / 'jniLibs' / abi
            directory.mkdir(parents=True)
            shutil.copyfile(prefix / 'lib/libffmpeg.so', directory / 'libffmpeg.so')
            build = work / ('ffmpeg-jni-' + abi)
            step(abi + '-ffmpeg-jni-configure',
                 [cmake, '-S', ff / 'jni', '-B', build, '-G', 'Ninja',
                  '-DCMAKE_TOOLCHAIN_FILE=' + str(ndk / 'build/cmake/android.toolchain.cmake'),
                  '-DANDROID_ABI=' + abi, '-DANDROID_PLATFORM=android-24',
                  '-DANDROID_STL=c++_shared', '-DCMAKE_BUILD_TYPE=Release'],
                 root, env, work / 'logs', deadline, 180)
            step(abi + '-ffmpeg-jni-build', [cmake, '--build', build, '--parallel', env['cores']],
                 root, env, work / 'logs', deadline, 420)
            built = list(build.rglob('libffmpegJNI.so'))
            require(len(built) == 1, 'missing/ambiguous actual CMake JNI output')
            verify(built[0], abi, env, readelf, True)
            shutil.copyfile(built[0], directory / 'libffmpegJNI.so')
            print('PASS_FFMPEG_NATIVE_JNI', abi, built[0].stat().st_size, digest(built[0]), flush=True)
        except Exception:
            import traceback
            traceback.print_exc()
            failures.append(abi)
            print('FFMPEG_NATIVE_JNI_EXIT', abi, 1, flush=True)
        else:
            print('FFMPEG_NATIVE_JNI_EXIT', abi, 0, flush=True)
    if failures:
        print('FFMPEG_NATIVE_JNI_INCOMPLETE', ','.join(failures), flush=True)
        return None
    print('PASS_DUAL_ABI_FFMPEG_JNI_NO_MPV_AAR_NO_APK', flush=True)
    return root


def prepare_native(src, root, states, native, renderer, notices, env, work, deadline, media, producer, early_jni):
    require, blob = media['require'], media['git_blob']
    digest, verify = producer['digest'], producer['verify_elf']
    readelf = Path(env['ANDROID_HOME']) / 'ndk/30.0.16248370/toolchains/llvm/prebuilt/linux-x86_64/bin/llvm-readelf'
    ff = root / 'libraries/decoder_ffmpeg'
    mpv = root / 'libraries/mpvplayer'
    port_ffmpeg_cmake(src, root, media)
    port_mpv_java(root, media)
    ndk = Path(env['ANDROID_HOME']) / 'ndk/30.0.16248370'
    cmake = Path(env['ANDROID_HOME']) / 'cmake/3.31.5/bin/cmake'
    require(cmake.is_file() and (ndk / 'build/cmake/android.toolchain.cmake').is_file(),
            'fixed consumer toolchain absent')
    prop = {'schema.version': '3', 'manifest.kind': 'same-run-native-consumer',
            'android.ndk.version': '30.0.16248370', 'android.api': '24',
            'ffmpeg.projected.tree': '7ea728c5d575ad2aad9524cb67a5fa025233c5ff',
            'ffmpeg.av3a': 'false', 'mpv-android.commit': '1bf892e3271e73d8649f2d209027f1fb17515d15',
            'media.commit': media['REF'], 'renderer-sdk.manifest.sha256': digest(renderer / 'files.sha256'),
            'native.producer.manifest.blob': producer['DEPENDENCIES_BLOB']}
    expected = {}
    early = early_jni / 'libraries/decoder_ffmpeg/src/main'
    require(tree_digests(early / 'jni', digest) == tree_digests(ff / 'src/main/jni', digest),
            'same-run JNI source identity drift before AAR')
    for abi in ABIS:
        _, _, prefix = states[abi]
        # Use precisely the earlier compiled sources/headers and native bytes.
        # The complete author motion/renderer export must match the two
        # libraries and all libplacebo headers used by the early JNI build.
        includes = ff / 'src/main/ffmpeg' / abi / 'include'
        includes.parent.mkdir(parents=True)
        early_includes = early / 'ffmpeg' / abi / 'include'
        for path in early_includes.iterdir():
            require(tree_digests(path, digest) == tree_digests(prefix / 'include' / path.name, digest),
                    'FFmpeg header drift between JNI and complete producer')
        shutil.copytree(early_includes, includes)
        sdk = ff / 'src/main/renderer-sdk' / abi
        sdk.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(renderer / abi, sdk)
        early_sdk = early / 'renderer-sdk' / abi
        require(tree_digests(early_sdk / 'include/libplacebo', digest) ==
                tree_digests(sdk / 'include/libplacebo', digest) and
                all(digest(early_sdk / 'lib' / name) == digest(sdk / 'lib' / name)
                    for name in ('libplacebo.a', 'libshaderc.a')),
                'complete renderer differs from earlier JNI inputs')
        early_native = early / 'jniLibs' / abi
        require(digest(early_native / 'libffmpeg.so') == digest(native / abi / 'libffmpeg.so'),
                'unified FFmpeg core identity drift')
        for module, libs in NATIVE.items():
            directory = (ff if module == 'decoder_ffmpeg' else mpv) / 'src/main/jniLibs' / abi
            directory.mkdir(parents=True, exist_ok=False)
            for name in libs:
                source = early_native / name if module == 'decoder_ffmpeg' else native / abi / name
                shutil.copyfile(source, directory / name)
                sha = digest(directory / name)
                require(sha == digest(source), 'same-run native packaging identity drift')
                expected[(module, abi, name)] = sha
                prop[abi + '.' + name + '.sha256'] = sha
        verify(ff / 'src/main/jniLibs' / abi / 'libffmpegJNI.so', abi, env, readelf, True)
        prop[abi + '.renderer.libplacebo.sha256'] = digest(sdk / 'lib/libplacebo.a')
        prop[abi + '.renderer.shaderc.sha256'] = digest(sdk / 'lib/libshaderc.a')
        prop[abi + '.ffmpeg.headers.sha256'] = digest(includes / 'libavcodec/avcodec.h')
        print('PASS_FFMPEG_JNI_SAME_RUN_AAR_INPUT', abi, expected[('decoder_ffmpeg', abi, 'libffmpegJNI.so')], flush=True)
    properties = ff / 'src/main/resources/META-INF/androidx.media3.decoder.ffmpeg/native-dependencies.properties'
    require(blob(properties.read_bytes()) == 'ec9f8c76c66cdf5b50bdf4bf031cfab51f336551',
            'old consumer provenance drift')
    properties.write_text(''.join(k + '=' + v + '\n' for k, v in sorted(prop.items())))
    # In the disposable packaging project, CMake already ran explicitly for both
    # ABIs. Never allow AGP's optional native-source condition to silently
    # succeed without binaries, or cause a second copy of the shared C++ runtime.
    ffgradle = ff / 'build.gradle.kts'
    text = ffgradle.read_text()
    start = text.index('// Configure the native build only if ffmpeg is present')
    end = text.index('\ndependencies {', start)
    require('android.externalNativeBuild.cmake.path' in text[start:end],
            'FFmpeg AGP native condition drift')
    text = text[:start] + '''
for (abi in listOf("armeabi-v7a", "arm64-v8a")) {
  for (lib in listOf("libffmpeg.so", "libffmpegJNI.so")) {
    check(file("src/main/jniLibs/$abi/$lib").isFile) { "Missing same-run native input $abi/$lib" }
  }
}
android.packaging.jniLibs.keepDebugSymbols.add("**/*.so")
''' + text[end:]
    ffgradle.write_text(text)
    mpvgradle = mpv / 'build.gradle.kts'
    text = mpvgradle.read_text()
    text = replace_once(text, '  namespace = "androidx.media3.mpvplayer"',
                        '  namespace = "androidx.media3.mpvplayer"\n  ndkVersion = "30.0.16248370"')
    mpvgradle.write_text(text + '''
for (abi in listOf("armeabi-v7a", "arm64-v8a")) {
  for (lib in listOf("libmpv.so", "libplayer.so", "libc++_shared.so")) {
    check(file("src/main/jniLibs/$abi/$lib").isFile) { "Missing same-run native input $abi/$lib" }
  }
}
android.packaging.jniLibs.keepDebugSymbols.add("**/*.so")
''')
    notice = ff / 'src/main/resources/META-INF/NOTICE.libplacebo'
    require(blob(notice.read_bytes()) == 'ed22849feb9c7ad56fcd1a9a5b8134a7a4c37359', 'old libplacebo notice drift')
    notice.write_text('Third-party component: libplacebo; LGPL v2.1 or later.\n'
        'Statically linked from FongMi/libplacebo@dc98e2fceb82233b3bb75e9c6249e581c57f3f2d.\n'
        'Source: https://github.com/FongMi/libplacebo/tree/dc98e2fceb82233b3bb75e9c6249e581c57f3f2d\n'
        'Exact corresponding source and relink material must accompany distribution.\n'
        'This runner-local candidate is not approved for distribution.\n')
    shutil.copyfile(renderer / 'LICENSE', ff / 'src/main/resources/META-INF/LICENSE.libplacebo')
    for module in (ff, mpv):
        target = module / ('src/main/resources/META-INF/fingmi-native-sources-' + module.name)
        shutil.copytree(notices, target)
        shutil.copyfile(src / 'migration/native-media-dependencies.json', target / 'native-media-dependencies.json')
        shutil.copyfile(src / 'migration/ffmpeg-source-projection.json', target / 'ffmpeg-source-projection.json')
        shutil.copyfile(renderer / 'provenance.properties', target / 'renderer-provenance.properties')
    return expected


def validate_mpv_api(root, jar, native, env, readelf, producer):
    require = producer['require']
    out = producer['output']
    api = out(['javap', '-classpath', jar, '-p', '-s', 'is.xyz.mpv.MPVLib'], root, env)
    stream = out(['javap', '-classpath', jar, '-p', '-s', 'is.xyz.mpv.MPVLib$Stream'], root, env)
    callbacks = {'eventCommandReply': '(JIJ)V', 'openStream': '(Ljava/lang/String;)Lis/xyz/mpv/MPVLib$Stream;',
                 'eventEndFile': '(IILjava/lang/String;)V', 'event': '(I)V',
                 'logMessage': '(Ljava/lang/String;ILjava/lang/String;)V'}
    for descriptor in ('(Ljava/lang/String;)V', '(Ljava/lang/String;Z)V',
                       '(Ljava/lang/String;J)V', '(Ljava/lang/String;D)V',
                       '(Ljava/lang/String;Ljava/lang/String;)V'):
        require(re.search(r'\beventProperty\([^;\n]*\);\s*descriptor: ' + re.escape(descriptor), api),
                'MPV property callback descriptor absent: ' + descriptor)
    for method, descriptor in callbacks.items():
        require(re.search(r'\b' + method + r'\([^;\n]*\);\s*descriptor: ' + re.escape(descriptor),
                          api), 'MPV Java callback descriptor absent: ' + method)
    for method, descriptor in {'read': '(Ljava/nio/ByteBuffer;)I', 'seek': '(J)J',
                               'size': '()J', 'cancel': '()V', 'close': '()V'}.items():
        require(re.search(r'\b' + method + r'\([^;\n]*\);\s*descriptor: ' + re.escape(descriptor), stream),
                'MPV stream descriptor absent: ' + method)
    methods = re.findall(r'\bnative\s+[^\n;]+?\b(\w+)\(', api)
    require('enqueueCommandLongResult' in methods and 'enqueueCommand' in methods and len(methods) >= 18,
            'MPV Java native method list drift')
    for abi in ABIS:
        symbols = out([readelf, '--dyn-syms', '--wide', native / abi / 'libplayer.so'], root, env)
        for method in methods:
            require(re.search(r'\bJava_is_xyz_mpv_MPVLib_' + method + r'\b', symbols),
                    'missing actual MPV JNI symbol: ' + abi + '/' + method)
        print('PASS_MPV_JAVA_NATIVE_ABI_CONTRACT', abi, len(methods), 'callbacks=10 stream=5', flush=True)



def smoke_mpv_bridge(root, jar, work, env, producer, deadline):
    # Exercise the compiled Java bridge's observer compatibility and real
    # factory registry on the JDK. No native method or Android stub executes.
    test = work / 'MpvBridgeCheck.java'
    test.write_text("""
import is.xyz.mpv.MPVLib;
import java.nio.ByteBuffer;
public class MpvBridgeCheck {
    static void check(boolean value) { if (!value) throw new AssertionError(); }
    public static void main(String[] args) {
        int[] hits = new int[2];
        MPVLib.EventObserver observer = new MPVLib.EventObserver() {
            public void eventProperty(String p) {}
            public void eventProperty(String p, long v) {}
            public void eventProperty(String p, boolean v) {}
            public void eventProperty(String p, double v) {}
            public void eventProperty(String p, String v) {}
            public void event(int id) {}
            public void eventEndFile(int reason, int error, String s) {}
            public void eventCommandReply(long id, int error) {
                check(id == 17 && error == -12); hits[0]++;
            }
        };
        MPVLib.EventObserver resultObserver = new MPVLib.EventObserver() {
            public void eventProperty(String p) {}
            public void eventProperty(String p, long v) {}
            public void eventProperty(String p, boolean v) {}
            public void eventProperty(String p, double v) {}
            public void eventProperty(String p, String v) {}
            public void event(int id) {}
            public void eventEndFile(int reason, int error, String s) {}
            public void eventCommandReply(long id, int error, long result) {
                check(id == 17 && error == -12 && result == (hits[1] == 0 ? 55 : 0));
                hits[1]++;
            }
        };
        MPVLib.addObserver(observer);
        MPVLib.addObserver(resultObserver);
        MPVLib.eventCommandReply(17, -12, 55);
        MPVLib.eventCommandReply(17, -12);
        MPVLib.removeObserver(observer);
        MPVLib.removeObserver(resultObserver);
        MPVLib.eventCommandReply(0, 0, 0);
        check(hits[0] == 2 && hits[1] == 2);
        String uri = "media3iso://test";
        int[] calls = {0};
        MPVLib.Stream stream = new MPVLib.Stream() {
            public int read(ByteBuffer buffer) { buffer.put((byte) 7); return 1; }
            public long seek(long position) { return position; }
            public long size() { return 123; }
            public void cancel() { calls[0]++; }
            public void close() { calls[0]++; }
        };
        check(MPVLib.openStream(uri) == null);
        MPVLib.registerStream(uri, () -> stream);
        check(MPVLib.openStream(uri) == stream);
        ByteBuffer buffer = ByteBuffer.allocate(1);
        check(stream.read(buffer) == 1 && buffer.get(0) == 7);
        check(stream.seek(22) == 22 && stream.size() == 123);
        stream.cancel(); stream.close();
        check(calls[0] == 2);
        MPVLib.unregisterStream(uri);
        check(MPVLib.openStream(uri) == null);
        System.out.println("PASS_MPV_COMPILED_JAVA_CALLBACK_REGISTRY_JVM_ONLY");
    }
}
""")
    classes = work / 'mpv-bridge-check'
    classes.mkdir()
    android = Path(env['ANDROID_HOME']) / 'platforms/android-36/android.jar'
    cp = str(jar) + os.pathsep + str(android)
    step = producer['run_step']
    step('mpv-bridge-javac', ['javac', '-classpath', cp, '-d', classes, test],
         root, env, work / 'logs', deadline, 60)
    step('mpv-bridge-java', ['java', '-cp', str(classes) + os.pathsep + cp, 'MpvBridgeCheck'],
         root, env, work / 'logs', deadline, 60)


def host_contract(src, work, root, aars, expected, env, deadline, media, producer):
    require, blob = media['require'], media['git_blob']
    host = work / 'host-media-input'
    host.mkdir()
    libs = host / 'app/libs'
    libs.mkdir(parents=True)
    app = src / 'app/build.gradle'
    require(blob(app.read_bytes()) == '4db9cae3dcf725ee039bcfe8307dd320039d2f83' and
            'fileTree' in app.read_text() and 'libs' in app.read_text(),
            'fixed host library input drift')
    shutil.copyfile(app, host / 'app/build.gradle')
    for name, aar in aars.items():
        shutil.copyfile(aar, libs / (name + '-release.aar'))
    groovy = host / 'src/main/groovy/com/fongmi/gradle'
    groovy.mkdir(parents=True)
    for name, sha in [('AbiApkPackaging', '3bc5f446c770d26de0091010aa201338692feb57'),
                      ('MpvNativeLibraries', '726d9dd79b9daee0b968c8a83eea510383f040f1'),
                      ('VerifyMpvNativeTask', '2c7f1d37590c0430320f1dc77b0f9062fcbef13d')]:
        path = src / ('buildSrc/src/main/groovy/com/fongmi/gradle/' + name + '.groovy')
        require(blob(path.read_bytes()) == sha, 'fixed host contract source drift: ' + name)
        shutil.copyfile(path, groovy / path.name)
    (host / 'src/main/groovy/HostMediaCheck.groovy').write_text('''
import com.fongmi.gradle.MpvNativeLibraries
class HostMediaCheck {
    static void main(String[] args) {
        def dir = new File(args[0])
        ['arm64-v8a', 'armeabi-v7a'].eachWithIndex { abi, i ->
            def actual = MpvNativeLibraries.hostLibraries(
                new File(dir, 'lib-mpvplayer-release.aar'),
                new File(dir, 'lib-decoder-ffmpeg-release.aar'), abi)
            if (actual != ['libc++_shared.so': args[i + 1]]) throw new IllegalStateException("Host C++ identity mismatch " + abi)
            println("PASS_REAL_TV_HOST_NATIVE_CONTRACT " + abi + " " + actual)
        }
    }
}
''')
    shutil.copytree(root / 'gradle/wrapper', host / 'gradle/wrapper')
    shutil.copyfile(root / 'gradlew', host / 'gradlew')
    (host / 'settings.gradle').write_text("rootProject.name = 'fingmi-host-media-contract'\n")
    (host / 'build.gradle').write_text("""
plugins { id 'groovy' }
dependencies { implementation gradleApi(); implementation localGroovy() }
tasks.register('verifyHostMedia', JavaExec) {
    classpath = sourceSets.main.runtimeClasspath
    mainClass = 'HostMediaCheck'
    args file('app/libs').absolutePath, '%s', '%s'
}
""" % tuple(expected[('mpvplayer', abi, 'libc++_shared.so')] for abi in ABIS))
    producer['run_step']('tv-real-native-contract',
        ['bash', 'gradlew', '--no-daemon', '--console=plain', '--max-workers=2', 'verifyHostMedia'],
        host, env, work / 'logs', deadline, 300)
    print('PASS_NATIVE_MEDIA_HOST_INPUT_LAYOUT_NO_APP_APK', len(aars), flush=True)


def build_consumers(src, work, states, native, renderer, notices, readelf, env, deadline, early_jni):
    media = runpy.run_path(str(src / 'migration/build-media-java.py'))
    producer = runpy.run_path(str(src / 'migration/build-native-producer.py'))
    require, digest = producer['require'], producer['digest']
    root = work / 'media'
    plan, old = selected_source(src, root, media, min(deadline, time.monotonic() + 480))
    expected = prepare_native(src, root, states, native, renderer, notices, env,
                              work, deadline, media, producer, early_jni)
    command = ['bash', 'gradlew', '--no-daemon', '--no-configuration-cache',
               '--console=plain', '--max-workers=2',
               '-Dorg.gradle.java.home=' + env['JAVA_HOME'],
               '-Dorg.gradle.jvmargs=-Xmx4g -XX:MaxMetaspaceSize=768m']
    if env.get('FINGMI_GRADLE_OFFLINE') == '1':
        command.append('--offline')
    producer['run_step']('native-media-gradle',
        command + [*(':' + r['name'] + ':assembleRelease' for r in plan['modules']),
                   ':lib-ui-danmaku:testReleaseUnitTest', '--tests',
                   'androidx.media3.ui.danmaku.DanmakuTimelineSnapshotTest'],
        root, env, work / 'logs', deadline, 900)
    # Enforce the prior source/JUnit closure before considering additional AARs.
    media['verify_outputs'](root, old)
    seen, aars = set(), {}
    for row in plan['modules']:
        module, name = row['dir'], row['name']
        files = [p for p in (root / 'libraries' / module).rglob(name + '-release.aar')
                 if 'outputs' in p.parts]
        require(len(files) == 1, 'missing/ambiguous new AAR: ' + name)
        aar = files[0]
        aars[name] = aar
        with ZipFile(aar) as z:
            names = z.namelist()
            require(len(names) == len(set(names)) and z.testzip() is None and
                    [n for n in names if n.endswith('.jar')] == ['classes.jar'],
                    'invalid AAR: ' + name)
            native_entries = {n for n in names if n.endswith('.so')}
            expected_entries = {'jni/' + abi + '/' + library
                                for abi in ABIS for library in NATIVE.get(module, ())}
            require(native_entries == expected_entries and
                    not any(n.endswith(('.a', '.apk', '.aar', '.dll')) for n in names),
                    'unexpected AAR native payload: ' + name)
            for n in native_entries:
                _, abi, library = n.split('/')
                import hashlib
                require(hashlib.sha256(z.read(n)).hexdigest() == expected[(module, abi, library)],
                        'AAR native bytes differ from same-run producer: ' + n)
            jar_data = z.read('classes.jar')
        with ZipFile(BytesIO(jar_data)) as z:
            classes = {n for n in z.namelist() if n.endswith('.class')}
            require(classes and not seen.intersection(classes) and z.testzip() is None,
                    'AAR class closure/duplicate: ' + name)
            seen.update(classes)
            if module == 'mpvplayer':
                require('is/xyz/mpv/MPVLib.class' in classes and 'is/xyz/mpv/MPVLib$Stream.class' in classes,
                        'MPV Java bridge classes absent')
                jar = work / 'mpv-classes.jar'
                jar.write_bytes(jar_data)
                validate_mpv_api(root, jar, native, env, readelf, producer)
                smoke_mpv_bridge(root, jar, work, env, producer, deadline)
        print('NATIVE_MEDIA_AAR', name, aar.stat().st_size, digest(aar), flush=True)
        if module in NATIVE:
            print('PASS_NATIVE_MEDIA_AAR_PAIR', name, 'both ABIs exact same-run bytes', flush=True)
    host_contract(src, work, root, aars, expected, env, deadline, media, producer)
