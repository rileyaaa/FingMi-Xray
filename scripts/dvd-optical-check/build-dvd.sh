#!/usr/bin/env bash
# Source-only proof; no player, license profile, Android package or install changes.
set -euo pipefail
umask 077
export LC_ALL=C
here=$(cd -- "$(dirname -- "$0")" && pwd)
root=$(cd -- "$here/../.." && pwd)
if [[ $# != 6 ]]; then
  echo "usage: $0 NDK_R30 JDK_21 VERIFIED_DVDREAD_TAR VERIFIED_DVDNAV_TAR JNI_HEADER NEW_EXTERNAL_OUTPUT" >&2
  exit 2
fi
ndk=$(realpath -e -- "$1"); jdk=$(realpath -e -- "$2"); readtar=$(realpath -e -- "$3")
navtar=$(realpath -e -- "$4"); header=$(realpath -e -- "$5"); out=$(realpath -m -- "$6")
case "$out" in "$root"|"$root"/*) echo "Output must be outside the checkout" >&2; exit 2;; esac
test ! -e "$out"
grep -Fxq 'Pkg.Revision = 30.0.16248370' "$ndk/source.properties"
printf '%s  %s\n' 2e3e04a305c15c3963aa03ae1b9a83c1d239880003fcf3dde986d3943355d407 "$readtar" | sha256sum -c
printf '%s  %s\n' a2a18f5ad36d133c74bf9106b6445806fa253b09141a46392550394b647b221e "$navtar" | sha256sum -c
mkdir "$out"
mkdir "$out/source"
tar --no-same-owner --no-same-permissions -xf "$readtar" -C "$out/source"
tar --no-same-owner --no-same-permissions -xf "$navtar" -C "$out/source"
readsrc="$out/source/libdvdread-7.0.1"; navsrc="$out/source/libdvdnav-7.0.0"
patch -d "$readsrc" -p1 --fuzz=0 --no-backup-if-mismatch < "$here/dvdread-stream-only.patch"
cp "$readsrc/COPYING" "$out/DVDREAD-COPYING"
cp "$navsrc/COPYING" "$out/DVDNAV-COPYING"
mkdir "$out/headers" "$out/headers/dvdread" "$out/headers/dvdnav"
sed -e 's/@DVDREAD_VERSION_MAJOR@/7/g' -e 's/@DVDREAD_VERSION_MINOR@/0/g' -e 's/@DVDREAD_VERSION_MICRO@/1/g'   "$readsrc/src/dvdread/version.h.in" > "$out/headers/dvdread/version.h"
sed -e 's/@DVDNAV_MAJOR@/7/g' -e 's/@DVDNAV_MINOR@/0/g' -e 's/@DVDNAV_SUB@/0/g'   "$navsrc/src/dvdnav/version.h.in" > "$out/headers/dvdnav/version.h"
tool="$ndk/toolchains/llvm/prebuilt/linux-x86_64/bin"
reader=libfingmi593-dvdread.so
nav=libfingmi593-dvdnav.so
bridge=libfingmi593-dvd-title.so
for mode in linux-host armeabi-v7a arm64-v8a; do
  d="$out/$mode"; mkdir "$d" "$d/read-config" "$d/nav-config"
  native=(); opts=(); includes=(); rpath=()
  case "$mode" in
    linux-host) cc=cc; cxx=c++; opts=(-pthread); includes=(-I "$jdk/include" -I "$jdk/include/linux")
        rpath=(-Wl,-rpath,'$ORIGIN'); machine='Advanced Micro Devices X86-64'; cl=ELF64;;
    armeabi-v7a) cc="$tool/clang"; cxx="$tool/clang++"; native=(--target=armv7a-linux-androideabi24)
        opts=(-Wl,-z,max-page-size=16384,-z,common-page-size=16384); machine=ARM; cl=ELF32; triple=arm-linux-androideabi;;
    arm64-v8a) cc="$tool/clang"; cxx="$tool/clang++"; native=(--target=aarch64-linux-android24)
        opts=(-Wl,-z,max-page-size=16384,-z,common-page-size=16384); machine=AArch64; cl=ELF64; triple=aarch64-linux-android;;
  esac
  cat > "$d/read-config/config.h" <<'CFG'
#define HAVE_SYS_PARAM_H 1
#define HAVE_LIMITS_H 1
#define HAVE_GETTIMEOFDAY 1
#define HAVE_STATIC_ASSERT 1
#define PACKAGE_VERSION "7.0.1"
#define UNUSED __attribute__((unused))
CFG
  if [[ "$mode" == linux-host ]]; then
    printf '%s\n' '#define HAVE_GETMNTENT_R 1' >> "$d/read-config/config.h"
  fi
  cat > "$d/nav-config/config.h" <<'CFG'
#define HAVE_STDINT_H 1
#define HAVE_INTTYPES_H 1
#define HAVE_SYS_STAT_H 1
#define HAVE_SYS_TYPES_H 1
#define HAVE_UNISTD_H 1
#define HAVE_GETTIMEOFDAY 1
#define HAVE_STRING_H 1
#define HAVE_STRINGS_H 1
#define VERSION "7.0.0"
CFG
  common=(-I "$out/headers" -D_DEFAULT_SOURCE -DHAVE_CONFIG_H -O2 -fPIC -shared -fvisibility=hidden -Wl,--no-undefined -Wl,-z,relro,-z,now)
  "$cc" "${native[@]}" -std=c11 -Werror=implicit-function-declaration "${common[@]}" "${opts[@]}" \
    -DFINGMI593_STREAM_READ_ONLY -DDVDREAD_API_EXPORT -I "$d/read-config" -I "$readsrc/src" -I "$readsrc/src/dvdread" \
    -Wl,-soname,"$reader" "$readsrc/src/"{bitreader,dvd_input,dvd_reader,dvd_udf,ifo_print,ifo_read,logger,md5,nav_print,nav_read}.c \
    -o "$d/$reader"
  "$cc" "${native[@]}" -std=c17 -Werror=implicit-function-declaration "${common[@]}" "${opts[@]}" "${rpath[@]}" \
    -DDVDNAV_API_EXPORT -I "$d/nav-config" -I "$navsrc/src" -I "$navsrc/src/dvdnav" -I "$navsrc/src/vm" -I "$readsrc/src" \
    -Wl,-soname,"$nav" "$navsrc/src/"{dvdnav,highlight,logger,navigation,read_cache,searching,settings}.c \
    "$navsrc/src/vm/"{decoder,getset,play,vm,vmcmd,vmget}.c -L "$d" -l:"$reader" -o "$d/$nav"
  "$cxx" "${native[@]}" -std=c++17 "${common[@]}" "${opts[@]}" "${rpath[@]}" -Wall -Wextra -Werror \
    -include "$header" "${includes[@]}" -I "$navsrc/src" -I "$readsrc/src" -Wl,-soname,"$bridge" \
    "$here/TvDvdTitleJni.cpp" -L "$d" -l:"$nav" -Wl,-rpath-link,"$d" -o "$d/$bridge"
  for name in "$reader" "$nav" "$bridge"; do
    "$tool/llvm-readelf" -W --file-header --program-headers --dynamic-table --dyn-symbols "$d/$name" > "$d/$name.elf"
    grep -Eq "Class:[[:space:]]+$cl$" "$d/$name.elf"
    grep -Eq "Machine:[[:space:]]+$machine$" "$d/$name.elf"
    grep -Fq "Library soname: [$name]" "$d/$name.elf"
    if grep -Eiq 'TEXTREL|libdvdcss|dvdcss_[a-z]|dvdcpxm_|UND[[:space:]]+(dlopen|dlsym|dlclose)(@|$)|Shared library: \[lib(av|sw)' "$d/$name.elf"; then exit 2; fi
    "$tool/llvm-strings" "$d/$name" > "$d/$name.strings"
    if grep -Ei 'libdvdcss[.]|^dvdcss_(open|read|close|seek)|^dvdcpxm_|^DVDCSS_METHOD$' "$d/$name.strings"; then exit 2; fi
    if [[ "$mode" != linux-host ]]; then
      awk '$1=="LOAD"{++n;if($NF!="0x4000") bad=1}END{exit(!n||bad)}' "$d/$name.elf"
      if grep -Eq 'RPATH|RUNPATH' "$d/$name.elf"; then exit 2; fi
      while IFS= read -r needed; do
        if [[ "$needed" == "$reader" || "$needed" == "$nav" ]]; then continue; fi
        if [[ "$needed" == libc++_shared.so ]]; then
          test -f "$tool/../sysroot/usr/lib/$triple/$needed"
        else
          [[ "$needed" =~ ^lib[.a-zA-Z0-9_+-]+[.]so$ ]]
          test -f "$tool/../sysroot/usr/lib/$triple/24/$needed"
        fi
      done < <(sed -nE 's/.*Shared library: \[([^]]+)\].*/\1/p' "$d/$name.elf")
    fi
  done
  grep -Fq "Shared library: [$reader]" "$d/$nav.elf"
  grep -Fq "Shared library: [$nav]" "$d/$bridge.elf"
  grep -Eq 'UND[[:space:]]+DVDOpenStream2$' "$d/$nav.elf"
  grep -Eq 'UND[[:space:]]+dvdnav_open_stream2$' "$d/$bridge.elf"
  if grep -Eq 'UND[[:space:]]+dvdnav_open(2)?$' "$d/$bridge.elf"; then exit 2; fi
  for fn in Contract Open Seek Next Close; do
    grep -Eq "GLOBAL[[:space:]]+DEFAULT[[:space:]]+[0-9]+[[:space:]]+Java_com_fingmi593_tv_TvDvdTitle_native$fn$" "$d/$bridge.elf"
  done
  echo "PASS $mode exact read-only DVD navigation and JNI linkage"
done
(cd "$out"; sha256sum {linux-host,armeabi-v7a,arm64-v8a}/*.so | tee SHA256SUMS)
