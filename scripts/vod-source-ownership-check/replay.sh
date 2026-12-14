#!/usr/bin/env bash
# Real VOD requests/scoped admission and current production method boundaries. No network or playback.
set -euo pipefail
umask 077
here=$(cd -- "$(dirname -- "$0")" && pwd)
root=$(cd -- "$here/../.." && pwd)
if [[ $# != 6 ]]; then
  echo "usage: $0 JBR21 SDK37_ROOT VERIFIED_MEDIA3 VERIFIED_HTTP_DEPS GRADLE_LIB_DIR NEW_WORK" >&2
  exit 2
fi
jdk=$(realpath -e -- "$1"); sdk=$(realpath -e -- "$2"); media=$(realpath -e -- "$3")
http=$(realpath -e -- "$4"); glib=$(realpath -e -- "$5"); work=$(realpath -m -- "$6")
case "$work" in "$root"|"$root"/*) exit 2;; esac
test ! -e "$work"
mkdir -p "$work/src"
verify() { printf '%s  %s\n' "$1" "$2" | sha256sum -c --status; }
platform="$sdk/platforms/android-37.0/android.jar"
verify bf1b4387cc7ca94fc6ef684f040d9d16fbf16248e181819f020736ea2053f177 "$platform"
verify 50813cf219c7c93ed8a32a750891ca6d1280729ecf7a90c49567adacd67ef31b "$media/common.aar"
verify 490fd23c7562a6a1183d63bf854b291ae3a77dce5a151450aa1937148c80c60b "$media/datasource.aar"
verify 6be2218c6a53fe3c57bc22ebdc723edcb7270a8a6f187545708aa5c0ed813977 "$media/android-all.jar"
verify 4039527bd1f2e40b66e20b0e52c689cf56074b938ea02678141495f5160f1047 "$http/okhttp-jvm-5.5.1.jar"
verify b97b640557a650d15411f2be29aef558c4e422a83653cb18ba494311dbed18be "$http/okio-jvm-3.18.1.jar"
verify 263bdc679e1f62012db7b091796279b6d71cf36f4797a98ff1ace05835f201c8 "$http/kotlin-stdlib-2.1.21.jar"
verify 958a035b74ff6c7d0cdff9c384524b645eb618f7117b60e1ee915f9cffd0e716 "$glib/guava-33.4.6-jre.jar"
verify cbfc3906b19b8f55dd7cfd6dfe0aa4532e834250d7f080bd8d211a3e246b59cb "$glib/failureaccess-1.0.3.jar"
for library in common datasource; do unzip -p "$media/$library.aar" classes.jar > "$work/$library.jar"; done
deps="$work/common.jar:$work/datasource.jar:$http/okhttp-jvm-5.5.1.jar:$http/okio-jvm-3.18.1.jar:$http/kotlin-stdlib-2.1.21.jar:$glib/guava-33.4.6-jre.jar:$glib/failureaccess-1.0.3.jar"
prior="$root/scripts/mpv-surface-probe"
main="$root/app/src/main/java/com/fongmi/android/tv"
policy="$root/tv-extension/src/main/java/com/fingmi593/policy"
catvod="$root/catvod/src/main/java/com/github/catvod/utils"
cc -shared -fPIC -O2 -Wall -Wextra -Werror -I "$jdk/include" -I "$jdk/include/linux" \
  -o "$work/host-properties.so" "$prior/progressive-host-properties.c" "$root/scripts/bluray-ts-consumer-check/host-array.c"
python3 -I "$here/check-live-transport.py" "$http" "$jdk/bin/java"
python3 -I "$here/extract-methods.py" "$root" "$work/src"
# Only the package-private retry's namespace changes for this isolated projection.
sed 's/^package com.fongmi.android.tv.player;/package com.fongmi.android.tv.playback.vod;/' \
  "$main/player/NetworkWakeRetry.java" > "$work/src/NetworkWakeRetry.java"
mapfile -t model < <(find "$here/model-fixture" -name '*.java' | LC_ALL=C sort)
run=(python3 -I "$prior/progressive-host-no-inet.py")
"${run[@]}" "$jdk/bin/javac" --release 21 -encoding UTF-8 -cp "$platform:$deps" -d "$work/classes" \
  "$main/playback/live/LiveSourceAdmission.java" "$main/playback/vod/"{VodPlaybackState,VodPlayRequest}.java "$policy/"{PlaybackOwnership,RemoteMediaAddress}.java \
  "$main/player/media/"{OpticalPlaybackAdmission,PlaybackNetworkScope,ConcatenatingUrl}.java \
  "$catvod/"{Auth,Crypto}.java "$work/src/"*.java "${model[@]}" "$here/Witness.java"
"${run[@]}" "$jdk/bin/java" -Xcheck:jni -cp "$work/classes:$media/android-all.jar:$deps" \
  com.fongmi.android.tv.playback.vod.Witness "$work/host-properties.so"
"${run[@]}" "$jdk/bin/java" "$root/scripts/standby-recovery-check/SyntaxGate.java" \
  "$main/playback/vod/VodPlaybackController.java" "$main/ui/activity/PlaybackActivity.java" \
  "$root/app/src/leanback/java/com/fongmi/android/tv/ui/activity/VideoActivity.java"
