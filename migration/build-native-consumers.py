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


def apply_exo_motion(src, root, media, *, java=False):
    """Exact reviewed production source projection on both disposable input trees."""
    require, blob = media['require'], media['git_blob']
    plan_path = src / 'migration/exo-motion/product-port.json'
    require(plan_path.is_file() and not plan_path.is_symlink() and
            blob(plan_path.read_bytes()) == 'fb91c75f2c38e907439c258323b7bd7dc22e5263', 'Exo Motion port identity drift')
    plan = json.loads(plan_path.read_bytes())
    require(plan['repository'] == 'FongMi/media' and plan['commit'] == media['REF'] and
            plan['schema'] == 1, 'Exo Motion fixed source provenance')
    for row in plan['files']:
        if not java and '/src/main/java/' in row['path']:
            continue
        target = root / row['path']
        require(target.is_file() and target.resolve() == target and
                target.stat().st_size == row['base_bytes'], 'Exo Motion source input drift')
        media['patch_exact'](target, row)
        require(target.stat().st_size == row['result_bytes'], 'Exo Motion result size drift')
    for row in plan['new_files']:
        if not java and '/src/main/java/' in row['path']:
            continue
        source, target = src / row['source'], root / row['path']
        require(source.is_file() and source.resolve() == source and
                not target.exists() and target.parent.is_dir(), 'Exo Motion new source collision')
        data = source.read_bytes()
        require(len(data) == row['bytes'] and blob(data) == row['blob'], 'Exo Motion source identity')
        with target.open('xb') as output:
            output.write(data)
    print('EXO_MOTION_PRODUCTION_SOURCE_PORT', 'JNI_AND_JAVA' if java else 'JNI_ONLY',
          'fb91c75f2c38e907439c258323b7bd7dc22e5263', flush=True)


def port_ffmpeg_cmake(src, root, media, *, motion=False):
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
    if motion:
        text = replace_once(text, 'find_library(android_log_lib log)', '''
set(motion_archive "${renderer_sdk}/lib/libmpv-motion.a")
if(NOT EXISTS "${motion_archive}" OR NOT EXISTS "${libplacebo_include}/mpv-motion/motion.h")
    message(FATAL_ERROR "Missing verified same-run Motion SDK for ${ANDROID_ABI}")
endif()
add_library(mpv_motion STATIC IMPORTED)
set_target_properties(mpv_motion PROPERTIES IMPORTED_LOCATION "${motion_archive}")
find_library(android_log_lib log)'''.lstrip())
        text = replace_once(text, '                      PRIVATE libplacebo\n',
                            '                      PRIVATE mpv_motion\n                      PRIVATE libplacebo\n')
        text = replace_once(text, '                    PRIVATE "-Wl,--exclude-libs,libplacebo.a"\n',
                            '                    PRIVATE "-Wl,--exclude-libs,libmpv-motion.a"\n'
                            '                    PRIVATE "-Wl,--exclude-libs,libplacebo.a"\n')
    if motion:
        require(blob(text.encode()) == '08f69b2155096e355987cae687977c18a13739dd', 'exact final Motion CMake projection drift')
    path.write_text(text)
    print('FFMPEG_RENDERER_CONSUMER_PORT', port['result'], blob(path.read_bytes()), flush=True)



def tree_digests(root, digest):
    if not root.is_dir():
        raise RuntimeError('same-run header/source tree missing')
    return {p.relative_to(root).as_posix(): digest(p) for p in root.rglob('*') if p.is_file()}


