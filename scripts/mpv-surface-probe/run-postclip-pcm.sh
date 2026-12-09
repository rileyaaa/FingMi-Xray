#!/usr/bin/env bash
# Exact source-built MPV only, host proof and synthetic files, no device or APK.
set -euo pipefail
umask 077
export LC_ALL=C
[[ $# == 2 ]] || { echo 'Usage: bash run-postclip-pcm.sh <verified MPV producer> <fresh output>' >&2; exit 2; }
m=$(realpath -e -- "$1")
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
[[ $(cat "$m/POSTCLIP_PCM_MODE") == 1 ]]
mrel=mpv-surface-probe
for f in "$mrel/mpv-v0.41.0-postclip-pcm.patch" "$mrel/fingmi593_pcm_tap.c" "$mrel/fingmi593_pcm_tap.h"; do
  wanted=$(awk -v f="$f" '$2==f{print $1}' "$m/MPV_SOURCE_PATCH_SHA256SUMS")
  [[ -n "$wanted" && $(sha256sum -- "$here/${f##*/}" | cut -d' ' -f1) == "$wanted" ]]
done
mkdir -- "$2"
o=$(realpath -e -- "$2")
[[ "$m$o" != *:* && "$m$o" != *$'\n'* ]]
p="$m/linux-host/prefix"
f="$m/ffmpeg/linux-host"
# Both independently recognizable audio tracks are native decoded FLAC.
# The second one contains true media silence, not synthetic AO underflow.
ffmpeg -nostdin -hide_banner -loglevel error \
  -f lavfi -i "aevalsrc=0.32*sin(2*PI*if(lt(t\,1.2)\,503\,733)*t):s=48000:d=4.4" \
  -f lavfi -i "aevalsrc=if(between(t\,2.42\,2.95)\,0\,0.32*sin(2*PI*997*t)):s=44100:d=4.4" \
  -map 0:a -map 1:a -c:a flac "$o/tap-fixture.mka"
c++ -std=c++17 -O2 -Wall -Wextra -Werror -DFINGMI593_PROVEN_SCRIPTLESS=1 -I"$p/include" \
  "$here/MpvPostclipPcmSmoke.cpp" -L"$p/lib" -lmpv "-Wl,-rpath-link,$p/lib" "-Wl,-rpath-link,$f" -o "$o/postclip"
for i in {1..3}; do
  env -u LD_PRELOAD LD_LIBRARY_PATH="$p/lib:$f" timeout 30s "$o/postclip" "$o/tap-fixture.mka" | tee "$o/postclip-$i.log"
done
