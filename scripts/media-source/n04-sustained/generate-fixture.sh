#!/bin/bash
set -euo pipefail
LC_ALL=C
test $# -eq 1
test ! -e "$1"
ffmpeg -hide_banner -loglevel error -nostdin -threads 1 -filter_threads 1 -filter_complex_threads 1 \
  -f lavfi -i 'nullsrc=size=320x180:rate=4,geq=lum=52+mod(floor(T)*3+floor(X/40)*17+floor(Y/30)*7\,128):cb=128:cr=128' \
  -f lavfi -i 'anullsrc=r=32000:cl=mono' \
  -t 276 -map 0:v:0 -map 1:a:0 -c:v libx264 -pix_fmt yuv420p -threads:v 1 -preset fast -crf 18 -g 24 \
  -c:a aac -b:a 24k -fflags +bitexact -movflags +faststart -y "$1"
