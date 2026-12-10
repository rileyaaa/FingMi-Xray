#!/usr/bin/env bash
# Local/candidate Android bridge builder. No signing and no repository writes.
set -euo pipefail
HERE=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
if [[ ${1:-} == --reproducible ]]; then
  shift
  exec bash "$HERE/scripts/xray-android-repro/replay.sh" "$@"
fi
: "${ANDROID_HOME:?Use the official pinned Android SDK and NDK r30}"
: "${1:?Provide an output AAR path outside the checkout}"
OUTPUT=$(realpath -m "$1")
case "$OUTPUT" in "$HERE"/*) echo "Use an isolated output directory" >&2; exit 2;; esac
[[ "$(go version)" == "go version go1.27.5 "* ]] || { echo "Go 1.27.5 required" >&2; exit 2; }
: "${ANDROID_NDK_HOME:=$ANDROID_HOME/ndk/30.0.16248370}"
export ANDROID_NDK_HOME GOTOOLCHAIN=local
grep -Eq '^Pkg.Revision[[:space:]]*=[[:space:]]*30\.0\.16248370$' "$ANDROID_NDK_HOME/source.properties"
MOBILE=v0.0.0-20261011034528-197770444867
GOBIND=$(command -v gobind)
GOMOBILE=$(command -v gomobile)
for tool in "$GOBIND" "$GOMOBILE"; do
  go version -m "$tool" | awk -v v="$MOBILE" '$1 == "mod" && $2 == "golang.org/x/mobile" && $3 == v{ok=1} END{exit !ok}'
done
export GOFLAGS="-buildvcs=false -mod=readonly"
mkdir -p "$(dirname "$OUTPUT")"
cd "$HERE/native-bridge"
go mod verify
go test -count=1 ./bridge
# Mirrors official libXray Android linker constraints for this pinned anet dependency.
# Safe publication claims require the resulting ELF sections and API floor, not this command alone.
gomobile bind -target=android/arm,android/arm64 -androidapi 24 -javapkg=com.fingmi593   -trimpath -ldflags='-checklinkname=0 -s -w -buildid= -extldflags=-Wl,-z,max-page-size=16384,--pack-dyn-relocs=android'   -o "$OUTPUT" ./bridge
sha256sum "$OUTPUT"
