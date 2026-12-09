#!/usr/bin/env bash
# Builds an isolated JNI/Dex proof and optional Mesa smoke. No APK, CI or app wiring.
set -euo pipefail
umask 077
export LC_ALL=C
if [[ ( $# != 2 && $# != 3 && $# != 5 ) || -z ${ANDROID_NDK_HOME:-} || -z ${ANDROID_HOME:-} || -z ${JAVA_HOME:-} ]]; then
  echo 'Usage: ANDROID_NDK_HOME=<Google r30> ANDROID_HOME=<SDK37/BT37> JAVA_HOME=<JDK21> bash scripts/fingmi593-mpv-android-probe.sh <verified MPV result> <fresh output> [official Media3-common 1.11.1 AAR [Guava 33.3.1-android JAR failureaccess 1.0.2 JAR]]' >&2
  exit 2
fi
m=$(realpath -e -- "$1")
r=$(realpath -e -- "$ANDROID_NDK_HOME")
s=$(realpath -e -- "$ANDROID_HOME")
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/mpv-surface-probe" && pwd)
ndk="$r/toolchains/llvm/prebuilt/linux-x86_64"
host_egl=$(cat "$m/HOST_EGL_MODE")
android_audio=0
if [[ -f "$m/ANDROID_AUDIOTRACK_MODE" ]]; then android_audio=$(cat "$m/ANDROID_AUDIOTRACK_MODE"); fi
[[ "$host_egl" == 0 || "$host_egl" == 1 ]]
[[ "$android_audio" == 0 || "$android_audio" == 1 ]]
pcm_tap=0
if [[ -f "$m/POSTCLIP_PCM_MODE" ]]; then pcm_tap=$(cat "$m/POSTCLIP_PCM_MODE"); fi
[[ "$pcm_tap" == 0 || "$pcm_tap" == 1 ]]
[[ "$m" != *:* && "$m" != *$'\n'* ]]
grep -Eq '^Pkg.Revision[[:space:]]*=[[:space:]]*30[.]0[.]16248370[[:space:]]*$' "$r/source.properties"
bt="$s/build-tools/37.0.0"
# Official SDK repository path for the 37.0 package; also accept sdkmanager's alias.
platform="$s/platforms/android-37.0"
if [[ ! -f "$platform/android.jar" ]]; then platform="$s/platforms/android-37"; fi
[[ -r "$platform/android.jar" && -x "$bt/d8" && -x "$bt/dexdump" ]]
"$JAVA_HOME/bin/javac" -version 2>&1 | grep -Eq '^javac 21([.]|$)'
export JAVA_HOME
mkdir -- "$2"
b=$(realpath -e -- "$2")
[[ "$b" != *:* && "$b" != *$'\n'* ]]
mkdir "$b/classes" "$b/dex"
media3= guava= access=
if (( $# >= 3 )); then
  media3_aar=$(realpath -e -- "$3")
  media3_hash=$(sha256sum -- "$media3_aar" | cut -d' ' -f1)
  if [[ "$media3_hash" != 50813cf219c7c93ed8a32a750891ca6d1280729ecf7a90c49567adacd67ef31b ]]; then
    echo 'Media3 AAR does not match the Google-published 1.11.1 SHA-256' >&2
    exit 1
  fi
  media3="$b/media3-common.jar"
  unzip -p "$media3_aar" classes.jar > "$media3"
fi
if [[ $# == 5 ]]; then
  guava=$(realpath -e -- "$4")
  access=$(realpath -e -- "$5")
  [[ $(sha256sum -- "$guava" | cut -d' ' -f1) == 2c3e41d1b380f2044d257947a3aa82dabf3ae4b978622745254aa18b6cf89ab0 ]]
  [[ $(sha256sum -- "$access" | cut -d' ' -f1) == 8a8f81cf9b359e3f6dfa691a1e776985c061ef2f223c9b2c80753e1b458e8064 ]]
fi
# Local receipts are consistency checks, NOT a signature over downloaded binaries.
receipt() {
  local want got
  want=$(awk -v p="$2" '$2 == p && NF == 2 && length($1) == 64 && $1 ~ /^[0-9a-f]+$/ { print $1 }' "$1")
  got=$(sha256sum -- "$3" | cut -d' ' -f1)
  [[ -n "$want" && "$want" == "$got" ]] || { printf '%s\n' "Fingerprint mismatch: $2" >&2; return 1; }
  printf '%s  %s\n' "$got" "$2"
}
receipt "$m/MPV_SOURCE_PATCH_SHA256SUMS" mpv-surface-probe/mpv-v0.41.0-lanczos-lut-padding.patch \
  "$here/mpv-v0.41.0-lanczos-lut-padding.patch" >> "$b/producer-inputs"
if [[ "$android_audio" == 1 ]]; then
  public_audio_patch=mpv-surface-probe/mpv-v0.41.0-public-audiotrack.patch
  receipt "$m/MPV_SOURCE_PATCH_SHA256SUMS" "$public_audio_patch" \
    "$here/mpv-v0.41.0-public-audiotrack.patch" >> "$b/producer-inputs"
  python3 "$here/check-audiotrack-sdk.py" "$m/src/mpv-0.41.0/audio/out/ao_audiotrack.c" \
    "$platform/android.jar" "$JAVA_HOME/bin/javap" | tee "$b/public-audiotrack-sdk.log"
fi
if [[ "$pcm_tap" == 1 ]]; then
  for input in mpv-v0.41.0-postclip-pcm.patch fingmi593_pcm_tap.c fingmi593_pcm_tap.h; do
    receipt "$m/MPV_SOURCE_PATCH_SHA256SUMS" "mpv-surface-probe/$input" "$here/$input" >> "$b/producer-inputs"
  done
fi
for mode in armeabi-v7a arm64-v8a linux-host; do
  # The candidate is deliberately scriptless. An option missing from a
  # different native binary does not certify that constraint.
  for backend in LUA JAVASCRIPT CPLUGINS; do
    grep -Fxq "#define HAVE_${backend} 0" "$m/$mode/mpv/config.h"
  done
done
for abi in armeabi-v7a arm64-v8a; do
  for lib in libmpv.so libass.so libplacebo.so; do
    input="$abi/prefix/lib/$lib"
    receipt "$m/SHA256SUMS" "$input" "$m/$input" >> "$b/producer-inputs"
  done
  receipt "$m/ffmpeg-input-SHA256SUMS" "$abi/libffmpeg.so" "$m/ffmpeg/$abi/libffmpeg.so" >> "$b/producer-inputs"
  case "$abi" in
    armeabi-v7a) target=armv7a-linux-androideabi24 triple=arm-linux-androideabi klass=ELF32 machine=ARM ;;
    arm64-v8a) target=aarch64-linux-android24 triple=aarch64-linux-android klass=ELF64 machine=AArch64 ;;
  esac
  receipt "$m/$abi/cxx-runtime-SHA256SUMS" libc++_shared.so "$ndk/sysroot/usr/lib/$triple/libc++_shared.so" > "$b/$abi-cxx-runtime"
  mkdir "$b/$abi"
  so="$b/$abi/libfingmi593-mpv-probe.so"
  prefix="$m/$abi/prefix"
  if [[ "$pcm_tap" == 1 ]]; then
    readelf -W --dyn-syms "$prefix/lib/libmpv.so" > "$b/$abi/pcm-exports"
    for symbol in prepare enable epoch dropped release read; do
      grep -Eq "GLOBAL[[:space:]]+DEFAULT[[:space:]]+[0-9]+[[:space:]]+mpv_fingmi593_pcm_$symbol$" "$b/$abi/pcm-exports"
    done
  fi
  extra_audio=()
  extra_pcm=()
  if [[ "$pcm_tap" == 1 ]]; then
    extra_pcm=(-DFINGMI593_ENABLE_PCM_READER=1 "$here/MpvPcmReaderJni.cpp")
  fi
  grep -Fxq "#define HAVE_AUDIOTRACK $android_audio" "$m/$abi/mpv/config.h"
  if [[ "$android_audio" == 1 ]]; then
    extra_audio=(-DFINGMI593_ENABLE_AUDIOTRACK=1 "-I$m/ffmpeg/ffmpeg-8.1.4" "-L$m/ffmpeg/$abi" -lffmpeg)
  fi
  "$ndk/bin/$target-clang++" -std=c++17 -Wall -Wextra -Werror -O2 -DFINGMI593_PROVEN_SCRIPTLESS=1 -shared -fPIC -fvisibility=hidden \
    -I"$prefix/include" "$here/NativeMpvProbe.cpp" "${extra_pcm[@]}" -L"$prefix/lib" -lmpv -landroid -lEGL -ldl \
    -Wl,--no-undefined -Wl,-z,max-page-size=16384 -Wl,-soname,libfingmi593-mpv-probe.so \
    "-Wl,-rpath-link,$prefix/lib" "-Wl,-rpath-link,$m/ffmpeg/$abi" "${extra_audio[@]}" -o "$so"
  readelf -Whl --dynamic --dyn-syms "$so" > "$b/$abi/jni.elf"
  elf="$b/$abi/jni.elf"
  grep -Eq "Class:[[:space:]]*$klass$" "$elf"
  grep -Eq "Machine:[[:space:]]*$machine$" "$elf"
  awk '$1=="LOAD" { if ($NF!="0x4000") bad=1; count++ } END { exit(count<1 || bad) }' "$elf"
  if grep -Eq 'TEXTREL|Shared library: \[(libav|libsw)|RPATH|RUNPATH' "$elf"; then exit 1; fi
  grep -Fq 'Library soname: [libfingmi593-mpv-probe.so]' "$elf"
  for lib in libmpv.so libandroid.so libEGL.so libc++_shared.so; do
    grep -Fq "Shared library: [$lib]" "$elf"
  done
  if [[ "$android_audio" == 1 ]]; then
    grep -Fq 'Shared library: [libffmpeg.so]' "$elf"
    grep -Eq 'GLOBAL[[:space:]]+DEFAULT[[:space:]]+[0-9]+[[:space:]]+JNI_OnLoad$' "$elf"
    for symbol in av_jni_set_java_vm av_jni_get_java_vm; do grep -Eq "UND[[:space:]]+$symbol$" "$elf"; done
  elif grep -Eq 'Shared library: \[libffmpeg\.so\]|[[:space:]]JNI_OnLoad$' "$elf"; then
    echo 'Unexpected JVM registry in the visual-only probe' >&2
    exit 1
  fi
  awk '$4=="FUNC" && $5=="GLOBAL" && $7!="UND" && $8~/^Java_/ {print $8}' "$elf" | sort > "$b/$abi/jni-exports"
  if [[ "$pcm_tap" == 1 ]]; then
    for method in nBeginDrain nClose nDrained nIsCurrent nMayPoll nRead nTailCurrent; do
      printf 'Java_com_fongmi_android_tv_probe_MpvPcmReader_%s\n' "$method"
    done
  fi > "$b/$abi/expected-jni"
  for method in nCreate nDispose nLoad nOpenPcmReader nPausePlayback nPlaybackSnapshot nReplace nReplaceTracked nRequestClose nSeekPlayback nSelectTrack nSnapshot nTrackSnapshot nWaitAndDropRetirement; do
     printf 'Java_com_fongmi_android_tv_probe_MpvSurfaceProbe_%s\n' "$method"
  done >> "$b/$abi/expected-jni"
  sort "$b/$abi/expected-jni" | diff -u - "$b/$abi/jni-exports"
done
java_src=( "$here/MpvSurfaceProbe.java" "$here/MpvPcmReader.java" "$here/MpvTrackSnapshot.java" "$here/MpvMedia3FrameGate.java" "$here/MpvRetirementCompletion.java")
d8_args=()
javac_classpath="$platform/android.jar"
if [[ -n "$media3" ]]; then
  java_src+=("$here/MpvMedia3Output.java" "$here/MpvMedia3Views.java" "$here/MpvMedia3PlaybackState.java")
  d8_args=(--classpath "$media3")
  javac_classpath="$javac_classpath:$media3"
fi
if [[ -n "$guava" ]]; then
  app_audio="$here/../../app/src/main/java/com/fongmi/android/tv/player/audio"
  java_src+=("$app_audio/AudioSubtitleCaptureScope.java" "$app_audio/AudioSubtitlePcmInput.java" "$here/MpvSubtitlePcmBinding.java")
  java_src+=("$here/MpvCommandFutures.java" "$here/MpvMedia3Tracks.java" "$here/MpvMedia3FixturePlayer.java" "$here/MpvMedia3PcmFeed.java" "$here/MpvFixturePcmSample.java")
  d8_args+=(--classpath "$guava" --classpath "$access")
  javac_classpath="$javac_classpath:$guava:$access"
fi
"$JAVA_HOME/bin/javac" --release 8 -Xlint:-options -classpath "$javac_classpath" -d "$b/classes" "${java_src[@]}"
java_pkg="$b/classes/com/fongmi/android/tv/probe"
dex_classes=("$java_pkg/"*.class)
if [[ -n "$guava" ]]; then
  dex_classes+=("$b/classes/com/fongmi/android/tv/player/audio/"*.class)
fi
"$bt/d8" --min-api 24 --lib "$platform/android.jar" "${d8_args[@]}" --output "$b/dex" "${dex_classes[@]}"
"$bt/dexdump" "$b/dex/classes.dex" > "$b/dexdump.txt"
grep -Fq "Lcom/fongmi/android/tv/probe/MpvSurfaceProbe;" "$b/dexdump.txt"
grep -Fq 'Lcom/fongmi/android/tv/probe/MpvSurfaceProbe$Status;' "$b/dexdump.txt"
grep -Fq 'Lcom/fongmi/android/tv/probe/MpvPcmReader;' "$b/dexdump.txt"
for method in nBeginDrain nClose nDrained nIsCurrent nMayPoll nRead nTailCurrent; do grep -Fq "name          : '$method'" "$b/dexdump.txt"; done
for method in nCreate nDispose nLoad nOpenPcmReader nPausePlayback nPlaybackSnapshot nReplace nRequestClose nSeekPlayback nSelectTrack nSnapshot nTrackSnapshot nReplaceTracked nWaitAndDropRetirement onNativeFirstFrame onNativeStateChanged; do
  grep -Fq "name          : '$method'" "$b/dexdump.txt"
done
if [[ -n "$media3" ]]; then
  grep -Fq 'Lcom/fongmi/android/tv/probe/MpvMedia3Output;' "$b/dexdump.txt"
  "$JAVA_HOME/bin/javap" -c -classpath "$b/classes:$media3" com.fongmi.android.tv.probe.MpvMedia3Output > "$b/media3-bytecode"
  grep -Fq 'androidx/media3/common/SimpleBasePlayer$State$Builder.setNewlyRenderedFirstFrame:(Z)' "$b/media3-bytecode"
  grep -Fq 'Lcom/fongmi/android/tv/probe/MpvMedia3Views;' "$b/dexdump.txt"
  grep -Fq 'Lcom/fongmi/android/tv/probe/MpvMedia3PcmFeed;' "$b/dexdump.txt"
  grep -Fq 'Lcom/fongmi/android/tv/probe/MpvFixturePcmSample;' "$b/dexdump.txt"
  "$JAVA_HOME/bin/javap" -c -p -classpath "$b/classes:$media3" \
    'com.fongmi.android.tv.probe.MpvMedia3Views$HolderBinding' \
    'com.fongmi.android.tv.probe.MpvMedia3Views$Binding' \
    'com.fongmi.android.tv.probe.MpvMedia3Views$TextureBinding' > "$b/media3-view-bytecode"
  grep -Fq 'android.view.SurfaceHolder$Callback' "$b/media3-view-bytecode"
  grep -Fq 'android.view.TextureView$SurfaceTextureListener' "$b/media3-view-bytecode"
  grep -Fq '.awaitRetired:()V' "$b/media3-view-bytecode"
  grep -Fq '.whenRetired:(Ljava/lang/Runnable;)V' "$b/media3-view-bytecode"
  "$JAVA_HOME/bin/javap" -c -p -classpath "$b/classes:$media3" \
    com.fongmi.android.tv.probe.MpvMedia3PlaybackState > "$b/media3-clock-bytecode"
  grep -Fq 'SimpleBasePlayer$State$Builder.setPlaybackState:(I)' "$b/media3-clock-bytecode"
  grep -Fq 'SimpleBasePlayer$State$Builder.setPlayerError:(Landroidx/media3/common/PlaybackException;)' "$b/media3-clock-bytecode"
  grep -Fq 'SimpleBasePlayer$State$Builder.setContentPositionMs:(Landroidx/media3/common/SimpleBasePlayer$PositionSupplier;)' "$b/media3-clock-bytecode"
  "$JAVA_HOME/bin/javac" --release 8 -Xlint:-options -classpath "$b/classes:$media3:$platform/android.jar" -d "$b/classes" "$here/MpvMedia3PlaybackStateTest.java"
  "$JAVA_HOME/bin/java" -ea -cp "$b/classes:$media3:$platform/android.jar" com.fongmi.android.tv.probe.MpvMedia3PlaybackStateTest | tee "$b/media3-playback-state.log"
else
  echo 'SKIP: source-level Media3 state bridge needs the pinned official Media3-common AAR.'
fi
if [[ -n "$guava" ]]; then
  for class in AudioSubtitleCaptureScope AudioSubtitlePcmInput 'AudioSubtitlePcmInput$Terminal'; do
    grep -Fq "Class descriptor  : 'Lcom/fongmi/android/tv/player/audio/$class;'" "$b/dexdump.txt"
  done
  grep -Fq 'Lcom/fongmi/android/tv/probe/MpvMedia3FixturePlayer;' "$b/dexdump.txt"
  "$JAVA_HOME/bin/javap" -c -p -classpath "$b/classes:$media3:$guava:$access"     com.fongmi.android.tv.probe.MpvMedia3FixturePlayer > "$b/media3-futures-bytecode"
  grep -Fq 'extends androidx.media3.common.SimpleBasePlayer' "$b/media3-futures-bytecode"
  grep -Fq 'handleSeek(int, long, int)' "$b/media3-futures-bytecode"
  grep -Fq 'handleSetPlayWhenReady(boolean)' "$b/media3-futures-bytecode"
  grep -Fq 'SimpleBasePlayer$MediaItemData$Builder.setTracks:(Landroidx/media3/common/Tracks;)' "$b/media3-futures-bytecode"
  if grep -Fq '.setPositionDiscontinuity' "$b/media3-futures-bytecode"; then exit 1; fi
  "$JAVA_HOME/bin/javac" --release 8 -Xlint:-options -classpath "$b/classes:$javac_classpath"     -d "$b/classes" "$here/MpvCommandFuturesTest.java"
  "$JAVA_HOME/bin/java" -ea -cp "$b/classes:$guava:$access"     com.fongmi.android.tv.probe.MpvCommandFuturesTest | tee "$b/media3-futures.log"
else
  echo 'SKIP: the isolated SimpleBasePlayer futures slice also needs both pinned Guava JARs.'
fi
"$JAVA_HOME/bin/javac" --release 8 -Xlint:-options -classpath "$b/classes" -d "$b/classes" "$here/MpvMedia3FrameGateTest.java" "$here/MpvRetirementCompletionTest.java"
"$JAVA_HOME/bin/java" -ea -cp "$b/classes" com.fongmi.android.tv.probe.MpvMedia3FrameGateTest | tee "$b/media3-frame-gate.log"
"$JAVA_HOME/bin/java" -ea -cp "$b/classes" com.fongmi.android.tv.probe.MpvRetirementCompletionTest | tee "$b/media3-retirement.log"

ulimit -c 0
c++ -std=c++17 -Wall -Wextra -Werror -O2 -pthread "$here/SurfaceMailboxTest.cpp" -o "$b/mailbox"
for _ in {1..100}; do timeout 10s "$b/mailbox"; done > "$b/mailbox.log"
[[ "$(grep -Fc 'PASS:' "$b/mailbox.log")" == 100 ]]
c++ -std=c++17 -Wall -Wextra -Werror -O2 -I"$m/linux-host/prefix/include" "$here/MpvPresentationReceiptTest.cpp" -o "$b/mpv-frame-receipt"
"$b/mpv-frame-receipt" | tee "$b/mpv-frame-receipt.log"
c++ -std=c++17 -Wall -Wextra -Werror -O2 -pthread "$here/MpvWindowRetirementTest.cpp" -o "$b/window-retirement"
for _ in {1..30}; do timeout 8s "$b/window-retirement"; done > "$b/window-retirement.log"
[[ "$(grep -Fc 'PASS:' "$b/window-retirement.log")" == 30 ]]
echo 'PASS: isolated JNI ELF on both Android ABIs, SDK37/min24 DEX, 100 host concurrency repetitions.'

if [[ "$host_egl" == 1 ]]; then
  p="$m/linux-host/prefix"
  f="$m/ffmpeg/linux-host"
  receipt "$m/ffmpeg-input-SHA256SUMS" linux-host/libffmpeg.so "$f/libffmpeg.so" >> "$b/producer-inputs"
  mkdir "$b/host-include"
  cp -R "$ndk/sysroot/usr/include/"{EGL,KHR,GLES2} "$b/host-include/"
  c++ -std=c++17 -Wall -Wextra -Werror -O2 -pthread -DFINGMI593_PROVEN_SCRIPTLESS=1 -I"$b/host-include" -I"$p/include" \
    "$here/MpvEglHostTest.cpp" -L"$p/lib" -lmpv "-Wl,-rpath-link,$p/lib" "-Wl,-rpath-link,$f" \
    -l:libEGL.so.1 -l:libGLESv2.so.2 -ldl -o "$b/egl-host"
  ffmpeg -nostdin -hide_banner -loglevel error -f lavfi \
    -i 'color=c=black:s=160x96:r=25:d=1.20,drawbox=x=12:y=10:w=34:h=20:color=red:t=fill' \
    -an -c:v mpeg4 -bf 0 -g 1 -q:v 3 "$b/synthetic.mkv"
  ffmpeg -nostdin -hide_banner -loglevel error -f lavfi \
    -i 'color=c=black:s=160x96:r=25:d=1.20,drawbox=x=12:y=10:w=34:h=20:color=lime:t=fill' \
    -an -c:v mpeg4 -bf 0 -g 1 -q:v 3 "$b/synthetic-next.mkv"
  ffmpeg -nostdin -hide_banner -loglevel error -f lavfi -i 'color=c=red:s=160x96:r=25:d=5' \
    -f lavfi -i 'sine=frequency=509:sample_rate=48000:duration=5' -c:v mpeg4 -bf 0 -g 1 -q:v 3 \
    -c:a pcm_s16le -shortest "$b/clock-fixture.mkv"
  printf '%s\n' 'not a Matroska file' > "$b/bad-clock-fixture.mkv"
  c++ -std=c++17 -Wall -Wextra -Werror -O2 -DFINGMI593_PROVEN_SCRIPTLESS=1 -I"$p/include" \
    "$here/MpvPlaybackClockSmoke.cpp" -L"$p/lib" -lmpv "-Wl,-rpath-link,$p/lib" "-Wl,-rpath-link,$f" -o "$b/playback-clock"
  for i in {1..3}; do
    env -u LD_PRELOAD LD_LIBRARY_PATH="$p/lib:$f" timeout 25s "$b/playback-clock" "$b/clock-fixture.mkv" "$b/bad-clock-fixture.mkv" | tee "$b/clock-$i.log"
  done
  bash "$here/make-track-fixtures.sh" "$b"
  c++ -std=c++17 -Wall -Wextra -Werror -O2 -DFINGMI593_PROVEN_SCRIPTLESS=1 -I"$p/include" \
    "$here/MpvTrackCatalogSmoke.cpp" -L"$p/lib" -lmpv "-Wl,-rpath-link,$p/lib" "-Wl,-rpath-link,$f" -o "$b/mpv-tracks"
  for i in {1..3}; do
    env -u LD_PRELOAD LD_LIBRARY_PATH="$p/lib:$f" timeout 25s "$b/mpv-tracks" \
      "$b/five-tracks.mkv" "$b/four-tracks.mkv" "$b/tracks-before.bin" "$b/tracks-after.bin" | tee "$b/tracks-$i.log"
  done
  "$JAVA_HOME/bin/javac" --release 8 -Xlint:-options -classpath "$b/classes" \
    -d "$b/classes" "$here/MpvTrackSnapshotTest.java"
  "$JAVA_HOME/bin/java" -ea -cp "$b/classes" com.fongmi.android.tv.probe.MpvTrackSnapshotTest \
    "$b/tracks-after.bin" | tee "$b/java-track-wire.log"
  for i in {1..3}; do
    env -u LD_PRELOAD LD_LIBRARY_PATH="$p/lib:$f" EGL_PLATFORM=surfaceless LIBGL_ALWAYS_SOFTWARE=1 \
      GALLIUM_DRIVER=llvmpipe timeout 30s "$b/egl-host" "$b/synthetic.mkv" "$b/synthetic-next.mkv" > "$b/egl-$i.log" 2>&1
    grep -F 'PASS: true EGL pbuffer' "$b/egl-$i.log"
  done
else
  echo 'SKIP: Linux EGL replay requires MPV producer FINGMI593_MPV_HOST_EGL=1 and software-video profile.'
fi
(
  cd -- "$b"
  sha256sum {armeabi-v7a,arm64-v8a}/libfingmi593-mpv-probe.so dex/classes.dex | tee SHA256SUMS
)
