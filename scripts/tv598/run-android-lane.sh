#!/usr/bin/env bash
# All existing ordinary lanes, with one shared isolated execution boundary.
set -euo pipefail
lane="${1:?lane}"
: "${APK_SOURCE:?exact newly built commit}"
root="$RUNNER_TEMP/tv598-avd"
export JAVA_HOME="$JAVA_HOME_21_X64"
export PATH="$JAVA_HOME/bin:$PATH"
test "$RUNNER_ENVIRONMENT" = github-hosted
test -c /dev/kvm
test -d /run/systemd/system
api=30
[ "$lane" != media9 ] || api=28
python3 -I -B -u current/scripts/tv598/android-entry-test.py prepare "$root" "$ANDROID_HOME" "$GITHUB_WORKSPACE/reference" --api "$api"
case "$lane" in
  media|media9|vod-playback|live-playback|guide-ui|library-ui|autonext-ui|live-source-ui|remote-ui|catchup-ui)
set -euo pipefail
if ! command -v ffmpeg >/dev/null; then
  sudo -n apt-get update -qq
  sudo -n env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends ffmpeg
fi
ffmpeg -version > "$RUNNER_TEMP/tv598-avd/FIXTURE_TOOL.txt"
python3 -I -B -u current/scripts/tv598/android-media-test.py fixtures "$RUNNER_TEMP/tv598-avd"

  ;;
  track-ui|buttons-ui)
set -euo pipefail
if ! command -v ffmpeg >/dev/null; then
  sudo -n apt-get update -qq
  sudo -n env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends ffmpeg
fi
ffmpeg -version > "$RUNNER_TEMP/tv598-avd/FIXTURE_TOOL.txt"
python3 -I -B -u current/scripts/tv598/android-media-test.py fixtures "$RUNNER_TEMP/tv598-avd"

export JAVA_HOME="$JAVA_HOME_21_X64"
export PATH="$JAVA_HOME/bin:$PATH"
python3 -I -B current/scripts/tv598/build-menu-automation.py "$ANDROID_HOME" "$RUNNER_TEMP/tv598-avd/menu-automation"

  ;;
  catalog-ui|search-retry|storage-ui|settings-ui|home-recovery|wallpaper-ui|keyboard|folder-ui)
:
  ;;
  background-ui)
set -euo pipefail
if ! command -v ffmpeg >/dev/null; then
  sudo -n apt-get update -qq
  sudo -n env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends ffmpeg
fi
ffmpeg -version > "$RUNNER_TEMP/tv598-avd/FIXTURE_TOOL.txt"
python3 -I -B -u current/scripts/tv598/android-media-test.py fixtures "$RUNNER_TEMP/tv598-avd" --duration 180

  ;;
  controls-ui)
set -euo pipefail
if ! command -v ffmpeg >/dev/null; then
  sudo -n apt-get update -qq
  sudo -n env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends ffmpeg
fi
ffmpeg -version > "$RUNNER_TEMP/tv598-avd/FIXTURE_TOOL.txt"
python3 -I -B -u current/scripts/tv598/android-media-test.py fixtures "$RUNNER_TEMP/tv598-avd" --subtitle-pair

  ;;
  subtitle-ui|subtitle-resume-ui)
set -euo pipefail
if ! command -v ffmpeg >/dev/null; then
  sudo -n apt-get update -qq
  sudo -n env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends ffmpeg
fi
ffmpeg -version > "$RUNNER_TEMP/tv598-avd/FIXTURE_TOOL.txt"
python3 -I -B -u current/scripts/tv598/android-media-test.py fixtures "$RUNNER_TEMP/tv598-avd" --subtitle-pair

export JAVA_HOME="$JAVA_HOME_21_X64"
export PATH="$JAVA_HOME/bin:$PATH"
python3 -I -B current/scripts/tv598/build-menu-automation.py "$ANDROID_HOME" "$RUNNER_TEMP/tv598-avd/menu-automation"

  ;;
  live-library-ui)
set -euo pipefail
if ! command -v ffmpeg >/dev/null; then
  sudo -n apt-get update -qq
  sudo -n env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends ffmpeg
fi
ffmpeg -version > "$RUNNER_TEMP/tv598-avd/FIXTURE_TOOL.txt"
python3 -I -B -u current/scripts/tv598/android-media-test.py fixtures "$RUNNER_TEMP/tv598-avd"

set -euo pipefail
export JAVA_HOME="$JAVA_HOME_21_X64"
python3 -I -B current/scripts/tv598/build-live-library-automation.py "$ANDROID_HOME" "$RUNNER_TEMP/tv598-avd/live-library-automation"

  ;;
  external-return-ui)
