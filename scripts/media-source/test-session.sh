#!/usr/bin/env bash
# Host test of the same Session, App bridge and JNI lease; no Android output or transport claim.
set -euo pipefail
umask 077
unset FINGMI593_TEST_REALTIME_AUDIO
test $# == 5 || { echo 'usage: test-session.sh FFMPEG_RESULT MPV_RESULT GOOGLE_CLASSES JDK21_INCLUDE NEW_OUT' >&2; exit 2; }
here=$(cd -- "$(dirname -- "$0")" && pwd)
probe=$(realpath "$here/../mpv-surface-probe")
app="$here/../../app/src/leanback/java/com/fingmi593/tv"
text="$here/../../open-media/src/main/java/androidx/media3/common/text"
timing="$here/../../app/src/main/java/com/fongmi/android/tv/utils/SubtitleOffsetUtil.java"
ff=$(realpath -e -- "$1")
mp=$(realpath -e -- "$2")
google=$(realpath -e -- "$3")
jdk=$(realpath -e -- "$4")
mkdir "$5"
out=$(realpath -e -- "$5")
mkdir "$out/compiled-config" "$out/classes" "$out/jni"
prefix="$mp/linux-host/prefix"
sed -n '/^static uint32_t tv_channel(/,/^\/\/ Initialize sub from/{ /^\/\//d; p; }' \
  "$mp/src/mpv-0.41.0/sub/sd_lavc.c" > "$out/palette.h"
cc -std=c17 -O2 -I"$out" "$here/tv-palette.c" -o "$out/palette"
"$out/palette"
for feature in LUA JAVASCRIPT CPLUGINS; do grep -Fxq "#define HAVE_$feature 0" "$mp/linux-host/mpv/config.h"; done
cmp "$ff/linux-host/libffmpeg.so" "$mp/ffmpeg/linux-host/libffmpeg.so"
cp="$google/common.jar:$google/datasource.jar:$google/annotation.jar"
java -m jdk.compiler/com.sun.tools.javac.Main -proc:none -encoding UTF-8 -source 17 -target 17 -Xlint:-options \
  -cp "$cp" -d "$out/classes" -h "$out/jni" "$app/"{MpvOwnedBridge,MpvProgressiveInput}.java \
  "$here/../../app/src/main/java/com/fongmi/android/tv/player/media/ConcatenatingUrl.java" \
  "$text/../DolbyVisionOutputPolicy.java" "$text/../../mpvplayer/MpvAndroidOptions.java" \
  "$text/../DecoderMode.java" "$text/../MediaChapter.java" "$text/../../mpvplayer/MpvDecoderMode.java" "$here/DecoderModeCheck.java" \
  "$text/SubtitleFontFile.java" "$text/../../mpvplayer/MpvSubtitleOptions.java" \
  "$text/../../mpvplayer/video/MpvVideoEqualizer.java" \
  "$text/../../mpvplayer/"{MpvConfigFileInspector,MpvPlayerConfig}.java "$here/MpvFontsCheck.java" "$here/MpvConfigCheck.java" \
  "$text/../../mpvplayer/"{TvButtonPlan,TvButtons}.java "$here/TvButtonsCheck.java" \
  "$text/../../mpvplayer/MpvLibrary.java" "$here/MpvBundledCheck.java" \
  "$text/../../exoplayer/source/"{TvMediaPolicy,TvCueBreaks}.java "$here/"{TvMediaPolicyCheck,TvCueCheck}.java \
  "$here/TvCaptionMetrics.java" "$here/TvCaptionMetricsCheck.java" \
  "$text/../VideoTransform.java" "$text/../../ui/TvSurfaceBinding.java" "$here/TvSurfaceCheck.java" \
  "$text/../../ui/TvSeekWindow.java" "$here/TvSeekWindowCheck.java" \
  "$text/../../ui/danmaku/"{Danmaku,DanmakuXml,DanmakuLanes}.java "$here/DanmakuCheck.java" \
  "$text/../../exoplayer/text/"{EmbeddedAss,EmbeddedWindows}.java "$here/EmbeddedSubtitleCheck.java" \
  "$text/../../exoplayer/ChapterCatalog.java" "$here/ChapterCatalogCheck.java" \
  "$text/../../mpvplayer/MpvEdlParts.java" "$here/EdlFormatCheck.java" \
  "$probe/MpvTrackSnapshot.java" "$here/MpvOpenSession.java" "$here/MpvPlaybackWorker.java" "$here/MpvPlaybackSlot.java" "$here/MpvReadWindow.java" "$here/PlaybackWorkerCheck.java" "$here/NativeCaptureCheck.java" "$here/OpenSessionHostCheck.java" "$timing" \
  "$text/"{SubtitleOffsets,SubtitleContent,WebvttWriter}.java "$here/SubtitleTextCheck.java" \
  "$here/../../app/src/main/java/com/fongmi/android/tv/player/audio/"{AudioSubtitleCaptureScope,AudioSubtitlePcmInput}.java \
  "$here/../../app/src/main/java/com/fongmi/android/tv/player/effect/audio/AudioEffectBands.java" "$here/AudioEffectCheck.java" \
  "$text/../audio/"{AudioChannelMode,AudioEffectParameters,PcmSoundStage,Pcm16MonoConverter,TimedPcmBuffer,AudioPcmSource,PlaybackPcmCapture,BufferedPlaybackPcmCapture}.java \
  "$text/../../exoplayer/audio/"{CapturingAudioProcessor,PcmEffectProcessor}.java "$here/DecodedSpeechCheck.java" \
  "$text/../util/"{TrackChoice,TrackRestoreQueue}.java "$here/TrackChoiceCheck.java" \
  "$text/../../exoplayer/text/"{TranscriptBuffer,TranscriptLoads,TranscriptSources}.java "$here/TranscriptCheck.java" \
  "$text/../../exoplayer/text/SubtitleFileInput.java" "$here/SubtitleInputCheck.java"
