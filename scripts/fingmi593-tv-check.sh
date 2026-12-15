#!/usr/bin/env bash
# Local/CI partial gates only. Only node --runner-exact may install pinned runner tools. No app install, signing or publication.
set -euo pipefail
umask 077
cd -- "$(dirname -- "$0")/.."
work="$(mktemp -d)"
trap 'rm -rf -- "$work"' EXIT
case "${1:-}" in
host)
    policy=tv-extension/src/main/java/com/fingmi593/policy
    testdir=tv-extension/src/test/java/com
    live=app/src/main/java/com/fongmi/android/tv/playback/live
    java -m jdk.compiler/com.sun.tools.javac.Main -source 17 -target 17 -encoding UTF-8 \
        -Xlint:all,-classfile,-options -Werror -proc:none -d "$work/classes" \
        "$policy/"*.java "$testdir/fingmi593/policy/"*.java "$live/LiveSourceAdmission.java" \
        "$testdir/fongmi/android/tv/playback/live/LiveSourceAdmissionContract.java"
    java -cp "$work/classes" com.fingmi593.policy.PolicyContract
    java -cp "$work/classes" com.fongmi.android.tv.playback.live.LiveSourceAdmissionContract
    python3 -I scripts/fingmi593-draft-fixtures.py | java -cp "$work/classes" com.fingmi593.policy.DraftFixtureContract
    java scripts/Fingmi593StrmWiring.java
    python3 -I scripts/settings-trust-save-check/check-editor-limits.py
    python3 -I scripts/settings-trust-save-check/check-phone-ack.py
    python3 -I scripts/settings-trust-save-check/extract-methods.py "$PWD" "$work/EditorProjection.java" --host-owner
    java -m jdk.compiler/com.sun.tools.javac.Main -source 17 -target 17 -encoding UTF-8 \
        -Xlint:all,-classfile,-options -Werror -proc:none -cp "$work/classes" -d "$work/host-editor" \
        "$work/EditorProjection.java" scripts/settings-trust-save-check/host/EditorOwnerContract.java
    java -cp "$work/classes:$work/host-editor" com.fingmi593.tv.EditorOwnerContract
    python3 -I scripts/settings-clear-restart-check/check-live-rules.py
    python3 -I scripts/settings-clear-restart-check/check-phone-draft.py
    python3 -I scripts/live-catalog-ownership-check/check-favorite-lines.py
    python3 -I scripts/live-catalog-ownership-check/check-provider-dialog.py
    python3 -I scripts/live-catalog-ownership-check/check-epg-rows.py
    python3 -I scripts/live-catalog-ownership-check/check-live-publication.py
    python3 -I scripts/live-catalog-ownership-check/check-live-input.py
    python3 -I scripts/live-catalog-ownership-check/check-live-commit.py
    python3 -I scripts/live-catalog-ownership-check/check-live-artwork.py
    python3 -I scripts/live-catalog-ownership-check/check-live-guide-route.py
    python3 -I scripts/live-catalog-ownership-check/check-browse-guide.py
    python3 -I scripts/live-catalog-ownership-check/check-browse-selection.py
    python3 -I scripts/vod-source-ownership-check/check-detail-delivery.py
    python3 -I scripts/vod-source-ownership-check/check-source-identity.py
    python3 -I scripts/vod-source-ownership-check/check-tv-retire.py
    python3 -I scripts/vod-source-ownership-check/check-profile-retirement.py
    python3 -I scripts/vod-source-ownership-check/check-tv-comments.py
    python3 -I scripts/vod-source-ownership-check/check-danmaku-search.py
    python3 -I scripts/vod-source-ownership-check/check-subtitle-pages.py
    python3 -I scripts/vod-source-ownership-check/check-tv-controls.py
    python3 -I scripts/standby-recovery-check/check-entrypoints.py .
    python3 -I scripts/standby-recovery-check/check-tv-updates.py
    python3 -I scripts/standby-recovery-check/check-network-refresh.py
    python3 -I scripts/standby-recovery-check/check-image-wake.py
    python3 -I scripts/standby-recovery-check/check-home-controls.py
    python3 -I scripts/standby-recovery-check/check-home-reload.py
    python3 -I scripts/standby-recovery-check/check-tv-renderer.py
    python3 -I scripts/standby-recovery-check/check-tv-loader-retirement.py
    python3 -I -B scripts/test-fingmi593-media-preflight.py
    python3 -I -B scripts/test-fingmi593-official-agp.py
    python3 -I -B scripts/test-fingmi593-central.py
    ;;