set -euo pipefail
if ! command -v ffmpeg >/dev/null; then
  sudo -n apt-get update -qq
  sudo -n env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends ffmpeg
fi
ffmpeg -version > "$RUNNER_TEMP/tv598-avd/FIXTURE_TOOL.txt"
python3 -I -B -u current/scripts/tv598/android-media-test.py fixtures "$RUNNER_TEMP/tv598-avd"

set -euo pipefail
export JAVA_HOME="$JAVA_HOME_21_X64"
export PATH="$JAVA_HOME/bin:$PATH"
python3 -I -B current/scripts/tv598/build-external-caller.py "$ANDROID_HOME" "$RUNNER_TEMP/tv598-avd/external-caller"

  ;;
  dlna-ui)
set -euo pipefail
sudo -n apt-get update -qq
sudo -n env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends ffmpeg
export JAVA_HOME="$JAVA_HOME_21_X64"
export PATH="$JAVA_HOME/bin:$PATH"
python3 -I -B current/scripts/tv598/android-media-test.py fixtures "$RUNNER_TEMP/tv598-avd" --duration 180
python3 -I -B current/scripts/tv598/build-upnp-probe.py "$ANDROID_HOME" "$RUNNER_TEMP/tv598-avd/upnp-probe"

  ;;
  optical-ui)
set -euo pipefail
sudo -n apt-get update -qq
sudo -n env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends ffmpeg genisoimage
python3 -I -B current/scripts/tv598/android-optical-ui.py fixtures "$RUNNER_TEMP/tv598-avd"

  ;;
  *) exit 2;;
