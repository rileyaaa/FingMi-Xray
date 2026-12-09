#!/usr/bin/env bash
# Offline host proof only. Uses a real JDK VM and local synthetic sound; not Android output.
set -euo pipefail
umask 077
if [[ $# != 3 || -z ${JAVA_HOME:-} ]]; then
  echo 'Usage: JAVA_HOME=<JDK 21> bash run-audio-witness.sh <verified mpv producer> <verified FFmpeg producer> <fresh output>' >&2
  exit 2
fi
m=$(realpath -e -- "$1")
prior=$(realpath -e -- "$2")
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
export LC_ALL=C
test "$(cat "$prior/ANDROID_AUDIO_JNI")" = 1
test "$(cat "$m/ANDROID_AUDIOTRACK_MODE")" = 1
grep -Eq '^\[GNUPG:\] VALIDSIG FCF986EA15E6E293A5644F10B4322F04D67658D8 ' "$prior/source.receipt"
mkdir -- "$3"
o=$(realpath -e -- "$3")
[[ "$m:$prior:$o" != *$'\n'* ]]
mkdir "$o/compiled-config" "$o/classes" "$o/source"
archive="$prior/sources/ffmpeg-8.1.4.tar.xz"
echo "8155bdaf6640bfcec206d543a152832d1737a225eb64edf7d9e4f912f0f04bac  $archive" | sha256sum -c
tar --no-same-owner --no-same-permissions -xJf "$archive" -C "$o/source"
src="$o/source/ffmpeg-8.1.4"
f="$m/ffmpeg/linux-host"
p="$m/linux-host/prefix"
expected=$(awk '$2=="linux-host/libffmpeg.so" && NF==2 {print $1}' "$m/ffmpeg-input-SHA256SUMS")
test -n "$expected"
echo "$expected  $f/libffmpeg.so" | sha256sum -c
grep -Fxq '#define CONFIG_JNI 0' "$prior/linux-host/config.h"
# FFmpeg's normal configure enables JNI only for Android. Compile the same
# signed-source registry file alone for this host VM test, not a new FFmpeg build.
printf '%s\n' '#define CONFIG_JNI 1' > "$o/compiled-config/config.h"
cc -O2 -Wall -Wextra -Wno-unused-parameter -Wno-unused-variable -Werror -fvisibility=hidden -fPIC \
  -I"$o/compiled-config" -I"$src" -I"$prior/linux-host" -I"$JAVA_HOME/include" -I"$JAVA_HOME/include/linux" \
  -c "$src/libavcodec/jni.c" -o "$o/upstream-jni.o"
for name in stub registry; do
  objects=()
  if [[ "$name" == registry ]]; then objects=("$o/upstream-jni.o"); fi
  c++ -std=c++17 -O2 -Wall -Wextra -Werror -shared -fPIC -Wl,--no-undefined \
    -I"$src" -I"$JAVA_HOME/include" -I"$JAVA_HOME/include/linux" "$here/MpvAudioVmHostTest.cpp" \
    "${objects[@]}" -L"$f" -lffmpeg -pthread "-Wl,-rpath,$f" -o "$o/$name.so"
done
"$JAVA_HOME/bin/javac" --release 8 -Xlint:-options -d "$o/classes" "$here/MpvAudioVmHostTest.java"
for name in stub registry; do
  "$JAVA_HOME/bin/java" -cp "$o/classes" com.fongmi.android.tv.probe.MpvAudioVmHostTest "$o/$name.so" "$name"
done
python3 "$here/mpv-pcm-time-fixture.py" generate "$o"
ffmpeg -nostdin -hide_banner -loglevel error -i "$o/pcm-input-1.wav" -i "$o/pcm-input-2.wav" \
  -map 0:a:0 -map 1:a:0 -c:a flac "$o/two-tracks.mka"
c++ -std=c++17 -O2 -Wall -Wextra -Werror -DFINGMI593_PROVEN_SCRIPTLESS=1 -I"$p/include" \
  "$here/MpvDecodedPcmSmoke.cpp" -L"$p/lib" -lmpv "-Wl,-rpath-link,$p/lib" "-Wl,-rpath-link,$f" -o "$o/decoded-pcm"
for aid in 1 2; do
  env -u LD_PRELOAD LD_LIBRARY_PATH="$p/lib:$f" timeout 15s "$o/decoded-pcm" \
    "$o/two-tracks.mka" "$o/pcm-output-$aid.wav" "$aid"
done
python3 "$here/mpv-pcm-time-fixture.py" verify "$o"