java -cp "$out/classes:$cp" androidx.media3.mpvplayer.TvButtonsCheck
java -cp "$out/classes:$cp" androidx.media3.exoplayer.source.TvMediaPolicyCheck
java -cp "$out/classes:$cp" androidx.media3.exoplayer.source.TvCueCheck
java -cp "$out/classes:$cp" androidx.media3.mpvplayer.MpvFontsCheck "$out/conf-fonts"
java -cp "$out/classes:$cp" androidx.media3.mpvplayer.MpvConfigCheck "$out/conf-fonts"
java -cp "$out/classes:$cp" androidx.media3.ui.TvSeekWindowCheck
java -cp "$out/classes:$cp" androidx.media3.ui.TvSurfaceCheck
java -cp "$out/classes:$cp" androidx.media3.ui.TvCaptionMetricsCheck
java -cp "$out/classes:$cp" androidx.media3.ui.danmaku.DanmakuCheck
java -cp "$out/classes:$cp" androidx.media3.exoplayer.ChapterCatalogCheck
java -cp "$out/classes:$cp" androidx.media3.exoplayer.text.TranscriptCheck
java -cp "$out/classes:$cp" androidx.media3.mpvplayer.EdlFormatCheck
java -cp "$out/classes:$cp" androidx.media3.common.util.TrackChoiceCheck
java -cp "$out/classes:$cp" androidx.media3.common.audio.AudioEffectCheck
java -m jdk.compiler/com.sun.tools.javac.Main -proc:none -encoding UTF-8 -source 17 -target 17 -Xlint:-options \
  -cp "$cp:$google/exoplayer.jar" -d "$out/classes" "$text/../../exoplayer/audio/TvAudioOutput.java" "$here/TvAudioOutputCheck.java"
java -cp "$out/classes:$cp:$google/exoplayer.jar" androidx.media3.exoplayer.audio.TvAudioOutputCheck
python3 -IB "$here/test-tv-audio-delay.py" "$out/classes:$cp:$google/exoplayer.jar"
python3 -IB "$here/test-tv-offset-owners.py" "$out/classes:$cp:$google/exoplayer.jar"
python3 -IB "$here/test-tv-replay-handoff.py" "$out/classes:$cp"
java -cp "$out/classes:$cp" com.fingmi593.tv.SubtitleTextCheck "$out/captions.vtt"
java -cp "$out/classes:$cp" androidx.media3.exoplayer.text.SubtitleInputCheck "$out/captions.vtt"
ffprobe -v error -protocol_whitelist file -select_streams s:0 -show_entries packet=pts,duration -of csv=p=0 \
  "$out/captions.vtt" > "$out/decoded-pts.csv"