phone)
    nano="$(realpath -e -- "${2:?Pass a local copy of the pinned nanohttpd 2.3.1 jar}")"
    expected="$(awk '$4 == "nanohttpd" { print $1 }' scripts/media-source/app-androidx.lock)"
    [[ $expected =~ ^[a-f0-9]{64}$ && $(sha256sum < "$nano" | cut -d' ' -f1) == "$expected" ]] \
        || { echo 'Check the pinned NanoHTTPD JAR' >&2; exit 1; }
    tv=app/src/leanback/java/com/fongmi/android/tv/ui/dialog
    policy=tv-extension/src/main/java/com/fingmi593/policy
    java -m jdk.compiler/com.sun.tools.javac.Main -source 17 -target 17 -encoding UTF-8 \
        -Xlint:all,-classfile,-options -Werror -proc:none -d "$work/classes" -cp "$nano" \
        "$tv/"{PhonePage,PhoneTransfer}.java \
        "$policy/"{SettingsEpoch,PhoneDraft,DraftInput,ChannelRules,BuiltInStations}.java \
        scripts/settings-trust-save-check/PhoneTransferWitness.java
    python3 -I scripts/mpv-surface-probe/progressive-host-no-inet.py "$(command -v java)" \
        -cp "$work/classes:$nano" com.fongmi.android.tv.ui.dialog.PhoneTransferWitness
    ;;
http)
    : "${FINGMI_TEST_DEPS:?Set to a local directory of the three pinned JARs}"
    deps="$(realpath -e -- "$FINGMI_TEST_DEPS")"
    (cd -- "$deps" && sha256sum -c - <<'SUM'
4039527bd1f2e40b66e20b0e52c689cf56074b938ea02678141495f5160f1047  okhttp-jvm-5.5.1.jar
b97b640557a650d15411f2be29aef558c4e422a83653cb18ba494311dbed18be  okio-jvm-3.18.1.jar
263bdc679e1f62012db7b091796279b6d71cf36f4797a98ff1ace05835f201c8  kotlin-stdlib-2.1.21.jar
SUM
    )
    cp="$deps/okhttp-jvm-5.5.1.jar:$deps/okio-jvm-3.18.1.jar:$deps/kotlin-stdlib-2.1.21.jar"
    tv=app/src/leanback/java/com/fingmi593/tv
    java -m jdk.compiler/com.sun.tools.javac.Main -source 17 -target 17 -encoding UTF-8 \
        -Xlint:all,-classfile,-options -Werror -proc:none -d "$work/classes" -cp "$cp" \
        tv-extension/src/main/java/com/fingmi593/policy/RemoteMediaAddress.java \
        "$tv/"{ScopedHttpRequests,ProtectedStrmReader,ProtectedStrmLoader}.java \
        tv-extension/src/test/java/com/fingmi593/tv/{ScopedHttpRequests,ProtectedStrm,ProtectedStrmLoader}Contract.java
    python3 -I scripts/settings-trust-save-check/check-latency.py "$deps"
    python3 -I scripts/vod-source-ownership-check/check-danmaku-search.py "$cp"
    python3 -I scripts/vod-source-ownership-check/check-subtitle-requests.py "$work/classes:$cp"
    for contract in ScopedHttpRequestsContract ProtectedStrmContract ProtectedStrmLoaderContract; do
        java -cp "$work/classes:$cp" "com.fingmi593.tv.$contract"
    done
    ;;
inputs)
    python3 -I -B - <<'PY'
from pathlib import Path
import runpy
from zipfile import ZipFile

gate = runpy.run_path("scripts/fingmi593-official-agp.py")
entries = gate["read_lock"]((Path("scripts") / gate["LOCK_NAME"]).read_bytes())
# Stage 28 supplies these six files only; do not mark the entire AGP graph present.
need = {("com.android.tools:" + part + ":32.5.3", ext)
        for part in ("repository", "sdklib", "sdk-common") for ext in ("jar", "pom")}
checked, missing = gate["inspect"](Path("m2").absolute(), {key: entries[key] for key in need})
if missing or checked.keys() != need:
    raise SystemExit("Incomplete Maven intake")
print("MAVEN_INPUTS 6/6: byte count and SHA-256 checked; not plugin resolution")
for archive in ("hook-release.aar", "tvbus-release.aar"):
    with ZipFile(Path("app/libs") / archive) as f:
        if "classes.jar" not in f.namelist() or f.testzip() is not None:
            raise SystemExit("Broken inherited AAR: " + archive)
print("INHERITED_AARS 2/2: zip integrity only, not the external Media3/MPV inputs")
PY
    ;;
