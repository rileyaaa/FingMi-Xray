#!/usr/bin/env bash
# Source-only, Linux host test of the Leanback byte adapter. No APK or libmpv runtime.
set -euo pipefail
if [[ $# != 6 ]]; then
  printf 'usage: %s JDK21 SDK37_ANDROID_JAR MEDIA3_COMMON_AAR MEDIA3_DATASOURCE_AAR ANDROID_ALL_14_JAR VERIFIED_GRADLE_GUAVA_JAR\n' "$0" >&2
  exit 2
fi
jdk=$(realpath -- "$1")
sdk=$(realpath -- "$2")
common=$(realpath -- "$3")
data=$(realpath -- "$4")
android=$(realpath -- "$5")
guava=$(realpath -- "$6")
here=$(cd -- "$(dirname -- "$0")" && pwd)
root=$(cd -- "$here/../.." && pwd)
test "$(uname -s)" = Linux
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
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
unzip -p "$common" classes.jar > "$tmp/common.jar"
unzip -p "$data" classes.jar > "$tmp/datasource.jar"
cc -shared -fPIC -O2 -Wall -Wextra -Werror -I "$jdk/include" -I "$jdk/include/linux" \
   -o "$tmp/libprogressive_fixture_properties.so" "$here/progressive-host-properties.c"
cat > "$tmp/ProgressiveHost.java" <<'JAVA'
public final class ProgressiveHost {
    public static void main(String[] args) throws Exception {
        System.load(args[0]);
        com.fingmi593.tv.MpvProgressiveInputTest.main(new String[0]);
    }
}
JAVA
classpath="$tmp/common.jar:$tmp/datasource.jar:$guava"
"$jdk/bin/javac" --release 17 -encoding UTF-8 -Xlint:all,-classfile -Werror -cp "$sdk:$classpath" -d "$tmp/classes" \
   "$root/app/src/leanback/java/com/fingmi593/tv/MpvProgressiveInput.java" \
   "$here/MpvProgressiveInputTest.java" "$tmp/ProgressiveHost.java"
"$jdk/bin/java" -Xcheck:jni -cp "$tmp/classes:$android:$classpath" \
   ProgressiveHost "$tmp/libprogressive_fixture_properties.so"
