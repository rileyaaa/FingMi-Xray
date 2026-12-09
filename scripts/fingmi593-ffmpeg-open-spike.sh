#!/usr/bin/env bash
# Local open-source decoder experiment only: no Gradle, AAR, APK, or release step.
set -euo pipefail
umask 077
export LC_ALL=C
if [[ $# != 2 || -z ${ANDROID_NDK_HOME:-} ]]; then
  echo 'Usage: ANDROID_NDK_HOME=<Google r30> bash scripts/fingmi593-ffmpeg-open-spike.sh <verified source directory> <new output directory>' >&2
  exit 2
fi
profile=${FINGMI593_FFMPEG_PROFILE:-audio}
android_audio=${FINGMI593_ANDROID_AUDIO:-0}
[[ "$android_audio" == 0 || "$android_audio" == 1 ]] || exit 2
case "$profile" in
  audio|software-video) ;;
  *) echo "Unknown FFmpeg proof profile: $profile" >&2; exit 2 ;;
esac
inputs=$(realpath -e -- "$1")
home=$(realpath -e -- "$ANDROID_NDK_HOME")
grep -Eq '^Pkg.Revision[[:space:]]*=[[:space:]]*30[.]0[.]16248370[[:space:]]*$' "$home/source.properties"
ndk="$home/toolchains/llvm/prebuilt/linux-x86_64/bin"
for tool in cc ffmpeg gpg make readelf sha256sum; do command -v "$tool" >/dev/null; done
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
mkdir -- "$2"
base=$(realpath -e -- "$2")
mkdir "$base/verify"
jobs=${JOBS_PER_TARGET:-3}
[[ "$jobs" =~ ^[1-9][0-9]?$ ]]
release=ffmpeg-8.1.4.tar.xz
fingerprint=FCF986EA15E6E293A5644F10B4322F04D67658D8
# Verify a private copy of the inputs used by configure and the compiler.
mkdir "$base/sources"
for name in "$release" "$release.asc" ffmpeg-devel.asc ffmpeg_jni.cc; do
  [[ -f "$inputs/$name" ]]
  cp -- "$inputs/$name" "$base/sources/$name"
done
inputs="$base/sources"
(
  cd -- "$inputs"
  sha256sum -c <<'PINS'
8155bdaf6640bfcec206d543a152832d1737a225eb64edf7d9e4f912f0f04bac  ffmpeg-8.1.4.tar.xz
68e6919f91cf810a86ee44ca8d045e60df2e45b31a75ed2985b8100043e4ad4b  ffmpeg_jni.cc
PINS
)
key=(gpg --homedir "$base/verify" --no-options --batch --no-autostart --no-auto-key-retrieve)
# Authenticate the pinned signer from the release page, not the local GnuPG web of trust.
"${key[@]}" --dearmor < "$inputs/ffmpeg-devel.asc" > "$base/verify/release-keys.gpg"
"${key[@]}" --no-default-keyring --keyring "$base/verify/release-keys.gpg" --status-fd 1 --verify "$inputs/$release.asc" "$inputs/$release" >"$base/source.receipt" 2>"$base/signature.log"
grep -Eq "^\[GNUPG:\] VALIDSIG $fingerprint " "$base/source.receipt"
tar --no-same-owner --no-same-permissions -xJf "$inputs/$release" -C "$base"
src="$base/ffmpeg-8.1.4"
cat >"$base/ffmpeg-exports.map" <<'MAP'
{
    global: av*; swr_*; sws_*; swresample_*; swscale_*;
    local: *;
};
MAP

build() (
  mode=$1
  mkdir "$base/$mode"
  cd -- "$base/$mode"
  flags=(--disable-shared --enable-static --enable-pic --disable-symver
    --disable-gpl --disable-version3 --disable-nonfree --disable-autodetect
    --disable-programs --disable-doc --disable-debug --disable-network --disable-avdevice
    --disable-everything --enable-protocol=file
    --enable-decoder=ac3,eac3,dca,mlp,truehd,aac,aac_latm,flac,alac,opus,vorbis,mp3,pcm_s16le
    --enable-parser=ac3,aac,dca,mlp,flac,mpegaudio
    --enable-demuxer=ac3,eac3,aac,dts,truehd,flac,wav,ogg,mp3,mov,matroska
    --enable-filter=minterpolate,format,scale)
  if [[ "$profile" == software-video ]]; then
    flags+=(--enable-decoder=mpeg4,ass,subrip --enable-parser=mpeg4video --enable-demuxer=ass,srt)
  fi
  target=
  cross=()
  case "$mode" in
    arm64-v8a) target=aarch64-linux-android24; arch=aarch64 ;;
    armeabi-v7a) target=armv7a-linux-androideabi24; arch=arm ;;
    linux-host) flags+=(--disable-x86asm) ;;
    *) return 2 ;;
  esac
  cc=cc
  if [[ -n "$target" ]]; then
    cc="$ndk/$target-clang"
    cxx="$ndk/$target-clang++"
    if [[ "$android_audio" == 1 ]]; then flags+=(--enable-jni); fi
    cross=(--enable-cross-compile --target-os=android "--arch=$arch"
      "--cc=$cc" "--cxx=$cxx" "--ar=$ndk/llvm-ar" "--nm=$ndk/llvm-nm"
      "--ranlib=$ndk/llvm-ranlib" "--strip=$ndk/llvm-strip")
  fi
  "$src/configure" "${cross[@]}" "${flags[@]}" >configure.log 2>&1
  expected_jni=0
  if [[ -n "$target" && "$android_audio" == 1 ]]; then expected_jni=1; fi
  grep -Fxq "#define CONFIG_JNI $expected_jni" config.h
  make -j"$jobs" >make.log 2>&1
  # Keep FFmpeg's internal ARM tables local so NEON uses valid local PIC relocations.
  objects=(libavformat/libavformat.a libavcodec/libavcodec.a libavfilter/libavfilter.a
    libswresample/libswresample.a libswscale/libswscale.a libavutil/libavutil.a)
  link=(-shared -Wl,--no-undefined -Wl,-z,relro,-z,now -Wl,-z,max-page-size=16384)
  "$cc" "${link[@]}" "-Wl,--version-script=$base/ffmpeg-exports.map" -Wl,-soname,libffmpeg.so \
    -Wl,--whole-archive "${objects[@]}" -Wl,--no-whole-archive -lm -ldl -pthread -o libffmpeg.so
  if [[ -n "$target" ]]; then
    "$cxx" "${link[@]}" -Wl,-soname,libffmpegJNI.so -fPIC -O2 -std=c++17 \
      -I"$src" -I. "$inputs/ffmpeg_jni.cc" -L. -lffmpeg -llog -o libffmpegJNI.so
  fi
)

