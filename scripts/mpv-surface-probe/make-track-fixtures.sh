#!/usr/bin/env bash
# Local synthetic media only. Keep fixture bytes outside the repository.
set -euo pipefail
o=$1
cat > "$o/embedded-zho.ass" <<'ASS'
[Script Info]
ScriptType: v4.00+
PlayResX: 160
PlayResY: 96
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,DejaVu Sans,14,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,2,5,5,5,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:00.10,0:00:03.20,Default,,0,0,0,,Localized caption
ASS
cat > "$o/embedded-eng.srt" <<'SRT'
1
00:00:00,100 --> 00:00:03,200
English caption
SRT
ffmpeg -nostdin -hide_banner -loglevel error -f lavfi -i 'color=c=red:s=160x96:r=25:d=4' \
  -f lavfi -i 'sine=frequency=509:sample_rate=48000:duration=4' \
  -f lavfi -i 'sine=frequency=887:sample_rate=44100:duration=4' \
  -i "$o/embedded-zho.ass" -i "$o/embedded-eng.srt" \
  -map 0:v:0 -map 1:a:0 -map 2:a:0 -map 3:s:0 -map 4:s:0 \
  -c:v mpeg4 -bf 0 -g 1 -q:v 3 -c:a pcm_s16le -c:s copy \
  -metadata:s:a:0 language=eng -metadata:s:a:0 'title=Audio English' \
  -metadata:s:a:1 language=jpn -metadata:s:a:1 'title=音軌 日本語' \
  -metadata:s:s:0 language=zho -metadata:s:s:0 'title=繁體字幕' \
  -metadata:s:s:1 language=eng -metadata:s:s:1 'title=English subtitles' \
  -disposition:a:0 default -disposition:a:1 0 -disposition:s:0 default -disposition:s:1 0 "$o/five-tracks.mkv"
ffmpeg -nostdin -hide_banner -loglevel error -i "$o/five-tracks.mkv" \
  -map 0:v -map 0:a:0 -map 0:s -c copy -metadata:s:a:0 language=fra \
  -metadata:s:a:0 'title=Different media' "$o/four-tracks.mkv"
