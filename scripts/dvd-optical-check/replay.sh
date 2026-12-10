#!/usr/bin/env bash
# Fresh host proof with real source, SDK, Media3 and pinned authored test input.
set -euo pipefail
umask 077
here=$(cd -- "$(dirname -- "$0")" && pwd)
root=$(cd -- "$here/../.." && pwd)
if [[ $# != 11 ]]; then
  echo "usage: $0 NDK_R30 JBR21 SDK37_ROOT VERIFIED_MEDIA3_DIR GUAVA_JAR VERIFIED_HTTP_DEPS DVDREAD_TAR DVDNAV_TAR FIXTURE_WHEEL PINNED_VIDEO_TS NEW_EXTERNAL_WORK" >&2
  exit 2
fi
ndk=$(realpath -e -- "$1"); jdk=$(realpath -e -- "$2"); sdk=$(realpath -e -- "$3"); media=$(realpath -e -- "$4")
guava=$(realpath -e -- "$5"); http=$(realpath -e -- "$6"); dvdread=$(realpath -e -- "$7"); dvdnav=$(realpath -e -- "$8")
wheel=$(realpath -e -- "$9"); video=$(realpath -e -- "${10}"); work=$(realpath -m -- "${11}")
case "$work" in "$root"|"$root"/*) echo "Work must be outside the checkout" >&2; exit 2;; esac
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
  "$owned/"{TvDvdTitle,DvdAc3Chapter,MpvProgressiveInput,MpvOwnerHttpInput,MpvOwnedBridge}.java \
  "$appmedia/"{PlaybackNetworkScope,ConcatenatingUrl}.java \
  "$root/catvod/src/main/java/com/github/catvod/utils/"{Auth,Crypto}.java \
  "$root/tv-extension/src/main/java/com/fingmi593/policy/RemoteMediaAddress.java" \
  "$prior/"{MpvProgressiveStreamHostTest,MpvOwnerHttpInputTest}.java "$here/"{TvDvdTitleTest,DvdAc3ChapterTest}.java
bash "$here/build-dvd.sh" "$ndk" "$jdk" "$dvdread" "$dvdnav" "$work/jni/com_fingmi593_tv_TvDvdTitle.h" "$work/build"
mkdir "$work/dex"
dexclasses=()
for name in TvDvdTitle 'TvDvdTitle$Pack' DvdAc3Chapter 'DvdAc3Chapter$Frame'; do
  dexclasses+=(-C "$work/classes" "com/fingmi593/tv/$name.class")
done
"$jdk/bin/jar" --create --file "$work/dex-input.jar" "${dexclasses[@]}"
JAVA_HOME="$jdk" "$sdk/build-tools/37.0.0/d8" --release --min-api 24 --lib "$platform" \
  --classpath "$work/classes" --output "$work/dex" "$work/dex-input.jar"
sha256sum "$work/dex/classes.dex"
sandbox=(python3 -I "$prior/progressive-host-no-inet.py")
for attempt in 1 2; do
  out="$work/replay-$attempt"
  mkdir "$out"
  "${sandbox[@]}" "$(command -v python3)" -I "$here/make-dvd-fixture.py" "$wheel" "$video"     "$out/title.iso" "$out/flagged.iso" "$out/pes-crc.iso" "$out/pes-pointer.iso"
  verify b8012deebeab4e42129b2d2b1548a37e929fb6781b20673bca6431d253d1c46c "$out/title.iso"
  verify 493f1decd9a885bac3391bb8cb35016ed7daf457b9b821e263cef483cf73fb81 "$out/flagged.iso"
  timeout -k 3 100 "${sandbox[@]}" "$jdk/bin/java" -Xmx420m -Xcheck:jni -cp "$work/classes:$media/android-all.jar:$cp" \
    com.fingmi593.tv.TvDvdTitleTest "$work/host-properties.so" "$work/build/linux-host/libfingmi593-dvd-title.so" \
    "$out/title.iso" "$out/flagged.iso" "$out"
  verify e2995fbbd8394840fe3ded9b78c1e6ecc6ad642a0193d2101433882fc4345445 "$out/full-title.ps"
  verify 6267bb6343d23195fe477c7e1dbec5345891fe6e8ba7ad924a00f6f6fafefb5d "$out/chapter-two.ps"
  timeout -k 3 100 "${sandbox[@]}" "$jdk/bin/java" -Xmx420m -Xcheck:jni -cp "$work/classes:$media/android-all.jar:$cp"     com.fingmi593.tv.DvdAc3ChapterTest "$work/host-properties.so" "$work/build/linux-host/libfingmi593-dvd-title.so"     "$out/title.iso" "$out" "$out/pes-crc.iso" "$out/pes-pointer.iso"
  python3 -I "$here/check-chapter-decode.py" "$prior/progressive-host-no-inet.py"     "$(command -v ffmpeg)" "$(command -v ffprobe)" "$out"
done
echo "PASS twice exact source-projected synthetic title and chapter packs; not an Android playback test"
