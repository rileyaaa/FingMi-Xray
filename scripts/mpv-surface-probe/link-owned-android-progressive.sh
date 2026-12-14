#!/usr/bin/env bash
# Reusable Android owner link proof only. The output is neither libplayer nor an APK.
set -euo pipefail
umask 077
export LC_ALL=C
if [[ $# != 4 && $# != 5 ]];then
  printf 'usage: %s NDK_R30 TRUSTED_FFMPEG_PRODUCER TRUSTED_MPV_PRODUCER NEW_EXTERNAL_OUT [JAVAC_GENERATED_JNI_HEADER]\n' "$0" >&2
  exit 2
fi
ndk=$(realpath -e -- "$1")
ff=$(realpath -e -- "$2")
mpv=$(realpath -e -- "$3")
out=$(realpath -m -- "$4")
jniFlags=()
if [[ $# == 5 ]]; then
  header=$(realpath -e -- "$5")
  jniFlags=(-include "$header")
fi
here=$(cd -- "$(dirname -- "$0")" && pwd)
repo=$(cd -- "$here/../.." && pwd)
case "$out" in "$repo"|"$repo"/*) echo "Use isolated output outside the checkout" >&2; exit 2;; esac
test ! -e "$out"
grep -Fxq 'Pkg.Revision = 30.0.16248370' "$ndk/source.properties"
session=${FINGMI593_OPEN_SESSION:-0}
[[ "$session" == 0 || "$session" == 1 ]]
if [[ "$session" == 1 ]]; then
  test "$(cat -- "$ff/PROFILE")" = tv-decoder
  test "${FINGMI593_NATIVE_AV_PROFILE:-}" = mpegts+spdif
  test "${FINGMI593_OWNED_AUDIO_EXPERIMENT:-}" = 1
  test $# == 5
  session_header=$(dirname -- "$header")/com_fingmi593_tv_MpvOpenSession.h
  test -s "$session_header"
  for target in armeabi-v7a arm64-v8a linux-host; do
    for feature in H264_DECODER HEVC_DECODER VP9_DECODER MPEGTS_DEMUXER SPDIF_MUXER; do
      grep -Fxq "#define CONFIG_$feature 1" "$ff/$target/config_components.h"
    done
    if [[ "$target" != linux-host ]]; then
      grep -Fxq '#define CONFIG_MEDIACODEC 1' "$ff/$target/config.h"
      for codec in H264 HEVC VP8 VP9 AV1 MPEG2 MPEG4; do
        grep -Fxq "#define CONFIG_${codec}_MEDIACODEC_DECODER 1" "$ff/$target/config_components.h"
      done
    fi
    for feature in LUA JAVASCRIPT CPLUGINS; do
      grep -Fxq "#define HAVE_$feature 0" "$mpv/$target/mpv/config.h"
    done
  done
else
  test "$(cat -- "$ff/PROFILE")" = software-video
fi
test "$(cat -- "$ff/ANDROID_AUDIO_JNI")" = 1
test "$(cat -- "$mpv/ANDROID_AUDIOTRACK_MODE")" = 1
test "$(cat -- "$mpv/POSTCLIP_PCM_MODE")" = 1
frame_mode=0
if [[ -r "$mpv/FRAME_TAG_MODE" ]]; then frame_mode=$(cat -- "$mpv/FRAME_TAG_MODE"); fi
[[ "$frame_mode" == 0 || "$frame_mode" == 1 ]]
if [[ "$frame_mode" == 1 ]]; then
  for input in mpv-v0.41.0-owned-frame.patch fingmi593_owned_frame.h; do
    pin=$(awk -v f="mpv-surface-probe/$input" '$2==f&&NF==2{print $1}' "$mpv/MPV_SOURCE_PATCH_SHA256SUMS")
    [[ "$pin" =~ ^[a-f0-9]{64}$ ]]
    printf '%s  %s\n' "$pin" "$here/$input" | sha256sum -c --status
  done
  cmp "$here/fingmi593_owned_frame.h" "$mpv/src/mpv-0.41.0/include/mpv/fingmi593_owned_frame.h"
fi
owned_parts=0
if [[ -r "$mpv/OWNED_SEGMENT_MODE" ]]; then owned_parts=$(cat -- "$mpv/OWNED_SEGMENT_MODE"); fi
[[ "$owned_parts" == 0 || "$owned_parts" == 1 ]]
if [[ "$owned_parts" == 1 ]]; then
  input=mpv-surface-probe/mpv-v0.41.0-owned-segment-policy.patch
  pin=$(awk -v f="$input" '$2==f&&NF==2{print $1}' "$mpv/MPV_SOURCE_PATCH_SHA256SUMS")
  [[ "$pin" =~ ^[a-f0-9]{64}$ ]]
  printf '%s  %s\n' "$pin" "$repo/scripts/$input" | sha256sum -c --status
fi
# These are handoffs from the verified local source producers, not publisher attestations.
# A signed FFmpeg tar/receipt is checked there, and their exact Android output is bound below.
grep -Eq '^\[GNUPG:\] VALIDSIG FCF986EA15E6E293A5644F10B4322F04D67658D8 ' "$ff/source.receipt"
profile=${FINGMI593_NATIVE_AV_PROFILE:-default}
approval=${FINGMI593_NATIVE_AV_COHORT_SHA256:-}
receipt="$mpv/AV-COHORT.json"
owned_audio=${FINGMI593_OWNED_AUDIO_EXPERIMENT:-0}
case "$owned_audio" in
  0) ;;
  1)
    if [[ "$profile" != mpegts+spdif || -z "$approval" ]]; then
      echo "Owned audio experiment requires the paired mpegts+spdif profile and approved native cohort receipt" >&2
      exit 2
    fi
    ;;
  *) echo "FINGMI593_OWNED_AUDIO_EXPERIMENT must be 0 or 1" >&2; exit 2;;
esac
cohort=$(python3 -I "$here/native-av-cohort.py" admit "$ff" "$mpv" "$ndk" "$profile" "$approval")
sdk="$ndk/toolchains/llvm/prebuilt/linux-x86_64"
tool="$sdk/bin"
mkdir -- "$out"
for d in armeabi-v7a arm64-v8a; do mkdir -- "$out/$d"; done
printf '%s\n'   'NDK 30.0.16248370 / Android API 24'   'FingMi 593 Android progressive owner ABI only; not libplayer.so'   'Expected source libmpv v0.41.0, FFmpeg 8.1.4 software-video + JNI, Android AudioTrack and PCM enabled' >"$out/SCOPE"
cat > "$out/binding.map" <<'MAP'
FM593_OWNED_MPV_1 {
  global:
    fm593_mpv_adopt_owned; fm593_mpv_load_owned; fm593_mpv_load_edl_owned; fm593_mpv_stop_owned; fm593_mpv_terminate_owned;
    fm593_mpv_wait_owned; fm593_mpv_ready_owned; fm593_mpv_owned_contract;
    fm593_mpv_get_subtitle_presentation; fm593_mpv_set_subtitle_presentation;
    Java_com_fingmi593_tv_MpvOwnedBridge_nativeContract;
    Java_com_fingmi593_tv_MpvOwnedBridge_nativeAdopt;
    Java_com_fingmi593_tv_MpvOwnedBridge_nativeLoad;
    Java_com_fingmi593_tv_MpvOwnedBridge_nativeLoadAt;
    Java_com_fingmi593_tv_MpvOwnedBridge_nativeLoadEdl;
    Java_com_fingmi593_tv_MpvOwnedBridge_nativeLoadEdlAt;
    Java_com_fingmi593_tv_MpvOwnedBridge_nativeReadyEntry;
    Java_com_fingmi593_tv_MpvOwnedBridge_nativePollEvent;
    Java_com_fingmi593_tv_MpvOwnedBridge_nativeGetSubtitlePresentation;
    Java_com_fingmi593_tv_MpvOwnedBridge_nativeSetSubtitlePresentation;
    Java_com_fingmi593_tv_MpvOwnedBridge_nativeStop;
    Java_com_fingmi593_tv_MpvOwnedBridge_nativeTerminate;
  local: *;
};
MAP
if [[ "$owned_audio" == 1 ]]; then
  sed -i '/^  local:/i\    Java_com_fingmi593_tv_MpvOwnedBridge_nativeBeginResumeFence;\n    Java_com_fingmi593_tv_MpvOwnedBridge_nativeReadResumeFence;' "$out/binding.map"
  printf '%s\n' 'Owned audio/resume receipt experiment (no App activation or production API).' >> "$out/SCOPE"
fi
soname=libfingmi593-owned-stream.so
session_args=()
if [[ "$session" == 1 ]]; then
  test "$frame_mode" = 1 && test "$owned_parts" = 1 || exit 2
  sed -i '/^  local:/i\    JNI_OnLoad;\n    Java_com_fingmi593_tv_MpvOwnedBridge_nativePlaybackEvent;\n    Java_com_fingmi593_tv_MpvOwnedBridge_nativeTracks;\n    Java_com_fingmi593_tv_MpvOwnedBridge_nativeSelect;\n    Java_com_fingmi593_tv_MpvOwnedBridge_nativeRate;\n    Java_com_fingmi593_tv_MpvOwnedBridge_nativeClock;\n    Java_com_fingmi593_tv_MpvOwnedBridge_nativePause;\n    Java_com_fingmi593_tv_MpvOwnedBridge_nativeSeek;\n    Java_com_fingmi593_tv_MpvOpenSession_nativePrepare;\n    Java_com_fingmi593_tv_MpvOpenSession_nativePcmEnable;\n    Java_com_fingmi593_tv_MpvOpenSession_nativePcmSealed;\n    Java_com_fingmi593_tv_MpvOpenSession_nativePcmRead;\n    Java_com_fingmi593_tv_MpvOpenSession_nativeChapterTitles;\n    Java_com_fingmi593_tv_MpvOpenSession_nativeTrackOrigins;\n    Java_com_fingmi593_tv_MpvOpenSession_nativeSidecar;\n    Java_com_fingmi593_tv_MpvOpenSession_nativeSubtitleLine;\n    Java_com_fingmi593_tv_MpvOpenSession_nativePlaybackFilter;\n    Java_com_fingmi593_tv_MpvOpenSession_nativeLoop;\n    Java_com_fingmi593_tv_MpvOpenSession_nativeGain;\n    Java_com_fingmi593_tv_MpvOpenSession_nativeAudioDelay;\n    Java_com_fingmi593_tv_MpvOpenSession_nativeVideoEqualizer;\n    Java_com_fingmi593_tv_MpvOpenSession_nativeCaptionStyle;\n    Java_com_fingmi593_tv_MpvOpenSession_nativeRelease;' "$out/binding.map"
  soname=libfingmi593-open-session.so
  session_args=(-DFM593_OPEN_SESSION=1 -DFINGMI593_PROVEN_SCRIPTLESS=1 -I "$here" -include "$session_header" "$here/../media-source/session.cpp" -landroid)
  printf '%s\n' 'Open TV decoder superset: output lease, AudioTrack, Android EGL and scoped entry ownership.' >> "$out/SCOPE"
fi
receipt_sha() {
  local receipt=$1 rel=$2
  awk -v p="$rel" '$2==p&&NF==2&&length($1)==64&&$1~/^[a-f0-9]+$/{if(++n>1)exit 2; x=$1} END{if(n!=1)exit 2;print x}' "$receipt"
}
copy_exact() {
  local rc=$1 rel=$2 src=$3 dst=$4 hash
  hash=$(receipt_sha "$rc" "$rel")
  cp -- "$src" "$dst"
  printf '%s  %s\n' "$hash" "$dst" | sha256sum -c --status
}
check_elf() {
  local lib=$1 rc=$2 file page=0x4000
  file=$(basename -- "$lib")
  # The exact official r30 ARMv7 libc++ is a 4 KiB platform input (not rebuilt here).
  # Do not extend this allowance to any project library or to ARM64.
  if [[ "$d" == armeabi-v7a && "$file" == libc++_shared.so ]]; then page=0x1000; fi
  "$tool/llvm-readelf" -W --file-header --program-headers --dynamic-table --dyn-symbols "$lib" > "$rc"
  grep -Eq "Class:[[:space:]]+$class$" "$rc"
  grep -Eq "Machine:[[:space:]]+$machine$" "$rc"
  awk -v page="$page" '$1=="LOAD"{ if ($NF!=page) bad=1; n++ } END{exit(n<1||bad)}' "$rc"
  grep -Fq "Library soname: [$file]" "$rc"
  if grep -Eq 'TEXTREL|\((RPATH|RUNPATH)\)' "$rc"; then return 1; fi
}
for d in armeabi-v7a arm64-v8a;do
  case "$d" in
    armeabi-v7a) class=ELF32; machine=ARM; target=armv7a-linux-androideabi24; triple=arm-linux-androideabi;;
    arm64-v8a) class=ELF64; machine=AArch64; target=aarch64-linux-android24; triple=aarch64-linux-android;;
  esac
  dir="$out/$d"
  src="$mpv/$d/prefix/lib"
  for lib in libass.so libmpv.so libplacebo.so;do copy_exact "$mpv/SHA256SUMS" "$d/prefix/lib/$lib" "$src/$lib" "$dir/$lib";done
  for lib in libffmpeg.so libffmpegJNI.so;do copy_exact "$ff/SHA256SUMS" "$d/$lib" "$ff/$d/$lib" "$dir/$lib";done
  cmp "$dir/libffmpeg.so" "$mpv/ffmpeg/$d/libffmpeg.so"
  cxx="$sdk/sysroot/usr/lib/$triple/libc++_shared.so"
  copy_exact "$mpv/$d/cxx-runtime-SHA256SUMS" libc++_shared.so "$cxx" "$dir/libc++_shared.so"
  if [[ "$profile" != default || -n "$approval" || -f "$receipt" ]]; then
    python3 -I "$here/native-av-cohort.py" stage "$receipt" "$cohort" "$d" "$dir"
  fi
  include="$mpv/src/mpv-0.41.0/include"
  test -f "$include/mpv/client.h" && test -f "$include/mpv/stream_cb.h"
  sha256sum "$include/mpv/"{client.h,stream_cb.h} > "$dir/MPV-HEADERS.sha256"
  audio_compile=()
  audio_link=()
  if [[ "$owned_audio" == 1 ]]; then
    audio_compile=(-DFM593_EXPERIMENTAL_OWNED_AUDIO=1 -I "$ff/ffmpeg-8.1.4" -I "$ff/$d")
    audio_link=(-lffmpeg)
  fi
  "$tool/clang++" --target="$target" -std=c++17 -fPIC -shared -O2 -Wall -Wextra -Werror \
     -fvisibility=hidden -fvisibility-inlines-hidden -ffile-prefix-map="$repo"=. \
     -I "$include" "$here/MpvAndroidOwnedBinding.cpp" \
     "${jniFlags[@]}" "$here/MpvOwnedBridgeJni.cpp" "${audio_compile[@]}" "${session_args[@]}" -L "$dir" -lmpv "${audio_link[@]}" \
     -Wl,--no-undefined -Wl,-z,max-page-size=16384,-z,common-page-size=16384 -Wl,-z,relro,-z,now \
     -Wl,--version-script="$out/binding.map" -Wl,-soname,"$soname" \
     -o "$dir/$soname"
  for lib in "$dir/"*.so; do check_elf "$lib" "$lib.elf"; done
  bridge="$dir/$soname.elf"
  if [[ "$session" == 1 ]]; then
    for symbol in JNI_OnLoad Java_com_fingmi593_tv_MpvOpenSession_native{Prepare,Release,PcmEnable,PcmSealed,PcmRead,ChapterTitles,VideoEqualizer,PlaybackFilter,TrackOrigins,Sidecar,SubtitleLine,CaptionStyle} Java_com_fingmi593_tv_MpvOwnedBridge_native{Clock,Pause,Seek,PlaybackEvent,Rate,Tracks,Select}; do
      grep -Eq "GLOBAL[[:space:]]+DEFAULT[[:space:]]+[0-9]+[[:space:]]+$symbol(@@FM593_OWNED_MPV_1)?$" "$bridge"
    done
    grep -Fq 'Shared library: [libandroid.so]' "$bridge"
    for symbol in mpv_create mpv_set_option mpv_set_option_string mpv_initialize mpv_fingmi593_pcm_{prepare,enable,dropped,epoch,eof_state,read,release} av_jni_set_java_vm av_jni_get_java_vm ANativeWindow_fromSurface; do
      grep -Eq "UND[[:space:]]+$symbol(@[^[:space:]]+)?$" "$bridge"
    done
  fi
  grep -Fq 'Shared library: [libmpv.so]' "$bridge"
  grep -Fq 'Shared library: [libc++_shared.so]' "$bridge"
  for boundary in BeginResumeFence ReadResumeFence; do
    if [[ "$owned_audio" == 1 ]]; then
      grep -Eq "GLOBAL[[:space:]]+DEFAULT[[:space:]]+[0-9]+[[:space:]]+Java_com_fingmi593_tv_MpvOwnedBridge_native${boundary}(@@FM593_OWNED_MPV_1)?$" "$bridge"
    elif grep -Fq "Java_com_fingmi593_tv_MpvOwnedBridge_native$boundary" "$bridge"; then
      echo "Unexpected owned audio JNI symbol in normal proof build" >&2
      exit 2
    fi
  done
  if [[ "$owned_audio" == 1 ]]; then
    grep -Fq 'Shared library: [libffmpeg.so]' "$bridge"
  elif grep -Fq 'Shared library: [libffmpeg.so]' "$bridge"; then
    echo "Unexpected direct FFmpeg dependency in normal proof build" >&2
    exit 2
  fi
  for f in adopt load load_edl stop terminate wait ready; do
    grep -Eq "GLOBAL[[:space:]]+DEFAULT[[:space:]]+[0-9]+[[:space:]]+fm593_mpv_${f}_owned(@@FM593_OWNED_MPV_1)?$" "$bridge"
  done
  grep -Eq 'GLOBAL[[:space:]]+DEFAULT[[:space:]]+[0-9]+[[:space:]]+fm593_mpv_owned_contract(@@FM593_OWNED_MPV_1)?$' "$bridge"
  for f in Contract Adopt Load LoadAt LoadEdl LoadEdlAt Stop Terminate ReadyEntry PollEvent GetSubtitlePresentation SetSubtitlePresentation; do
    grep -Eq "GLOBAL[[:space:]]+DEFAULT[[:space:]]+[0-9]+[[:space:]]+Java_com_fingmi593_tv_MpvOwnedBridge_native${f}(@@FM593_OWNED_MPV_1)?$" "$bridge"
  done
  for f in stream_cb_add_ro client_api_version command_async command_node_async wait_event terminate_destroy get_property set_property;do
    grep -Eq "UND[[:space:]]+mpv_$f(@[^[:space:]]+)?$" "$bridge"
    grep -Eq "[[:space:]][0-9]+[[:space:]]+mpv_$f(@@[^[:space:]]+)?$" "$dir/libmpv.so.elf"
  done
  for f in libffmpeg.so libass.so libplacebo.so; do
    grep -Fq "Shared library: [$f]" "$dir/libmpv.so.elf"
  done
  grep -Eq 'UND[[:space:]]+av_jni_get_java_vm(@[^[:space:]]+)?$' "$dir/libmpv.so.elf"
  for f in prepare enable epoch dropped release read;do grep -Eq "[[:space:]][0-9]+[[:space:]]+mpv_fingmi593_pcm_$f$" "$dir/libmpv.so.elf";done
  if [[ "$frame_mode" == 1 ]]; then
    grep -Eq "GLOBAL[[:space:]]+DEFAULT[[:space:]]+[0-9]+[[:space:]]+mpv_fingmi593_render_owned_frame$" "$dir/libmpv.so.elf"
  fi
  if [[ "$owned_parts" == 1 ]]; then
    grep -Eq "UND[[:space:]]+mpv_fingmi593_owned_segment_policy(@[^[:space:]]+)?$" "$bridge"
    grep -Eq "GLOBAL[[:space:]]+DEFAULT[[:space:]]+[0-9]+[[:space:]]+mpv_fingmi593_owned_segment_policy$" "$dir/libmpv.so.elf"
  fi
  # Resolve staged dependencies exactly once; Android system libs must be in the API-24 sysroot.
  while IFS= read -r need;do
    [[ "$need" =~ ^lib[.a-zA-Z0-9_+-]+\.so$ ]]
    test -f "$dir/$need" || test -f "$sdk/sysroot/usr/lib/$triple/24/$need"
  done < <(sed -nE 's/.*Shared library: \[([^]]+)\].*/\1/p' "$dir/"*.elf | sort -u)
  printf '%s %s %s: linked owned bridge to verified libmpv and shared closure\n' "$d" "$class" "$machine"
  awk -v abi="$d" '$1=="LOAD"{print abi, "official libc++_shared PT_LOAD", $NF}' "$dir/libc++_shared.so.elf"
done
(cd "$out" && sha256sum {armeabi-v7a,arm64-v8a}/*.so >SHA256SUMS)
cat "$out/SHA256SUMS"
printf '%s\n' 'PASS: linked Android native candidate, no Android execution, libplayer, APK or production engine switch.'
