#!/usr/bin/env bash
# Android-target compilation only. Leaves no classes/objects/APK in the checkout.
set -euo pipefail
if [[ $# != 2 || $(uname -s) != Linux || $(uname -m) != x86_64 ]]; then
  printf 'usage: TMPDIR=<large scratch volume> %s GOOGLE_NDK_R30_ZIP OFFICIAL_MPV_0.41_TAR_GZ\n' "$0" >&2
  exit 2
fi
ndkZip=$(realpath -- "$1")
mpvSrc=$(realpath -- "$2")
here=$(cd -- "$(dirname -- "$0")" && pwd)
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
printf '%s  %s\n' 753611f410d002cfcd3f3dc2ef49aad532089d3180b436c060a90bf0fcb64df2 "$ndkZip" \
 ee21092a5ee427353392360929dc64645c54479aefdb5babc5cfbb5fad626209 "$mpvSrc" | sha256sum -c
commit=$(gzip -dc "$mpvSrc" | { git get-tar-commit-id; cat >/dev/null; })
test "$commit" = 41f6a645068483470267271e1d09966ca3b9f413
unzip -q "$ndkZip" 'android-ndk-r30/source.properties' 'android-ndk-r30/toolchains/llvm/prebuilt/linux-x86_64/*' -d "$tmp"
tar --no-same-owner --no-same-permissions -xzf "$mpvSrc" -C "$tmp" \
 mpv-0.41.0/include/mpv/client.h mpv-0.41.0/include/mpv/stream_cb.h
grep -Fx 'Pkg.Revision = 30.0.16248370' "$tmp/android-ndk-r30/source.properties"
tool="$tmp/android-ndk-r30/toolchains/llvm/prebuilt/linux-x86_64/bin"
for entry in 'armeabi-v7a armv7a-linux-androideabi24 ELF32 ARM' 'arm64-v8a aarch64-linux-android24 ELF64 AArch64'; do
  read -r abi target bits machine <<< "$entry"
  object="$tmp/$abi.o"
  # The translation imports the same native cookie/lease as the actual host fixture.
  # mpv is deliberately unresolved here; this verifies Android codegen, not final linking.
  "$tool/clang++" --target="$target" -std=c++17 -fPIC -O2 -Wall -Wextra -Werror \
    -ffile-prefix-map="$tmp"=. -I "$tmp/mpv-0.41.0/include" -c "$here/MpvProgressiveStreamHost.cpp" -o "$object"
  "$tool/llvm-readelf" -W -h -s "$object" >"$tmp/elf"
  grep -Eq "Class:[[:space:]]+$bits$" "$tmp/elf"
  grep -Eq "Machine:[[:space:]]+$machine$" "$tmp/elf"
  grep -Eq 'UND[[:space:]]+mpv_client_api_version$' "$tmp/elf"
  grep -Eq 'UND[[:space:]]+mpv_stream_cb_add_ro$' "$tmp/elf"
  "$tool/llvm-nm" --defined-only "$object" >"$tmp/defined"
  grep -q 'Java_com_fingmi593_tv_MpvProgressiveStreamHostTest_stage' "$tmp/defined"
  printf '%s %s %s API=24 JNI object only, sha256=%s\n' "$abi" "$bits" "$machine" "$(sha256sum "$object"|cut -d' ' -f1)"
done
