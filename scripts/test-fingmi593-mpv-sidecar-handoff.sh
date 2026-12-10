#!/usr/bin/env bash
# Local producer tasks only: test ZIP inputs / no AGP, APK, signing, account or network work.
set -euo pipefail
umask 077
export LC_ALL=C
if [[ $# != 4 || -z ${JAVA_HOME:-} || $(uname -s) != Linux || $(uname -m) != x86_64 ]]; then
  echo 'Usage: JAVA_HOME=<JDK21> test-fingmi593-mpv-sidecar-handoff.sh GRADLE_ZIP NDK_R30 VERIFIED_TAGGED_ANDROID_LINK NEW_EXTERNAL_OUT' >&2
  exit 2
fi
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
zip=$(realpath -e -- "$1")
ndk=$(realpath -e -- "$2")
proof=$(realpath -e -- "$3")
out=$(realpath -m -- "$4")
case "$out" in "$root"|"$root"/*) echo 'Use a new output directory outside the checkout' >&2;exit 2;;esac
test ! -e "$out"
hash=acd53f1edaf02f1a8ff99879f8a34b302661a057d9b063ae9e35b552f804d20a
grep -Fxq "distributionSha256Sum=$hash" "$root/gradle/wrapper/gradle-wrapper.properties"
printf '%s  %s\n' "$hash" "$zip" | sha256sum -c --status
grep -Fxq 'Pkg.Revision = 30.0.16248370' "$ndk/source.properties"
grep -Fxq 'commonsCompress = "1.28.0"' "$root/gradle/libs.versions.toml"
(cd "$proof"; sha256sum -c --status SHA256SUMS)
mkdir "$out"
unzip -q -- "$zip" -d "$out/tool"
tool="$ndk/toolchains/llvm/prebuilt/linux-x86_64/bin"
export GRADLE_USER_HOME="$out/gradle-home"
g="$out/tool/gradle-9.7.1/bin/gradle"
mkdir -p "$out/source-test/buildSrc/src/main"
cp -R -- "$root/buildSrc/src/main/groovy" "$out/source-test/buildSrc/src/main/"
cat > "$out/c-link-fixture.c" <<'C'
// This file is *only* a harmless linker/ELF fixture, not an MPV Java/JNI player or a replacement AAR.
extern unsigned long mpv_client_api_version(void);
extern unsigned avutil_version(void);
unsigned long test_native_dependencies(void) { return mpv_client_api_version() ^ avutil_version(); }
C
for abi in armeabi-v7a arm64-v8a; do
  case "$abi" in armeabi-v7a) target=armv7a-linux-androideabi24;;arm64-v8a) target=aarch64-linux-android24;;esac
  "$tool/llvm-nm" -D --defined-only "$proof/$abi/libmpv.so" >"$out/$abi.exports"
  grep -Eq '^.* mpv_fingmi593_render_owned_frame$' "$out/$abi.exports"
  "$tool/clang" --target="$target" -shared -fPIC -O2 -Wall -Wextra -Werror "$out/c-link-fixture.c" \
    -L"$proof/$abi" -lmpv -lffmpeg -Wl,-soname,libplayer.so -Wl,--no-undefined \
    -Wl,-z,max-page-size=16384 -o "$out/$abi-test-libplayer.so"
done
python3 -I - "$out" "$proof" <<'PY'
import hashlib
import json
import os
from pathlib import Path
import sys
from zipfile import ZipFile, ZIP_STORED

out, proof = map(Path, sys.argv[1:])
abis = ("arm64-v8a", "armeabi-v7a")
mpv, ffmpeg, aux = ("lib-mpvplayer-release.aar", "lib-decoder-ffmpeg-release.aar", "media-auxiliary-test-only.aar")
extra_aar = "media-duplicate-test-only.aar"
scenarios = ("complete", "missing-aux", "renamed", "corrupt", "duplicate-aux", "wrong-aux-abi")
for scenario in scenarios:
    where = out / scenario
    where.mkdir()
    keep = (mpv, ffmpeg, aux) if scenario != "missing-aux" else (mpv, ffmpeg)
    if scenario == "duplicate-aux":
        keep = (*keep, extra_aar)
    for file in keep:
        destination = where / file
        if scenario != "complete" and not (scenario in ("renamed", "wrong-aux-abi") or file == extra_aar):
            os.link(out / "complete" / file, destination)
            continue
        if scenario == "renamed" and file != mpv or scenario == "wrong-aux-abi" and file != aux:
            os.link(out / "complete" / file, destination)
            continue
        with ZipFile(destination, "w", compression=ZIP_STORED) as archive:
            for abi in abis:
                values = {
                    mpv: [("libmpv.so", proof / abi / "libmpv.so"),
                          ("libc++_shared.so", proof / abi / "libc++_shared.so"),
                          ("libplayer.so", (proof / abi / "libfingmi593-owned-stream.so") if scenario == "renamed"
                           else out / f"{abi}-test-libplayer.so")],
                    ffmpeg: [(n, proof / abi / n) for n in ("libffmpeg.so", "libffmpegJNI.so")],
                    aux: [(n, proof / ("armeabi-v7a" if scenario == "wrong-aux-abi" else abi) / n)
                          for n in ("libass.so", "libplacebo.so")],
                    extra_aar: [("libass.so", proof / abi / "libass.so")],
                }[file]
                for name, source in values:
                    archive.write(source, f"jni/{abi}/{name}")
    def digest(p):
        with p.open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest()
    receipt = json.dumps({
        "schema": 1, "tv_source": "cdc311120b03c310f8b475ae89108b6e178a052d",
        "source_receipt": "disposable native graph fixture; missing complete Media3 and real libplayer API",
        "archives": [{"file": n, "sha256": digest(where / n)} for n in sorted(keep)],
    }, sort_keys=True).encode()
    (where / "fingmi593-media-inputs.json").write_bytes(receipt)
    (where / "fixture.sha256").write_text(hashlib.sha256(receipt).hexdigest())
    if scenario == "corrupt":
        (where / aux).unlink()  # don't change the hard-linked verified source.
        with (out / "complete" / aux).open("rb") as src, (where / aux).open("wb") as dst:
            import shutil
            shutil.copyfileobj(src, dst)
            dst.write(b"TEST ONLY altered after approval")
PY
cat > "$out/source-test/settings.gradle" <<'GRADLE'
rootProject.name = 'fingmi593-mpv-native-stage-test'
GRADLE
cat > "$out/source-test/buildSrc/build.gradle" <<'GRADLE'
plugins { id 'groovy' }
dependencies {
    implementation gradleApi()
    implementation localGroovy()
    implementation fileTree(dir: new File(gradle.gradleHomeDir, 'lib'),
            include: ['commons-compress-1.28.0.jar', 'commons-io-*.jar', 'commons-codec-*.jar', 'commons-lang3-*.jar'])
}
GRADLE
cat > "$out/source-test/build.gradle" <<'GRADLE'
import com.fongmi.gradle.MpvSidecarHandoff
import com.fongmi.gradle.PrepareRuntimeTask
import com.fongmi.gradle.VerifyMpvNativeTask

def sample = new File(providers.gradleProperty('inputFixture').get())
def manifest = new File(sample,'fingmi593-media-inputs.json')
def digest = new File(sample,'fixture.sha256').text
def inputs = fileTree(sample) { include '*.aar' }
def mpv = new File(sample,'lib-mpvplayer-release.aar')
def ffmpeg = new File(sample,'lib-decoder-ffmpeg-release.aar')
def abis = ['arm64-v8a', 'armeabi-v7a']
tasks.register('verifyHost', VerifyMpvNativeTask) {
    mpvArchive.set(mpv)
    ffmpegArchive.set(ffmpeg)
    it.abis.set(abis)
    mpvHandoffReceipt.set(manifest)
    mpvHandoffApproval.set(digest)
    mpvHandoffArchives.from(inputs)
}
abis.each { String arch ->
    tasks.register(arch == 'arm64-v8a' ? 'stageArm64' : 'stageArm32', PrepareRuntimeTask) {
        module.set('mpv')
        abi.set(arch)
        versionCode.set(1)
        versionName.set('fixture-only')
        inputArchive.set(mpv)
        ffmpegAar.set(ffmpeg)
        mpvHandoffReceipt.set(manifest)
        mpvHandoffApproval.set(digest)
        mpvHandoffArchives.from(inputs)
        outputDirectory.set(layout.buildDirectory.dir("only-test/${sample.name}/${arch}"))
    }
}
tasks.register('probeExactNames') {
    doLast { MpvSidecarHandoff.inspect(manifest, digest, inputs.files, 'arm64-v8a') }
}
GRADLE
run_case() {
  "$g" --offline --console=plain --max-workers=2 --project-dir "$out/source-test" \
    -PinputFixture="$out/$1" "${@:2}"
}
run_case complete verifyHost stageArm64 stageArm32 >"$out/positive.log" 2>&1 || { cat "$out/positive.log"; exit 1; }
for case in missing-aux duplicate-aux corrupt wrong-aux-abi renamed; do
  command=stageArm64
  case "$case" in
    missing-aux) failure='missing native dependency libass.so';;
    duplicate-aux) failure='ambiguous native dependency libass.so';;
    corrupt) failure='approved archive content changed';;
    wrong-aux-abi) failure='ELF ABI mismatch for arm64-v8a';;
    renamed) failure='wrong or renamed library libplayer.so'; command=probeExactNames;;
  esac
  if run_case "$case" "$command" >"$out/$case.log" 2>&1;then
    echo "Invalid dependency accepted: $case" >&2; exit 1
  fi
  grep -F "$failure" "$out/$case.log"
  test ! -e "$out/source-test/build/only-test/$case/arm64-v8a/assets/runtime.json"
done
if run_case missing-aux verifyHost >"$out/host-missing-aux.log" 2>&1; then
  echo 'Leanback host admitted the same incomplete set its sidecar refused' >&2; exit 1
fi
grep -F 'missing native dependency libass.so' "$out/host-missing-aux.log"
python3 -I - "$out" <<'PY'
import hashlib
import json
from pathlib import Path
import sys

base = Path(sys.argv[1])
for abi in ("arm64-v8a", "armeabi-v7a"):
    directory = base / "source-test/build/only-test/complete" / abi
    metadata = json.loads((directory / "assets/runtime.json").read_text())
    proof = json.loads((directory / "verification/mpv-native-handoff.json").read_text())
    assert proof["abi"] == metadata["abi"] == abi
    assert metadata["compatibilityId"] == "mpv-jni-ffmpeg-shared-v1"
    assert set(metadata["hostLibraries"]) == {"libc++_shared.so"}
    assert dict(proof["sidecarLibraries"]) == {Path(row["path"]).name: row["sha256"] for row in metadata["files"]}
    assert proof["mediaReceiptSha256"] == (base / "complete/fixture.sha256").read_text()
    assert proof["hostLibraries"]["libc++_shared.so"] == metadata["hostLibraries"]["libc++_shared.so"]
    assert set(proof["hostLibraries"]) == {"libc++_shared.so", "libffmpeg.so", "libplacebo.so", "libass.so"}
    libs = directory / "lib" / abi
    assert set(p.name for p in libs.iterdir()) == {"libmpv.so", "libplayer.so"}
    for library, expected in proof["sidecarLibraries"].items():
        with (libs / library).open("rb") as stream:
            assert hashlib.file_digest(stream, "sha256").hexdigest() == expected
    assert not (directory / "assets/mpv-native-handoff.json").exists()
    print("PASS verified locked host/sidecar split and unmodified runtime metadata shape", abi)
assert not list(base.rglob("*.apk")), "no APK is produced"
PY
echo 'PASS genuine Gradle native tasks + real checked tagged ARM runtime: two ABI staging cases and six denials; no APK or signature'