def build_early_ffmpeg_jni(src, work, states, notices, readelf, env, deadline, *, renderer=None):
    """Build the actual ordinary diagnostic JNI or the final verified Motion JNI.
    Only the complete renderer-export lane may become the paired AAR input.
    Outputs live only in this runner scratch.
    """
    media = runpy.run_path(str(src / 'migration/build-media-java.py'))
    producer = runpy.run_path(str(src / 'migration/build-native-producer.py'))
    require, blob, digest = producer['require'], producer['blob'], producer['digest']
    manifest = (src / 'migration/native-media-source.json').read_bytes()
    require(blob(manifest) == SOURCE_BLOB, 'FFmpeg JNI source manifest drift')
    plan = json.loads(manifest)
    require(plan['repository'] == 'FongMi/media' and plan['commit'] == media['REF'],
            'FFmpeg JNI source provenance drift')
    root = work / ('final-motion-ffmpeg-jni' if renderer is not None else 'early-ffmpeg-jni')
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
        port_ffmpeg_cmake(src, root, media, motion=renderer is not None)
        if renderer is not None:
            apply_exo_motion(src, root, media)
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
            if renderer is not None:
                shutil.copytree(renderer / abi / 'include/mpv-motion', sdk / 'include/mpv-motion')
                shutil.copyfile(renderer / abi / 'lib/libmpv-motion.a', sdk / 'lib/libmpv-motion.a')
                require(digest(sdk / 'lib/libmpv-motion.a') == digest(prefix / 'lib/libmpv-motion.a')
                        and digest(sdk / 'include/mpv-motion/motion.h') ==
                            digest(prefix / 'include/mpv-motion/motion.h'),
                        'final JNI Motion archive/header identity drift')
            directory = ff / 'jniLibs' / abi
            directory.mkdir(parents=True)
            shutil.copyfile(prefix / 'lib/libffmpeg.so', directory / 'libffmpeg.so')
            build = work / (('motion-ffmpeg-jni-' if renderer is not None else 'ffmpeg-jni-') + abi)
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
            if renderer is not None:
                raw = producer['output']([readelf, '-sW', built[0]], root, env, deadline=deadline)
                names = {line.split()[-1] for line in raw.splitlines()
                         if re.match(r'\s*\d+:', line) and len(line.split()) >= 8
                         and line.split()[3] == 'FUNC' and line.split()[6] != 'UND'}
                require({'mp_motion_supported', 'mp_motion_create', 'mp_motion_destroy',
                         'mp_motion_capture_supported', 'mp_motion_capture_frame',
                         'mp_motion_frame_destroy', 'mp_motion_render_frames',
                         'Java_androidx_media3_decoder_ffmpeg_FfmpegVideoDecoder_ffmpegRenderMotionFrame',
                         'Java_androidx_media3_decoder_ffmpeg_FfmpegVideoDecoder_ffmpegGetMotionState'} <= names,
                        'final Motion JNI actual SDK and JNI definitions absent: ' + abi)
                print('PASS_FINAL_EXO_MOTION_JNI_LINK', abi, digest(built[0]), 'NOT_DEVICE', flush=True)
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
    port_ffmpeg_cmake(src, root, media, motion=True)
    apply_exo_motion(src, root, media, java=True)
    port_mpv_java(root, media)
    helper = src / 'migration/mpv-load-identity/project.py'
    require(helper.is_file() and not helper.is_symlink() and
            blob(helper.read_bytes()) == '6df733f3cbcd0ec372a3763cd8fbb47eb0faf625',
            'MPV lifecycle projection helper identity drift')
    runpy.run_path(str(helper))['apply'](root, 'media')
    helper = src / 'migration/mpv-load-owner/project.py'
    require(helper.is_file() and not helper.is_symlink() and
            blob(helper.read_bytes()) == 'e1537447a4de7b9fa6126229d7ad96ed844c4ae7',
            'MPV owner projection helper identity drift')
    runpy.run_path(str(helper))['apply'](root, 'bridge')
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
        # Use precisely the final compiled sources/headers and native bytes.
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
                    for name in ('libplacebo.a', 'libshaderc.a', 'libmpv-motion.a')) and
                tree_digests(early_sdk / 'include/mpv-motion', digest) ==
                tree_digests(sdk / 'include/mpv-motion', digest),
                'complete renderer differs from final Motion JNI inputs')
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
        prop[abi + '.renderer.motion.sha256'] = digest(sdk / 'lib/libmpv-motion.a')
        prop[abi + '.renderer.motion-header.sha256'] = digest(sdk / 'include/mpv-motion/motion.h')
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
    require(mpvgradle.is_file() and not mpvgradle.is_symlink() and
            mpvgradle.resolve() == root.resolve() / 'libraries/mpvplayer/build.gradle.kts',
            'MPV Gradle packaging input path drift')
    configured_blob = blob(mpvgradle.read_bytes())
    require(configured_blob == 'e0a0db72a1414ecd081d8a85963d15008515a7f6',
            'MPV configured Gradle input drift: ' + configured_blob)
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
    packaged_blob = blob(mpvgradle.read_bytes())
    require(packaged_blob == '6b27a04b12047faa83fff19ab1346c18f834706f',
            'MPV Gradle native packaging projection drift: ' + packaged_blob)
    print('PASS_MPV_GRADLE_PACKAGING_PROJECTION', configured_blob, packaged_blob, flush=True)
    notice = ff / 'src/main/resources/META-INF/NOTICE.libplacebo'
    require(blob(notice.read_bytes()) == 'ed22849feb9c7ad56fcd1a9a5b8134a7a4c37359', 'old libplacebo notice drift')
    notice.write_text('Third-party component: libplacebo; LGPL v2.1 or later.\n'
        'Statically linked from FongMi/libplacebo@dc98e2fceb82233b3bb75e9c6249e581c57f3f2d.\n'
        'Source: https://github.com/FongMi/libplacebo/tree/dc98e2fceb82233b3bb75e9c6249e581c57f3f2d\n'
        'Exact corresponding source and relink material must accompany distribution.\n'
        'This runner-local candidate is not approved for distribution.\n')
    shutil.copyfile(renderer / 'LICENSE', ff / 'src/main/resources/META-INF/LICENSE.libplacebo')
    motion_notice = ff / 'src/main/resources/META-INF/NOTICE.mpv-motion'
    motion_license = ff / 'src/main/resources/META-INF/LICENSE.mpv-motion'
    require(not motion_notice.exists() and not motion_license.exists(), 'Motion notice collision')
    motion_notice.write_text('Third-party component: mpv Motion SDK; LGPL v2.1 or later.\n'
        'Statically linked from FongMi/mpv@f964d1495355d5c6626df3de1d3eeb90ddee2aba.\n'
        'Source: https://github.com/FongMi/mpv/tree/f964d1495355d5c6626df3de1d3eeb90ddee2aba/video/out/gpu_next\n'
        'Exact corresponding source and relink material must accompany distribution.\n'
        'This runner-local candidate is not approved for distribution.\n')
    shutil.copyfile(renderer / 'LICENSE.mpv-motion', motion_license)
    for module in (ff, mpv):
        target = module / ('src/main/resources/META-INF/fingmi-native-sources-' + module.name)
        shutil.copytree(notices, target)
        shutil.copyfile(src / 'migration/native-media-dependencies.json', target / 'native-media-dependencies.json')
        shutil.copyfile(src / 'migration/ffmpeg-source-projection.json', target / 'ffmpeg-source-projection.json')
        shutil.copyfile(renderer / 'provenance.properties', target / 'renderer-provenance.properties')
        if module == ff:
            shutil.copyfile(src / 'migration/exo-motion/product-port.json', target / 'exo-motion-product-port.json')
    return expected


