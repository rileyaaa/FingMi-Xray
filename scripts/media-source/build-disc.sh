#!/usr/bin/env bash
# The Java owner supplies read-only blocks. Only libudfread and this bridge are built.
set -euo pipefail
umask 077
export LC_ALL=C
test "$#" == 4
here=$(cd "$(dirname "$0")" && pwd)
source=$(realpath -e "$1");header=$(realpath -e "$2");out=$(realpath -m "$3");ndk=$4
mkdir "$out"
printf '%s  %s\n' bb477cbd4cfbfc7787d9d05b71ee5e70430f5cfebf1297497f7e83547958050f "$source" | sha256sum -c -
tar --no-same-owner --no-same-permissions -xf "$source" -C "$out"
src="$out/libudfread-1.2.0/src"
sed -e 's/@UDFREAD_VERSION_MAJOR@/1/g' -e 's/@UDFREAD_VERSION_MINOR@/2/g' -e 's/@UDFREAD_VERSION_MICRO@/0/g' \
    "$src/udfread-version.h.in" > "$out/udfread-version.h"
cat > "$out/config.h" <<'EOF'
#define HAVE_UDFREAD_VERSION_H 1
#define HAVE_UNISTD_H 1
#define HAVE_FCNTL_H 1
#define HAVE_PTHREAD_H 1
EOF
modes=(linux-host)
if [[ $ndk != host ]];then
  grep -Fqx 'Pkg.Revision = 30.0.16248370' "$ndk/source.properties"
  tool="$ndk/toolchains/llvm/prebuilt/linux-x86_64/bin"
  modes+=(arm64-v8a armeabi-v7a)
fi
for mode in "${modes[@]}";do
  d="$out/$mode";mkdir "$d"
  lib=libfingmi593-udfread.so
  bridge=libfingmi593-disc.so
  if [[ $mode == linux-host ]];then
    opts=(-pthread -I "$JAVA_HOME/include" -I "$JAVA_HOME/include/linux")
    cc=cc;cxx=c++;readelf=readelf
    link=(-Wl,-rpath,'$ORIGIN')
  else
    if [[ $mode == arm64-v8a ]];then target=aarch64-linux-android24;machine=AArch64
    else target=armv7a-linux-androideabi24;machine=ARM;fi
    cc="$tool/clang";cxx="$tool/clang++";readelf="$tool/llvm-readelf"
    opts=(--target="$target" -Wl,-z,max-page-size=16384,-z,common-page-size=16384)
    link=(-static-libstdc++)
  fi
  flags=("${opts[@]}" -D_FILE_OFFSET_BITS=64 -O2 -fPIC -shared -fvisibility=hidden \
    -I "$src" -I "$out" -Wl,--no-undefined -Wl,-z,relro,-z,now)
  "$cc" "${flags[@]}" -std=c99 -D_POSIX_C_SOURCE=200809L -DHAVE_CONFIG_H=1 -DUDFREAD_API_EXPORT \
    -Werror=implicit-function-declaration -Wl,-soname,"$lib" \
    "$src/"{default_blockinput,ecma167,udfread,udfread-version}.c -o "$d/$lib"
  "$cxx" "${flags[@]}" "${link[@]}" -std=c++17 -fno-rtti -fno-exceptions -Wall -Werror -Wextra \
    -include "$header" -Wl,-soname,"$bridge" "$here/DiscVolume.cpp" -L "$d" -l:"$lib" -o "$d/$bridge"
  for name in "$lib" "$bridge";do
    "$readelf" -W -h -l -d --dyn-syms "$d/$name" > "$d/$name.elf"
    grep -Fq "Library soname: [$name]" "$d/$name.elf"
    if [[ $mode != linux-host ]];then
      grep -Eq "Machine:[[:space:]]+$machine$" "$d/$name.elf"
      awk '$1=="LOAD"{++n;if($NF!="0x4000") bad=1}END{exit(!n||bad)}' "$d/$name.elf"
      if grep -Eq 'TEXTREL|RPATH|RUNPATH' "$d/$name.elf"; then exit 2; fi
      while IFS= read -r dep;do
        [[ "$dep" == "$lib" || "$dep" =~ ^lib(c|dl|m|log|android)\.so$ ]]
      done < <(sed -nE 's/.*Shared library: \[([^]]+)\].*/\1/p' "$d/$name.elf")
    fi
  done
  grep -Fq "Shared library: [$lib]" "$d/$bridge.elf"
  grep -Eq 'UND[[:space:]]+udfread_open_input$' "$d/$bridge.elf"
  if grep -Eq 'UND[[:space:]]+udfread_open$' "$d/$bridge.elf";then exit 2;fi
  for name in Contract Open Entries FileSize ReadFile Close;do
    grep -Eq "GLOBAL[[:space:]]+DEFAULT[[:space:]]+[0-9]+[[:space:]]+Java_androidx_media3_datasource_DiscVolume_native$name$" "$d/$bridge.elf"
  done
  echo "OPEN_DISC_JNI $mode 6/6 UDF user block input"
  sha256sum "$d/$lib" "$d/$bridge"
done
