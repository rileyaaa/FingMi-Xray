#!/usr/bin/env bash
# Compiles actual owned Java and signed-release UDF source; every media request stays offline.
set -euo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd)
root=$(cd -- "$here/../.." && pwd)
if [[ $# != 11 ]]; then
  echo "usage: $0 NDK_R30 JBR21 SDK37_ANDROID_JAR COMMON_AAR DATASOURCE_AAR ANDROID_ALL_14_JAR GUAVA_JAR HTTP_DEPS VERIFIED_UDF_SOURCE VERIFIED_PYCDLIB_WHEEL NEW_EXTERNAL_WORK" >&2
  exit 2
fi
ndk=$(realpath -e -- "$1"); jdk=$(realpath -e -- "$2"); sdk=$(realpath -e -- "$3"); common=$(realpath -e -- "$4")
data=$(realpath -e -- "$5"); host=$(realpath -e -- "$6"); guava=$(realpath -e -- "$7"); http=$(realpath -e -- "$8")
source=$(realpath -e -- "$9"); wheel=$(realpath -e -- "${10}"); work=$(realpath -m -- "${11}")
case "$work" in "$root"|"$root"/*) echo "Work must be outside the checkout" >&2; exit 2;; esac
test ! -e "$work"
umask 077
mkdir "$work"
verify() { printf '%s  %s\n' "$1" "$2" | sha256sum -c --status; }
verify bf1b4387cc7ca94fc6ef684f040d9d16fbf16248e181819f020736ea2053f177 "$sdk"
verify 50813cf219c7c93ed8a32a750891ca6d1280729ecf7a90c49567adacd67ef31b "$common"
verify 490fd23c7562a6a1183d63bf854b291ae3a77dce5a151450aa1937148c80c60b "$data"
verify 6be2218c6a53fe3c57bc22ebdc723edcb7270a8a6f187545708aa5c0ed813977 "$host"
verify 958a035b74ff6c7d0cdff9c384524b645eb618f7117b60e1ee915f9cffd0e716 "$guava"
verify e34237025865cc24168fcc9653d52ce66ad92d2cfdd2068e751a919846b76908 "$http/media3-datasource-okhttp-1.11.1.aar"
verify 4039527bd1f2e40b66e20b0e52c689cf56074b938ea02678141495f5160f1047 "$http/okhttp-jvm-5.5.1.jar"
verify b97b640557a650d15411f2be29aef558c4e422a83653cb18ba494311dbed18be "$http/okio-jvm-3.18.1.jar"
verify 263bdc679e1f62012db7b091796279b6d71cf36f4797a98ff1ace05835f201c8 "$http/kotlin-stdlib-2.1.21.jar"
verify cbfc3906b19b8f55dd7cfd6dfe0aa4532e834250d7f080bd8d211a3e246b59cb "$http/failureaccess-1.0.3.jar"
verify a905827335f0066af3fd416c5cf9b1f29dffaf4d0914b714555213d1809f38d4 "$wheel"
for p in common datasource datasource-okhttp;do
  case "$p" in
    common) in="$common";;
    datasource) in="$data";;
    *) in="$http/media3-datasource-okhttp-1.11.1.aar";;
  esac
  unzip -p "$in" classes.jar > "$work/$p.jar"
done
cp="$work/common.jar:$work/datasource.jar:$work/datasource-okhttp.jar:$guava:$http/okhttp-jvm-5.5.1.jar:$http/okio-jvm-3.18.1.jar:$http/kotlin-stdlib-2.1.21.jar:$http/failureaccess-1.0.3.jar"
prior="$root/scripts/mpv-surface-probe"
owned="$root/app/src/leanback/java/com/fingmi593/tv"
media="$root/app/src/main/java/com/fongmi/android/tv/player/media"
cc -shared -fPIC -O2 -Wall -Wextra -Werror -I "$jdk/include" -I "$jdk/include/linux" \
   -o "$work/host-properties.so" "$prior/progressive-host-properties.c"
"$jdk/bin/javac" --release 21 -encoding UTF-8 -Xlint:all,-classfile -Werror -cp "$sdk:$cp" -d "$work/classes" -h "$work/jni" \
  "$owned/"{TvUdfImage,MpvProgressiveInput,MpvOwnerHttpInput,MpvOwnedBridge}.java \
  "$media/"{PlaybackNetworkScope,ConcatenatingUrl}.java \
  "$root/catvod/src/main/java/com/github/catvod/utils/"{Auth,Crypto}.java \
  "$root/tv-extension/src/main/java/com/fingmi593/policy/RemoteMediaAddress.java" \
  "$prior/"{MpvProgressiveStreamHostTest,MpvOwnerHttpInputTest}.java "$here/TvUdfImageTest.java"
bash "$here/build-volumes.sh" "$ndk" "$jdk" "$source" "$work/jni/com_fingmi593_tv_TvUdfImage.h" "$work/build"
python3 -I "$prior/progressive-host-no-inet.py" "$(command -v python3)" -I "$here/make-fixture.py" "$wheel" "$work/fixture.iso"
python3 -I "$prior/progressive-host-no-inet.py" "$(command -v python3)" -I "$here/make-fixture.py" "$wheel" "$work/repeat-fixture.iso"
cmp "$work/fixture.iso" "$work/repeat-fixture.iso"
sha256sum "$work/fixture.iso"
for attempt in 1 2;do
  timeout -k 3 30 python3 -I "$prior/progressive-host-no-inet.py" "$jdk/bin/java" -Xcheck:jni \
    -cp "$work/classes:$host:$cp" com.fingmi593.tv.TvUdfImageTest \
    "$work/host-properties.so" "$work/build/linux-host/libfingmi593-udf-image.so" "$work/fixture.iso"
done
