#!/usr/bin/env bash
# Run stock Media3 in local Robolectric only. No native load, Android device, or downloads here.
set -euo pipefail
umask 077
if [[ $# != 4 || -z ${JAVA_HOME:-} || -z ${ANDROID_HOME:-} ]]; then
  echo 'Usage: JAVA_HOME=... ANDROID_HOME=... bash run-host.sh <Android probe output> <Maven classpath file> <Robolectric API34 jar> <fresh output>' >&2
  exit 2
fi
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
proof=$(realpath -e -- "$1")
cp_file=$(realpath -e -- "$2")
api34=$(realpath -e -- "$3")
[[ $(sha256sum -- "$api34" | cut -d' ' -f1) == 3fdac2d463f431c6b8d83b9d0ca739e795de75fffedee648c6761bd4bd864701 ]]
android="$ANDROID_HOME/platforms/android-37.0/android.jar"
if [[ ! -r "$android" ]]; then android="$ANDROID_HOME/platforms/android-37/android.jar"; fi
[[ -r "$android" && -r "$proof/classes/com/fongmi/android/tv/probe/MpvMedia3FixturePlayer.class" ]]
export FINGMI593_MPV_TRACK_BEFORE="$proof/tracks-before.bin"
export FINGMI593_MPV_TRACK_AFTER="$proof/tracks-after.bin"
[[ -s "$FINGMI593_MPV_TRACK_BEFORE" && -s "$FINGMI593_MPV_TRACK_AFTER" ]]
mkdir -- "$4"
out=$(realpath -e -- "$4")
mkdir "$out/jars" "$out/host-sdk" "$out/test-classes"
ln -s "$api34" "$out/host-sdk/android-all-instrumented-14-robolectric-10818077-i7.jar"
cp=
while IFS= read -r part; do
  [[ -r "$part" ]]
  case "$part" in
    */media3-common-1.11.1.aar)
      [[ $(sha256sum -- "$part" | cut -d' ' -f1) == 50813cf219c7c93ed8a32a750891ca6d1280729ecf7a90c49567adacd67ef31b ]] ;;
    */guava-33.3.1-android.jar)
      [[ $(sha256sum -- "$part" | cut -d' ' -f1) == 2c3e41d1b380f2044d257947a3aa82dabf3ae4b978622745254aa18b6cf89ab0 ]] ;;
    */failureaccess-1.0.2.jar)
      [[ $(sha256sum -- "$part" | cut -d' ' -f1) == 8a8f81cf9b359e3f6dfa691a1e776985c061ef2f223c9b2c80753e1b458e8064 ]] ;;
  esac
  if [[ "$part" == *.aar ]]; then
    jar="$out/jars/$(basename -- "${part%.aar}").jar"
    unzip -p "$part" classes.jar > "$jar"
    part="$jar"
  fi
  cp="${cp:+$cp:}$part"
done < <(tr ':' '\n' < "$cp_file"; printf '\n')
"$JAVA_HOME/bin/javac" --release 8 -Xlint:-options -cp "$proof/classes:$android:$cp" \
  -d "$out/test-classes" "$here/MpvMedia3FixturePlayerHostTest.java"
"$JAVA_HOME/bin/java" -ea -Drobolectric.offline=true -Drobolectric.dependency.dir="$out/host-sdk" \
  -classpath "$out/test-classes:$proof/classes:$cp:$android" org.junit.runner.JUnitCore \
  com.fongmi.android.tv.probe.MpvMedia3FixturePlayerHostTest | tee "$out/listeners.log"