diff -u <(printf '%s\n' 37,204 250,1 360000123,1000) "$out/decoded-pts.csv"
echo 'OPEN_SUBTITLE WebVTT 3/3 timings read by ffprobe'
# Host FFmpeg lacks a JavaVM registry. Compile only that upstream C unit from our signed source.
src="$ff/ffmpeg-8.1.4"
c++ -std=c++17 -O2 -Wall -Wextra -Werror -I"$src" -I"$ff/linux-host" \
  "$here/check-session-filter.cpp" -L"$ff/linux-host" -lffmpeg -o "$out/filter-check"
env -u LD_PRELOAD LD_LIBRARY_PATH="$ff/linux-host" "$out/filter-check"
printf '%s\n' '#define CONFIG_JNI 1' > "$out/compiled-config/config.h"
cc -O2 -Wall -Wextra -Wno-unused-parameter -Wno-unused-variable -Werror -fvisibility=hidden -fPIC \
  -I"$out/compiled-config" -I"$src" -I"$ff/linux-host" -I"$jdk" -I"$jdk/linux" \
  -c "$src/libavcodec/jni.c" -o "$out/jni.o"
c++ -std=c++17 -O2 -Wall -Wextra -Werror -shared -fPIC -Wl,--no-undefined \
  -DFINGMI593_PROVEN_SCRIPTLESS=1 -DFM593_OPEN_SESSION=1 -DFM593_HOST_OWNERSHIP_TEST=1 -DFM593_EXPERIMENTAL_OWNED_AUDIO=1 \
  -I"$jdk" -I"$jdk/linux" -I"$src" -I"$ff/linux-host" -I"$prefix/include" -I"$probe" \
  -include "$out/jni/com_fingmi593_tv_MpvOpenSession.h" -include "$out/jni/com_fingmi593_tv_MpvOwnedBridge.h" \
  "$here/session.cpp" "$probe/"{MpvAndroidOwnedBinding,MpvOwnedBridgeJni}.cpp "$out/jni.o" \
  -L"$prefix/lib" -lmpv -L"$ff/linux-host" -lffmpeg -pthread -o "$out/libfingmi593-open-session.so"
cd "$out"
for presence in absent present; do
  directory="$out"
  if test "$presence" = absent; then directory="$out/compiled-config"; fi
  env -u LD_PRELOAD LD_LIBRARY_PATH="$prefix/lib:$ff/linux-host" timeout 20s \
    python3 -I "$probe/progressive-host-no-inet.py" "$(command -v java)" -Xcheck:jni \
      -Djava.library.path="$directory" -cp "$out/classes:$cp" androidx.media3.mpvplayer.MpvBundledCheck "$presence"
done
env -u LD_PRELOAD LD_LIBRARY_PATH="$prefix/lib:$ff/linux-host" timeout 20s \
  python3 -I "$probe/progressive-host-no-inet.py" "$(command -v java)" -Xcheck:jni \
    -Djava.library.path="$out" -cp "$out/classes:$cp" com.fingmi593.tv.DecoderModeCheck
{ printf 'header:'; cat "$mp/fixtures/lower.wav"; printf 'other-assets:'; cat "$mp/fixtures/upper.wav"; printf ':trailer'; } > packed-media
env -u LD_PRELOAD LD_LIBRARY_PATH="$prefix/lib:$ff/linux-host" timeout 30s \
  python3 -I "$probe/progressive-host-no-inet.py" "$(command -v java)" -Xcheck:jni -Djava.library.path="$out" \
    -cp "$out/classes:$cp" com.fingmi593.tv.OpenSessionHostCheck packed-media \
    "$(stat -c %s "$mp/fixtures/lower.wav")" "$(stat -c %s "$mp/fixtures/upper.wav")"
