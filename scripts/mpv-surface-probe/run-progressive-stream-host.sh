#!/usr/bin/env bash
# Linux x86_64 libmpv fixture only. The optional HTTP path also denies IP sockets.
set -euo pipefail
if [[ ( $# != 7 && $# != 8 ) || $(uname -s) != Linux || $(uname -m) != x86_64 ]]; then
  printf 'usage: %s JDK21 SDK37_ANDROID_JAR COMMON_AAR DATASOURCE_AAR ANDROID_ALL_14_JAR GRADLE_GUAVA_JAR VERIFIED_DEB_DIRECTORY [VERIFIED_HTTP_DIRECTORY]\n' "$0" >&2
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
env LD_LIBRARY_PATH="$localLib" ldd "$localLib/libmpv.so.2" > "$tmp/direct-dependencies"
if grep -F 'not found' "$tmp/direct-dependencies"; then exit 2; fi
unzip -p "$common" classes.jar > "$tmp/common.jar"
unzip -p "$data" classes.jar > "$tmp/datasource.jar"
flags=(-std=c++17 -shared -fPIC -O2 -Wall -Wextra -Werror -I "$jdk/include" -I "$jdk/include/linux" -I "$include" -Wl,-z,defs)
c++ "${flags[@]}" "$here/MpvProgressiveStreamHost.cpp" -L "$localLib" -lmpv -o "$tmp/actual.so"
c++ "${flags[@]}" "$here/MpvProgressiveStreamCallbacksHost.cpp" -o "$tmp/callbacks-only.so"
if readelf -d "$tmp/callbacks-only.so" | grep -F 'libmpv'; then exit 2; fi
cc -shared -fPIC -O2 -Wall -Wextra -Werror -I "$jdk/include" -I "$jdk/include/linux" \
   -o "$tmp/host-properties.so" "$here/progressive-host-properties.c"
classpath="$tmp/common.jar:$tmp/datasource.jar:$guava"
"$jdk/bin/javac" --release 17 -encoding UTF-8 -Xlint:all,-classfile -Werror -cp "$sdk:$classpath" -d "$tmp/classes" \
   "$root/app/src/leanback/java/com/fingmi593/tv/MpvProgressiveInput.java" "$here/MpvProgressiveStreamHostTest.java"
args=(-Xcheck:jni -cp "$tmp/classes:$android:$classpath" com.fingmi593.tv.MpvProgressiveStreamHostTest "$tmp/host-properties.so")
timeout -k 2 30 "$jdk/bin/java" "${args[@]}" "$tmp/callbacks-only.so" callbacks-only
env LD_LIBRARY_PATH="$localLib" timeout -k 2 30 "$jdk/bin/java" "${args[@]}" "$tmp/actual.so"

if [[ $# == 8 ]]; then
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
    "$root/app/src/main/java/com/fongmi/android/tv/player/media/PlaybackNetworkScope.java" \
    "$root/tv-extension/src/main/java/com/fingmi593/policy/RemoteMediaAddress.java" \
    "$root/catvod/src/main/java/com/github/catvod/utils/"{Auth,Crypto}.java \
    "$here/MpvOwnerHttpInputTest.java"
  env LD_LIBRARY_PATH="$localLib" timeout -k 2 30 python3 -I "$here/progressive-host-no-inet.py" \
    "$jdk/bin/java" -Xcheck:jni -cp "$tmp/classes:$android:$httpClasspath" \
    com.fingmi593.tv.MpvOwnerHttpInputTest "$tmp/host-properties.so" "$tmp/actual.so"
fi
