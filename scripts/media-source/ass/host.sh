#!/usr/bin/env bash
set -euo pipefail
umask 077
test $# = 5
here=$(cd -- "$(dirname -- "$0")" && pwd)
src="$here/../../../open-media/src/main/java/androidx/media3"
ass=$(realpath -e "$1/linux-host/prefix/include")
mp=$(realpath -e "$2/linux-host/prefix/lib")
jdk=$(realpath -e "$3")
ttf=$(realpath -e "$4")
mkdir -- "$5"
cd -- "$5"
mkdir classes jni
java -m jdk.compiler/com.sun.tools.javac.Main -proc:none -encoding UTF-8 -source 17 -target 17 -Xlint:-options \
  -d classes -h jni "$src/common/text/SubtitleFontFile.java" "$src/common/util/AndroidFontConfig.java" \
  "$src/exoplayer/libass/"{LibassConfiguration,LibassFontFile,AssCanvas,AssTimeline,AssFrames,CueOwners}.java "$here/AssCanvasCheck.java"
cc -std=c17 -Wall -Wextra -Werror -Wno-unused-parameter -fvisibility=hidden -fPIC -shared -O2 \
  -I"$ass" -I"$jdk" -I"$jdk/linux" -Ijni "$here/canvas.c" -Wl,--no-undefined -L"$mp" -lass \
  -o libfingmi593-caption.so
LD_LIBRARY_PATH="$mp" python3 -I "$here/../../mpv-surface-probe/progressive-host-no-inet.py" \
  "$(command -v java)" -Xcheck:jni -Djava.library.path="$PWD" -cp classes \
  androidx.media3.exoplayer.libass.AssCanvasCheck "$ttf"
