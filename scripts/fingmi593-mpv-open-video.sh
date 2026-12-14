#!/usr/bin/env bash
# Decode and composite synthetic 160x96 frames in MPV's Linux software renderer.
set -euo pipefail
umask 077
export LC_ALL=C
modes=(armeabi-v7a arm64-v8a linux-host)
if [[ "${1:-}" == --host-only ]]; then modes=(linux-host); shift; fi
if [[ $# != 3 ]]; then
  echo 'Usage: bash scripts/fingmi593-mpv-open-video.sh <software-video MPV result> <DejaVuSans.ttf> <new output directory>' >&2
  exit 2
fi
m=$(realpath -e -- "$1")
font=$(realpath -e -- "$2")
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
mkdir -- "$3"
b=$(realpath -e -- "$3")
[[ "$b$m" != *:* && "$b$m" != *$'\n'* ]]
f="$m/ffmpeg"
p="$m/linux-host/prefix"
# Input is an already verified local experiment, not a downloaded executable.
for abi in "${modes[@]}"; do
  name="$abi/libffmpeg.so"
  want=$(awk -v p="$name" '$2==p && NF==2 && length($1)==64 && $1~/^[0-9a-f]+$/{print $1}' "$m/ffmpeg-input-SHA256SUMS")
  got=$(sha256sum "$f/$name" | cut -d' ' -f1)
  [[ -n "$want" && "$want" == "$got" ]]
done
[[ -s "$p/lib/libmpv.so" && -s "$p/lib/libass.so" ]]
cp -- "$font" "$b/DejaVuSans.ttf"
(
  cd -- "$b"
  echo '57f73e11f51999432bf7ab22ce55b6f945d5eca1bf824404cfa9ec2e3718c84e  DejaVuSans.ttf' | sha256sum -c
)
cat > "$b/caption.ass" <<'ASS'
[Script Info]
ScriptType: v4.00+
PlayResX: 160
PlayResY: 96

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,DejaVu Sans,16,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,1,0,2,6,6,10,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:00.28,0:00:00.68,Default,,0,0,0,,ASS pixel probe
ASS
cat > "$b/caption.srt" <<'SRT'
1
00:00:00,280 --> 00:00:00,680
SRT pixel probe
SRT
ffmpeg -nostdin -hide_banner -loglevel error -f lavfi -i 'color=c=black:s=160x96:r=25:d=1.20,drawbox=x=12:y=10:w=34:h=20:color=red:t=fill' \
  -an -c:v mpeg4 -bf 0 -g 1 -q:v 3 -attach "$b/DejaVuSans.ttf" -metadata:s:t mimetype=application/x-truetype-font "$b/plain.mkv"
ffmpeg -nostdin -hide_banner -loglevel error -i "$b/plain.mkv" -i "$b/caption.ass" \
  -map 0:v:0 -map 1:s:0 -map 0:t:0 -c copy "$b/embedded.mkv"
cc -std=c17 -Wall -Wextra -Werror -I"$p/include" -I"$f/ffmpeg-8.1.4" -I"$f/linux-host" \
  "$here/fingmi593-mpv-open-render.c" -L"$p/lib" -lmpv -L"$f/linux-host" -lffmpeg \
  "-Wl,-rpath,$p/lib:$f/linux-host" "-Wl,-rpath-link,$p/lib" -o "$b/render"
extra=()
if [[ ${FINGMI593_OPEN_TV_DECODERS:-0} == 1 ]]; then
  ffmpeg -nostdin -hide_banner -loglevel error -i "$b/plain.mkv" -map 0:v:0 \
    -c:v libx264 -threads 1 -bf 0 -g 1 -pix_fmt yuv420p "$b/avc.mkv"
  extra+=("$b/avc.mkv")
fi
ulimit -c 0
env -u LD_PRELOAD LD_LIBRARY_PATH="$p/lib:$f/linux-host" "$b/render" "$b/plain.mkv" "$b/embedded.mkv" "$b/caption.ass" "$b/caption.srt" "${extra[@]}" | tee "$b/render.log"
