#!/usr/bin/env bash
# Exact TV policy/adapter production Java compiles against SDK37; tiny host-only
# lifecycle doubles stimulate its real methods without pretending to be a TV.
set -euo pipefail
umask 077
here=$(cd -- "$(dirname -- "$0")" && pwd)
root=$(cd -- "$here/../.." && pwd)
if [[ $# != 3 ]]; then
  echo "usage: $0 JBR21 SDK37_ROOT NEW_EXTERNAL_WORK" >&2
  exit 2
fi
jdk=$(realpath -e -- "$1"); sdk=$(realpath -e -- "$2"); work=$(realpath -m -- "$3")
case "$work" in "$root"|"$root"/*) exit 2;; esac
test ! -e "$work"
mkdir "$work"
platform="$sdk/platforms/android-37.0/android.jar"
printf '%s  %s\n' bf1b4387cc7ca94fc6ef684f040d9d16fbf16248e181819f020736ea2053f177 "$platform" | sha256sum -c --status
noinet="$root/scripts/mpv-surface-probe/progressive-host-no-inet.py"
run=(python3 -I "$noinet")
prod="$root/tv-extension/src/main/java/com/fingmi593/policy"
harness="$root/tv-extension/src/test/java/com/fingmi593/policy/PolicyContract.java"
adapter="$root/app/src/leanback/java/com/fingmi593/tv/TvNetworkRecovery.java"
renderer="$root/app/src/leanback/java/com/fingmi593/tv/TvRendererLifecycle.java"
"${run[@]}" "$jdk/bin/javac" --release 17 -encoding UTF-8 -Xlint:all,-classfile -Werror -cp "$platform" \
  -d "$work/prod" "$prod/"*.java "$harness" "$adapter" "$renderer"
"${run[@]}" "$jdk/bin/java" -cp "$work/prod" com.fingmi593.policy.PolicyContract
mapfile -t standins < <(find "$here/framework-fixture" -type f -name '*.java' | LC_ALL=C sort)
"${run[@]}" "$jdk/bin/javac" --release 17 -encoding UTF-8 -Xlint:all,-classfile -Werror -cp "$work/prod" \
  -d "$work/test" "${standins[@]}" "$here/StandbyContract.java" "$here/SyntaxGate.java"
"${run[@]}" "$jdk/bin/java" -cp "$work/test" SyntaxGate "$adapter" \
  "$root/app/src/leanback/java/com/fongmi/android/tv/ui/activity/"{HomeActivity,LiveActivity,VideoActivity}.java
test ! -d "$work/prod/android" # The host doubles never enter compile or DEX for the TV adapter.
mkdir "$work/dex"
"${run[@]}" "$jdk/bin/jar" --create --file "$work/adapter.jar" -C "$work/prod" com/fingmi593/tv
JAVA_HOME="$jdk" "${run[@]}" "$sdk/build-tools/37.0.0/d8" --release --min-api 24 --lib "$platform" \
  --classpath "$work/prod" --output "$work/dex" "$work/adapter.jar"
sha256sum "$work/dex/classes.dex"
for v in 24 37; do
  for scenario in ordinary live-visit standby screen-live screen-vod idle-live idle-vod short-live short-vod back-live back-vod handover teardown retiring-pause retiring-replace retiring-staggered retiring-cancel retiring-denied late-bind loss-grace loss-last observer-late terminal-between terminal-silent pause-threshold pause-short pause-switch pause-after-wake replace-threshold replace-short replace-switch links-late links-cosmetic links-unavailable family-home family-live family-vod loss-unreported power-hint power-home power-live power-vod power-cancel power-cold power-wake power-late attach-home attach-live attach-vod attach-back attach-cold attach-cancel first-registration late-wake-ready late-wake-cancelled late-wake-network watch-power watch-stale watch-uncertain watch-late watch-short watch-after watch-denied watch-cancel watch-screen watch-exhaust receiver-cold receiver-back receiver-long receiver-owner receiver-network receiver-denied receiver-cancel receiver-finish receiver-destroy receiver-asleep staggered-return staggered-after staggered-cancel staggered-screen staggered-exhaust staggered-denied manager-cold manager-missing manager-throw manager-short manager-cancel manager-screen manager-power manager-power-lag manager-exhaust manager-denied sample-first sample-short sample-resume sample-wake sample-loss sample-lost-switch sample-network sample-links sample-duplicate sample-cancel sample-screen sample-exhaust sample-denied power-error-attach power-error-change power-error-wake power-error-ticket power-error-cancel power-error-limit power-error-denied power-error-cold power-error-owner; do
    "${run[@]}" "$jdk/bin/java" -Dfixture.sdk="$v" -cp "$work/prod:$work/test" StandbyContract "$scenario"
  done
done
# Normal foreground Wifi transitions: constrain an onLost hint to an
# independent offline sample and the actual TV item on both guest API levels.
for v in 28 30; do
  for scenario in same-default-new-episode same-default-same-episode same-attempt-new-outage-duplicate same-attempt-item-replaced same-outage-duplicate new-default available-is-not-lost return-sample-unstable focus-loss callback-races-default-publication fast-player-error item-changed-before-sample handover-is-not-offline loss-confirmation-expired stale-then-absent stale-then-handover stale-then-confirmed-return stale-occurrence-replaced stale-expired stale-owner-paused silent-loss-late-error silent-loss-focus silent-loss-handover silent-loss-no-gap; do
    "${run[@]}" "$jdk/bin/java" -Dfixture.sdk="$v" -cp "$work/prod:$work/test" ForegroundLossContract "$scenario" candidate
  done
done
python3 -I "$here/check-entrypoints.py" "$root"
