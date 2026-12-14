#!/usr/bin/env bash
# Usage: host.sh <verified ffmpeg build> <google> <jdk include> <new work>
set -euo pipefail
umask 077
test "$#" -eq 4
here=$(cd -- "$(dirname -- "$0")" && pwd)
media="$here/../../../open-media/src/main/java/androidx/media3"
ff=$(realpath -e "$1")
google=$(realpath -e "$2")
jdk=$(realpath -e "$3")
mkdir "$4"
cd -- "$4"
cp="$google/common.jar:$google/decoder.jar"
java -m jdk.compiler/com.sun.tools.javac.Main -proc:none -source 17 -target 17 -Xlint:-options -encoding UTF-8 \
  -h jni -d classes -classpath "$cp" "$here/"{TvVideoFrames,TvVideoDecoder,TvMotion,TvVideoCheck,DecoderSelectionCheck,TextSelectionCheck}.java \
  "$media/common/"{DecoderMode,DolbyVisionOutputPolicy}.java "$media/exoplayer/"{DecoderMode,DecoderSelection}.java \
  "$media/exoplayer/trackselection/"{AudioPreloadSlot,CaptionChoice}.java
java -cp classes androidx.media3.exoplayer.DecoderSelectionCheck
java -cp classes androidx.media3.exoplayer.trackselection.TextSelectionCheck
cc -O2 -std=c17 -fPIC -fvisibility=hidden -shared -Wall -Wextra -Werror -Wno-unused-parameter \
   -I"$jdk" -I"$jdk/linux" -Ijni -I"$ff/ffmpeg-8.1.4" -I"$ff/linux-host" "$here/video-session.c" \
   -Wl,--no-undefined -L"$ff/linux-host" -lffmpeg -o libfingmi593-video.so
for name in h264 hevc vp9; do
    cp "$ff/video-test/$name."{mkv,yuv} .
done
python3 -I -B "$here/packets.py"
env -u LD_PRELOAD LD_LIBRARY_PATH="$ff/linux-host" timeout 20s \
    python3 -I "$here/../../mpv-surface-probe/progressive-host-no-inet.py" "$(command -v java)" \
    -Xcheck:jni -Djava.library.path="$PWD:$ff/linux-host" -classpath "classes:$cp" androidx.media3.decoder.ffmpeg.TvVideoCheck
