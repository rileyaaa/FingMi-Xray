#!/usr/bin/env bash
# Official stock Media3 listener/commands and production TV network timing; not an Android media decoder.
set -euo pipefail
umask 077
here=$(cd -- "$(dirname -- "$0")" && pwd)
root=$(cd -- "$here/../.." && pwd)
if [[ $# != 6 ]]; then
  echo "usage: $0 JBR21 SDK37_ROOT VERIFIED_MEDIA3_DIR GUAVA_JAR FAILUREACCESS_JAR NEW_EXTERNAL_WORK" >&2
  exit 2
fi
jdk=$(realpath -e -- "$1"); sdk=$(realpath -e -- "$2"); media=$(realpath -e -- "$3")
guava=$(realpath -e -- "$4"); failure=$(realpath -e -- "$5"); work=$(realpath -m -- "$6")
case "$work" in "$root"|"$root"/*) exit 2;; esac
test ! -e "$work"
mkdir "$work"
platform="$sdk/platforms/android-37.0/android.jar"
verify() { printf '%s  %s\n' "$1" "$2" | sha256sum -c --status; }
verify bf1b4387cc7ca94fc6ef684f040d9d16fbf16248e181819f020736ea2053f177 "$platform"
verify 50813cf219c7c93ed8a32a750891ca6d1280729ecf7a90c49567adacd67ef31b "$media/common.aar"
verify 6be2218c6a53fe3c57bc22ebdc723edcb7270a8a6f187545708aa5c0ed813977 "$media/android-all.jar"
verify 958a035b74ff6c7d0cdff9c384524b645eb618f7117b60e1ee915f9cffd0e716 "$guava"
verify cbfc3906b19b8f55dd7cfd6dfe0aa4532e834250d7f080bd8d211a3e246b59cb "$failure"
unzip -p "$media/common.aar" classes.jar > "$work/common.jar"
prior="$root/scripts/mpv-surface-probe"
cc -shared -fPIC -O2 -Wall -Wextra -Werror -I "$jdk/include" -I "$jdk/include/linux" \
  -o "$work/host-properties.so" "$prior/progressive-host-properties.c" "$root/scripts/bluray-ts-consumer-check/host-array.c"
run=(python3 -I "$prior/progressive-host-no-inet.py")
deps="$work/common.jar:$guava:$failure"
main="$root/app/src/main/java/com/fongmi/android/tv"
lean="$root/app/src/leanback/java/com/fongmi/android/tv/ui/activity"
tv="$root/app/src/leanback/java/com/fingmi593/tv"
policy="$root/tv-extension/src/main/java/com/fingmi593/policy"
"$jdk/bin/javac" --release 17 -encoding UTF-8 -Xlint:all,-classfile -Werror -cp "$platform:$deps" -d "$work/prod" \
  "$policy/"{NetworkObservation,ScreenWake,WarmResume}.java "$tv/TvNetworkRecovery.java" "$main/player/NetworkWakeRetry.java"
host="$root/scripts/standby-recovery-check"
mapfile -t doubles < <(find "$host/framework-fixture" -name '*.java' ! -name Handler.java ! -name Looper.java \
  ! -name Build.java ! -name SystemClock.java | LC_ALL=C sort)
"$jdk/bin/javac" --release 17 -encoding UTF-8 -Xlint:all,-classfile -Werror -cp "$work/prod:$media/android-all.jar:$deps" \
  -d "$work/test" "${doubles[@]}" "$here/framework-media/"*.java "$host/SyntaxGate.java" \
  "$here/"{HostPlayer,NetworkWakeRetryHostTest}.java
"${run[@]}" "$jdk/bin/java" -cp "$work/test" SyntaxGate "$main/player/PlayerManager.java" "$main/service/PlaybackService.java" \
  "$main/ui/activity/PlaybackActivity.java" "$main/playback/live/LivePlaybackController.java" "$main/playback/vod/VodPlaybackController.java" \
  "$lean/"{LiveActivity,VideoActivity}.java
mkdir "$work/dex"
"$jdk/bin/jar" --create --file "$work/dex-input.jar" -C "$work/prod" com/fongmi/android/tv/player
JAVA_HOME="$jdk" "$sdk/build-tools/37.0.0/d8" --release --min-api 24 --lib "$platform" \
  --classpath "$work/common.jar" --output "$work/dex" "$work/dex-input.jar"
sha256sum "$work/dex/classes.dex"
for scenario in resume-live resume-vod expiry negative \
    foreground-error-before-return foreground-error-after-return foreground-no-lost foreground-wrong-loss \
    foreground-wrong-default-still-active foreground-sample-denied foreground-capture-unfocused \
    foreground-capture-noninteractive foreground-claim-unfocused foreground-claim-noninteractive \
    foreground-dispatch-unfocused foreground-dispatch-noninteractive foreground-focus-epoch foreground-screen-epoch \
    foreground-episode-changed foreground-switch-after-lost-delivery foreground-attempt-changed foreground-occurrence-changed foreground-player-changed \
    foreground-tls foreground-certificate foreground-protocol foreground-bad-http foreground-cancelled \
    foreground-wrong-surface foreground-fallback foreground-never-played foreground-late-callback \
    foreground-plain-expiry foreground-repeat-loss; do
  timeout -k 3 30 "${run[@]}" "$jdk/bin/java" -Xcheck:jni -cp "$work/test:$work/prod:$media/android-all.jar:$deps" \
     com.fongmi.android.tv.player.NetworkWakeRetryHostTest "$work/host-properties.so" "$scenario"
done
for sdk in 24 25; do
  for scenario in foreground-legacy-api-no-foreground resume-vod; do
    timeout -k 3 30 "${run[@]}" "$jdk/bin/java" -Dfixture.sdk="$sdk" -Xcheck:jni -cp "$work/test:$work/prod:$media/android-all.jar:$deps" \
       com.fongmi.android.tv.player.NetworkWakeRetryHostTest "$work/host-properties.so" "$scenario"
  done
done
python3 -I "$here/check-entrypoints.py" "$root"
