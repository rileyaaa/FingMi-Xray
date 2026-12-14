"""Build the TV-pinned RTMP client from original source, not an alleged JitPack binary.

Release v3.2.0.m2 (Apache-2.0 at root; embedded librtmp LGPL-2.1-or-later).
Compile the exact upstream CMake source list with TV API 24, 16 KiB alignment,
standard string.h prototypes and an export map from javac. Do not run the
publishing/Gradle scripts or ship host binaries. Preserve the separate source
archive with any future private test redistribution so users can rebuild.
"""
import argparse
from hashlib import sha1, sha256
import json
from pathlib import Path
import re
import runpy
import subprocess
from tempfile import TemporaryDirectory
from urllib.request import build_opener

HERE = Path(__file__).resolve().parent
FF = runpy.run_path(str(HERE / "build-ffmpeg.py"))
archive, checked, require = FF["archive"], FF["checked"], FF["require"]
REPO = "mcxinyu/LibRtmp-Client-for-Android"
COMMIT = "f0f713a1c88f72f62f177d035c38cc88a27be8c5"
LOCK = "4c87640f6e9ea92080f0457ced1edbf1ac482b54991fc0fb85b129750547c497"
BASE = "rtmp-client/src/main/"
JAVA = "java/io/antmedia/rtmp_client/"
ID = "rtmp-client-3.2.0.m2-f0f713a"
PREFIX = "com/fingmi593/source/rtmp-client/3.2.0.m2-f0f713a"
TARGETS = {"armeabi-v7a": "armv7a-linux-androideabi24", "arm64-v8a": "aarch64-linux-android24"}
SO = "librtmp-jni.so"
FLAGS = ["-std=gnu11", "-O2", "-fvisibility=hidden", "-fPIC", "-shared", "-Icpp/librtmp",
         "-include", "string.h", "-DNO_CRYPTO", "-Wl,--no-undefined", "-Wl,-z,relro,-z,now",
         "-Wl,-soname," + SO, "-Wl,-z,max-page-size=16384", "-Wl,--version-script=exports.map"]
POM = b"""<project xmlns="http://maven.apache.org/POM/4.0.0">
  <modelVersion>4.0.0</modelVersion>
  <groupId>com.fingmi593.source</groupId>
  <artifactId>rtmp-client</artifactId>
  <version>3.2.0.m2-f0f713a</version>
  <packaging>aar</packaging>
</project>
"""


def digest(data):
    return sha256(data).hexdigest()


def snapshot(root, seed):
    listing = checked((HERE / "app-rtmp.lock").read_bytes(), LOCK, "RTMP lock")
    entries = {}
    opener = build_opener() if seed is None else None
    for row in listing.decode("ascii").splitlines():
        pin, oid, name = row.split()
        require(name not in entries and not name.startswith("/") and ".." not in name, "Invalid RTMP input")
        if seed is not None:
            path = seed / name
            require(path == path.resolve(strict=True) and path.is_file(), "Invalid RTMP seed")
            data = path.read_bytes()
        else:
            url = f"https://raw.githubusercontent.com/{REPO}/{COMMIT}/{name}"
            with opener.open(url, timeout=45) as stream:
                require(stream.status == 200 and stream.geturl() == url, "Unexpected RTMP response")
                data = stream.read(1024 * 1024)
        checked(data, pin, name)
        require(sha1(b"blob %d\0" % len(data) + data).hexdigest() == oid, "RTMP revision mismatch")
        entries[name] = data
    require(len(entries) == 29, "Wrong RTMP inventory")
    cmake = entries["rtmp-client/CMakeLists.txt"].decode()
    units = sorted(set(re.findall(r"src/main/(cpp/[\w/.-]+\.c)\b", cmake)))
    require(len(units) == 8 and set(units) == {name[len(BASE):] for name in entries
            if name.startswith(BASE) and name.endswith(".c")} and
            "add_definitions(-DNO_CRYPTO)" in cmake and "-Wl,-z,max-page-size=16384" in cmake,
            "Unreviewed RTMP toolchain or source list")
    for key, data in entries.items():
        path = root / key
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(data)
    return entries, units


def javac(root):
    proc = ["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-proc:none",
            "-source", "8", "-target", "8", "-Xlint:-options", "-encoding", "UTF-8", "-d", "classes", "-h", "jni"]
    subprocess.run(proc + [JAVA + "RTMPMuxer.java", JAVA + "RtmpClient.java"], check=True, cwd=root)
    jar = {p.relative_to(root / "classes").as_posix(): p.read_bytes()
           for p in (root / "classes").rglob("*.class")}
    require(set(jar) == {"io/antmedia/rtmp_client/" + key + ".class"
                         for key in ("RTMPMuxer", "RtmpClient", "RtmpClient$RtmpIOException")}, "Class mismatch")
    headers = "\n".join(p.read_text() for p in (root / "jni").glob("*.h"))
    # The pinned native source has a hand-written header using the default
    # javac guard, with additional C bodies of its own. Separate only *our*
    # guards, never suppress those bodies (three muxer entry points).
    (root / "prototypes.h").write_text(headers.replace("_Included_io_antmedia_", "_Checked_io_antmedia_"))
    api = set(re.findall(r"JNICALL (Java_io_antmedia_rtmp_1client_\w+)", headers))
    require(len(api) == 16, "Wrong RTMP API size")
    # Reject prototype mismatches at C compile time. Upstream has one legacy
    # native-only seek export; the Java API doesn't declare it, so don't export it.
    (root / "exports.map").write_text("{ global:\n" + "".join(f" {sym};\n" for sym in sorted(api)) +
                                     "local: *;\n};\n")
    return archive(jar), api


