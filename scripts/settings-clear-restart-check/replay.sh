#!/usr/bin/env bash
# Stock SDK compile + controlled preference/Keystore receipts, not Android device validation.
set -euo pipefail
umask 077
here=$(cd -- "$(dirname -- "$0")" && pwd)
root=$(cd -- "$here/../.." && pwd)
if [[ $# < 4 || $# > 5 ]]; then
  echo "usage: $0 JBR21 SDK37_ROOT VERIFIED_ANDROID_ALL_DIR NEW_EXTERNAL_WORK [VERIFIED_OLD_593_STORE_JAVA]" >&2
  exit 2
fi
jdk=$(realpath -e -- "$1"); sdk=$(realpath -e -- "$2"); media=$(realpath -e -- "$3"); work=$(realpath -m -- "$4")
case "$work" in "$root"|"$root"/*) exit 2;; esac
test ! -e "$work"; mkdir "$work"
platform="$sdk/platforms/android-37.0/android.jar"; runtime="$media/android-all.jar"
printf '%s  %s\n' bf1b4387cc7ca94fc6ef684f040d9d16fbf16248e181819f020736ea2053f177 "$platform" \
   6be2218c6a53fe3c57bc22ebdc723edcb7270a8a6f187545708aa5c0ed813977 "$runtime" | sha256sum -c --status
prior="$root/scripts/mpv-surface-probe"
no_inet="$prior/progressive-host-no-inet.py"
cc -shared -fPIC -O2 -Wall -Wextra -Werror -I "$jdk/include" -I "$jdk/include/linux" \
  -o "$work/host-properties.so" "$prior/progressive-host-properties.c"
export TV_XRAY_WITNESS_HOST_PROPERTIES="$work/host-properties.so"
tv="$root/app/src/leanback/java/com/fingmi593/tv"
policy="$root/tv-extension/src/main/java/com/fingmi593/policy"
compile() {
  python3 -I "$no_inet" "$jdk/bin/javac" --release 17 -encoding UTF-8 -cp "$platform" -d "$1" \
    "$2" "$policy/"{DraftInput,SettingWrites,ChannelRules,BuiltInStations}.java "$here/RestartWitness.java"
}
compile "$work/candidate" "$tv/TvXrayStore.java"
old="$work/candidate"
if [[ $# == 5 ]]; then
  oldest=$(realpath -e -- "$5")
  python3 -I - "$oldest" <<'PY'
import pathlib,sys,hashlib
data=pathlib.Path(sys.argv[1]).read_bytes()
assert hashlib.sha1(f'blob {len(data)}\0'.encode()+data).hexdigest()=='147a3a4cca14b64ded56b66b5d19430deb9832c5'
PY
  old="$work/oldest"
  compile "$old" "$oldest"
fi
bash "$here/scenarios.sh" "$jdk/bin/java" "$no_inet" "$runtime" "$old" "$work/candidate" - "$work"
