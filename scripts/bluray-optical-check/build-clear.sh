#!/usr/bin/env bash
# Source-only Linux / Android-API24 proof. No APK, distribution, or installation.
set -euo pipefail
umask 077
export LC_ALL=C
here=$(cd -- "$(dirname -- "$0")" && pwd)
root=$(cd -- "$here/../.." && pwd)
if [[ $# != 6 ]]; then
  echo "usage: $0 NDK_R30 JBR21 VERIFIED_BLURAY_TAR VERIFIED_UDFREAD_TAR JNI_HEADER NEW_EXTERNAL_OUTPUT" >&2
  exit 2
fi
ndk=$(realpath -e -- "$1"); jdk=$(realpath -e -- "$2"); archive=$(realpath -e -- "$3")
udftar=$(realpath -e -- "$4"); header=$(realpath -e -- "$5"); out=$(realpath -m -- "$6")
case "$out" in "$root"|"$root"/*) exit 2;; esac
test ! -e "$out"
grep -Fxq 'Pkg.Revision = 30.0.16248370' "$ndk/source.properties"
printf '%s  %s\n' 76b5dc40097f28dca4ebb009c98ed51321b2927453f75cc72cf74acd09b9f449 "$archive" | sha256sum -c
printf '%s  %s\n' bb477cbd4cfbfc7787d9d05b71ee5e70430f5cfebf1297497f7e83547958050f "$udftar" | sha256sum -c
mkdir "$out"
mkdir "$out/source" "$out/bluray-config" "$out/udf-config" "$out/headers" "$out/headers/udfread"
tar --no-same-owner --no-same-permissions -xf "$archive" -C "$out/source"
tar --no-same-owner --no-same-permissions -xf "$udftar" -C "$out/source"
bd="$out/source/libbluray-1.4.1"; udf="$out/source/libudfread-1.2.0"
patch -d "$bd" -p1 --fuzz=0 --no-backup-if-mismatch < "$here/clear-callback-only.patch"
cp "$bd/COPYING" "$out/LIBBLURAY-COPYING"
cp "$udf/COPYING" "$out/LIBUDFREAD-COPYING"
cp "$udf/src/"{udfread.h,blockinput.h} "$out/headers/udfread/"
cat > "$out/bluray-config/config.h" <<'CFG'
#define VERSION "1.4.1"
#define HAVE_LIBUDFREAD 1
#define HAVE_DIRENT_H 1
#define HAVE_STRINGS_H 1
#define HAVE_SYS_TIME_H 1
#define HAVE_PTHREAD_H 1
CFG
cat > "$out/udf-config/config.h" <<'CFG'
#define HAVE_UDFREAD_VERSION_H 1
#define HAVE_UNISTD_H 1
#define HAVE_FCNTL_H 1
#define HAVE_PTHREAD_H 1
CFG
sed -e 's/@UDFREAD_VERSION_MAJOR@/1/g' -e 's/@UDFREAD_VERSION_MINOR@/2/g' -e 's/@UDFREAD_VERSION_MICRO@/0/g' \
    "$udf/src/udfread-version.h.in" > "$out/udf-config/udfread-version.h"
sed -e 's/@BLURAY_VERSION_MAJOR@/1/g' -e 's/@BLURAY_VERSION_MINOR@/4/g' -e 's/@BLURAY_VERSION_MICRO@/1/g' \
    "$bd/src/libbluray/bluray-version.h.in" > "$out/bluray-config/bluray-version.h"
python3 -I - "$bd/src/meson.build" <<'PY' > "$out/sources.txt"
import re
from pathlib import Path
import sys

p=Path(sys.argv[1])
s=p.read_text().split('# Platform-specific source files')[0]
all_sources=list(dict.fromkeys(re.findall(r"'([a-zA-Z0-9_/.]+\.c)'",s)))
cut={x for x in all_sources if x.startswith('libbluray/bdj/native/')} | {
    'libbluray/bdj/bdj.c', 'libbluray/disc/aacs.c', 'libbluray/disc/bdplus.c', 'libbluray/disc/dec.c',
}
assert len(cut) == 11 and cut <= set(all_sources)
kept=[x for x in all_sources if x not in cut]
kept.extend(('file/dir_posix.c','file/dirs_xdg.c','file/file_posix.c','file/mount.c'))
assert len(kept) == 43 and not any(p.startswith('file/dl_') for p in kept)
assert all((p.parent/x).is_file() for x in kept)
print(*kept, sep="\n")
PY
mapfile -t list < "$out/sources.txt"
for k in "${!list[@]}"; do list[$k]="$bd/src/${list[$k]}"; done
tool="$ndk/toolchains/llvm/prebuilt/linux-x86_64/bin"
reader=libfingmi593-udfread.so
core=libfingmi593-clear-bluray.so
bridge=libfingmi593-bluray-title.so
for mode in linux-host armeabi-v7a arm64-v8a; do
  d="$out/$mode"; mkdir "$d"
  native=(); opts=(); includes=(); rpath=()
  case "$mode" in
    linux-host) cc=cc; cxx=c++; opts=(-pthread); includes=(-I "$jdk/include" -I "$jdk/include/linux")
        rpath=(-Wl,-rpath,'$ORIGIN'); machine='Advanced Micro Devices X86-64'; cl=ELF64;;
    armeabi-v7a) cc="$tool/clang"; cxx="$tool/clang++"; native=(--target=armv7a-linux-androideabi24)
        opts=(-Wl,-z,max-page-size=16384,-z,common-page-size=16384); machine=ARM; cl=ELF32; triple=arm-linux-androideabi;;
    arm64-v8a) cc="$tool/clang"; cxx="$tool/clang++"; native=(--target=aarch64-linux-android24)
        opts=(-Wl,-z,max-page-size=16384,-z,common-page-size=16384); machine=AArch64; cl=ELF64; triple=aarch64-linux-android;;
  esac
  flags=(-D_POSIX_C_SOURCE=200809L -D_DEFAULT_SOURCE -DHAVE_CONFIG_H=1 -O2 -fPIC -shared -fvisibility=hidden
         -Wl,--no-undefined,--as-needed -Wl,-z,relro,-z,now)
  "$cc" "${native[@]}" -std=c99 "${flags[@]}" "${opts[@]}" -DUDFREAD_API_EXPORT -D_FILE_OFFSET_BITS=64 \
    -Werror=implicit-function-declaration -I "$udf/src" -I "$out/udf-config" -Wl,-soname,"$reader" \
    "$udf/src/"{default_blockinput,ecma167,udfread,udfread-version}.c -o "$d/$reader"
  "$cc" "${native[@]}" -std=c99 "${flags[@]}" "${opts[@]}" "${rpath[@]}" -DFINGMI593_CLEAR_STREAM_ONLY -DBLURAY_API_EXPORT \
    -Werror=implicit-function-declaration -I "$out/bluray-config" -I "$out/headers" -I "$bd/src" -I "$bd/src/libbluray" \
    -I "$bd/src/libbluray/disc" "${list[@]}" -Wl,-soname,"$core" -L "$d" -l:"$reader" -o "$d/$core"
  "$cxx" "${native[@]}" -std=c++17 -fno-exceptions -fno-rtti "${flags[@]}" "${opts[@]}" "${rpath[@]}" -Wall -Wextra -Werror \
    -include "$header" "${includes[@]}" -I "$out/bluray-config" -I "$bd/src/libbluray" -Wl,-soname,"$bridge" \
    "$here/TvBlurayTitleJni.cpp" -L "$d" -l:"$core" -Wl,-rpath-link,"$d" -o "$d/$bridge"
  for name in "$reader" "$core" "$bridge"; do
    "$tool/llvm-readelf" -W --file-header --program-headers --dynamic-table --dyn-symbols "$d/$name" > "$d/$name.elf"
    grep -Eq "Class:[[:space:]]+$cl$" "$d/$name.elf"
    grep -Eq "Machine:[[:space:]]+$machine$" "$d/$name.elf"
    grep -Fq "Library soname: [$name]" "$d/$name.elf"
    if grep -Eiq 'TEXTREL|Shared library: \[lib(aacs|bdplus|mmbd|jvm|av|sw)|UND[[:space:]]+(dlopen|dlsym|dlvsym|dlclose|android_dlopen_ext|JNI_CreateJavaVM|JNI_GetCreatedJavaVMs)(@|$)' "$d/$name.elf"; then exit 2; fi
    if grep -Fq 'Shared library: [libdl.so]' "$d/$name.elf"; then exit 2; fi
    if [[ "$mode" != linux-host ]]; then
      awk '$1=="LOAD"{++n;if($NF!="0x4000") bad=1}END{exit(!n||bad)}' "$d/$name.elf"
      if grep -Eq 'RPATH|RUNPATH' "$d/$name.elf"; then exit 2; fi
      while IFS= read -r needed; do
        if [[ "$needed" == "$reader" || "$needed" == "$core" ]]; then continue; fi
        if [[ "$needed" == libc++_shared.so ]]; then
          test -f "$tool/../sysroot/usr/lib/$triple/$needed"
        else
          [[ "$needed" =~ ^lib[.a-zA-Z0-9_+-]+[.]so$ ]]
          test -f "$tool/../sysroot/usr/lib/$triple/24/$needed"
        fi
      done < <(sed -nE 's/.*Shared library: \[([^]]+)\].*/\1/p' "$d/$name.elf")
    fi
  done
  grep -Fq "Shared library: [$reader]" "$d/$core.elf"
  grep -Fq "Shared library: [$core]" "$d/$bridge.elf"
  grep -Eq 'UND[[:space:]]+udfread_open_input$' "$d/$core.elf"
  grep -Eq 'UND[[:space:]]+bd_open_stream$' "$d/$bridge.elf"
  if grep -Eq 'UND[[:space:]]+bd_open(_disc|_files)?$' "$d/$bridge.elf"; then exit 2; fi
  for fn in Contract Open Info Seek Read Close; do
    grep -Eq "GLOBAL[[:space:]]+DEFAULT[[:space:]]+[0-9]+[[:space:]]+Java_com_fingmi593_tv_TvBlurayTitle_native$fn$" "$d/$bridge.elf"
  done
  echo "PASS $mode exact clear Blu-ray/UDF and owner JNI linkage"
done
(cd "$out"; sha256sum {linux-host,armeabi-v7a,arm64-v8a}/*.so | tee SHA256SUMS)
