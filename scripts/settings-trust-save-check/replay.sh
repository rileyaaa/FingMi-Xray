#!/usr/bin/env bash
# Real editor/store/policy; controlled UI/Android Keystore receipts; no native certificate/connection claim.
set -euo pipefail
umask 077
here=$(cd -- "$(dirname -- "$0")" && pwd)
root=$(cd -- "$here/../.." && pwd)
if [[ $# != 4 ]]; then
  echo "usage: $0 JBR21 SDK37_ROOT VERIFIED_MEDIA3_DIR NEW_EXTERNAL_WORK" >&2
  exit 2
fi
jdk=$(realpath -e -- "$1"); sdk=$(realpath -e -- "$2"); media=$(realpath -e -- "$3"); work=$(realpath -m -- "$4")
case "$work" in "$root"|"$root"/*) exit 2;; esac
test ! -e "$work"; mkdir "$work"
platform="$sdk/platforms/android-37.0/android.jar"
printf '%s  %s\n' bf1b4387cc7ca94fc6ef684f040d9d16fbf16248e181819f020736ea2053f177 "$platform" \
   6be2218c6a53fe3c57bc22ebdc723edcb7270a8a6f187545708aa5c0ed813977 "$media/android-all.jar" | sha256sum -c --status
prior="$root/scripts/mpv-surface-probe"
cc -shared -fPIC -O2 -Wall -Wextra -Werror -I "$jdk/include" -I "$jdk/include/linux" \
  -o "$work/host-properties.so" "$prior/progressive-host-properties.c"
python3 -I "$here/extract-methods.py" "$root" "$work/EditorProjection.java"
run=(python3 -I "$prior/progressive-host-no-inet.py")
tv="$root/app/src/leanback/java/com/fingmi593/tv"
policy="$root/tv-extension/src/main/java/com/fingmi593/policy"
"${run[@]}" "$jdk/bin/javac" --release 17 -encoding UTF-8 -cp "$platform" -d "$work/classes" \
  "$tv/TvXrayStore.java" "$policy/"{ChannelRules,BuiltInStations,DraftInput,SettingWrites,SettingsEpoch}.java \
  "$work/EditorProjection.java" "$here/"{TrustWitness,FixturePreferences,PinConsentWitness}.java
for scenario in fresh existing; do
  timeout -k 3 30 "${run[@]}" "$jdk/bin/java" -Xcheck:jni -cp "$work/classes:$media/android-all.jar" \
    com.fingmi593.tv.TrustWitness "$work/host-properties.so" "$scenario"
done
timeout -k 3 30 "${run[@]}" "$jdk/bin/java" -Xcheck:jni -cp "$work/classes:$media/android-all.jar" \
  com.fingmi593.tv.PinConsentWitness "$work/host-properties.so"
"${run[@]}" "$jdk/bin/java" "$root/scripts/standby-recovery-check/SyntaxGate.java" "$tv/TvXraySettings.java"