python3 -I "$here/../fingmi593-mpv-open-fixtures.py" verify "$out"
mkdir "$out/seek"
cd "$out/seek"
env -u LD_PRELOAD LD_LIBRARY_PATH="$prefix/lib:$ff/linux-host" timeout 30s \
  python3 -I "$probe/progressive-host-no-inet.py" "$(command -v java)" -Xcheck:jni -Djava.library.path="$out" \
    -cp "$out/classes:$cp" com.fingmi593.tv.OpenSessionHostCheck "$out/packed-media" \
    "$(stat -c %s "$mp/fixtures/lower.wav")" "$(stat -c %s "$mp/fixtures/upper.wav")" seek
verify_seek() {
python3 -I -B - "$here/../fingmi593-mpv-open-fixtures.py" "$1" <<'PY'
import array, runpy, sys, wave
with wave.open("edl-output.wav", "rb") as f:
    assert (f.getnchannels(), f.getsampwidth(), f.getframerate()) == (1, 2, 48000)
    data = array.array("h", f.readframes(f.getnframes()))
if sys.byteorder != "little":
    data.byteswap()
assert 107400 <= len(data) <= 108600, len(data)
tone = runpy.run_path(sys.argv[1])["estimate"]
frequencies = [round(tone(data, start, start + 300)) for start in (50, 550, 1150, 1750)]
assert all(abs(actual - target) < 20 for actual, target in zip(frequencies, [880, 440, 880, 440])), frequencies
print(f"{sys.argv[2]} {len(data)} samples {frequencies} Hz")
PY
}
verify_seek OPEN_MPV_AFTER_SEEK

mkdir "$out/worker"
cd "$out/worker"
python3 -I -B - "$mp/fixtures/lower.wav" <<'PY'
import sys, wave
with wave.open(sys.argv[1]) as src, wave.open("long.wav", "wb") as dst:
    dst.setparams(src.getparams())
    dst.writeframes(src.readframes(src.getnframes()) * 4)
PY
cat > chapters.ffmeta <<'CHAPTERS'
;FFMETADATA1
[CHAPTER]
TIMEBASE=1/1000
START=0
END=1250
title=開始 🎬
[CHAPTER]
TIMEBASE=1/1000
START=1250
END=3000
title=第二章
[CHAPTER]
TIMEBASE=1/1000
START=3000
END=4000
title=結尾
CHAPTERS
ffmpeg -v error -nostdin -i long.wav -stream_loop 3 -i "$mp/fixtures/upper.wav" \
  -i "$mp/fixtures/embedded.ass" -i chapters.ffmeta -map_chapters 3 -map 0:a -map 1:a -map 2:s -map 2:s -c copy \
  -metadata:s:a:1 title=音軌二 -metadata:s:s:0 language=eng -metadata:s:s:1 language=zho \
  -disposition:a:0 default -disposition:a:1 0 -disposition:s:0 default -disposition:s:1 0 dual.mkv
# The real Matroska demux hands us the ReadOrder/Layer payload. Exercise the
# Google-extractor sample prefix separately; Android parser/runtime are not run here.
ffmpeg -v error -nostdin -protocol_whitelist file -i dual.mkv -map 0:s:0 -c copy -f data embedded.sample
java -cp "$out/classes:$cp" androidx.media3.exoplayer.text.EmbeddedSubtitleCheck \
  "$mp/fixtures/embedded.ass" embedded.sample restored.ass
for file in dual.mkv restored.ass; do
  ffprobe -v error -protocol_whitelist file -select_streams s:0 -show_entries packet=pts_time,duration_time \
    -of csv=p=0 "$file" > "$file.times"
done
diff -u <(printf '%s\n' '0.280000,0.380000') restored.ass.times
diff -u dual.mkv.times restored.ass.times
# The fast PCM file sink can drain the whole last second while paused.
# Exercise chapter navigation against the same paced host clock used by capture.
env -u LD_PRELOAD FINGMI593_TEST_REALTIME_AUDIO=1 LD_LIBRARY_PATH="$prefix/lib:$ff/linux-host" timeout 30s \
  python3 -I "$probe/progressive-host-no-inet.py" "$(command -v java)" -Xcheck:jni -Djava.library.path="$out" \
    -cp "$out/classes:$cp" com.fingmi593.tv.PlaybackWorkerCheck "$out/packed-media" \
    "$(stat -c %s "$mp/fixtures/lower.wav")" "$(stat -c %s "$mp/fixtures/upper.wav")" chapters
