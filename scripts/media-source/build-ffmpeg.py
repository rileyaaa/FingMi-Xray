"""Produce the open FFmpeg audio and clear video extensions, not FongMi's private motion renderer or an APK."""
import argparse
import ctypes
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import os
import re
import subprocess
from urllib.request import urlopen
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

HERE = Path(__file__).resolve().parent
LOCK = HERE / "ffmpeg.lock"
SDK = "bf1b4387cc7ca94fc6ef684f040d9d16fbf16248e181819f020736ea2053f177"
ABIS = ("armeabi-v7a", "arm64-v8a")
PACKAGE = "androidx/media3/decoder/ffmpeg/"
NOTICE = ("FingMi 593 source build, based on AndroidX Media3 1.11.1 (Apache-2.0).\n"
          "Decoder/renderer use Objects.requireNonNull. The optional Checker Framework\n"
          "annotation is omitted. Manifest declares namespace and API 24. Audio JNI unchanged.\n"
          "FFmpeg 8.1.4: dynamically linked, LGPL-2.1-or-later, replaceable libffmpeg.so.\n"
          "Independent TV clear SDR video adapter. Not the original proprietary TV AAR.\n")


def require(value, message):
    if not value:
        raise ValueError(message)


def checked(data, digest, label):
    require(sha256(data).hexdigest() == digest, "Wrong SHA-256: " + label)
    return data


def snapshot(source, dest):
    lines = LOCK.read_text().splitlines()
    for line in lines:
        pin, name, url = line.split()
        target = dest / name
        target.parent.mkdir(exist_ok=True, parents=True)
        if source is None:
            # One request only. A rate limit or unverified origin stops the producer.
            with urlopen(url, timeout=90) as response:
                require(response.geturl() == url and response.status == 200, "URL mismatch: " + name)
                body = response.read(24 * 1024 * 1024)
        else:
            body = (source / name).read_bytes()
        target.write_bytes(checked(body, pin, name))
    print(f"SOURCE_INPUTS checked={len(lines)} FFmpeg=8.1.4 Media3=1.11.1", flush=True)


def archive(entries):
    buf = BytesIO()
    with ZipFile(buf, "w") as out:
        for name, data in sorted(entries.items()):
            info = ZipInfo(name)
            info.external_attr = 0o100644 << 16
            out.writestr(info, data, compress_type=ZIP_DEFLATED)
    return buf.getvalue()


def java_sources(src, dest, android):
    dest.mkdir()
    units = []
    for path in sorted(src.glob("*.java")):
        text = path.read_text()
        if path.stem == "FfmpegAudioRenderer" and not android:
            continue  # Requires the actual SDK. Host mode never produces an AAR.
        if path.stem in ("FfmpegAudioDecoder", "FfmpegAudioRenderer"):
            text = text.replace("com.google.common.base.Preconditions.checkNotNull",
                                "java.util.Objects.requireNonNull").replace("checkNotNull(", "requireNonNull(")
        if path.stem == "FfmpegLibrary":
            text = text.replace("import org.checkerframework.checker.nullness.qual.MonotonicNonNull;\n", "")
            text = text.replace("@MonotonicNonNull ", "")
        unit = dest / path.name
        unit.write_text("// Modified for FingMi 593: see META-INF/FINGMI-NOTICE.txt.\n" + text)
        units.append(unit)
    return units


def check_registration(cpp, classes):
    # Read the actual registration tables and compare both class ownership and method descriptors.
    cpp = re.sub(r'"\s+"', "", cpp)
    count = 0
    for name, size in (("FfmpegAudioDecoder", 6), ("FfmpegLibrary", 3)):
        require(f'FindClass("{PACKAGE}{name}")' in cpp, "JNI class mismatch")
        table = cpp.split("k" + name + "Methods[] = {")[1].split("};")[0]
        bindings = re.findall(r'\{"(\w+)",\s*"([^"]+)",\s*reinterpret_cast<void\*>\((\w+)\)', table)
        require(len(bindings) == size and all(key == function for key, _, function in bindings),
                "JNI bindings changed: " + name)
        txt = subprocess.check_output(["java", "-m", "jdk.jdeps/com.sun.tools.javap.Main", "-s", "-p",
                                      classes / PACKAGE / (name + ".class")], text=True)
        java = re.findall(r"native \S+ (\w+)\(.*?\);\s+descriptor: (\S+)", txt)
        require(sorted(java) == sorted((key, sig) for key, sig, _ in bindings), "JNI types: " + name)
        if name == "FfmpegAudioDecoder":
            expected = re.search(r'GetMethodID\(clazz, "growOutputBuffer",\s*"([^"]+)"\)', cpp)[1]
            actual = re.search(r'growOutputBuffer\(.*?\);\s+descriptor: (\S+)', txt)[1]
            require(expected == actual, "Native output-buffer callback mismatch")
        count += len(java)
    print(f"JNI_LINK native={count}/9 java_callback=1/1 (descriptors, not device execution)", flush=True)


