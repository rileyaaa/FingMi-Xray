#!/usr/bin/env bash
# The external ffmpeg CLI generates/references samples. The decoder under test is libffmpeg.so.
set -euo pipefail
base=$(realpath -e -- "$1")
here=$(cd -- "$(dirname -- "$0")" && pwd)
cd -- "$base"
mkdir video-test
cd video-test
cc -std=c17 -Wall -Wextra -Werror -I../ffmpeg-8.1.4 -I../linux-host \
  "$here/video-check.c" -L../linux-host -Wl,-rpath,'$ORIGIN/../linux-host' -lffmpeg -o decode
unset LD_PRELOAD LD_LIBRARY_PATH
for codec in h264 hevc vp9; do
  case "$codec" in
    h264) encode=(-c:v libx264 -preset veryfast -bf 2) ;;
    hevc) encode=(-c:v libx265 -preset ultrafast -x265-params pools=none:frame-threads=1:log-level=error:bframes=2) ;;
    vp9) encode=(-c:v libvpx-vp9 -deadline realtime -cpu-used 8) ;;
  esac
  ffmpeg -nostdin -hide_banner -loglevel error -f lavfi -i testsrc2=size=96x64:rate=25 \
    -frames:v 16 -threads 1 -an -pix_fmt yuv420p "${encode[@]}" "$codec.mkv"
  ffmpeg -nostdin -hide_banner -loglevel error -protocol_whitelist file -i "$codec.mkv" \
    -threads 1 -pix_fmt yuv420p -f rawvideo "$codec.yuv"
  ./decode "$codec" "$codec.mkv" "$codec.yuv"
done
