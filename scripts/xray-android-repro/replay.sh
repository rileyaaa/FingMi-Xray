#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Standalone reproducible Xray Android library. Never signs or runs the bridge.
set -euo pipefail
export LC_ALL=C TZ=UTC
umask 077
die() { echo "$*" >&2; exit 2; }
package_only=0
if [[ "${1:-}" == --package-only ]]; then package_only=1; shift; fi
if [[ $# != 2 ]]; then
  die "usage: $0 [--package-only] <verified offline Go proxy directory> <new output directory outside checkout>"
fi
: "${ANDROID_HOME:?Set ANDROID_HOME to the verified Android SDK37}"
: "${ANDROID_NDK_HOME:=$ANDROID_HOME/ndk/30.0.16248370}"
: "${JAVA_HOME:?Set JAVA_HOME to a verified JDK 21}"
[[ $(uname -s)/$(uname -m) == Linux/x86_64 ]] || die "A verified Linux x86_64 toolchain is required"
here=$(cd -- "$(dirname -- "$0")" && pwd)
root=$(cd -- "$here/../.." && pwd)
proxy=$(realpath -e -- "$1")
out=$(realpath -m -- "$2")
[[ -d "$proxy" && ! -e "$out" && ! -L "$out" ]] || die "Use an existing Go proxy and an absent output"
case "$out" in "$root"|"$root"/*) die "Use isolated output outside the checkout";; esac
[[ -d $(dirname -- "$out") ]] || die "The output parent must exist"
ANDROID_HOME=$(realpath -e -- "$ANDROID_HOME")
ANDROID_NDK_HOME=$(realpath -e -- "$ANDROID_NDK_HOME")
JAVA_HOME=$(realpath -e -- "$JAVA_HOME")
export ANDROID_HOME ANDROID_NDK_HOME JAVA_HOME

# Override builder/user settings that could silently select another module graph.
unset GOROOT GOOS GOARCH GOAMD64 GOEXPERIMENT GODEBUG CGO_ENABLED CC CXX CGO_CFLAGS CGO_LDFLAGS CLASSPATH
export GOTOOLCHAIN=local GOENV=off GOWORK=off GOFLAGS='-buildvcs=false -mod=readonly' GOSUMDB=off
export GOPRIVATE= GONOPROXY= GONOSUMDB= GOINSECURE= GOVCS='*:off'
go_bin=$(command -v go)
export PATH="$(dirname -- "$go_bin"):$JAVA_HOME/bin:/usr/bin:/bin"
[[ "$(go version)" == "go version go1.27.5 linux/amd64" ]] || die "Go 1.27.5 is required"
"$JAVA_HOME/bin/javac" -version 2>&1 | grep -Eq '^javac 21([.]|$)' || die "JDK 21 is required"
grep -Eq '^Pkg.Revision[[:space:]]*=[[:space:]]*30\.0\.16248370$' "$ANDROID_NDK_HOME/source.properties"
printf '%s  %s\n' bf1b4387cc7ca94fc6ef684f040d9d16fbf16248e181819f020736ea2053f177 \
  "$ANDROID_HOME/platforms/android-37.0/android.jar" | sha256sum -c --status || die "Unexpected official SDK37 platform"

# The build uses only reviewed checked-in source bytes, not a recursive ZIP of a
# worktree. A source update requires an intentional snapshot/receipt revision.
source="$root/native-bridge"
(cd "$source" && sha256sum -c --status "$here/native-source.sha256") || die "Native source snapshot differs from its lock"
stage=$(mktemp -d "$(dirname -- "$out")/.fingmi593-bind.XXXXXXXX")
cleanup() {
  # Go extracts modules read-only. Restore write access only on owned cache
  # directories (never follow links or change the caller's file-proxy tree).
  if [[ -d "$stage/modcache" ]]; then
    find -P "$stage/modcache" -type d -exec chmod u+w -- {} +
  fi
  rm -rf -- "$stage"
}
trap cleanup EXIT
mkdir -p "$stage"/{bin,home,tmp,cache,modcache,gopath,packer,source,binder,result}
export HOME="$stage/home" GOTMPDIR="$stage/tmp" TMPDIR="$stage/tmp"
export GOPATH="$stage/gopath" GOMODCACHE="$stage/modcache" GOCACHE="$stage/cache"
# Paths are correctly escaped as file URLs; no direct, network or untrusted cache fallback.
as_file_url() { python3 -I -c 'from pathlib import Path; import sys; print(Path(sys.argv[1]).resolve().as_uri())' "$1"; }
third_party=$(as_file_url "$proxy")
export GOPROXY="$third_party"

while read -r hash rel; do
  [[ "$rel" == ./* && "$rel" != *..* && -f "$source/$rel" && ! -L "$source/$rel" ]] || die "Invalid pinned source path"
  install -D -m 0644 -- "$source/$rel" "$stage/source/$rel"
done <"$here/native-source.sha256"
(cd "$stage/source" && sha256sum -c --status "$here/native-source.sha256") || die "Native source copy verification failed"

module=github.com/rileyaaa/fingmi593/native-bridge
version=v0.0.0-20261210060408-7a27ae70f699
cat >"$stage/project.sum" <<'SUM'
github.com/rileyaaa/fingmi593/native-bridge v0.0.0-20261210060408-7a27ae70f699 h1:8fSnxyxWTi5Q3TA9hLn+76MN1VgSc95pvmHsFP5mIRA=
github.com/rileyaaa/fingmi593/native-bridge v0.0.0-20261210060408-7a27ae70f699/go.mod h1:I/cCkVE0kvVEsfd0lKAece14k3d1QAY+Pmpu7mq7mzM=
SUM
cat >"$stage/packer/go.mod" <<'MOD'
module example.invalid/fingmi593-modulezip

go 1.27.5

require golang.org/x/mod v0.42.0
MOD
grep '^golang.org/x/mod v0.42.0[ /]' "$stage/source/go.sum" >"$stage/packer/go.sum"
cp -- "$here/modulezip.go" "$stage/packer/main.go"
(
  cd "$stage/packer"
  go run . "$stage/source" "$stage/own-proxy"
) >"$stage/actual.sum"
cmp "$stage/project.sum" "$stage/actual.sum" || die "Native module does not match its locked Go checksums"

export GOPROXY="$(as_file_url "$stage/own-proxy"),$third_party"
cd "$stage/binder"
cp -- "$here/binder.mod" go.mod
# The binder locks the same graph as the TV library. Do not invoke tidy or
# accept a toolchain's replacement of go.mod or go.sum at build time.
cat "$stage/source/go.sum" "$stage/project.sum" >go.sum
cp go.sum "$stage/binder.sum"
go mod download "$module@$version"
cat > targets.go <<'GO'
package blend

import (
	_ "github.com/rileyaaa/fingmi593/native-bridge/bridge"
	_ "golang.org/x/mobile/bind"
)
GO
go build -trimpath -o "$stage/bin/" golang.org/x/mobile/cmd/gobind golang.org/x/mobile/cmd/gomobile
export PATH="$stage/bin:$PATH"
if (( ! package_only )); then
  go test -count=1 "$module/bridge"
fi
# Pinned gomobile ignores a failed graph query and leaves an empty go.mod.
# Fail at the original lookup instead, with the actual absent module name.
for target in arm arm64; do
  GOOS=android GOARCH="$target" go list -m -json all >/dev/null
done
gomobile bind -target=android/arm,android/arm64 -androidapi 24 -javapkg=com.fingmi593 \
  -trimpath '-ldflags=-checklinkname=0 -s -w -buildid= -extldflags=-Wl,-z,max-page-size=16384,--pack-dyn-relocs=android' \
  -o "$stage/result/bridge.aar" "$module/bridge"
export GOPROXY=off
go mod verify
cmp go.mod "$here/binder.mod"
cmp go.sum "$stage/binder.sum"
(
  cd "$stage/result"
  printf '%s\n' \
    '5fb718ac5965513d7c275f4d1cb8be03f7ad2483fda8b6ad46d9ac1d88d116f6  bridge.aar' \
    'c201992d81a55c1293bc6f644799ce2caf675a247ae4ff57ded19543acbce2ae  bridge-sources.jar' > SHA256SUMS
  sha256sum bridge.aar bridge-sources.jar
  sha256sum -c SHA256SUMS
)
mv -T --no-clobber -- "$stage/result" "$out"
[[ ! -e "$stage/result" ]] || die "Output arrived during this build; it was not replaced"
