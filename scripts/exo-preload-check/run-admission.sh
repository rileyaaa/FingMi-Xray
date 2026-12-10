#!/usr/bin/env bash
# Runs the actual first-party admission with official Media3 item/value APIs, not Exo playback.
set -euo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd)
root=$(cd -- "$here/../.." && pwd)
if [[ $# != 7 ]]; then
  echo "usage: $0 JBR21 API37_ANDROID_JAR COMMON_AAR EXOPLAYER_AAR ANDROID_ALL_14_JAR GUAVA_JAR HTTP_DEPS_DIR" >&2
  exit 2
fi
jdk=$(realpath -e -- "$1"); sdk=$(realpath -e -- "$2"); common=$(realpath -e -- "$3")
exo=$(realpath -e -- "$4"); host=$(realpath -e -- "$5"); guava=$(realpath -e -- "$6"); http=$(realpath -e -- "$7")
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
check() { printf '%s  %s\n' "$1" "$2" | sha256sum -c --status; }
check bf1b4387cc7ca94fc6ef684f040d9d16fbf16248e181819f020736ea2053f177 "$sdk"
check 50813cf219c7c93ed8a32a750891ca6d1280729ecf7a90c49567adacd67ef31b "$common"
check 588592baec110837c33ce0c82bb76464203e6b0621177bbe5d88779001a6f1ed "$exo"
check 6be2218c6a53fe3c57bc22ebdc723edcb7270a8a6f187545708aa5c0ed813977 "$host"
check 958a035b74ff6c7d0cdff9c384524b645eb618f7117b60e1ee915f9cffd0e716 "$guava"
check 4039527bd1f2e40b66e20b0e52c689cf56074b938ea02678141495f5160f1047 "$http/okhttp-jvm-5.5.1.jar"
check b97b640557a650d15411f2be29aef558c4e422a83653cb18ba494311dbed18be "$http/okio-jvm-3.18.1.jar"
check 263bdc679e1f62012db7b091796279b6d71cf36f4797a98ff1ace05835f201c8 "$http/kotlin-stdlib-2.1.21.jar"
check cbfc3906b19b8f55dd7cfd6dfe0aa4532e834250d7f080bd8d211a3e246b59cb "$http/failureaccess-1.0.3.jar"
unzip -p "$common" classes.jar > "$tmp/common.jar"
unzip -p "$exo" classes.jar > "$tmp/exoplayer.jar"
classpath="$tmp/common.jar:$tmp/exoplayer.jar:$guava:$http/okhttp-jvm-5.5.1.jar:$http/okio-jvm-3.18.1.jar:$http/kotlin-stdlib-2.1.21.jar:$http/failureaccess-1.0.3.jar"
bootstrap="$root/scripts/mpv-surface-probe"
cc -shared -fPIC -O2 -Wall -Wextra -Werror -I "$jdk/include" -I "$jdk/include/linux" \
  -o "$tmp/host-properties.so" "$bootstrap/progressive-host-properties.c"
"$jdk/bin/javac" --release 21 -encoding UTF-8 -Werror -Xlint:all,-classfile \
  -cp "$sdk:$classpath" -d "$tmp/classes" \
  "$root/app/src/main/java/com/fongmi/android/tv/player/exo/ExoPreloadAdmission.java" \
  "$root/app/src/main/java/com/fongmi/android/tv/player/media/PlaybackNetworkScope.java" \
  "$root/catvod/src/main/java/com/github/catvod/utils/"{Auth,Crypto}.java "$here/ExoPreloadAdmissionTest.java"
timeout -k 2 20 python3 -I "$bootstrap/progressive-host-no-inet.py" \
  "$jdk/bin/java" -Xcheck:jni -cp "$tmp/classes:$host:$classpath" \
  com.fongmi.android.tv.player.exo.ExoPreloadAdmissionTest "$tmp/host-properties.so"
