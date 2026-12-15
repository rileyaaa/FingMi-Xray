#!/usr/bin/env bash
# Builds native probes only. No Gradle, JNI adapter, APK or publish path.
set -euo pipefail
umask 077
export LC_ALL=C
host=0
package_only=0
case "${1:-}" in
  --host-only) host=1; shift ;;
  --package-only) package_only=1; shift ;;
esac
if [[ $# != 4 || ($host != 1 && -z ${ANDROID_NDK_HOME:-}) ]]; then
  echo 'Usage: ANDROID_NDK_HOME=<Google r30> bash scripts/fingmi593-mpv-open-spike.sh <source inputs> <verified FFmpeg result> <trusted Libass result> <new output directory>' >&2
  exit 2
fi
inputs=$(realpath -e -- "$1")
prior=$(realpath -e -- "$2")
ass=$(realpath -e -- "$3")
r=
if [[ "$host" == 0 ]]; then
  r=$(realpath -e -- "$ANDROID_NDK_HOME")
  grep -Eq '^Pkg.Revision[[:space:]]*=[[:space:]]*30[.]0[.]16248370[[:space:]]*$' "$r/source.properties"
  ndk="$r/toolchains/llvm/prebuilt/linux-x86_64/bin"
fi
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
jobs=${JOBS_PER_TARGET:-3}
host_egl=${FINGMI593_MPV_HOST_EGL:-0}
android_audio=${FINGMI593_ANDROID_AUDIO:-0}
pcm_tap=${FINGMI593_PCM_TAP:-0}
frame_tag=${FINGMI593_FRAME_TAG:-0}
owned_parts=${FINGMI593_OWNED_SEGMENTS:-0}
[[ "$owned_parts" == 0 || "$owned_parts" == 1 ]] || exit 2
[[ "$frame_tag" == 0 || "$frame_tag" == 1 ]] || exit 2
[[ "$pcm_tap" == 0 || "$pcm_tap" == 1 ]] || exit 2
[[ "$android_audio" == 0 || "$android_audio" == 1 ]] || exit 2
if [[ "$android_audio" == 1 ]]; then
  [[ $(cat -- "$prior/ANDROID_AUDIO_JNI") == 1 ]]
fi
[[ "$jobs" =~ ^[1-9][0-9]?$ ]]
[[ "$host_egl" == 0 || "$host_egl" == 1 ]] || { echo 'FINGMI593_MPV_HOST_EGL must be 0 or 1' >&2; exit 2; }
mkdir -- "$4"
b=$(realpath -e -- "$4")
[[ "$b$r$ass$prior" != *"'"* && "$b$r$ass$prior" != *$'\n'* ]]
mkdir "$b/source-inputs" "$b/src" "$b/tools" "$b/vulkan-include" "$b/ffmpeg"
cat > "$b/source-pins" <<'PINS'
ee21092a5ee427353392360929dc64645c54479aefdb5babc5cfbb5fad626209  mpv-0.41.0.tar.gz
716954501d9b76e6906fddda66febc5886493d0673dd265ec1e6e52f4e5cd7c6  libplacebo-7.351.0.tar.gz
33dbeae44d8315ece57e14eba4b1b4a02ac5406d1c4f49cd20048c91522a6b9a  glad-73db193f853e2ee079bf3ca8a64aa2eaf6459043.tar.gz
85ece4451f492d0c13c5dd7c13a64681a86afae63a5f347908daf103ce6d2f67  jinja2-3.1.6-py3-none-any.whl
722695808f4b6457b320fdc131280796bdceb04ab50fe1795cd540799ebe1698  markupsafe-3.0.3.tar.gz
PINS
while read -r digest name; do cp -- "$inputs/$name" "$b/source-inputs/$name"; done < "$b/source-pins"
(
  cd -- "$b/source-inputs"
  sha256sum -c ../source-pins
  for pair in 'mpv-0.41.0.tar.gz 41f6a645068483470267271e1d09966ca3b9f413' 'libplacebo-7.351.0.tar.gz 3188549fba13bbdf3a5a98de2a38c2e71f04e21e' 'glad-73db193f853e2ee079bf3ca8a64aa2eaf6459043.tar.gz 73db193f853e2ee079bf3ca8a64aa2eaf6459043'; do
    read -r file ref <<< "$pair"
    got=$(gzip -dc "$file" | { git get-tar-commit-id; cat >/dev/null; })
    [[ "$ref" == "$got" ]]
  done
  for file in mpv-0.41.0.tar.gz libplacebo-7.351.0.tar.gz markupsafe-3.0.3.tar.gz;
    do tar --no-same-owner --no-same-permissions -xzf "$file" -C ../src; done
  glad=../src/libplacebo-7.351.0/3rdparty/glad
  mkdir -p "$glad"
  tar --no-same-owner --no-same-permissions -xzf glad-73db193f853e2ee079bf3ca8a64aa2eaf6459043.tar.gz -C "$glad" --strip-components=1
  python3 -m zipfile -e jinja2-3.1.6-py3-none-any.whl ../tools
)
# Keep the complete upstream GPU path; initialize only unused LUT components.
mpv_patch=mpv-surface-probe/mpv-v0.41.0-lanczos-lut-padding.patch
(
  cd -- "$here"
  sha256sum -- "$mpv_patch"
) > "$b/MPV_SOURCE_PATCH_SHA256SUMS"
patch --batch --forward --fuzz=0 -p1 -d "$b/src/mpv-0.41.0" < "$here/$mpv_patch"
if [[ "$android_audio" == 1 ]]; then
  audio_patch=mpv-surface-probe/mpv-v0.41.0-public-audiotrack.patch
  (cd -- "$here"; sha256sum -- "$audio_patch") >> "$b/MPV_SOURCE_PATCH_SHA256SUMS"
  patch --batch --forward --fuzz=0 -p1 -d "$b/src/mpv-0.41.0" < "$here/$audio_patch"
fi
if [[ "$pcm_tap" == 1 ]]; then
  caption_patch=mpv-surface-probe/mpv-v0.41.0-tv-captions.patch
  (cd -- "$here"; sha256sum -- "$caption_patch") >> "$b/MPV_SOURCE_PATCH_SHA256SUMS"
  patch --batch --forward --fuzz=0 -p1 -d "$b/src/mpv-0.41.0" < "$here/$caption_patch"
  pcm_patch=mpv-surface-probe/mpv-v0.41.0-postclip-pcm.patch
  (cd -- "$here"; sha256sum -- "$pcm_patch" \
    mpv-surface-probe/fingmi593_pcm_tap.{c,h}) >> "$b/MPV_SOURCE_PATCH_SHA256SUMS"
  cp -- "$here"/mpv-surface-probe/fingmi593_pcm_tap.{c,h} "$b/src/mpv-0.41.0/player/"
  patch --batch --forward --fuzz=0 -p1 -d "$b/src/mpv-0.41.0" < "$here/$pcm_patch"
fi
if [[ "$frame_tag" == 1 ]]; then
  frame_patch=mpv-surface-probe/mpv-v0.41.0-owned-frame.patch
  (cd -- "$here"; sha256sum -- "$frame_patch" \
    mpv-surface-probe/fingmi593_owned_frame.h) >> "$b/MPV_SOURCE_PATCH_SHA256SUMS"
  cp -- "$here/mpv-surface-probe/fingmi593_owned_frame.h" "$b/src/mpv-0.41.0/include/mpv/"
  patch --batch --forward --fuzz=0 -p1 -d "$b/src/mpv-0.41.0" < "$here/$frame_patch"
fi
if [[ "$owned_parts" == 1 ]]; then
  segment_patch=mpv-surface-probe/mpv-v0.41.0-owned-segment-policy.patch
  (cd -- "$here"; sha256sum -- "$segment_patch") >> "$b/MPV_SOURCE_PATCH_SHA256SUMS"
  patch --batch --forward --fuzz=0 -p1 -d "$b/src/mpv-0.41.0" < "$here/$segment_patch"
fi
export PATH="$ass/tools:$PATH"
export PYTHONPATH="$b/tools:$b/src/markupsafe-3.0.3/src:$ass/tools"
# These are trusted local producer results, not externally authenticated binaries.
# The earlier verified FFmpeg archive supplies fresh public headers, and this
# recipe snapshots exactly the binaries and generated headers it will link.
f="$b/ffmpeg"
cp -- "$prior/sources/ffmpeg-8.1.4.tar.xz" "$f/"
(
  cd -- "$f"
  echo '8155bdaf6640bfcec206d543a152832d1737a225eb64edf7d9e4f912f0f04bac  ffmpeg-8.1.4.tar.xz' | sha256sum -c
  tar --no-same-owner --no-same-permissions -xJf ffmpeg-8.1.4.tar.xz
)
if [[ "$host" == 1 ]]; then
  modes=(linux-host)
  file=Vulkan-Headers-v1.4.321.tar.gz
  cp -- "$inputs/$file" "$b/source-inputs/"
  printf '%s  %s\n' e3865307e665f6a4ac4f7bbca7b3ba95e4191c7f8adf9f04b084ef514a2454e9 "$b/source-inputs/$file" | sha256sum -c
  tar --no-same-owner --no-same-permissions -xzf "$b/source-inputs/$file" -C "$b/vulkan-include" --strip-components=2 \
    Vulkan-Headers-2cd90f9d20df57eac214c148f3aed885372ddcfe/include/{vulkan,vk_video}
else
  cp -R "$ndk/../sysroot/usr/include/"{vulkan,vk_video} "$b/vulkan-include/"
  modes=(armeabi-v7a arm64-v8a linux-host)
fi
for mode in "${modes[@]}"; do
  mkdir -p "$f/$mode/libavutil"
  cp -- "$prior/$mode/libavutil/"{avconfig.h,ffversion.h} "$f/$mode/libavutil/"
  (
    cd -- "$f/$mode"
    sha256sum -c <<'PINS'
975611ad5eba15212d9e1d5fca9d4fdf0daec6d2269b2fcab8e29af8667164bc  libavutil/avconfig.h
76228328b00f2630ee231a1fb683f496e2f8b0199c8dd84295a1e586ef0e22d2  libavutil/ffversion.h
PINS
  )
  path="$mode/libffmpeg.so"
  cp -- "$prior/$path" "$f/$path"
  got=$(sha256sum "$f/$path" | cut -d' ' -f1)
  if [[ "$mode" != linux-host ]]; then
    if [[ "$android_audio" == 1 ]]; then
      grep -Fxq '#define CONFIG_JNI 1' "$prior/$mode/config.h"
    fi
    want=$(awk -v p="$path" '$2==p && NF==2 && length($1)==64 && $1~/^[0-9a-f]+$/{print $1}' "$prior/SHA256SUMS")
    [[ -n "$want" && "$want" == "$got" ]]
  fi
  printf '%s  %s\n' "$got" "$path" >> "$b/ffmpeg-input-SHA256SUMS"
  readelf -W --dyn-syms "$f/$path" > "$f/$mode/exports"
  grep -Eq '[[:space:]]swresample_version$' "$f/$mode/exports"
  grep -Eq '[[:space:]]swscale_version$' "$f/$mode/exports"
done

m() { python3 -m mesonbuild.mesonmain "$@"; }
compile() (
  mode=$1
  o="$b/$mode"
  prefix="$o/prefix"
  pc="$prefix/lib/pkgconfig"
  mkdir -p "$pc" "$o/ass"
  for lib in ass harfbuzz fribidi freetype; do cp -- "$ass/$mode/prefix/lib/lib$lib.a" "$o/ass/"; done
  cp -R "$ass/$mode/prefix/include/ass" "$o/ass/"
  (cd "$o/ass"; sha256sum ./*.a ./ass/*.h) > "$o/libass-input-SHA256SUMS"
  export PKG_CONFIG_PATH="$pc"
  export PKG_CONFIG_LIBDIR="$pc"
  cross=()
  cc=cc; cxx=c++; native_link=()
  case "$mode" in
    arm64-v8a) target=aarch64-linux-android24; family=aarch64; cpu=aarch64; class=ELF64; machine=AArch64; triple=aarch64-linux-android ;;
    armeabi-v7a) target=armv7a-linux-androideabi24; family=arm; cpu=armv7a; class=ELF32; machine=ARM; triple=arm-linux-androideabi ;;
    linux-host) target= ;;
    *) return 2 ;;
  esac
  if [[ -n "$target" ]]; then
    cc="$ndk/$target-clang"
    cxx="$ndk/$target-clang++"
    cat > "$o/ndk.ini" <<INI
[binaries]
c = '$cc'
cpp = '$cxx'
ar = '$ndk/llvm-ar'
strip = '$ndk/llvm-strip'
pkg-config = '/usr/bin/pkg-config'
[built-in options]
c_link_args = ['-Wl,-z,max-page-size=16384', '-Wl,--no-undefined']
cpp_link_args = ['-Wl,-z,max-page-size=16384', '-Wl,--no-undefined']
[host_machine]
system = 'android'
cpu_family = '$family'
cpu = '$cpu'
endian = 'little'
[properties]
needs_exe_wrapper = true
pkg_config_libdir = '$pc'
INI
    cross=(--cross-file "$o/ndk.ini")
    native_link=(-Wl,-z,max-page-size=16384)
    digest=$(sha256sum "$ndk/../sysroot/usr/lib/$triple/libc++_shared.so" | cut -d' ' -f1)
    [[ "$digest" == "$(awk '$2=="libc++_shared.so" {print $1}' "$ass/$mode/cxx-runtime-SHA256SUMS")" ]]
    printf '%s  libc++_shared.so\n' "$digest" > "$o/cxx-runtime-SHA256SUMS"
  fi
  echo '{ global: ass_*; local: *; };' > "$o/ass-exports.map"
  "$cxx" -shared -Wl,--no-undefined "-Wl,--version-script=$o/ass-exports.map" \
    -Wl,-soname,libass.so "${native_link[@]}" -Wl,--whole-archive "$o/ass/libass.a" -Wl,--no-whole-archive \
    "$o/ass/libharfbuzz.a" "$o/ass/libfribidi.a" "$o/ass/libfreetype.a" -lm -o "$prefix/lib/libass.so"
  cat > "$pc/libass.pc" <<TYPE
Name: libass
Description: shared open Libass sourced from the 593 probe
Version: 0.17.5
Libs: -L$prefix/lib -lass
Cflags: -I$o/ass
TYPE
  # Retain the versioned pkg-config interface without manufacturing split libraries.
  for c in libavcodec libavformat libavutil libavfilter libswresample libswscale; do
    key=${c^^}
    ver=$(awk -v key="$key" '$1=="#define" && $2~("^" key "_VERSION_(MAJOR|MINOR|MICRO)$") && $3~/^[0-9]+$/ {n[$2]=$3} END { if(!(key"_VERSION_MAJOR" in n) || !(key"_VERSION_MINOR" in n) || !(key"_VERSION_MICRO" in n)) exit 1; print n[key"_VERSION_MAJOR"]"."n[key"_VERSION_MINOR"]"."n[key"_VERSION_MICRO"] }' "$f/ffmpeg-8.1.4/$c/"version*.h)
    cat > "$pc/$c.pc" <<TYPE
Name: $c
Description: FFmpeg public headers and single shared-library link
Version: $ver
Libs: -L$f/$mode -lffmpeg
Cflags: -I$f/ffmpeg-8.1.4 -I$f/$mode
TYPE
  done
  common=("--prefix=$prefix" --libdir=lib --wrap-mode=nodownload --auto-features=disabled -Doptimization=2 -Ddefault_library=shared)
  if [[ -n "$target" ]]; then
    placebo_opts=(-Dopengl=enabled -Dgl-proc-addr=enabled)
    mpv_opts=(-Dgl=enabled -Degl-android=enabled)
    if [[ "$android_audio" == 1 ]]; then mpv_opts+=(-Daudiotrack=enabled); fi
  elif [[ "$host_egl" == 1 ]]; then
    placebo_opts=(-Dopengl=enabled -Dgl-proc-addr=enabled "-Dc_args=-I$b/vulkan-include" "-Dcpp_args=-I$b/vulkan-include")
    mpv_opts=(-Dgl=enabled -Dplain-gl=enabled "-Dc_link_args=-Wl,--no-undefined")
  else
    placebo_opts=(-Dopengl=disabled "-Dc_args=-I$b/vulkan-include" "-Dcpp_args=-I$b/vulkan-include")
    mpv_opts=(-Dgl=disabled "-Dc_link_args=-Wl,--no-undefined")
  fi
  m setup "$o/placebo" "$b/src/libplacebo-7.351.0" "${common[@]}" "${cross[@]}" "${placebo_opts[@]}" \
    -Ddemos=false -Dvulkan=disabled > "$o/placebo.setup.log" 2>&1
  m compile -C "$o/placebo" -j "$jobs" > "$o/placebo.make.log" 2>&1
  m install --no-rebuild -C "$o/placebo" > "$o/placebo.install.log" 2>&1
  m setup "$o/mpv" "$b/src/mpv-0.41.0" "${common[@]}" "${cross[@]}" "${mpv_opts[@]}" \
    -Dlibmpv=true -Db_lundef=true -Dcplayer=false -Dbuild-date=false -Dvulkan=disabled > "$o/mpv.setup.log" 2>&1
  expected_audiotrack=0
  if [[ -n "$target" && "$android_audio" == 1 ]]; then expected_audiotrack=1; fi
  grep -Fxq "#define HAVE_AUDIOTRACK $expected_audiotrack" "$o/mpv/config.h"
  m compile -C "$o/mpv" -j "$jobs" > "$o/mpv.make.log" 2>&1
  m install --no-rebuild -C "$o/mpv" > "$o/mpv.install.log" 2>&1
  readelf -Whl --dynamic --dyn-syms "$prefix/lib/libmpv.so" > "$o/mpv.elf"
  if [[ "$pcm_tap" == 1 ]]; then
    for symbol in prepare enable epoch dropped release read; do
      grep -Eq "GLOBAL[[:space:]]+DEFAULT[[:space:]]+[0-9]+[[:space:]]+mpv_fingmi593_pcm_$symbol$" "$o/mpv.elf"
    done
  fi
  if [[ "$owned_parts" == 1 ]]; then
    grep -Eq 'GLOBAL[[:space:]]+DEFAULT[[:space:]]+[0-9]+[[:space:]]+mpv_fingmi593_owned_segment_policy$' "$o/mpv.elf"
  fi
  if [[ "$frame_tag" == 1 ]]; then
    grep -Eq 'GLOBAL[[:space:]]+DEFAULT[[:space:]]+[0-9]+[[:space:]]+mpv_fingmi593_render_owned_frame$' "$o/mpv.elf"
  fi
  grep -Fq 'Shared library: [libffmpeg.so]' "$o/mpv.elf"
  grep -Fq 'Shared library: [libass.so]' "$o/mpv.elf"
  grep -Fq 'Shared library: [libplacebo.so' "$o/mpv.elf"
  if grep -Eq 'TEXTREL|Shared library: \[(libav|libsw)' "$o/mpv.elf"; then return 1; fi
  if [[ -n "$target" ]]; then
    for lib in libmpv.so libass.so libplacebo.so; do
      report="$o/$lib.elf"
      readelf -Whl --dynamic "$prefix/lib/$lib" > "$report"
      grep -Eq "Class:[[:space:]]*$class$" "$report"
      grep -Eq "Machine:[[:space:]]*$machine$" "$report"
      awk '$1=="LOAD"{ if ($NF!="0x4000") bad=1; count++ } END{ exit(count<1 || bad) }' "$report"
    done
    grep -Fq 'Shared library: [libEGL.so]' "$o/mpv.elf"
    grep -Eq 'UND[[:space:]]+pl_opengl_create(@[^[:space:]]+)?$' "$o/mpv.elf"
    if [[ "$android_audio" == 1 ]]; then
      grep -Eq 'UND[[:space:]]+av_jni_get_java_vm(@[^[:space:]]+)?$' "$o/mpv.elf"
      # The actual AudioTrack source object, not just an option name in config.
      find "$o/mpv" -type f -name '*audio_out_ao_audiotrack.c.o' -print -quit | grep -q .
    fi
    readelf -W --dyn-syms "$prefix/lib/libplacebo.so" > "$o/libplacebo-exports"
    grep -Eq '[[:space:]][0-9]+[[:space:]]+pl_opengl_create(@[^[:space:]]+)?$' "$o/libplacebo-exports"
  fi
)

pids=()
for mode in "${modes[@]}"; do
  compile "$mode" > "$b/$mode.log" 2>&1 &
  pids+=("$!")
done
failed=0
for i in "${!pids[@]}"; do
  if ! wait "${pids[$i]}"; then
    echo "Failed: ${modes[$i]} (see $b/${modes[$i]}.log and its build logs)" >&2
    failed=1
  fi
done
(( failed == 0 ))

if (( ! package_only )); then
  p="$b/linux-host/prefix"
  mkdir "$b/fixtures"
  python3 "$here/fingmi593-mpv-open-fixtures.py" generate "$b/fixtures"
  ffmpeg -nostdin -hide_banner -loglevel error -i "$b/fixtures/lower.wav" -i "$b/fixtures/embedded.ass" \
    -map 0:a:0 -map 1:s:0 -c:a copy -c:s ass "$b/fixtures/embedded.mkv"
  cc -std=c17 -Wall -Wextra -Werror -I"$p/include" -I"$f/ffmpeg-8.1.4" -I"$f/linux-host" \
    "$here/fingmi593-mpv-open-smoke.c" -L"$p/lib" -lmpv -L"$f/linux-host" -lffmpeg \
    "-Wl,-rpath,$p/lib:$f/linux-host" "-Wl,-rpath-link,$p/lib" -o "$b/smoke"
  export LD_LIBRARY_PATH="$p/lib:$f/linux-host"
  unset LD_PRELOAD
  ldd -r "$p/lib/libmpv.so" > "$b/linux-link-receipt"
  if grep -Eq 'undefined symbol|not found' "$b/linux-link-receipt"; then exit 1; fi
  "$b/smoke" "$b/fixtures/lower.wav" "$b/fixtures/upper.wav" "$b/fixtures/edl-output.wav"
  python3 "$here/fingmi593-mpv-open-fixtures.py" verify "$b/fixtures"
  "$b/smoke" "$b/fixtures/embedded.mkv"
fi
if [[ "$host" == 1 ]]; then
  echo "MPV_HOST_ONLY; no Android artifacts or cohort"
  exit 0
fi
(
  cd -- "$b"
  sha256sum {armeabi-v7a,arm64-v8a}/prefix/lib/{libass.so,libmpv.so,libplacebo.so} | tee SHA256SUMS
)
printf '%s\n' "$host_egl" > "$b/HOST_EGL_MODE"
printf '%s\n' "$android_audio" > "$b/ANDROID_AUDIOTRACK_MODE"
printf '%s\n' "$pcm_tap" > "$b/POSTCLIP_PCM_MODE"
printf '%s\n' "$frame_tag" > "$b/FRAME_TAG_MODE"
printf '%s\n' "$owned_parts" > "$b/OWNED_SEGMENT_MODE"
python3 -I "$here/mpv-surface-probe/native-av-cohort.py" seal "$prior" "$b" "$r" > "$b/AV-COHORT.sha256"
if (( package_only )); then
  echo 'MPV_BUILD_ONLY; no host smoke was run'
else
  echo 'PASS: dual-ARM native link and Linux MPV smoke, not Android playback or an APK.'
fi