esac
extra=()
if [ "$(stat -c %G /dev/kvm)" = kvm ]; then extra+=(-p SupplementaryGroups=kvm); fi
unit="tv598-$lane-$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT"
trap 'sudo -n systemctl stop "$unit.service" || true' EXIT
run() {
  local env_flags=()
  if [ "${TV598_RELEASE_SMOKE:-}" = 1 ]; then env_flags=("--setenv=TV598_RELEASE_SMOKE=1"); fi
  sudo -n /usr/bin/systemd-run --quiet --wait --pipe --collect --service-type=exec \
    "--unit=$unit" "${env_flags[@]}" "--uid=$(id -u)" "--gid=$(id -g)" "--working-directory=$root" \
    -p PrivateNetwork=yes -p NoNewPrivileges=yes -p PrivateTmp=yes \
    -p RuntimeMaxSec=2500 -p TimeoutStopSec=15 "${extra[@]}" -- /usr/bin/python3 "$@"
}
case "$lane" in
  media) run -I -B -u "$GITHUB_WORKSPACE/current/scripts/tv598/android-media-test.py" \
  isolated "$RUNNER_TEMP/tv598-avd" --sdk "$ANDROID_HOME" --reference "$GITHUB_WORKSPACE/reference" \
  --pair "$RUNNER_TEMP/tv598-pair" --source "$APK_SOURCE";;
  media9) run -I -B -u "$GITHUB_WORKSPACE/current/scripts/tv598/android-media-test.py" \
  isolated "$RUNNER_TEMP/tv598-avd" --sdk "$ANDROID_HOME" --reference "$GITHUB_WORKSPACE/reference" \
  --pair "$RUNNER_TEMP/tv598-pair" --source "$APK_SOURCE" --api 28;;
  vod-playback) run -I -B -u "$GITHUB_WORKSPACE/current/scripts/tv598/android-vod-playback.py" \
  "$RUNNER_TEMP/tv598-avd" --sdk "$ANDROID_HOME" --reference "$GITHUB_WORKSPACE/reference" \
  --pair "$RUNNER_TEMP/tv598-pair" --source "$APK_SOURCE";;
  live-playback) run -I -B -u "$GITHUB_WORKSPACE/current/scripts/tv598/android-vod-playback.py" \
  "$RUNNER_TEMP/tv598-avd" --sdk "$ANDROID_HOME" --reference "$GITHUB_WORKSPACE/reference" \
  --pair "$RUNNER_TEMP/tv598-pair" --source "$APK_SOURCE" --journey live;;
  track-ui) run -I -B -u "$GITHUB_WORKSPACE/current/scripts/tv598/android-media-test.py" \
  isolated "$RUNNER_TEMP/tv598-avd" --sdk "$ANDROID_HOME" --reference "$GITHUB_WORKSPACE/reference" \
  --pair "$RUNNER_TEMP/tv598-pair" --source "$APK_SOURCE" --plan "$GITHUB_WORKSPACE/current/.ac/tv598-track-ui.json";;
  guide-ui) run -I -B -u "$GITHUB_WORKSPACE/current/scripts/tv598/android-vod-playback.py" \
  "$RUNNER_TEMP/tv598-avd" --sdk "$ANDROID_HOME" --reference "$GITHUB_WORKSPACE/reference" \
  --pair "$RUNNER_TEMP/tv598-pair" --source "$APK_SOURCE" --journey guide;;
  catalog-ui) run -I -B -u "$GITHUB_WORKSPACE/current/scripts/tv598/android-entry-test.py" \
  isolated "$RUNNER_TEMP/tv598-avd" "$ANDROID_HOME" "$GITHUB_WORKSPACE/reference" \
  --pair "$RUNNER_TEMP/tv598-pair" --source "$APK_SOURCE" --journey catalog;;
  search-retry) run -I -B -u "$GITHUB_WORKSPACE/current/scripts/tv598/android-entry-test.py" \
  isolated "$RUNNER_TEMP/tv598-avd" "$ANDROID_HOME" "$GITHUB_WORKSPACE/reference" \
  --pair "$RUNNER_TEMP/tv598-pair" --source "$APK_SOURCE" --journey search-retry;;
  storage-ui) run -I -B -u "$GITHUB_WORKSPACE/current/scripts/tv598/android-entry-test.py" \
  isolated "$RUNNER_TEMP/tv598-avd" "$ANDROID_HOME" "$GITHUB_WORKSPACE/reference" \
  --pair "$RUNNER_TEMP/tv598-pair" --source "$APK_SOURCE" --journey storage;;
  background-ui) run -I -B -u "$GITHUB_WORKSPACE/current/scripts/tv598/android-media-test.py" \
  isolated "$RUNNER_TEMP/tv598-avd" --sdk "$ANDROID_HOME" --reference "$GITHUB_WORKSPACE/reference" \
  --pair "$RUNNER_TEMP/tv598-pair" --source "$APK_SOURCE" --plan "$GITHUB_WORKSPACE/current/.ac/tv598-background-ui.json";;
  settings-ui) run -I -B -u "$GITHUB_WORKSPACE/current/scripts/tv598/android-entry-test.py" \
  isolated "$RUNNER_TEMP/tv598-avd" "$ANDROID_HOME" "$GITHUB_WORKSPACE/reference" \
  --pair "$RUNNER_TEMP/tv598-pair" --source "$APK_SOURCE" --journey settings-ui;;
  home-recovery) run -I -B -u "$GITHUB_WORKSPACE/current/scripts/tv598/android-entry-test.py" \
  isolated "$RUNNER_TEMP/tv598-avd" "$ANDROID_HOME" "$GITHUB_WORKSPACE/reference" \
  --pair "$RUNNER_TEMP/tv598-pair" --source "$APK_SOURCE" --journey home-recovery;;
  wallpaper-ui) run -I -B -u "$GITHUB_WORKSPACE/current/scripts/tv598/android-entry-test.py" \
  isolated "$RUNNER_TEMP/tv598-avd" "$ANDROID_HOME" "$GITHUB_WORKSPACE/reference" \
  --pair "$RUNNER_TEMP/tv598-pair" --source "$APK_SOURCE" --journey wallpaper;;
  controls-ui) run -I -B -u "$GITHUB_WORKSPACE/current/scripts/tv598/android-media-test.py" \
  isolated "$RUNNER_TEMP/tv598-avd" --sdk "$ANDROID_HOME" --reference "$GITHUB_WORKSPACE/reference" \
  --pair "$RUNNER_TEMP/tv598-pair" --source "$APK_SOURCE" --plan "$GITHUB_WORKSPACE/current/.ac/tv598-controls-ui.json";;
  subtitle-ui) run -I -B -u "$GITHUB_WORKSPACE/current/scripts/tv598/android-media-test.py" \
  isolated "$RUNNER_TEMP/tv598-avd" --sdk "$ANDROID_HOME" --reference "$GITHUB_WORKSPACE/reference" \
  --pair "$RUNNER_TEMP/tv598-pair" --source "$APK_SOURCE" --plan "$GITHUB_WORKSPACE/current/.ac/tv598-subtitle-ui.json";;
  subtitle-resume-ui) run -I -B -u "$GITHUB_WORKSPACE/current/scripts/tv598/android-media-test.py" \
  isolated "$RUNNER_TEMP/tv598-avd" --sdk "$ANDROID_HOME" --reference "$GITHUB_WORKSPACE/reference" \
  --pair "$RUNNER_TEMP/tv598-pair" --source "$APK_SOURCE" --plan "$GITHUB_WORKSPACE/current/.ac/tv598-subtitle-resume-ui.json";;
  library-ui) run -I -B -u "$GITHUB_WORKSPACE/current/scripts/tv598/android-vod-playback.py" \
  "$RUNNER_TEMP/tv598-avd" --sdk "$ANDROID_HOME" --reference "$GITHUB_WORKSPACE/reference" \
  --pair "$RUNNER_TEMP/tv598-pair" --source "$APK_SOURCE" --journey library;;
  autonext-ui) run -I -B -u "$GITHUB_WORKSPACE/current/scripts/tv598/android-vod-playback.py" \
  "$RUNNER_TEMP/tv598-avd" --sdk "$ANDROID_HOME" --reference "$GITHUB_WORKSPACE/reference" \
  --pair "$RUNNER_TEMP/tv598-pair" --source "$APK_SOURCE" --journey autonext;;
  live-library-ui) run -I -B -u "$GITHUB_WORKSPACE/current/scripts/tv598/android-vod-playback.py" \
  "$RUNNER_TEMP/tv598-avd" --sdk "$ANDROID_HOME" --reference "$GITHUB_WORKSPACE/reference" \
  --pair "$RUNNER_TEMP/tv598-pair" --source "$APK_SOURCE" --journey live-library;;
  external-return-ui) run -I -B -u "$GITHUB_WORKSPACE/current/scripts/tv598/android-vod-playback.py" \
  "$RUNNER_TEMP/tv598-avd" --sdk "$ANDROID_HOME" --reference "$GITHUB_WORKSPACE/reference" \
  --pair "$RUNNER_TEMP/tv598-pair" --source "$APK_SOURCE" --journey external-return;;
  live-source-ui) run -I -B -u "$GITHUB_WORKSPACE/current/scripts/tv598/android-vod-playback.py" \
  "$RUNNER_TEMP/tv598-avd" --sdk "$ANDROID_HOME" --reference "$GITHUB_WORKSPACE/reference" \
  --pair "$RUNNER_TEMP/tv598-pair" --source "$APK_SOURCE" --journey live-source;;
  keyboard) run -I -B -u "$GITHUB_WORKSPACE/current/scripts/tv598/android-entry-test.py" \
  isolated "$RUNNER_TEMP/tv598-avd" "$ANDROID_HOME" "$GITHUB_WORKSPACE/reference" \
  --pair "$RUNNER_TEMP/tv598-pair" --source "$APK_SOURCE" --journey keyboard;;
  folder-ui) run -I -B -u "$GITHUB_WORKSPACE/current/scripts/tv598/android-entry-test.py" \
  isolated "$RUNNER_TEMP/tv598-avd" "$ANDROID_HOME" "$GITHUB_WORKSPACE/reference" \
  --pair "$RUNNER_TEMP/tv598-pair" --source "$APK_SOURCE" --journey folder;;
  buttons-ui) run -I -B -u "$GITHUB_WORKSPACE/current/scripts/tv598/android-media-test.py" \
  isolated "$RUNNER_TEMP/tv598-avd" --sdk "$ANDROID_HOME" --reference "$GITHUB_WORKSPACE/reference" \
  --pair "$RUNNER_TEMP/tv598-pair" --source "$APK_SOURCE" --plan "$GITHUB_WORKSPACE/current/.ac/tv598-buttons-ui.json";;
  remote-ui) run -I -B -u "$GITHUB_WORKSPACE/current/scripts/tv598/android-media-test.py" \
  isolated "$RUNNER_TEMP/tv598-avd" --sdk "$ANDROID_HOME" --reference "$GITHUB_WORKSPACE/reference" \
  --pair "$RUNNER_TEMP/tv598-pair" --source "$APK_SOURCE" --plan "$GITHUB_WORKSPACE/current/.ac/tv598-remote-ui.json";;
  catchup-ui) run -I -B -u "$GITHUB_WORKSPACE/current/scripts/tv598/android-vod-playback.py" \
  "$RUNNER_TEMP/tv598-avd" --sdk "$ANDROID_HOME" --reference "$GITHUB_WORKSPACE/reference" \
  --pair "$RUNNER_TEMP/tv598-pair" --source "$APK_SOURCE" --journey catchup;;
  dlna-ui) run -I -B -u "$GITHUB_WORKSPACE/current/scripts/tv598/android-dlna-ui.py" \
  "$RUNNER_TEMP/tv598-avd" --sdk "$ANDROID_HOME" --reference "$GITHUB_WORKSPACE/reference" \
  --pair "$RUNNER_TEMP/tv598-pair" --source "$APK_SOURCE";;
  optical-ui) run -I -B -u "$GITHUB_WORKSPACE/current/scripts/tv598/android-optical-ui.py" run \
  "$RUNNER_TEMP/tv598-avd" --sdk "$ANDROID_HOME" --reference "$GITHUB_WORKSPACE/reference" \
  --pair "$RUNNER_TEMP/tv598-pair" --source "$APK_SOURCE";;
  *) exit 2;;
esac