env -u LD_PRELOAD LD_LIBRARY_PATH="$prefix/lib:$ff/linux-host" timeout 30s \
  python3 -I "$probe/progressive-host-no-inet.py" "$(command -v java)" -Xcheck:jni -Djava.library.path="$out" \
    -cp "$out/classes:$cp" com.fingmi593.tv.PlaybackWorkerCheck "$out/packed-media" \
    "$(stat -c %s "$mp/fixtures/lower.wav")" "$(stat -c %s "$mp/fixtures/upper.wav")"
python3 -I -B - "$mp/fixtures/lower.wav" <<'PY'
import sys, wave
with wave.open("short.wav") as src, wave.open(sys.argv[1]) as original:
    assert src.getnchannels() == 1 and src.getsampwidth() == 2 and src.getframerate() == 48000
    assert src.getnframes() == original.getnframes() == 48000
    assert src.readframes(48000) == original.readframes(48000)
    print("OPEN_WORKER_SHORT", src.getnframes(), "samples; no clock fabricated after demux retirement")
PY
verify_seek OPEN_WORKER_AFTER_SEEK
python3 -I -B - "$here/../fingmi593-mpv-open-fixtures.py" <<'PY'
import array, runpy, sys, wave
tone = runpy.run_path(sys.argv[1])["estimate"]
with wave.open("selected.wav", "rb") as f:
    assert (f.getnchannels(), f.getsampwidth(), f.getframerate()) == (1, 2, 48000)
    selected = array.array("h", f.readframes(f.getnframes()))
with open("selected.pcm", "wb") as source:
    source.write(selected.tobytes())
if sys.byteorder != "little":
    selected.byteswap()
tones = [round(tone(selected, start, start + 300)) for start in (250, 1300, 2350, 3400)]
print("OPEN_MPV_TRACKS samples=", len(selected), "selected Hz=", tones)
assert 191000 <= len(selected) <= 193000 and all(abs(hz - 880) < 20 for hz in tones)
for pitch in (1, 2):
    with wave.open(f"rate{pitch}.wav", "rb") as f:
        assert (f.getnchannels(), f.getsampwidth(), f.getframerate()) == (1, 2, 48000)
        data = array.array("h", f.readframes(f.getnframes()))
    if sys.byteorder != "little":
        data.byteswap()
    frequencies = [round(tone(data, start, start + 300)) for start in (250, 800, 1300)]
    print("OPEN_MPV_RATE speed=2 pitch=", pitch, "samples=", len(data), "Hz=", frequencies)
    assert 90000 <= len(data) <= 101000
    assert all(abs(actual - pitch * 440) < 20 for actual in frequencies)
PY
java -cp "$out/classes:$cp" androidx.media3.common.audio.DecodedSpeechCheck selected.pcm speech.pcm
python3 -I -B - <<'PY'
import array, sys
with open('speech.pcm', 'rb') as f:
    values = array.array('h', f.read())
if sys.byteorder != 'little':
    values.byteswap()
tones = [sum(a <= 0 < b for a, b in zip(values[start:start + 8000], values[start+1:start+8001])) * 2
         for start in (1600, 17600, 33600, 49600)]
assert all(abs(tone - 880) <= 12 for tone in tones), tones
print("OPEN_PCM MPV audio 2 -> 16 kHz mono; Hz=", tones)
PY
env -u LD_PRELOAD FINGMI593_TEST_REALTIME_AUDIO=1 LD_LIBRARY_PATH="$prefix/lib:$ff/linux-host" \
    timeout 20s python3 -I "$probe/progressive-host-no-inet.py" "$(command -v java)" -Xcheck:jni \
    -Djava.library.path="$out" -cp "$out/classes:$cp" com.fingmi593.tv.NativeCaptureCheck
