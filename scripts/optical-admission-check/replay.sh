#!/usr/bin/env bash
# Actual SDK/Media3 source admission. No optical JNI, no live App, no network.
set -euo pipefail
umask 077
here=$(cd -- "$(dirname -- "$0")" && pwd)
root=$(cd -- "$here/../.." && pwd)
if [[ $# != 6 ]]; then
  echo "usage: $0 JBR21 SDK37_ROOT VERIFIED_MEDIA3_DIR GUAVA_JAR VERIFIED_HTTP_DEPS NEW_EXTERNAL_WORK" >&2
  exit 2
fi
jdk=$(realpath -e -- "$1"); sdk=$(realpath -e -- "$2"); media=$(realpath -e -- "$3")
guava=$(realpath -e -- "$4"); http=$(realpath -e -- "$5"); work=$(realpath -m -- "$6")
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
prior="$root/scripts/mpv-surface-probe"
owned="$root/app/src/leanback/java/com/fingmi593/tv"
appmedia="$root/app/src/main/java/com/fongmi/android/tv/player/media"
cc -shared -fPIC -O2 -Wall -Wextra -Werror -I "$jdk/include" -I "$jdk/include/linux" \
  -o "$work/host-properties.so" "$prior/progressive-host-properties.c"
"$jdk/bin/javac" --release 21 -encoding UTF-8 -Xlint:all,-classfile -Werror -cp "$platform:$cp" -d "$work/classes" \
  "$owned/"{TvOpticalInput,TvUdfImage,TvDvdTitle,TvBlurayTitle,BlurayM2tsDataReader,MpvProgressiveInput,MpvOwnerHttpInput,MpvOwnedBridge}.java \
  "$appmedia/"{OpticalPlaybackAdmission,PlaybackNetworkScope,ConcatenatingUrl}.java \
  "$root/catvod/src/main/java/com/github/catvod/utils/"{Auth,Crypto}.java \
  "$root/tv-extension/src/main/java/com/fingmi593/policy/RemoteMediaAddress.java" "$here/OpticalAdmissionTest.java"
python3 -I "$here/check-entrypoints.py" "$root"
mkdir "$work/dex"
dexclasses=()
for t in OpticalPlaybackAdmission 'OpticalPlaybackAdmission$OwnedImage' 'OpticalPlaybackAdmission$ClosedLegacySource' 'OpticalPlaybackAdmission$Decision'; do
  dexclasses+=(-C "$work/classes" "com/fongmi/android/tv/player/media/$t.class")
done
dexclasses+=(-C "$work/classes" com/fingmi593/tv/TvOpticalInput.class)
"$jdk/bin/jar" --create --file "$work/dex-input.jar" "${dexclasses[@]}"
IFS=: read -r -a closure <<< "$work/classes:$cp"
classpath=()
for lib in "${closure[@]}"; do classpath+=(--classpath "$lib"); done
JAVA_HOME="$jdk" "$sdk/build-tools/37.0.0/d8" --release --min-api 24 --lib "$platform" \
  "${classpath[@]}" --output "$work/dex" "$work/dex-input.jar"
sha256sum "$work/dex/classes.dex"
for attempt in 1 2; do
  timeout -k 3 30 python3 -I "$prior/progressive-host-no-inet.py" "$jdk/bin/java" -Xcheck:jni \
     -cp "$work/classes:$media/android-all.jar:$cp" com.fingmi593.tv.OpticalAdmissionTest "$work/host-properties.so"
done