node)
    : "${ANDROID_HOME:?Preinstalled Android SDK root required}"
    ndk="$ANDROID_HOME/ndk/28.2.13676358"
    cmake="$ANDROID_HOME/cmake/3.22.1/bin"
    if [[ ${2:-} == --runner-exact ]]; then
        : "${RUNNER_TEMP:?Require isolated runner}"
        missing=()
        [[ -f "$ndk/source.properties" ]] || missing+=('ndk;28.2.13676358')
        [[ -x "$cmake/cmake" ]] || missing+=('cmake;3.22.1')
        if (( ${#missing[@]} )); then
            # Only use pre-authorized SDK manager packages. Never answer
            # a license prompt, change SDK platforms or fall back here.
            "$ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager" --sdk_root="$ANDROID_HOME" \
                --install "${missing[@]}" </dev/null
        fi
        grep -E '^Pkg\.Revision[[:space:]]*=[[:space:]]*28\.2\.13676358$' "$ndk/source.properties"
        # SDK manager's CMake build may report its Android git suffix.
        if [[ -r "$cmake/../source.properties" ]]; then
            grep -E '^Pkg\.Revision[[:space:]]*=[[:space:]]*3\.22\.1$' "$cmake/../source.properties"
        else
            grep -Fq 'path="cmake;3.22.1"' "$cmake/../package.xml"
        fi
        "$cmake/cmake" --version | grep -E '^cmake version 3\.22\.1(-[[:alnum:].-]+)?$'
        echo 'NODE_EXACT: NDK r28c / CMake 3.22.1'
    elif [[ ! -x "$cmake/cmake" || ! -f "$ndk/build/cmake/android.toolchain.cmake" ]]; then
        # Same C++17 source, independent link probe on a stock Ubuntu runner.
        # Do not change the app's Gradle settings or claim the historical toolchain.
        ndk="$ANDROID_HOME/ndk/30.0.16248370"
        cmake="$ANDROID_HOME/cmake/3.31.5/bin"
        echo 'NODE_DIAGNOSTIC: NDK r30 / CMake 3.31.5, not the historical r28c / 3.22.1 link'
    fi
    if [[ ! -x "$cmake/cmake" || ! -x "$cmake/ninja" || ! -f "$ndk/build/cmake/android.toolchain.cmake" ]]; then
        echo 'BLOCKED_NODE: missing preinstalled NDK or CMake' >&2
        exit 2
    fi
    sha256sum -c - <<'SUM'
2c591838e691f3d0f18f4c5e4232a75f467a08cea33d8637aa6ea5a8d47bc416  nodejs/src/main/jniLibs/arm64-v8a/libnode.so
e9a2f2e6489398fb8968134f75ed385e27563ff2c56ec614b224d354e298511b  nodejs/src/main/jniLibs/armeabi-v7a/libnode.so
SUM
    for abi in armeabi-v7a arm64-v8a; do
        "$cmake/cmake" -S nodejs/src/main/cpp -B "$work/$abi" -G Ninja \
            -DCMAKE_MAKE_PROGRAM="$cmake/ninja" -DCMAKE_TOOLCHAIN_FILE="$ndk/build/cmake/android.toolchain.cmake" \
            -DANDROID_ABI="$abi" -DANDROID_PLATFORM=android-24 -DCMAKE_BUILD_TYPE=Release -DCMAKE_CXX_STANDARD=17
        "$cmake/cmake" --build "$work/$abi" --target nodebridge
        so="$work/$abi/libnodebridge.so"
        if [[ $abi = arm64-v8a ]]; then arch=AArch64; else arch=ARM; fi
        readelf -h "$so" | grep -E "Machine:[[:space:]]+$arch[[:space:]]*$"
        readelf -d "$so" | grep -F '(NEEDED)' | grep -F '[libnode.so]'
        readelf -lW "$so" | awk '$1=="LOAD" {count++;if($NF!="0x4000")bad=1} END {exit bad||!count}'
        sha256sum "$so"
        echo "NODE_LINK $abi API24 16KiB; not an installed runtime"
    done
    ;;
standby)
    : "${ANDROID_HOME:?Preinstalled Android SDK root required}"
    jar="$ANDROID_HOME/platforms/android-37.0/android.jar"
    if [[ ! -f $jar || ! -x $ANDROID_HOME/build-tools/37.0.0/d8 ]]; then
        echo 'BLOCKED_STANDBY_DEX: pinned API 37.0 or Build Tools 37.0.0 absent. Installed platforms:'
        ls -1 "$ANDROID_HOME/platforms"
        exit 2
    fi
    # Record preinstalled execution prerequisites, not an emulator pass.
    # Never provision an image, change KVM permissions or contact an adb device.
    python3 -I -B - "$ANDROID_HOME" <<'PY'
from pathlib import Path
import os
import sys
sdk = Path(sys.argv[1])
images = [p for p in (sdk / "system-images").glob("android-*/*/x86_64/system.img")
          if p.is_file() and p.stat().st_size > 0]
print("TV_ART_PREREQUISITES",
      "emulator=" + str(os.access(sdk / "emulator/emulator", os.X_OK)),
      "adb=" + str(os.access(sdk / "platform-tools/adb", os.X_OK)),
      "kvm_rw=" + str(os.access("/dev/kvm", os.R_OK | os.W_OK)),
      "x86_64_images=" + str(len(images)), "ART_NOT_RUN")
PY
    bash scripts/standby-recovery-check/replay.sh "$JAVA_HOME" "$ANDROID_HOME" "$work/replay"
    python3 -I -B scripts/fingmi593-tv-resources.py "$ANDROID_HOME/build-tools/37.0.0"
    ;;
*) echo 'Usage: bash scripts/fingmi593-tv-check.sh host|phone|http|inputs|node|standby' >&2; exit 2 ;;
esac