def compile_java(work, sdk):
    src = work / "inputs/open"
    google = work / "inputs/google"
    classes = work / "classes"
    libs = [google / "annotation.jar"]
    for name in ("common", "datasource", "decoder", "exoplayer", "extractor", "ui", "effect", "exoplayer-hls", "transformer", "muxer"):
        dest = google / (name + ".jar")
        with ZipFile(google / (name + ".aar")) as aar:
            dest.write_bytes(aar.read("classes.jar"))
        libs.append(dest)
    if sdk:
        libs.append(sdk)
    units = java_sources(src, work / "src", sdk is not None)
    units.extend(HERE / "video" / (key + ".java") for key in ("TvVideoFrames", "TvVideoDecoder", "TvMotion"))
    if sdk:
        units.append(HERE / "video/TvVideoRenderer.java")
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-source", "17", "-target", "17",
                    "-Xlint:-options", "-proc:none",
                    "-encoding", "UTF-8", "-classpath", os.pathsep.join(map(str, libs)), "-d", classes, "-h", work / "headers", *units],
                   check=True)
    check_registration((src / "ffmpeg_jni.cc").read_text(), classes)
    blobs = {f.relative_to(classes).as_posix(): f.read_bytes() for f in sorted(classes.rglob("*.class"))}
    if sdk:
        require(PACKAGE + "FfmpegAudioRenderer.class" in blobs, "Missing Android audio renderer")
    (work / "classes.jar").write_bytes(archive(blobs))
    return libs[:-1] if sdk else libs


def producer(work, sdk, combined=False, *, package_only=False):
    env = dict(os.environ, FINGMI593_FFMPEG_PROFILE="tv-decoder", FINGMI593_FFMPEG_SPDIF="1",
               FINGMI593_FFMPEG_MPEGTS="1", FINGMI593_ANDROID_AUDIO="1")
    if sdk:
        env["ANDROID_NDK_HOME"] = str(sdk.parents[2] / "ndk/30.0.16248370")
    require(not package_only or combined, "Use the unchanged paired native profile")
    modes = (["--package-only"] if package_only else [] if combined
             else ["--android-only" if sdk else "--host-only"])
    subprocess.run(["bash", HERE.parent / "fingmi593-ffmpeg-open-spike.sh",
                    *modes, work / "inputs/open", work / "native"],
                   env=env, check=True)


def host_verify(work):
    library = ctypes.CDLL(str(work / "native/linux-host/libffmpeg.so"))
    find = library.avcodec_find_decoder_by_name
    find.restype = ctypes.c_void_p
    find.argtypes = [ctypes.c_char_p]
    names = re.findall(r'return "(\w+)";', (work / "src/FfmpegLibrary.java").read_text())
    require(len(names) == 16 and all(find(n.encode("ascii")) for n in names), "Missing decoder in TV profile")
    print("FFMPEG_REGISTRY 16/16 (native registration, not a Java video renderer); host only")


def video_library(work, sdk, abi):
    native = work / "native"
    tools = sdk.parents[2] / "ndk/30.0.16248370/toolchains/llvm/prebuilt/linux-x86_64/bin"
    target = {"arm64-v8a": "aarch64-linux-android24", "armeabi-v7a": "armv7a-linux-androideabi24"}[abi]
    output = work / (abi + "-video.so")
    subprocess.run([
        tools / (target + "-clang"), "-std=c17", "-fPIC", "-shared", "-O2", "-fvisibility=hidden",
        "-Wall", "-Wextra", "-Werror", "-Wno-unused-parameter", "-Wno-deprecated-declarations",
        "-I", work / "headers", "-I", native / "ffmpeg-8.1.4", "-I", native / abi, HERE / "video/video-session.c",
        "-Wl,--no-undefined", "-Wl,-z,relro,-z,now", "-Wl,-z,max-page-size=16384",
        "-Wl,-soname,libfingmi593-video.so", "-L", native / abi, "-lffmpeg", "-landroid", "-o", output
    ], check=True)
    header = (work / "headers/androidx_media3_decoder_ffmpeg_TvVideoFrames.h").read_text()
    required = set(re.findall(r"JNICALL (Java_androidx_media3_decoder_ffmpeg_TvVideoFrames_\w+)", header))
    elf = subprocess.check_output([tools / "llvm-readelf", "-W", "-d", "--dyn-syms", output], text=True)
    exported = set(re.findall(r"GLOBAL\s+DEFAULT\s+\d+\s+(Java_\w+)", elf))
    deps = set(re.findall(r"Shared library: \[([^\]]+)\]", elf))
    require(len(required) == 7 and required == exported, "TV FFmpeg JNI mismatch " + abi)
    require({"libffmpeg.so", "libandroid.so"} <= deps <= {"libffmpeg.so", "libandroid.so", "libc.so",
                "libm.so", "libdl.so"}, "Unexpected TV video dependencies " + repr(deps))
    for symbol in ("avcodec_receive_frame", "avcodec_send_packet", "avfilter_graph_config", "av_buffersink_get_frame",
                   "av_buffersrc_add_frame_flags", "ANativeWindow_fromSurface",
                   "ANativeWindow_unlockAndPost", "ANativeWindow_release"):
        require(symbol in elf, "Missing video dependency: " + symbol)
    data = output.read_bytes()
    print("OPEN_TV_VIDEO", abi, "7/7 JNI + Android Window imports", sha256(data).hexdigest())
    return data