def verify(elf, api, abi):
    exports = set(re.findall(r"GLOBAL\s+DEFAULT\s+\d+\s+(Java_\w+)", elf))
    require(exports == api, "Missing or extra RTMP JNI export")
    require("Library soname: [" + SO + "]" in elf, "Wrong RTMP soname")
    if abi == "host":
        return
    deps = set(re.findall(r"Shared library: \[([^\]]+)\]", elf))
    require({"libc.so", "liblog.so"} <= deps <= {"libc.so", "liblog.so", "libm.so", "libdl.so"},
            "Wrong RTMP dependencies")
    machine = {"arm64-v8a": "AArch64", "armeabi-v7a": "ARM"}[abi]
    require(re.search(r"Machine:\s+" + machine + r"\s", elf), "Wrong RTMP architecture")
    segments = [int(line.split()[-1], 0) for line in elf.splitlines() if line.lstrip().startswith("LOAD ")]
    require(segments and min(segments) >= 16384, "Unaligned RTMP segments")


def compile_native(root, units, api, *, includes=None, ndk=None, abi="host"):
    if abi == "host":
        # Only the host projects the two Android log macros to stderr.
        for name in ("cpp/flvmuxer/xiecc_rtmp.c", "cpp/librtmp-jni.c"):
            path = root / name
            body, n = re.subn(r"__android_log_print\(ANDROID_LOG_[A-Z]+, *LOG_TAG, *__VA_ARGS__\)",
                              "fprintf(stderr, __VA_ARGS__)", path.read_text())
            require(n == 1 and body.count("#include <android/log.h>") == 1, "Changed logging")
            path.write_text(body.replace("#include <android/log.h>", "#include <stdio.h>"))
        cc, readelf = "cc", "readelf"
        flags, libs = ["-I", includes, "-I", includes / "linux"], ["-lm"]
    else:
        tools = ndk / "toolchains/llvm/prebuilt/linux-x86_64/bin"
        cc, readelf = tools / (TARGETS[abi] + "-clang"), tools / "llvm-readelf"
        flags, libs = [], ["-llog", "-lm"]
    out = root / abi
    out.mkdir()
    prototypes = ["-include", "prototypes.h"]
    subprocess.run([cc, *FLAGS, *flags, *prototypes, *units, *libs, "-o", out / SO], cwd=root, check=True)
    elf = subprocess.check_output([readelf, "-W", "-h", "-l", "-d", "--dyn-syms", out / SO], text=True)
    verify(elf, api, abi)
    data = (out / SO).read_bytes()
    print("RTMP_JNI", abi, len(api), digest(data), flush=True)
    return data


def rebuild(out, seed, *, includes=None, sdk=None):
    out.mkdir(mode=0o700)
    with TemporaryDirectory(dir=out) as d:
        entries, units = snapshot(Path(d), seed)
        root = Path(d) / BASE
        jar, api = javac(root)
        if includes is not None:
            compile_native(root, units, api, includes=includes)
            subprocess.run(["java", "-Djava.library.path=host", "-cp", "classes",
                            HERE / "RtmpIdleCheck.java"], cwd=root, check=True)
            return
        checked((sdk / "platforms/android-37.0/android.jar").read_bytes(), FF["SDK"], "SDK37.0")
        ndk = sdk / "ndk/30.0.16248370"
        require(re.search(r"^Pkg\.Revision\s*=\s*30\.0\.16248370\s*$",
                          (ndk / "source.properties").read_text(), re.M), "Wrong NDK")
        archive_files = {"AndroidManifest.xml": entries[BASE + "AndroidManifest.xml"], "classes.jar": jar,
                         "R.txt": b"", "META-INF/rtmp/LICENSE": entries["LICENSE"],
                         "META-INF/rtmp/librtmp/COPYING": entries[BASE + "cpp/librtmp/COPYING"],
                         "META-INF/rtmp/SOURCE": (REPO + "@" + COMMIT + "\n" + LOCK + "\n").encode()}
        for abi in TARGETS:
            archive_files["jni/" + abi + "/" + SO] = compile_native(root, units, api, ndk=ndk, abi=abi)
        sources = archive({**entries, "rebuild/tv-rtmp.py": Path(__file__).read_bytes(),
                           **{"rebuild/" + name: (HERE / name).read_bytes()
                              for name in ("app-rtmp.lock", "build-ffmpeg.py", "RtmpIdleCheck.java")}})
        aar = archive(archive_files)
        for suffix, blob in ((".aar", aar), (".pom", POM), ("-sources.jar", sources)):
            (out / (ID + suffix)).write_bytes(blob)
        record = {"commit": COMMIT, "lock": LOCK, "module": PREFIX, "sha256": digest(aar),
                  "classes": digest(jar), "sources": digest(sources), "pom": digest(POM),
                  "jni": {abi: digest(archive_files["jni/" + abi + "/" + SO]) for abi in TARGETS}}
        (out / "receipt.json").write_text(json.dumps(record, sort_keys=True) + "\n")
        print("RTMP_SOURCE_AAR", json.dumps(record, sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--seed", type=Path)
    source.add_argument("--fetch", action="store_true")
    platform = parser.add_mutually_exclusive_group(required=True)
    platform.add_argument("--host-include", type=Path)
    platform.add_argument("--android-home", type=Path)
    opt = parser.parse_args()
    rebuild(opt.out.resolve(), opt.seed.absolute() if opt.seed else None,
            includes=opt.host_include.resolve() if opt.host_include else None,
            sdk=opt.android_home.resolve() if opt.android_home else None)
