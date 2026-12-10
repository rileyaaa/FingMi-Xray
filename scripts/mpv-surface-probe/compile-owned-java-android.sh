#!/usr/bin/env bash
# Exact App carrier + typed JNI DEX for API 24; no fixtures, app assembly or library activation.
set -euo pipefail
export LC_ALL=C
umask 077
if [[ $# != 7 || $(uname -s) != Linux || $(uname -m) != x86_64 ]]; then
  printf 'usage: %s JDK21 SDK37_HOME COMMON_AAR DATASOURCE_AAR VERIFIED_HTTP_DIRECTORY GRADLE_GUAVA_JAR NEW_EXTERNAL_OUT\n' "$0" >&2
  exit 2
fi
jdk=$(realpath -e -- "$1")
sdk=$(realpath -e -- "$2")
common=$(realpath -e -- "$3")
datasource=$(realpath -e -- "$4")
http=$(realpath -e -- "$5")
guava=$(realpath -e -- "$6")
out=$(realpath -m -- "$7")
here=$(cd -- "$(dirname -- "$0")" && pwd)
root=$(cd -- "$here/../.." && pwd)
case "$out" in "$root"|"$root"/*) echo "Use isolated output outside the checkout" >&2; exit 2;; esac
test ! -e "$out"
tools="$sdk/build-tools/37.0.0"
android="$sdk/platforms/android-37.0/android.jar"
aar="$http/media3-datasource-okhttp-1.11.1.aar"
okhttp="$http/okhttp-jvm-5.5.1.jar"
okio="$http/okio-jvm-3.18.1.jar"
kotlin="$http/kotlin-stdlib-2.1.21.jar"
fail="$http/failureaccess-1.0.3.jar"
printf '%s  %s\n' \
  bf1b4387cc7ca94fc6ef684f040d9d16fbf16248e181819f020736ea2053f177 "$android" \
  b773a721be3d4988dea9660815a9e441b76100e5b0f5c72b5893cfadadc76c6f "$tools/d8" \
  860eac6a099ae2b3f0e39a1c7e43272f8bab48440c19a941e3fc87de099d7bd6 "$tools/dexdump" \
  a26ee56252adcff6752c379ae255a0ad538ebec60189e078ec6855487107637d "$tools/lib/d8.jar" \
  50813cf219c7c93ed8a32a750891ca6d1280729ecf7a90c49567adacd67ef31b "$common" \
  490fd23c7562a6a1183d63bf854b291ae3a77dce5a151450aa1937148c80c60b "$datasource" \
  958a035b74ff6c7d0cdff9c384524b645eb618f7117b60e1ee915f9cffd0e716 "$guava" \
  e34237025865cc24168fcc9653d52ce66ad92d2cfdd2068e751a919846b76908 "$aar" \
  4039527bd1f2e40b66e20b0e52c689cf56074b938ea02678141495f5160f1047 "$okhttp" \
  b97b640557a650d15411f2be29aef558c4e422a83653cb18ba494311dbed18be "$okio" \
  263bdc679e1f62012db7b091796279b6d71cf36f4797a98ff1ace05835f201c8 "$kotlin" \
  cbfc3906b19b8f55dd7cfd6dfe0aa4532e834250d7f080bd8d211a3e246b59cb "$fail" | sha256sum -c --status
"$jdk/bin/javac" -version 2>&1 | grep -Eq '^javac 21([.]|$)'
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
unzip -p "$common" classes.jar > "$tmp/common.jar"
unzip -p "$datasource" classes.jar > "$tmp/datasource.jar"
unzip -p "$aar" classes.jar > "$tmp/http.jar"
deps=("$tmp/common.jar" "$tmp/datasource.jar" "$tmp/http.jar" "$guava" "$okhttp" "$okio" "$kotlin" "$fail")
cpArg=$(IFS=:; printf '%s' "${deps[*]}")
d8Arg=()
for entry in "${deps[@]}"; do d8Arg+=(--classpath "$entry"); done
mkdir -p -- "$out/dex" "$out/jni"
"$jdk/bin/javac" --release 21 -encoding UTF-8 -Xlint:all,-classfile -Werror -cp "$android:$cpArg" \
  -d "$tmp/classes" -h "$out/jni" \
  "$root/app/src/leanback/java/com/fingmi593/tv/"{MpvOwnedBridge,MpvOwnerHttpInput,MpvProgressiveInput}.java \
  "$root/app/src/main/java/com/fongmi/android/tv/player/media/PlaybackNetworkScope.java" \
  "$root/tv-extension/src/main/java/com/fingmi593/policy/RemoteMediaAddress.java" \
  "$root/catvod/src/main/java/com/github/catvod/utils/"{Auth,Crypto}.java
"$jdk/bin/jar" --create --file "$tmp/app-owned.jar" -C "$tmp/classes" .
JAVA_HOME="$jdk" "$tools/d8" --release --min-api 24 --lib "$android" "${d8Arg[@]}" \
  --output "$out/dex" "$tmp/app-owned.jar"
"$tools/dexdump" -d "$out/dex/classes.dex" > "$out/dexdump.txt"
for class in MpvOwnedBridge MpvOwnerHttpInput MpvProgressiveInput; do
  grep -Eq "Class descriptor[[:space:]]*:[[:space:]]*'Lcom/fingmi593/tv/$class;'" "$out/dexdump.txt"
done
if grep -Eq "Mpv.*(HostTest|Fixture)" "$out/dexdump.txt"; then exit 2; fi
header=jni/com_fingmi593_tv_MpvOwnedBridge.h
for method in Contract Adopt Load LoadEdl Stop Terminate ReadyEntry PollEvent GetSubtitlePresentation SetSubtitlePresentation;do
  grep -q "Java_com_fingmi593_tv_MpvOwnedBridge_native$method" "$out/$header"
  grep -Eq "name[[:space:]]*:[[:space:]]*'native$method'" "$out/dexdump.txt"
done
(cd "$out" && sha256sum "$header" dex/classes.dex > SHA256SUMS && cat SHA256SUMS)
printf '%s\n' 'PASS Android API24 DEX: exact App Java source and generated JNI contract, not AGP project or APK.'