def bundle(work, sdk, deps):
    src = work / "inputs/open"
    binary = work / "native"
    manifest = (src / "AndroidManifest.xml").read_text().replace(
        "<manifest />", '<manifest package="androidx.media3.decoder.ffmpeg" '
        'xmlns:android="http://schemas.android.com/apk/res/android">'
        '<uses-sdk android:minSdkVersion="24"/></manifest>')
    payload = {
        "AndroidManifest.xml": manifest.encode(),
        "classes.jar": (work / "classes.jar").read_bytes(),
        "proguard.txt": (src / "proguard-rules.txt").read_bytes() +
                        b"\n-keep class androidx.media3.decoder.ffmpeg.FfmpegAudioRenderer { public <init>(...); }\n" +
                        b"-keep class androidx.media3.decoder.ffmpeg.TvVideoFrames { *; }\n",
        "META-INF/FINGMI-NOTICE.txt": NOTICE.encode(),
        "META-INF/Apache-2.0.txt": (src / "LICENSE").read_bytes(),
        "META-INF/LGPL-2.1.txt": (binary / "ffmpeg-8.1.4/COPYING.LGPLv2.1").read_bytes(),
        "META-INF/ffmpeg.lock": LOCK.read_bytes(),
    }
    for abi in ABIS:
        for name in ("libffmpeg.so", "libffmpegJNI.so"):
            payload[f"jni/{abi}/{name}"] = (binary / abi / name).read_bytes()
        payload[f"jni/{abi}/libfingmi593-video.so"] = video_library(work, sdk, abi)
    result = archive(payload)
    with ZipFile(BytesIO(result)) as aar:
        require(set(aar.namelist()) == set(payload) and all(aar.read(k) == v for k, v in payload.items()),
                "AAR readback mismatch")
        dex = work / "dex"
        dex.mkdir()
        classes = work / "aar-classes.jar"
        classes.write_bytes(aar.read("classes.jar"))
        tool = sdk.parents[2] / "build-tools/37.0.0/d8"
        classpath = [part for jar in deps for part in ("--classpath", jar)]
        subprocess.run([tool, "--min-api", "24", "--lib", sdk, *classpath, "--output", dex, classes], check=True)
        data = (dex / "classes.dex").read_bytes()
        require(data.startswith(b"dex\n") and
                all(("L" + PACKAGE + name + ";").encode() in data
                    for name in ("FfmpegAudioDecoder", "FfmpegAudioRenderer", "FfmpegLibrary",
                                 "TvVideoFrames", "TvVideoDecoder", "TvVideoRenderer", "TvMotion")), "DEX surface")
    out = work / "fingmi593-ffmpeg-audio-open.aar"
    out.write_bytes(result)
    print("OPEN_AUDIO_AAR ARMv7+ARM64 DEX=API24", out.name, len(result), sha256(result).hexdigest())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["host", "android", "combined"])
    parser.add_argument("work", type=Path, help="New output directory")
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--inputs", type=Path, help="Offline directory containing the exact lock tree")
    inputs.add_argument("--fetch", action="store_true", help="Use only the pinned upstream URLs")
    parser.add_argument("--package-only", action="store_true")
    args = parser.parse_args()
    require(not args.package_only or args.mode == "combined", "Package-only requires combined build")
    work = args.work.resolve()
    work.mkdir(mode=0o700)
    sdk = None
    if args.mode in ("android", "combined"):
        sdk = Path(os.environ["ANDROID_HOME"]).resolve() / "platforms/android-37.0/android.jar"
        checked(sdk.read_bytes(), SDK, "Android SDK 37 rev. 2")
    snapshot(args.inputs, work / "inputs")
    deps = compile_java(work, sdk)
    producer(work, sdk, args.mode == "combined", package_only=args.package_only)
    if args.mode in ("host", "combined") and not args.package_only:
        host_verify(work)
        jdk = Path(os.environ["JAVA_HOME"]) / "include" if "JAVA_HOME" in os.environ else None
        if args.mode == "combined" or (jdk and (jdk / "jni.h").is_file()):
            subprocess.run(["bash", HERE / "video/host.sh", work / "native", work / "inputs/google", jdk,
                            work / "packet-test"], check=True)
    if sdk:
        bundle(work, sdk, deps)


if __name__ == "__main__":
    main()