def validate_mpv_api(root, jar, native, env, readelf, producer):
    require = producer['require']
    out = producer['output']
    api = out(['javap', '-classpath', jar, '-p', '-s', 'is.xyz.mpv.MPVLib'], root, env)
    stream = out(['javap', '-classpath', jar, '-p', '-s', 'is.xyz.mpv.MPVLib$Stream'], root, env)
    callbacks = {'eventCommandReply': '(JIJ)V', 'openStream': '(Ljava/lang/String;)Lis/xyz/mpv/MPVLib$Stream;',
                 'eventEndFile': '(IILjava/lang/String;)V', 'event': '(I)V',
                 'eventFileLifecycle': '(IJIILjava/lang/String;)V',
                 'eventFileLifecycleWithRedirect': '(IJIILjava/lang/String;JI)V',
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
    require(re.search(r'\benqueueCommandLongResult\([^;\n]*\);\s*descriptor: '
                      + re.escape('(JLjava/lang/String;[Ljava/lang/String;)I'), api),
            'MPV Java long-result request descriptor absent')
    require(re.search(r'\bgetPropertyString\([^;\n]*\);\s*descriptor: '
                      + re.escape('(Ljava/lang/String;)Ljava/lang/String;'), api),
            'MPV Java native JSON string getter descriptor absent')
    methods = re.findall(r'\bnative\s+[^\n;]+?\b(\w+)\(', api)
    require('getPropertyString' in methods and 'enqueueCommandLongResult' in methods and 'enqueueCommand' in methods and len(methods) >= 18,
            'MPV Java native method list drift')
    for abi in ABIS:
        symbols = out([readelf, '--dyn-syms', '--wide', native / abi / 'libplayer.so'], root, env)
        for method in methods:
            require(re.search(r'\bJava_is_xyz_mpv_MPVLib_' + method + r'\b', symbols),
                    'missing actual MPV JNI symbol: ' + abi + '/' + method)
        print('PASS_MPV_JAVA_NATIVE_ABI_CONTRACT', abi, len(methods), 'callbacks=12 stream=5', flush=True)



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
        long requestId = (1L << 42) + 1;
        long clientId = (1L << 40) + 17;
        MPVLib.EventObserver observer = new MPVLib.EventObserver() {
            public void eventProperty(String p) {}
            public void eventProperty(String p, long v) {}
            public void eventProperty(String p, boolean v) {}
            public void eventProperty(String p, double v) {}
            public void eventProperty(String p, String v) {}
            public void event(int id) {}
            public void eventEndFile(int reason, int error, String s) {}
            public void eventCommandReply(long id, int error) {
                check(id == requestId && error == (hits[0] == 0 ? 0 : -12)); hits[0]++;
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
                check(id == requestId && error == (hits[1] == 0 ? 0 : -12)
                    && result == (hits[1] == 0 ? clientId : 0));
                hits[1]++;
            }
        };
        MPVLib.addObserver(observer);
        MPVLib.addObserver(resultObserver);
        MPVLib.eventCommandReply(requestId, 0, clientId);
        MPVLib.eventCommandReply(requestId, -12);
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


HOST_VERIFY_BLOB = '7d41381a3787586f0fa3f9238ea478f570ca06fe'
HOST_WRAPPER_SHA256 = 'acd53f1edaf02f1a8ff99879f8a34b302661a057d9b063ae9e35b552f804d20a'


def verified_host_sources(src, env, producer, test=False):
    helper = src / 'migration/verify-host-inputs.py'
    producer['require'](helper.is_file() and not helper.is_symlink() and
                        producer['blob'](helper.read_bytes()) == HOST_VERIFY_BLOB,
                        'host input verifier identity drift')
    return runpy.run_path(str(helper))['verify'](src, env, test=test)


def host_gradle_command(env):
    cmd = ['bash', 'gradlew', '--no-daemon', '--no-configuration-cache',
           '--console=plain', '--max-workers=2',
           '-Dorg.gradle.java.home=' + env['JAVA_HOME'],
           '-Dorg.gradle.jvmargs=-Xmx3g -XX:MaxMetaspaceSize=768m']
    if env.get('FINGMI_GRADLE_OFFLINE') == '1':
        cmd.append('--offline')
    return cmd


def host_source_target(host, path):
    # The audited ported settings are evidence only. The isolated harness
    # never configures the real app project or its signing block.
    return host / ('verified-source/settings.gradle' if path == 'settings.gradle' else path)


def prepare_host_contract(src, work, env, deadline, producer):
    require, blob = producer['require'], producer['blob']
    sources = verified_host_sources(src, env, producer, test=True)
    host = work / 'host-media-input'
    host.mkdir()
    (host / 'app/libs').mkdir(parents=True)
    for path, data in sources.items():
        target = host_source_target(host, path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    wrappers = {
        'gradlew': '4f906e0c811fc9e230eb44819f509cd0627f2600',
        'gradle/wrapper/gradle-wrapper.jar': 'e708b1c023ec8b20f512888fe07c5bd3ff77bb8f',
        'gradle/wrapper/gradle-wrapper.properties': 'b5720b64300eaa3fe50d7f0548e9da82ce067a24',
    }
    for path, sha in wrappers.items():
        source = src / path
        require(source.is_file() and source.resolve() == source and
                blob(source.read_bytes()) == sha, 'host Gradle wrapper input drift: ' + path)
        target = host / path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    props = host / 'gradle/wrapper/gradle-wrapper.properties'
    require('gradle-9.7.1-bin.zip' in props.read_text() and
            'distributionSha256Sum=' not in props.read_text(), 'host wrapper distribution drift')
    with props.open('a', encoding='utf-8') as stream:
        stream.write('\ndistributionSha256Sum=' + HOST_WRAPPER_SHA256 + '\n')
    (host / 'gradle.properties').write_text(
        'org.gradle.java.installations.auto-download=false\n'
        'org.gradle.java.installations.auto-detect=false\n'
        'org.gradle.java.installations.paths=' + env['JAVA_HOME'] + '\n', encoding='utf-8')
    (host / 'settings.gradle').write_text("rootProject.name = 'fingmi-host-media-contract'\n")
    # Compile the unmodified actual TV buildSrc (including PrepareRuntimeTask
    # and its fixed commons-compress dependency), not a stub Gradle API.
    # The task registration mirrors the fixed app/runtime build scripts, but
    # no Android application plugin or signing configuration is evaluated.
    (host / 'build.gradle').write_text("""
import com.fongmi.gradle.AbiApkPackaging
import com.fongmi.gradle.VerifyMpvNativeTask
import com.fongmi.gradle.PrepareRuntimeTask

def mpv = layout.projectDirectory.file('app/libs/lib-mpvplayer-release.aar')
def ffmpeg = layout.projectDirectory.file('app/libs/lib-decoder-ffmpeg-release.aar')
def verify = tasks.register('verifyPairedHostNative', VerifyMpvNativeTask) {
    mpvArchive.set(mpv)
    ffmpegArchive.set(ffmpeg)
    abis.set(AbiApkPackaging.ABI_FLAVORS.values().toList())
}
AbiApkPackaging.ABI_FLAVORS.each { flavor, abi ->
    tasks.register("prepare${flavor.capitalize()}MpvRuntime", PrepareRuntimeTask) { task ->
        task.dependsOn(verify)
        task.module.set('mpv')
        task.abi.set(abi)
        task.versionCode.set(590)
        task.versionName.set('5.9.0')
        task.inputArchive.set(mpv)
        task.ffmpegAar.set(ffmpeg)
        task.outputDirectory.set(layout.buildDirectory.dir("payload/${abi}"))
    }
}
""", encoding='utf-8')
    recovery = env.get('FINGMI_FULL_DEPENDENCY_RECOVERY') == '1'
    if recovery:
        # The fixed upstream buildSrc explicitly supports an optional
        # test.gradle. Only this disposable copy adds a before-compile check
        # of the artifact selected by its actual compileClasspath.
        (host / 'buildSrc/test.gradle').write_text("""
tasks.named('compileGroovy') {
    doFirst {
        def selected = configurations.compileClasspath.incoming.artifacts.artifacts.findAll { a ->
            def id = a.id.componentIdentifier
            id instanceof org.gradle.api.artifacts.component.ModuleComponentIdentifier &&
                id.group == 'org.apache.commons' && id.module == 'commons-compress'
        }
        if (selected.size() != 1) throw new GradleException('Fixed buildSrc commons-compress absent or ambiguous')
        def a = selected.iterator().next()
        def f = a.file.canonicalFile
        if (a.id.componentIdentifier.version != '1.28.0' || f.name != 'commons-compress-1.28.0.jar')
            throw new GradleException('Fixed buildSrc commons-compress version drift')
        def sha1 = java.security.MessageDigest.getInstance('SHA-1').digest(f.bytes).encodeHex().toString()
        def sha256 = java.security.MessageDigest.getInstance('SHA-256').digest(f.bytes).encodeHex().toString()
        def expected = new File(System.getenv('GRADLE_USER_HOME'), 'caches/modules-2/files-2.1/org.apache.commons/commons-compress/1.28.0/' + sha1.replaceFirst('^0+', '') + '/commons-compress-1.28.0.jar').canonicalFile
        if (f != expected || sha256 != 'e1522945218456f3649a39bc4afd70ce4bd466221519dba7d378f2141a4642ca')
            throw new GradleException('Fixed buildSrc commons-compress artifact identity drift')
        println('PASS_ACTUAL_BUILDSRC_COMMONS_COMPRESS ' + f.length() + ' ' + sha256)
    }
}
""", encoding='utf-8')
    logs = work / 'host-logs'
    logs.mkdir()
    producer['run_step']('tv-host-buildsrc-preflight',
        host_gradle_command(env) + ['help'], host, env, logs, deadline, 240)
    if recovery:
        entry = runpy.run_path(str(src / 'migration/build-libraries.py'))
        entry['verify_recovered_coordinate'](src, env, 'org.apache.commons:commons-compress:1.28.0')
        label = 'PASS_ACTUAL_BUILDSRC_COMMONS_COMPRESS '
        original = (logs / 'tv-host-buildsrc-preflight.log').read_text(encoding='utf-8')
        rows = [line for line in original.splitlines() if line.startswith(label)]
        require(len(rows) == 1, 'actual buildSrc commons-compress compile evidence absent')
        offline = dict(env, FINGMI_GRADLE_OFFLINE='1')
        producer['run_step']('tv-host-buildsrc-offline-replay',
            host_gradle_command(offline) + ['--rerun-tasks', 'help'], host, offline, logs, deadline, 240)
        replay = (logs / 'tv-host-buildsrc-offline-replay.log').read_text(encoding='utf-8')
        require([line for line in replay.splitlines() if line.startswith(label)] == rows,
                'actual buildSrc commons-compress offline replay identity drift')
        print(rows[0], flush=True)
        print('PASS_ACTUAL_BUILDSRC_COMMONS_COMPRESS_OFFLINE_REPLAY', flush=True)
    print('PASS_REAL_TV_BUILDSRC_PREFLIGHT_NO_MEDIA_NO_APK', flush=True)


def verify_runtime_payload(host, abi, expected, producer):
    require, digest = producer['require'], producer['digest']
    payload = host / 'build/payload' / abi
    manifest = payload / 'assets/runtime.json'
    require(manifest.is_file() and not manifest.is_symlink() and
            0 < manifest.stat().st_size <= 64 * 1024, 'runtime metadata absent: ' + abi)
    with ZipFile(host / 'app/libs/lib-mpvplayer-release.aar') as archive:
        files = []
        for name in ('libmpv.so', 'libplayer.so'):
            rel = 'lib/' + abi + '/' + name
            path = payload / rel
            sha = expected[('mpvplayer', abi, name)]
            size = archive.getinfo('jni/' + abi + '/' + name).file_size
            require(path.is_file() and path.resolve() == path and path.stat().st_size == size
                    and digest(path) == sha, 'runtime payload differs from paired AAR: ' + rel)
            files.append(dict(path=rel, size=size, sha256=sha))
    require({p.relative_to(payload).as_posix() for p in payload.rglob('*')
             if p.is_file() or p.is_symlink()} ==
            {'assets/runtime.json', *(row['path'] for row in files)},
            'runtime payload inventory drift: ' + abi)
    player = files[1]
    wanted = dict(module='mpv', packageName='com.fongmi.runtime.mpv',
                  versionCode=590, versionName='5.9.0',
                  compatibilityId='mpv-jni-ffmpeg-shared-v1', abi=abi,
                  sha256=player['sha256'], size=player['size'], library=player['path'],
                  hostLibraries={'libc++_shared.so': expected[('mpvplayer', abi, 'libc++_shared.so')]},
                  files=sorted(files, key=lambda row: row['path']))
    require(json.loads(manifest.read_bytes()) == wanted, 'runtime metadata contract drift: ' + abi)
    print('PASS_REAL_TV_HOST_NATIVE_CONTRACT', abi,
          json.dumps(wanted['hostLibraries'], sort_keys=True), flush=True)
    print('PASS_REAL_TV_MPV_RUNTIME_PAYLOAD_NO_APK', abi, digest(manifest),
          json.dumps(files, sort_keys=True), flush=True)


def audit_host_media_imports(src, classes, generated_resources=()):
    # Explicit imports only: a bounded inventory to plan the next app build,
    # not a claim of complete classpath, resources, reflective or native ABI.
    available = {name[:-6].replace('/', '.').replace('$', '.') for name in classes}
    available.update(generated_resources)
    sources = []
    for root in (src / 'app/src', src / 'catvod/src'):
        for folder in sorted(root.iterdir()):
            if folder.name in ('main', 'leanback', 'mobile'):
                sources.extend(sorted((folder / 'java').rglob('*.java')))
    texts = [p.read_text(encoding='utf-8') for p in sources]
    for path, text in zip(sources, texts):
        package = re.search(r'(?m)^package\s+([\w.]+)\s*;', text)
        if package:
            available.add(package[1] + '.' + path.stem)
    missing, wildcards = {}, set()
    for text in texts:
        for match in re.finditer(r'(?m)^import\s+(static\s+)?((?:androidx\.media3|is\.xyz\.mpv)\.[\w.*]+)\s*;', text):
            is_static, name = match.groups()
            if is_static:
                name = name.rsplit('.', 1)[0]
            elif name.endswith('.*'):
                wildcards.add(name)
                continue
            # Locally declared outer classes may contain nested classes; do
            # not infer nested type availability from mere outer class names.
            if name not in available:
                missing[name] = missing.get(name, 0) + 1
    print('HOST_MEDIA_EXPLICIT_IMPORT_INVENTORY_NO_APP_COMPILE', len(sources), len(missing),
          json.dumps(dict(missing=missing, wildcard_imports=sorted(wildcards),
                          generated_resources=sorted(generated_resources)), sort_keys=True), flush=True)
    return missing


def host_contract(src, work, root, aars, expected, env, deadline, media, producer):
    require, digest = producer['require'], producer['digest']
    host = work / 'host-media-input'
    sources = verified_host_sources(src, env, producer)
    for path, data in sources.items():
        target = host_source_target(host, path)
        require(target.is_file() and target.resolve() == target and target.read_bytes() == data,
                'isolated host input changed after preflight: ' + path)
    libs = host / 'app/libs'
    require(libs.is_dir() and not any(libs.iterdir()) and
            set(aars) == {'lib-' + name.replace('_', '-') for name in MODULES},
            'host same-run AAR input inventory drift')
    for name, aar in aars.items():
        target = libs / (name + '-release.aar')
        shutil.copyfile(aar, target)
        require(digest(target) == digest(aar), 'host AAR copy identity drift: ' + name)
    producer['run_step']('tv-real-native-contract',
        host_gradle_command(env) + ['verifyPairedHostNative',
                                    'prepareArm64MpvRuntime', 'prepareArm32MpvRuntime'],
        host, env, work / 'host-logs', deadline, 360)
    for abi in ABIS:
        verify_runtime_payload(host, abi, expected, producer)
    print('PASS_NATIVE_MEDIA_HOST_INPUT_LAYOUT_NO_APP_APK', len(aars), flush=True)
    print('PASS_DUAL_ABI_TV_MPV_RUNTIME_PAYLOAD_NO_APK_NO_SIGNING', flush=True)


def build_consumers(src, work, states, native, renderer, notices, readelf, env, deadline, early_jni,
                    full=False, retained=None, host_javac=False, host_deadline=None):
    media = runpy.run_path(str(src / 'migration/build-media-java.py'))
    producer = runpy.run_path(str(src / 'migration/build-native-producer.py'))
    require, digest = producer['require'], producer['digest']
    full_build=None
    native_ass={}
    native_disc={}
    if full:
        script=src/'migration/build-full-candidate.py'
        require(producer['blob'](script.read_bytes())=='e27d25d845148c0d20d4c066f76e97d3ef21aaa7',
                'full candidate script identity drift')
        full_build=runpy.run_path(str(script))
        if host_deadline is not None:
            budget = runpy.run_path(str(full_build['fixed'](
                src, 'migration/host-javac-scope.py', full_build['HOST_JAVAC_POLICY'])))
            require(not host_javac and env.get('FINGMI_FULL_DEPENDENCY_RECOVERY') == '1'
                    and deadline == host_deadline - budget['FULL_RESERVE_SECONDS'],
                    'full native prehost/host deadline drift')
            producer['budget_timeout'](deadline, 120, 'full-native-prehost')
        native_ass=full_build['prepare_android_libass'](
            src,work,states,native,notices,env,deadline,producer,readelf)
        native_disc=full_build['prepare_android_hdmv'](
            src,work,states,native,notices,env,deadline,producer,readelf)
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
            if module == 'decoder_ffmpeg':
                prefix = 'androidx/media3/decoder/ffmpeg/'
                require({prefix + n + '.class' for n in (
                    'FfmpegMotionRenderersFactory', 'FfmpegMotionInterpolationController',
                    'FfmpegMotionInterpolationController$FormatSupport',
                    'FfmpegMotionInterpolationController$OutputState',
                    'FfmpegMotionControl', 'FfmpegMotionControl$Owner',
                    'FfmpegMotionControl$Request', 'FfmpegMotionControl$Snapshot',
                    'FfmpegVideoRenderer', 'FfmpegVideoDecoder')} <= classes,
                    'actual Motion consumer AAR class closure missing')
                print('PASS_EXO_MOTION_ACTUAL_AAR_CLASSES_AND_SAME_RUN_NATIVE', 'NOT_DEVICE', flush=True)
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
    audit_host_media_imports(src, seen)
    host_contract(src, work, root, aars, expected, env, deadline, media, producer)
    if full:
        require(full_build is not None, 'full helper not prepared')
        if host_deadline is not None:
            producer['budget_timeout'](deadline, 120, 'full-native-prehost', completed=True)
        full_build['continue_full'](src, work, root, aars, seen, expected, env,
                                   host_deadline if host_deadline is not None else deadline,
                                   media, producer, readelf, retained, audit_host_media_imports,native_ass,native_disc,
                                   host_javac=host_javac)
