#!/usr/bin/env bash
# Real host JNI and native PCM only; no device app, network or package.
set -euo pipefail
umask 077
[[ $# == 2 && -n ${JAVA_HOME:-} ]] || { echo 'Usage: JAVA_HOME=<JDK> bash run-pcm-reader.sh <verified MPV result> <fresh output>' >&2; exit 2; }
m=$(realpath -e -- "$1")
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
mkdir -- "$2"
o=$(realpath -e -- "$2")
[[ "$m$o" != *:* && "$m$o" != *$'\n'* ]]
bash "$here/run-postclip-pcm.sh" "$m" "$o/native"
p="$m/linux-host/prefix"
f="$m/ffmpeg/linux-host"
c++ -std=c++17 -O2 -Wall -Wextra -Werror -fPIC -shared -pthread -Wl,--no-undefined \
  -DFINGMI593_PROVEN_SCRIPTLESS=1 -I"$p/include" -I"$JAVA_HOME/include" -I"$JAVA_HOME/include/linux" \
  "$here/MpvPcmReaderHostFixture.cpp" "$here/MpvPcmReaderJni.cpp" \
  -L"$p/lib" -lmpv "-Wl,-rpath-link,$p/lib" "-Wl,-rpath-link,$f" -o "$o/libpcm-reader-test.so"
mkdir "$o/classes"
audio="$here/../../app/src/main/java/com/fongmi/android/tv/player/audio"
"$JAVA_HOME/bin/javac" --release 8 -Xlint:-options -d "$o/classes" "$here/MpvPcmReader.java" "$here/MpvMedia3PcmFeed.java" \
  "$here/MpvFixturePcmSample.java" "$here/MpvSubtitlePcmBinding.java" "$here/MpvPcmReaderHostTest.java"   "$audio/AudioSubtitleCaptureScope.java" "$audio/AudioSubtitlePcmInput.java"
for i in {1..3}; do
  env -u LD_PRELOAD LD_LIBRARY_PATH="$p/lib:$f" timeout 30s "$JAVA_HOME/bin/java" \
    -cp "$o/classes" com.fongmi.android.tv.probe.MpvPcmReaderHostTest "$o/libpcm-reader-test.so" \
    "$o/native/tap-fixture.mka" | tee "$o/reader-$i.log"
done
