#!/usr/bin/env bash
# Linux witness plus API-24 Android cross-build. Never installs or packages an APK.
set -euo pipefail
umask 077
export LC_ALL=C
here=$(cd -- "$(dirname -- "$0")" && pwd)
root=$(cd -- "$here/../.." && pwd)
if [[ $# != 5 ]]; then
  echo "usage: $0 NDK_R30 JDK21 VERIFIED_LIBUDFREAD_1.2.0_TAR_XZ GENERATED_JNI_HEADER NEW_EXTERNAL_OUTPUT" >&2
  exit 2
fi
ndk=$(realpath -e -- "$1"); jdk=$(realpath -e -- "$2"); archive=$(realpath -e -- "$3"); header=$(realpath -e -- "$4")
out=$(realpath -m -- "$5")
case "$out" in "$root"|"$root"/*) echo "Output must be outside the checkout" >&2; exit 2;; esac
test ! -e "$out"
grep -Fxq 'Pkg.Revision = 30.0.16248370' "$ndk/source.properties"
printf '%s  %s\n' bb477cbd4cfbfc7787d9d05b71ee5e70430f5cfebf1297497f7e83547958050f "$archive" | sha256sum -c
printf '%s  %s\n' e3ed8dc7fab472ad382b1b6cd068f1dc0084c34e5ec2c460c1dd84fa14a9d368c4d7af08a23efc5057e7f021f5812222c01247d5f304632716c94fc8c689a1a2 "$archive" | sha512sum -c
mkdir -- "$out"
mkdir "$out/source" "$out/config"
tar --no-same-owner --no-same-permissions -xf "$archive" -C "$out/source"
src="$out/source/libudfread-1.2.0/src"
sed -e 's/@UDFREAD_VERSION_MAJOR@/1/g' -e 's/@UDFREAD_VERSION_MINOR@/2/g' -e 's/@UDFREAD_VERSION_MICRO@/0/g' \
    "$src/udfread-version.h.in" > "$out/config/udfread-version.h"
# Exact Feature availability for these three pinned POSIX targets, matching upstream Meson.
cat >"$out/config/config.h" <<'CFG'
#define HAVE_UDFREAD_VERSION_H 1
#define HAVE_UNISTD_H 1
#define HAVE_FCNTL_H 1
#define HAVE_PTHREAD_H 1
CFG
tool="$ndk/toolchains/llvm/prebuilt/linux-x86_64/bin"
lib=libfingmi593-udfread.so
bridge=libfingmi593-udf-image.so
for mode in linux-host armeabi-v7a arm64-v8a; do
  mkdir "$out/$mode"
  d="$out/$mode"
  native=(); opts=(); includes=(); cxxlink=()
  case "$mode" in
    linux-host) cc=cc; cxx=c++; opts=(-pthread); includes=(-I "$jdk/include" -I "$jdk/include/linux");
                 cxxlink=(-Wl,-rpath,'$ORIGIN'); machine='Advanced Micro Devices X86-64'; cl=ELF64;;
    armeabi-v7a) cc="$tool/clang"; cxx="$tool/clang++"; native=(--target=armv7a-linux-androideabi24);
                 opts=(-Wl,-z,max-page-size=16384,-z,common-page-size=16384); machine=ARM; cl=ELF32; triple=arm-linux-androideabi;;
    arm64-v8a) cc="$tool/clang"; cxx="$tool/clang++"; native=(--target=aarch64-linux-android24);
               opts=(-Wl,-z,max-page-size=16384,-z,common-page-size=16384); machine=AArch64; cl=ELF64; triple=aarch64-linux-android;;
  esac
  "$cc" "${native[@]}" -std=c99 -D_POSIX_C_SOURCE=200809L -D_FILE_OFFSET_BITS=64 -DHAVE_CONFIG_H=1 -DUDFREAD_API_EXPORT \
    -Werror=implicit-function-declaration -O2 -fPIC -shared -fvisibility=hidden -Wl,--no-undefined -Wl,-z,relro,-z,now \
    -I "$src" -I "$out/config" "${opts[@]}" -Wl,-soname,"$lib" \
    "$src/"{default_blockinput,ecma167,udfread,udfread-version}.c -o "$d/$lib"
  "$cxx" "${native[@]}" -std=c++17 -D_FILE_OFFSET_BITS=64 -O2 -fPIC -shared -Wall -Wextra -Werror \
    -fvisibility=hidden -include "$header" "${includes[@]}" -I "$src" -I "$out/config" -Wl,--no-undefined -Wl,-z,relro,-z,now \
    "${opts[@]}" "${cxxlink[@]}" -Wl,-soname,"$bridge" "$here/TvUdfImageJni.cpp" -L "$d" -l:"$lib" -o "$d/$bridge"
  for name in "$lib" "$bridge"; do
    "$tool/llvm-readelf" -W --file-header --program-headers --dynamic-table --dyn-symbols "$d/$name" > "$d/$name.elf"
    grep -Eq "Class:[[:space:]]+$cl$" "$d/$name.elf"
    grep -Eq "Machine:[[:space:]]+$machine$" "$d/$name.elf"
    grep -Fq "Library soname: [$name]" "$d/$name.elf"
    if grep -Fq TEXTREL "$d/$name.elf"; then exit 2; fi
    if [[ "$mode" != linux-host ]]; then
      awk '$1=="LOAD"{++n;if($NF!="0x4000") bad=1}END{exit(!n||bad)}' "$d/$name.elf"
      if grep -Eq 'RPATH|RUNPATH' "$d/$name.elf"; then exit 2; fi
      while IFS= read -r needed; do
        if [[ "$needed" == "$lib" ]]; then continue; fi
        if [[ "$needed" == libc++_shared.so ]]; then
          test -f "$tool/../sysroot/usr/lib/$triple/$needed"
        else
          [[ "$needed" =~ ^lib[.a-zA-Z0-9_+-]+[.]so$ ]]
          test -f "$tool/../sysroot/usr/lib/$triple/24/$needed"
        fi
      done < <(sed -nE 's/.*Shared library: \[([^]]+)\].*/\1/p' "$d/$name.elf")
    fi
  done
  grep -Fq "Shared library: [$lib]" "$d/$bridge.elf"
  grep -Eq 'UND[[:space:]]+udfread_open_input$' "$d/$bridge.elf"
  if grep -Eq 'UND[[:space:]]+udfread_open$' "$d/$bridge.elf"; then exit 2; fi
  for fn in Contract Open FileSize ReadFile Close; do
    grep -Eq "GLOBAL[[:space:]]+DEFAULT[[:space:]]+[0-9]+[[:space:]]+Java_com_fingmi593_tv_TvUdfImage_native$fn$" "$d/$bridge.elf"
  done
  echo "PASS $mode actual libudfread and JNI linkage"
done
(cd "$out"; sha256sum {linux-host,armeabi-v7a,arm64-v8a}/*.so | tee SHA256SUMS)
