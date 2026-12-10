#!/usr/bin/env bash
# Rebuild checked libbluray/UDF/JNI; observe only a locally authored synthetic title.
set -euo pipefail
umask 077
here=$(cd -- "$(dirname -- "$0")" && pwd)
root=$(cd -- "$here/../.." && pwd)
if [[ $# != 11 ]]; then
  echo "usage: $0 NDK_R30 JBR21 SDK37_ROOT VERIFIED_MEDIA3_DIR GUAVA_JAR VERIFIED_HTTP_DEPS BLURAY_TAR UDF_TAR PYCDLIB_WHEEL PINNED_AUTHORED_BDMV_ROOT NEW_EXTERNAL_WORK" >&2
  exit 2
fi
ndk=$(realpath -e -- "$1"); jdk=$(realpath -e -- "$2"); sdk=$(realpath -e -- "$3"); media=$(realpath -e -- "$4")
guava=$(realpath -e -- "$5"); http=$(realpath -e -- "$6"); bluray=$(realpath -e -- "$7"); udf=$(realpath -e -- "$8")
wheel=$(realpath -e -- "$9"); tree=$(realpath -e -- "${10}"); work=$(realpath -m -- "${11}")
case "$work" in "$root"|"$root"/*) exit 2;; esac
test ! -e "$work"
mkdir "$work"
verify() { printf '%s  %s\n' "$1" "$2" | sha256sum -c --status; }
platform="$sdk/platforms/android-37.0/android.jar"
verify bf1b4387cc7ca94fc6ef684f040d9d16fbf16248e181819f020736ea2053f177 "$platform"
verify 50813cf219c7c93ed8a32a750891ca6d1280729ecf7a90c49567adacd67ef31b "$media/common.aar"
verify 490fd23c7562a6a1183d63bf854b291ae3a77dce5a151450aa1937148c80c60b "$media/datasource.aar"
verify 6be2218c6a53fe3c57bc22ebdc723edcb7270a8a6f187545708aa5c0ed813977 "$media/android-all.jar"
verify 958a035b74ff6c7d0cdff9c384524b645eb618f7117b60e1ee915f9cffd0e716 "$guava"
verify e34237025865cc24168fcc9653d52ce66ad92d2cfdd2068e751a919846b76908 "$http/media3-datasource-okhttp-1.11.1.aar"
verify 4039527bd1f2e40b66e20b0e52c689cf56074b938ea02678141495f5160f1047 "$http/okhttp-jvm-5.5.1.jar"
verify b97b640557a650d15411f2be29aef558c4e422a83653cb18ba494311dbed18be "$http/okio-jvm-3.18.1.jar"
verify 263bdc679e1f62012db7b091796279b6d71cf36f4797a98ff1ace05835f201c8 "$http/kotlin-stdlib-2.1.21.jar"
verify cbfc3906b19b8f55dd7cfd6dfe0aa4532e834250d7f080bd8d211a3e246b59cb "$http/failureaccess-1.0.3.jar"
unzip -p "$media/common.aar" classes.jar > "$work/common.jar"
unzip -p "$media/datasource.aar" classes.jar > "$work/datasource.jar"
unzip -p "$http/media3-datasource-okhttp-1.11.1.aar" classes.jar > "$work/datasource-okhttp.jar"
cp="$work/common.jar:$work/datasource.jar:$work/datasource-okhttp.jar:$guava:$http/okhttp-jvm-5.5.1.jar:$http/okio-jvm-3.18.1.jar:$http/kotlin-stdlib-2.1.21.jar:$http/failureaccess-1.0.3.jar"
prior="$root/scripts/mpv-surface-probe"; owned="$root/app/src/leanback/java/com/fingmi593/tv"
appmedia="$root/app/src/main/java/com/fongmi/android/tv/player/media"
cc -shared -fPIC -O2 -Wall -Wextra -Werror -I "$jdk/include" -I "$jdk/include/linux" \
  -o "$work/host-properties.so" "$prior/progressive-host-properties.c"
"$jdk/bin/javac" --release 21 -encoding UTF-8 -Xlint:all,-classfile -Werror -cp "$platform:$cp" -d "$work/classes" -h "$work/jni" \
  "$owned/"{TvBlurayTitle,BlurayM2tsDataReader,MpvProgressiveInput,MpvOwnerHttpInput,MpvOwnedBridge}.java \
  "$appmedia/"{PlaybackNetworkScope,ConcatenatingUrl}.java \
  "$root/catvod/src/main/java/com/github/catvod/utils/"{Auth,Crypto}.java \
  "$root/tv-extension/src/main/java/com/fingmi593/policy/RemoteMediaAddress.java" \
  "$prior/"{MpvProgressiveStreamHostTest,MpvOwnerHttpInputTest}.java "$here/TvBlurayTitleTest.java"
bash "$here/build-clear.sh" "$ndk" "$jdk" "$bluray" "$udf" "$work/jni/com_fingmi593_tv_TvBlurayTitle.h" "$work/build"
mkdir "$work/dex"
dexclasses=()
for t in BlurayM2tsDataReader 'BlurayM2tsDataReader$EpochCheck' 'BlurayM2tsDataReader$PacketSource' TvBlurayTitle 'TvBlurayTitle$Track' 'TvBlurayTitle$Chapter' 'TvBlurayTitle$Info' 'TvBlurayTitle$Range' 'TvBlurayTitle$Seek'; do
  dexclasses+=(-C "$work/classes" "com/fingmi593/tv/$t.class")
done
"$jdk/bin/jar" --create --file "$work/dex-input.jar" "${dexclasses[@]}"
JAVA_HOME="$jdk" "$sdk/build-tools/37.0.0/d8" --min-api 24 --release --lib "$platform" \
  --classpath "$work/classes" --output "$work/dex" "$work/dex-input.jar"
sha256sum "$work/dex/classes.dex"
sandbox=(python3 -I "$prior/progressive-host-no-inet.py")
for attempt in 1 2; do
  out="$work/replay-$attempt"
  mkdir "$out"
  "${sandbox[@]}" "$(command -v python3)" -I "$here/make-fixture.py" "$wheel" "$tree" "$out"
  verify a94e756ccc0effeaae4a6823901b23f37607cdeb6dfa8d137c78a9af6902a9bd "$out/clear.iso"
  verify 8f5b79c7a21087cfa7b37c8f2e4e5772501e0a876d4ab80743b3ac27f1c3289f "$out/flagged-packet.iso"
  verify 6109f3f95e92123a1e7745557d488a2196b2b656d63121b882edd0edd419f6f1 "$out/protected-marker.iso"
  timeout -k 3 100 "${sandbox[@]}" "$jdk/bin/java" -Xmx420m -Xcheck:jni -cp "$work/classes:$media/android-all.jar:$cp" \
    com.fingmi593.tv.TvBlurayTitleTest "$work/host-properties.so" "$work/build/linux-host/libfingmi593-bluray-title.so" "$out"
  python3 -I "$here/check-output.py" "$prior/progressive-host-no-inet.py" "$(command -v ffmpeg)" "$(command -v ffprobe)" "$out"
done
echo "PASS twice: exact clear BDMV source playback data, true host decode, no Android playback claim"
