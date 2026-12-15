#!/usr/bin/env bash
# Independent producer probe. Do not run Gradle or package an AAR/APK.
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
  echo 'Usage: ANDROID_NDK_HOME=<Google r30> bash scripts/fingmi593-ass-open-spike.sh <source directory> <prior FFmpeg result> <DejaVuSans.ttf> <new output directory>' >&2
  exit 2
fi
inp=$(realpath -e -- "$1")
f=$(realpath -e -- "$2")
font=$(realpath -e -- "$3")
modes=(linux-host)
ndk_home=
if [[ "$host" == 0 ]]; then
  modes=(armeabi-v7a arm64-v8a linux-host)
  ndk_home=$(realpath -e -- "$ANDROID_NDK_HOME")
  grep -Eq '^Pkg.Revision[[:space:]]*=[[:space:]]*30[.]0[.]16248370[[:space:]]*$' "$ndk_home/source.properties"
  ndk="$ndk_home/toolchains/llvm/prebuilt/linux-x86_64/bin"
fi
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
jobs=${JOBS_PER_TARGET:-3}
[[ "$jobs" =~ ^[1-9][0-9]?$ ]]
mkdir -- "$4"
out_root=$(realpath -e -- "$4")
# Compiler paths are embedded in Meson's single-quoted machine file.
[[ "$out_root$ndk_home" != *"'"* && "$out_root$ndk_home" != *$'\n'* ]]
mkdir "$out_root/inputs" "$out_root/src" "$out_root/tools"
# Pin public inputs announced by each maintainer; build without fetching dependencies.
cat > "$out_root/source-pins" <<'PINS'
2dca25c0e0c837ddf00b52011b3f82cac1e4ddd3ad018227806b0c2288864acc  libass-0.17.5.tar.xz
93cd47eb719c325107f2d3cf087d06299e944c3b48a40b55537302304dea1dd5  freetype-2.15.0.tar.xz
1de5e8073d035388b71d0b2d452b1da1f8caeea8a7702997b401fe1b6250727f  fribidi-1.0.18.tar.xz
6f6db164359a2da5a84ef826615b448b33e6306067ad829d85d5b0bf936f1bb8  harfbuzz-12.3.2.tar.xz
4b27aafce281e652dcb437b28007457411245d975c48b5db3a797d3e93ae1585  meson-1.10.0-py3-none-any.whl
0830252db77884957a1a4b87b05a1e2d9b5f658b8367f82999a941884cbe0238  ninja-linux.zip
PINS
while read -r digest name; do cp -- "$inp/$name" "$out_root/inputs/$name"; done < "$out_root/source-pins"
(
  cd -- "$out_root/inputs"
  sha256sum -c ../source-pins
  for archive in ./*.tar.xz; do tar --no-same-owner --no-same-permissions -xJf "$archive" -C ../src; done
  python3 -m zipfile -e meson-1.10.0-py3-none-any.whl ../tools
  python3 -m zipfile -e ninja-linux.zip ../tools
)
chmod u+x "$out_root/tools/ninja"
cp -- "$font" "$out_root/DejaVuSans.ttf"
(
  cd -- "$out_root"
  printf '%s\n' '57f73e11f51999432bf7ab22ce55b6f945d5eca1bf824404cfa9ec2e3718c84e  DejaVuSans.ttf' | sha256sum -c
)
# This is a trusted local handoff from the first recipe, not binary attestation:
# its editable receipt detects mismatches but cannot establish the producer's identity.
# Re-extract authenticated public headers and snapshot the actual link inputs once.
prior=$f
f="$out_root/ffmpeg"
mkdir "$f"
cp -- "$prior/sources/ffmpeg-8.1.4.tar.xz" "$f/"
(
  cd -- "$f"
  sha256sum -c <<'PINS'
8155bdaf6640bfcec206d543a152832d1737a225eb64edf7d9e4f912f0f04bac  ffmpeg-8.1.4.tar.xz
PINS
  tar --no-same-owner --no-same-permissions -xJf ffmpeg-8.1.4.tar.xz
)
for mode in "${modes[@]}"; do
  mkdir -p "$f/$mode/libavutil"
  cp -- "$prior/$mode/libavutil/avconfig.h" "$f/$mode/libavutil/avconfig.h"
  (
    cd -- "$f/$mode"
    printf '%s\n' '975611ad5eba15212d9e1d5fca9d4fdf0daec6d2269b2fcab8e29af8667164bc  libavutil/avconfig.h' | sha256sum -c
  )
  path="$mode/libffmpeg.so"
  cp -- "$prior/$path" "$f/$path"
  got=$(sha256sum "$f/$path" | cut -d' ' -f1)
  if [[ "$mode" != linux-host ]]; then
    want=$(awk -v p="$path" '$2==p && NF==2 && length($1)==64 && $1~/^[0-9a-f]+$/{print $1}' "$prior/SHA256SUMS")
    [[ -n "$want" && "$want" == "$got" ]]
  fi
  printf '%s  %s\n' "$got" "$path" >> "$out_root/ffmpeg-input-SHA256SUMS"
done

export PATH="$out_root/tools:$PATH"
export PYTHONPATH="$out_root/tools"
compile() (
  mode=$1
  out="$out_root/$mode"
  prefix="$out/prefix"
  mkdir -p "$prefix"
  export PKG_CONFIG_LIBDIR="$prefix/lib/pkgconfig"
  export PKG_CONFIG_PATH="$prefix/lib/pkgconfig"
  cross=()
  c=cc; cpp=c++; flags=(); target=
  case "$mode" in
    arm64-v8a) target=aarch64-linux-android24; family=aarch64; cpu=aarch64; class=ELF64; machine=AArch64; triple=aarch64-linux-android ;;
    armeabi-v7a) target=armv7a-linux-androideabi24; family=arm; cpu=armv7a; class=ELF32; machine=ARM; triple=arm-linux-androideabi ;;
    linux-host) ;;
    *) return 2 ;;
  esac
  if [[ -n "$target" ]]; then
    c="$ndk/$target-clang"
    cpp="$ndk/$target-clang++"
    cat > "$out/cross.ini" <<CROSS
[binaries]
c = '$c'
cpp = '$cpp'
ar = '$ndk/llvm-ar'
strip = '$ndk/llvm-strip'
pkg-config = '/usr/bin/pkg-config'

[host_machine]
system = 'android'
cpu_family = '$family'
cpu = '$cpu'
endian = 'little'

[properties]
needs_exe_wrapper = true
pkg_config_libdir = '$prefix/lib/pkgconfig'
CROSS
    cross=(--cross-file "$out/cross.ini")
    flags=(-Wl,-z,max-page-size=16384)
    sha256sum "$ndk/../sysroot/usr/lib/$triple/libc++_shared.so" | awk '{print $1 "  libc++_shared.so"}' >"$out/cxx-runtime-SHA256SUMS"
  fi
  m() { python3 -m mesonbuild.mesonmain "$@"; }
  component() {
    local source=$1; shift
    m setup --wrap-mode=nodownload --prefix "$prefix" --libdir lib --default-library=static --auto-features=disabled -Db_staticpic=true -Doptimization=2 -Dstrip=false "${cross[@]}" "$out/$source" "$out_root/src/$source" "$@" >"$out/$source.setup.log" 2>&1 || { tail -40 "$out/$source.setup.log"; return 1; }
    m compile -C "$out/$source" -j "$jobs" >"$out/$source.make.log" 2>&1 || { tail -40 "$out/$source.make.log"; return 1; }
    m install --no-rebuild -C "$out/$source" >"$out/$source.install.log" 2>&1
  }
  component freetype-2.15.0 -Dzlib=disabled -Dharfbuzz=disabled -Dbzip2=disabled -Dpng=disabled -Dbrotli=disabled
  component fribidi-1.0.18 -Ddocs=false -Dbin=false -Dtests=false
  component harfbuzz-12.3.2 -Dfreetype=enabled -Dglib=disabled -Dgobject=disabled -Dicu=disabled -Dtests=disabled -Dutilities=disabled
  component libass-0.17.5 -Drequire-system-font-provider=false -Dfontconfig=disabled -Dlibunibreak=disabled
  ccflags=(-fPIC -O2 -Wall -Wextra -Werror -std=c17 -I"$prefix/include" -I"$f/ffmpeg-8.1.4" -I"$f/$mode")
  "$c" "${ccflags[@]}" -c "$here/fingmi593-ass-open-smoke.c" -o "$out/subtitle-probe.o"
  static=(-L"$prefix/lib" -Wl,-Bstatic -lass -lharfbuzz -lfribidi -lfreetype -Wl,-Bdynamic)
  shared="$out/libfingmi593-assprobe.so"
  "$cpp" -shared -Wl,-soname,libfingmi593-assprobe.so -Wl,--exclude-libs,ALL \
    -Wl,--no-undefined -Wl,-z,relro,-z,now "${flags[@]}" "$out/subtitle-probe.o" \
    "${static[@]}" -L"$f/$mode" -lffmpeg -lm -o "$shared"
  readelf -Whl --dynamic --dyn-syms "$shared" >"$out/receipt.elf"
  grep -F 'Shared library: [libffmpeg.so]' "$out/receipt.elf"
  for entry in fingmi593_ass_open fingmi593_ass_close fingmi593_ass_version fingmi593_render_ass; do
    grep -Eq "[[:space:]]$entry$" "$out/receipt.elf"
  done
  if grep -Eq 'TEXTREL|Shared library: \[(libav|libsw|libass)' "$out/receipt.elf"; then return 1; fi
  if [[ -n "$target" ]]; then
    grep -Eq "Class:[[:space:]]*$class$" "$out/receipt.elf"
    grep -Fq 'Shared library: [libc++_shared.so]' "$out/receipt.elf"
    grep -Eq "Machine:[[:space:]]*$machine$" "$out/receipt.elf"
    awk '$1=="LOAD"{ if ($NF!="0x4000") bad=1; count++ } END{ exit(count<1 || bad) }' "$out/receipt.elf"
  elif (( ! package_only )); then
    "$c" "${ccflags[@]}" -DFINGMI593_ASS_PROBE_MAIN -c "$here/fingmi593-ass-open-smoke.c" -o "$out/subtitle-smoke.o"
    "$c" "$out/subtitle-smoke.o" -L"$out" -lfingmi593-assprobe -L"$f/$mode" -lffmpeg \
      "-Wl,-rpath,$out:$f/$mode" -o "$out/subtitle-smoke"
    env -u LD_PRELOAD -u LD_LIBRARY_PATH "$out/subtitle-smoke" "$out_root/DejaVuSans.ttf"
  fi
)
pids=()
for abi in "${modes[@]}"; do
  compile "$abi" >"$out_root/$abi.log" 2>&1 &
  pids+=("$!")
done
failed=0
for i in "${!pids[@]}"; do
  if ! wait "${pids[$i]}"; then
    echo "Failed: ${modes[$i]} (see $out_root/${modes[$i]}.log and its build logs)" >&2
    failed=1
  fi
done
if (( failed )); then exit 1; fi
cat "$out_root/linux-host.log"
if [[ "$host" == 1 ]]; then
  echo "LIBASS_HOST_ONLY; no Android artifacts"
  exit 0
fi
(
  cd -- "$out_root"
  sha256sum {armeabi-v7a,arm64-v8a}/libfingmi593-assprobe.so | tee SHA256SUMS
)
if (( package_only )); then
  echo 'LIBASS_BUILD_ONLY; no subtitle smoke was run'
else
  echo 'PASS: isolated Libass renderer, not a player, JNI runtime, or APK.'
fi
