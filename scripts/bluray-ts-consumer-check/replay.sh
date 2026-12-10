#!/usr/bin/env bash
# Host-only Media3 extraction of exact, self-authored clear Blu-ray reader receipts.
set -euo pipefail
umask 077
here=$(cd -- "$(dirname -- "$0")" && pwd)
root=$(cd -- "$here/../.." && pwd)
if [[ $# != 9 ]]; then
  echo "usage: $0 JBR21 SDK37_ROOT VERIFIED_MEDIA3 VER_EXTRACTOR_INPUT GUAVA_JAR DISC_FIXTURE_1 DISC_FIXTURE_2 VERIFIED_LINUX_BD_LEASE NEW_WORK" >&2
  exit 2
fi
jdk=$(realpath -e -- "$1"); sdk=$(realpath -e -- "$2"); media=$(realpath -e -- "$3"); extractor=$(realpath -e -- "$4")
guava=$(realpath -e -- "$5"); fixture1=$(realpath -e -- "$6"); fixture2=$(realpath -e -- "$7"); native=$(realpath -e -- "$8"); work=$(realpath -m -- "$9")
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
# Google Maven androidx.media3 1.11.1 published .module checksums.
verify 6b2d58d23a0c53425249d8b7c945600019d61a8b404c8fb8cd9ca860c5738508 "$extractor/extractor.aar"
verify 930fca2f018f06f1d08c12599f8c97f31eddbd728edee5de06eb53a882f8fc54 "$extractor/container.aar"
verify c3bcd704959026e0d644b0260f9e682a2e26e7357c2cf82d990bcb323f800d49 "$extractor/decoder.aar"
verify b10c5ba58a8b4632c825ac4a475714422460e75ec376f0f8182264314a545cd4 "$native/libfingmi593-bluray-title.so"
verify f9bde3e4731b1b5336e429d780b46b96ba04b8d485a6b3dbcf24b572df5c94bf "$native/libfingmi593-clear-bluray.so"
verify 27660b662dbfddf5146275b5386d2a53d1297e76ef3f8419b4fce08cd9e8e47e "$native/libfingmi593-udfread.so"
for library in common datasource; do unzip -p "$media/$library.aar" classes.jar > "$work/$library.jar"; done
for library in extractor container decoder; do unzip -p "$extractor/$library.aar" classes.jar > "$work/$library.jar"; done
deps="$work/common.jar:$work/datasource.jar:$work/extractor.jar:$work/container.jar:$work/decoder.jar:$guava"
prior="$root/scripts/mpv-surface-probe"
owned="$root/app/src/leanback/java/com/fingmi593/tv"
cc -shared -fPIC -O2 -Wall -Wextra -Werror -I "$jdk/include" -I "$jdk/include/linux" \
  -o "$work/host-properties.so" "$prior/progressive-host-properties.c" "$here/host-array.c"
"$jdk/bin/javac" --release 21 -encoding UTF-8 -Xlint:all,-classfile -Werror -cp "$platform:$deps" -d "$work/classes" \
  "$owned/"{BlurayM2tsDataReader,TvBlurayTitle,MpvProgressiveInput}.java "$here/BlurayTsConsumerTest.java"
mkdir "$work/dex"
classes=()
for t in BlurayM2tsDataReader 'BlurayM2tsDataReader$EpochCheck' 'BlurayM2tsDataReader$PacketSource' \
         TvBlurayTitle 'TvBlurayTitle$Track' 'TvBlurayTitle$Chapter' 'TvBlurayTitle$Info' 'TvBlurayTitle$Range' 'TvBlurayTitle$Seek'; do
  classes+=(-C "$work/classes" "com/fingmi593/tv/$t.class")
done
"$jdk/bin/jar" --create --file "$work/dex-input.jar" "${classes[@]}"
IFS=: read -r -a closure <<< "$work/classes:$deps"
cp_args=()
for lib in "${closure[@]}"; do cp_args+=(--classpath "$lib"); done
JAVA_HOME="$jdk" "$sdk/build-tools/37.0.0/d8" --release --min-api 24 --lib "$platform" \
  "${cp_args[@]}" --output "$work/dex" "$work/dex-input.jar"
sha256sum "$work/dex/classes.dex"
for fixture in "$fixture1" "$fixture2"; do
  timeout -k 3 50 python3 -I "$prior/progressive-host-no-inet.py" "$jdk/bin/java" -Xcheck:jni \
    -cp "$work/classes:$media/android-all.jar:$deps" com.fingmi593.tv.BlurayTsConsumerTest "$work/host-properties.so" "$fixture" "$native/libfingmi593-bluray-title.so"
done
