#!/usr/bin/env bash
# Linux x86_64 libmpv fixture only. The optional HTTP path also denies IP sockets.
set -euo pipefail
if [[ ( $# < 7 || $# > 9 ) || $(uname -s) != Linux || $(uname -m) != x86_64 ]]; then
  printf 'usage: %s JDK21 SDK37_ANDROID_JAR COMMON_AAR DATASOURCE_AAR ANDROID_ALL_14_JAR GRADLE_GUAVA_JAR VERIFIED_DEB_DIRECTORY [VERIFIED_HTTP_DIRECTORY [TRUSTED_SOURCE_MPV_OUTPUT]]\n' "$0" >&2
  exit 2
fi
jdk=$(realpath -- "$1")
sdk=$(realpath -- "$2")
common=$(realpath -- "$3")
data=$(realpath -- "$4")
android=$(realpath -- "$5")
guava=$(realpath -- "$6")
packages=$(realpath -- "$7")
here=$(cd -- "$(dirname -- "$0")" && pwd)
root=$(cd -- "$here/../.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
verify() {
  local expected=$1 path=$2 actual
  actual=$(sha256sum -- "$path") || exit 2
  if [[ ${actual:0:64} != "$expected" ]]; then
    printf 'Unrecognized test input: %s\n' "$(basename -- "$path")" >&2
    exit 2
  fi
}
verify bf1b4387cc7ca94fc6ef684f040d9d16fbf16248e181819f020736ea2053f177 "$sdk"
verify 50813cf219c7c93ed8a32a750891ca6d1280729ecf7a90c49567adacd67ef31b "$common"
verify 490fd23c7562a6a1183d63bf854b291ae3a77dce5a151450aa1937148c80c60b "$data"
verify 6be2218c6a53fe3c57bc22ebdc723edcb7270a8a6f187545708aa5c0ed813977 "$android"
verify 958a035b74ff6c7d0cdff9c384524b645eb618f7117b60e1ee915f9cffd0e716 "$guava"
mkdir "$tmp/runtime"
while read -r sha package; do
  cp -- "$packages/$package.deb" "$tmp/"
  verify "$sha" "$tmp/$package.deb"
  dpkg-deb -x "$tmp/$package.deb" "$tmp/runtime"
done <<'DEBS'
62e6dca41f7b28a6d5e28ce9e15ebb7c27dae0f0b194df4715816ab0720e49a4 libmpv2
4e9e970a912b60bccdd69800acafa50eed0d18a0a95f67019b3336d081650b98 libmpv-dev
c0ba25b8fa478fabbeccfd97ddc2ef06f55eeb9b0274aae1f343a4fe59e10ea2 libmujs3
94315c693da499bb61ee613741f286547f24c3c96dea39496ba5306cddce2087 liblua5.2-0
eb772a1649d900ac46ffeab61a8b911e81d571f88ef5dcd0eed9aad5b45b003e libuchardet0
4ddb8b7c9cafbea65b65727dbba207e3a33c08457ef6c179b23296cb9d5b52dc libsndio7.0
651685e081f51e16447bdd44c4d3cded9a3f64a0993b6a65a55bc0a566bd81d7 libsixel1
0ed2b236615b7dabee911e66152b3fb61572e6305811a9646cb4ef9828e3b78e libva-wayland2
DEBS
localLib="$tmp/runtime/usr/lib/x86_64-linux-gnu"
include="$tmp/runtime/usr/include"
verify a6209320c6f0d216747ab661d487e3d359bc1ba172467b8685629512f27f12b9 "$localLib/libmpv.so.2"
verify 188e58b6d14383e15a5dffdc4ecebbdfbf2e412b9c099ff21b571f747a8ce32d "$include/mpv/stream_cb.h"
c++ -std=c++17 -O2 -Wall -Wextra -Werror -I "$include" "$here/MpvOwnedEventReceiptTest.cpp" -o "$tmp/event-order"
"$tmp/event-order"
env LD_LIBRARY_PATH="$localLib" ldd "$localLib/libmpv.so.2" > "$tmp/direct-dependencies"
if grep -F 'not found' "$tmp/direct-dependencies"; then exit 2; fi
unzip -p "$common" classes.jar > "$tmp/common.jar"
unzip -p "$data" classes.jar > "$tmp/datasource.jar"
flags=(-std=c++17 -shared -fPIC -O2 -Wall -Wextra -Werror -I "$jdk/include" -I "$jdk/include/linux" -I "$include" -Wl,-z,defs)
c++ "${flags[@]}" "$here/MpvProgressiveStreamCallbacksHost.cpp" -o "$tmp/callbacks-only.so"
if readelf -d "$tmp/callbacks-only.so" | grep -F 'libmpv'; then exit 2; fi
cc -shared -fPIC -O2 -Wall -Wextra -Werror -I "$jdk/include" -I "$jdk/include/linux" \
   -o "$tmp/host-properties.so" "$here/progressive-host-properties.c"
classpath="$tmp/common.jar:$tmp/datasource.jar:$guava"
"$jdk/bin/javac" --release 17 -encoding UTF-8 -Xlint:all,-classfile -Werror -cp "$sdk:$classpath" -d "$tmp/classes" -h "$tmp/jni" \
   "$root/app/src/leanback/java/com/fingmi593/tv/"{MpvProgressiveInput,MpvOwnedBridge}.java "$here/MpvProgressiveStreamHostTest.java"
contract="$tmp/jni/com_fingmi593_tv_MpvOwnedBridge.h"
native=("$here/MpvProgressiveStreamHost.cpp" "$here/MpvAndroidOwnedBinding.cpp" "$here/MpvOwnedBridgeJni.cpp")
c++ "${flags[@]}" -include "$contract" "${native[@]}" -L "$localLib" -lmpv -o "$tmp/actual.so"
# Real libmpv with its fixture entry point but no negotiated Java owner interface.
c++ "${flags[@]}" "${native[@]:0:2}" -L "$localLib" -lmpv -o "$tmp/legacy-contract.so"
args=(-Xcheck:jni -cp "$tmp/classes:$android:$classpath" com.fingmi593.tv.MpvProgressiveStreamHostTest "$tmp/host-properties.so")
timeout -k 2 30 "$jdk/bin/java" "${args[@]}" "$tmp/callbacks-only.so" callbacks-only
env LD_LIBRARY_PATH="$localLib" timeout -k 2 30 "$jdk/bin/java" "${args[@]}" "$tmp/actual.so"
env LD_LIBRARY_PATH="$localLib" timeout -k 2 30 python3 -I "$here/progressive-host-no-inet.py" \
  "$jdk/bin/java" "${args[@]}" "$tmp/actual.so" typed-owner
env LD_LIBRARY_PATH="$localLib" timeout -k 2 30 python3 -I "$here/progressive-host-no-inet.py" \
  "$jdk/bin/java" "${args[@]}" "$tmp/legacy-contract.so" missing-owner-contract

if [[ $# -ge 8 ]]; then
  http=$(realpath -- "$8")
  httpAar="$http/media3-datasource-okhttp-1.11.1.aar"
  httpJar="$http/okhttp-jvm-5.5.1.jar"
  okio="$http/okio-jvm-3.18.1.jar"
  kotlin="$http/kotlin-stdlib-2.1.21.jar"
  failureaccess="$http/failureaccess-1.0.3.jar"
  verify e34237025865cc24168fcc9653d52ce66ad92d2cfdd2068e751a919846b76908 "$httpAar"
  verify 4039527bd1f2e40b66e20b0e52c689cf56074b938ea02678141495f5160f1047 "$httpJar"
  verify b97b640557a650d15411f2be29aef558c4e422a83653cb18ba494311dbed18be "$okio"
  verify 263bdc679e1f62012db7b091796279b6d71cf36f4797a98ff1ace05835f201c8 "$kotlin"
  verify cbfc3906b19b8f55dd7cfd6dfe0aa4532e834250d7f080bd8d211a3e246b59cb "$failureaccess"
  unzip -p "$httpAar" classes.jar > "$tmp/datasource-okhttp.jar"
  httpClasspath="$classpath:$tmp/datasource-okhttp.jar:$httpJar:$okio:$kotlin:$failureaccess"
  "$jdk/bin/javac" --release 17 -encoding UTF-8 -Xlint:all,-classfile -Werror -cp "$tmp/classes:$sdk:$httpClasspath" -d "$tmp/classes" \
    "$root/app/src/leanback/java/com/fingmi593/tv/MpvOwnerHttpInput.java" \
    "$root/app/src/main/java/com/fongmi/android/tv/player/media/"{PlaybackNetworkScope,ConcatenatingUrl}.java \
    "$root/tv-extension/src/main/java/com/fingmi593/policy/RemoteMediaAddress.java" \
    "$root/catvod/src/main/java/com/github/catvod/utils/"{Auth,Crypto}.java \
    "$here/"{MpvOwnerHttpInputTest,MpvOwnedRangeContractTest}.java
  env LD_LIBRARY_PATH="$localLib" timeout -k 2 30 python3 -I "$here/progressive-host-no-inet.py" \
    "$jdk/bin/java" -Xcheck:jni -cp "$tmp/classes:$android:$httpClasspath" \
    com.fingmi593.tv.MpvOwnerHttpInputTest "$tmp/host-properties.so" "$tmp/actual.so"
  timeout -k 2 30 python3 -I "$here/progressive-host-no-inet.py" \
    "$jdk/bin/java" -Xcheck:jni -cp "$tmp/classes:$android:$httpClasspath" \
    com.fingmi593.tv.MpvOwnedRangeContractTest "$tmp/host-properties.so"
fi

if [[ $# == 9 ]]; then
  producer=$(realpath -e -- "$9")
  verify ee21092a5ee427353392360929dc64645c54479aefdb5babc5cfbb5fad626209 "$producer/source-inputs/mpv-0.41.0.tar.gz"
  verify 8155bdaf6640bfcec206d543a152832d1737a225eb64edf7d9e4f912f0f04bac "$producer/ffmpeg/ffmpeg-8.1.4.tar.xz"
  sourceLib="$producer/linux-host/prefix/lib"
  sourceFfmpeg="$producer/ffmpeg/linux-host"
  hdr="$producer/src/mpv-0.41.0/include"
  verify 3c073236a09cb456c6e80587d5523c8771c32fb22ca014e0f99cc3d43905b75c "$hdr/mpv/client.h"
  verify 188e58b6d14383e15a5dffdc4ecebbdfbf2e412b9c099ff21b571f747a8ce32d "$hdr/mpv/stream_cb.h"
  c++ -std=c++17 -shared -fPIC -O2 -Wall -Wextra -Werror -I "$jdk/include" -I "$jdk/include/linux" -I "$hdr" \
    -Wl,-z,defs -include "$contract" "${native[@]}" \
    -L "$sourceLib" -lmpv -o "$tmp/source-built.so"
  env LD_LIBRARY_PATH="$sourceLib:$sourceFfmpeg" ldd -r "$tmp/source-built.so" >"$tmp/source-dependencies"
  if grep -Eq 'not found|undefined symbol' "$tmp/source-dependencies"; then exit 2; fi
  grep -Fq "$sourceLib/libmpv.so.2" "$tmp/source-dependencies"
  grep -Fq "$sourceFfmpeg/libffmpeg.so" "$tmp/source-dependencies"
  env LD_LIBRARY_PATH="$sourceLib:$sourceFfmpeg" timeout -k 2 30 python3 -I "$here/progressive-host-no-inet.py" \
    "$jdk/bin/java" -Xcheck:jni -cp "$tmp/classes:$android:$httpClasspath" \
    com.fingmi593.tv.MpvOwnerHttpInputTest "$tmp/host-properties.so" "$tmp/source-built.so"
  env LD_LIBRARY_PATH="$sourceLib:$sourceFfmpeg" timeout -k 2 30 python3 -I "$here/progressive-host-no-inet.py" \
    "$jdk/bin/java" "${args[@]}" "$tmp/source-built.so" typed-owner
  env LD_LIBRARY_PATH="$sourceLib:$sourceFfmpeg" timeout -k 2 30 python3 -I "$here/progressive-host-no-inet.py" \
    "$jdk/bin/java" "${args[@]}" "$tmp/source-built.so" owned-event
  if [[ -f "$producer/OWNED_SEGMENT_MODE" && $(cat "$producer/OWNED_SEGMENT_MODE") == 1 ]]; then
    pin=$(awk '$2=="mpv-surface-probe/mpv-v0.41.0-owned-segment-policy.patch"&&NF==2{print $1}' "$producer/MPV_SOURCE_PATCH_SHA256SUMS")
    [[ "$pin" =~ ^[a-f0-9]{64}$ ]]
    verify "$pin" "$here/mpv-v0.41.0-owned-segment-policy.patch"
    env LD_LIBRARY_PATH="$localLib" timeout -k 2 30 python3 -I "$here/progressive-host-no-inet.py" \
      "$jdk/bin/java" -Xcheck:jni -cp "$tmp/classes:$android:$httpClasspath" \
      com.fingmi593.tv.MpvOwnerHttpInputTest "$tmp/host-properties.so" "$tmp/actual.so" edl-policy-missing
    env LD_LIBRARY_PATH="$sourceLib:$sourceFfmpeg" timeout -k 2 30 python3 -I "$here/progressive-host-no-inet.py" \
      "$jdk/bin/java" -Xcheck:jni -cp "$tmp/classes:$android:$httpClasspath" \
      com.fingmi593.tv.MpvOwnerHttpInputTest "$tmp/host-properties.so" "$tmp/source-built.so" owned-edl
  fi
  if [[ -n ${FINGMI593_RENDER_NDK_HOME:-} ]]; then
    # Optional render join: only the exact patched native source can satisfy the frame symbol.
    ndk=$(realpath -e -- "$FINGMI593_RENDER_NDK_HOME")
    grep -Fxq 'Pkg.Revision = 30.0.16248370' "$ndk/source.properties"
    test "$(cat "$producer/HOST_EGL_MODE")" = 1
    test "$(cat "$producer/FRAME_TAG_MODE")" = 1
    for input in mpv-v0.41.0-owned-frame.patch fingmi593_owned_frame.h; do
      pin=$(awk -v name="mpv-surface-probe/$input" '$2==name&&NF==2{print $1}' "$producer/MPV_SOURCE_PATCH_SHA256SUMS")
      [[ "$pin" =~ ^[a-f0-9]{64}$ ]]
      verify "$pin" "$here/$input"
    done
    cmp "$here/fingmi593_owned_frame.h" "$hdr/mpv/fingmi593_owned_frame.h"
    hostIncludes="$tmp/host-egl"
    mkdir "$hostIncludes"
    cp -R "$ndk/toolchains/llvm/prebuilt/linux-x86_64/sysroot/usr/include/"{EGL,GLES2,KHR} "$hostIncludes/"
    c++ -std=c++17 -shared -fPIC -O2 -Wall -Wextra -Werror -DFINGMI593_PROVEN_SCRIPTLESS=1 \
      -I "$jdk/include" -I "$jdk/include/linux" -I "$hostIncludes" -I "$hdr" \
      -Wl,-z,defs "$here/MpvOwnedRenderHost.cpp" -L "$sourceLib" -lmpv \
      -l:libEGL.so.1 -l:libGLESv2.so.2 -ldl -o "$tmp/owned-render.so"
    env LD_LIBRARY_PATH="$sourceLib:$sourceFfmpeg" ldd -r "$tmp/owned-render.so" >"$tmp/render-link"
    if grep -Eq 'not found|undefined symbol' "$tmp/render-link"; then exit 2; fi
    grep -Fq "$sourceLib/libmpv.so.2" "$tmp/render-link"
    grep -Fq "$sourceFfmpeg/libffmpeg.so" "$tmp/render-link"
    "$jdk/bin/javac" --release 17 -encoding UTF-8 -Xlint:all,-classfile -Werror \
      -cp "$tmp/classes:$sdk:$httpClasspath" -d "$tmp/classes" "$here/MpvOwnedRenderHostTest.java"
    for color in red lime;do
      ffmpeg -nostdin -hide_banner -loglevel error -f lavfi -i "color=c=$color:s=160x96:r=25:d=2.4" \
         -threads 1 -an -c:v mpeg4 -bf 0 -g 1 -q:v 3 "$tmp/$color.mkv"
    done
    # Different colors (not video colors) in two real ASS tracks with the
    # same baseline cue times. The official selection IDs are asserted by the test.
    font=${FINGMI593_RENDER_FONT:-/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf}
    verify 57f73e11f51999432bf7ab22ce55b6f945d5eca1bf824404cfa9ec2e3718c84e "$font"
    make_ass() {
      local color=$1 align=$2 word=$3
      cat <<ASS
[Script Info]
ScriptType: v4.00+
PlayResX: 160
PlayResY: 96

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,DejaVu Sans,16,&H00${color},&H00${color},&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,1,0,${align},6,6,10,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:00.56,0:00:00.96,Default,,0,0,0,,${word}
ASS
    }
    make_ass FFFF00 2 Primary > "$tmp/primary.ass"
    make_ass 00FFFF 8 Secondary > "$tmp/secondary.ass"
    ffmpeg -nostdin -hide_banner -loglevel error -i "$tmp/red.mkv" -i "$tmp/primary.ass" -i "$tmp/secondary.ass" \
      -map 0:v:0 -map 1:s:0 -map 2:s:0 -c copy -attach "$font" \
      -metadata:s:t mimetype=application/x-truetype-font "$tmp/dual.mkv"
    timeout -k 2 45 env LD_LIBRARY_PATH="$sourceLib:$sourceFfmpeg" EGL_PLATFORM=surfaceless LIBGL_ALWAYS_SOFTWARE=1 \
      GALLIUM_DRIVER=llvmpipe python3 -I "$here/progressive-host-no-inet.py" "$jdk/bin/java" -Xcheck:jni \
      -cp "$tmp/classes:$android:$httpClasspath" com.fingmi593.tv.MpvOwnedRenderHostTest \
      "$tmp/host-properties.so" "$tmp/source-built.so" "$tmp/owned-render.so" "$tmp/red.mkv" "$tmp/lime.mkv" "$tmp/dual.mkv"
  fi
  printf '%s\n' 'Source-built 0.41 host runtime and FFmpeg loaded from the verified local producer.'
fi