pids=()
for abi in armeabi-v7a arm64-v8a linux-host; do
  build "$abi" >"$base/$abi.log" 2>&1 &
  pids+=("$!")
done
failed=0
for pid in "${pids[@]}"; do wait "$pid" || failed=1; done
if (( failed )); then echo "FFmpeg build failed; see logs in $base" >&2; exit 1; fi

inspect() {
  local abi=$1 class=$2 machine=$3 file report
  for lib in libffmpeg.so libffmpegJNI.so; do
    file="$base/$abi/$lib"
    report="$file.elf.txt"
    readelf -Whl --dynamic --dyn-syms "$file" > "$report"
    grep -Eq "Class:[[:space:]]*$class$" "$report"
    grep -Eq "Machine:[[:space:]]*$machine$" "$report"
    grep -Eq 'Type:[[:space:]]*DYN ' "$report"
    grep -Fq "Library soname: [$lib]" "$report"
    awk '$1=="LOAD"{ if ($NF!="0x4000") bad=1; count++ } END{ exit(count<1 || bad) }' "$report"
    if grep -Eq 'TEXTREL|Shared library: \[(libav|libsw)' "$report"; then return 1; fi
    if [[ "$lib" == libffmpegJNI.so ]]; then
      grep -Fq 'Shared library: [libffmpeg.so]' "$report"
      grep -Eq '[[:space:]]JNI_OnLoad$' "$report"
    else
      grep -Eq '[[:space:]]avcodec_send_packet$' "$report"
      grep -Eq '[[:space:]]avfilter_graph_config$' "$report"
      grep -Eq '[[:space:]]swresample_version$' "$report"
      grep -Eq '[[:space:]]swscale_version$' "$report"
      if [[ "$android_audio" == 1 ]]; then
        grep -Eq '[[:space:]]av_jni_(set|get)_java_vm$' "$report"
        if [[ $(grep -Ec '[[:space:]]av_jni_(set|get)_java_vm$' "$report") != 2 ]]; then return 1; fi
      fi
      if grep -Eq '[[:space:]]ff_tx_tab_' "$report"; then return 1; fi
    fi
  done
}
inspect armeabi-v7a ELF32 ARM
inspect arm64-v8a ELF64 AArch64
(
  cd -- "$base"
  mkdir fixtures
  cases=()
  for spec in ac3:ac3:ac3 eac3:eac3:eac3 dts:dca:dts aac:aac:adts flac:flac:flac truehd.mka:truehd:matroska; do
    IFS=: read -r name codec muxer <<< "$spec"
    file="fixtures/synthetic.$name"
    ffmpeg -nostdin -hide_banner -loglevel error -f lavfi \
      -i 'sine=frequency=997:sample_rate=48000:duration=0.25' -ac 2 -c:a "$codec" -strict experimental -f "$muxer" "$file"
    cases+=("$file" "$codec")
  done
  cc -std=c17 -Wall -Wextra -Werror -I"$src" -Ilinux-host \
    "$here/fingmi593-ffmpeg-open-smoke.c" -Llinux-host -Wl,-rpath,'$ORIGIN/linux-host' -lffmpeg -o smoke
  ./smoke "${cases[@]}" | tee smoke.log
  sha256sum {armeabi-v7a,arm64-v8a}/libffmpeg{,JNI}.so | tee SHA256SUMS
)
printf '%s\n' "$profile" > "$base/PROFILE"
printf '%s\n' "$android_audio" > "$base/ANDROID_AUDIO_JNI"
printf '%s\n' 'PASS: local open decoder prototype only, not a Media3/MPV adoption or APK.'
