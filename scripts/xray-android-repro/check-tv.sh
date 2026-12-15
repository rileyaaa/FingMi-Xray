#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Signed public Go intake, then the existing file-only reproducibility replay.
set -euo pipefail
umask 077
export LC_ALL=C TZ=UTC
cd -- "$(dirname -- "$0")/../.."
here="$PWD/scripts/xray-android-repro"
case "$*" in
    --source-only|--runner|--go-handoff|--stage-package) ;;
    *) echo "usage: $0 --source-only|--runner|--go-handoff|--stage-package" >&2; exit 2 ;;
esac
(cd native-bridge && sha256sum -c "$here/native-source.sha256")
python3 -I - <<'PY'
from pathlib import Path
import re

def requires(path):
    text = Path(path).read_text()
    if not re.search(r"^go 1\.27\.5$", text, re.M) or re.search(r"^(replace|exclude|toolchain)\b", text, re.M):
        raise SystemExit(f"{path}: expected only the pinned Go graph")
    return set(re.findall(r"^\s+(\S+) (v\S+)", text, re.M))

modules = requires("native-bridge/go.mod")
project = ("github.com/rileyaaa/fingmi593/native-bridge", "v0.0.0-20261210060408-7a27ae70f699")
binder = requires("scripts/xray-android-repro/binder.mod")
# kr/text is pinned by the source graph only, not required by the binder.
if not modules or (modules - {("github.com/kr/text", "v0.2.0")}) | {project} != binder:
    raise SystemExit("bridge and binder module graphs differ")
pins = {(name, version) for name, version, digest in
        (row.split() for row in Path("native-bridge/go.sum").read_text().splitlines())
        if re.fullmatch(r"h1:[A-Za-z0-9+/]{43}=", digest)}
for name, version in sorted(modules):
    if {(name, version), (name, version + "/go.mod")} - pins:
        raise SystemExit(f"missing content or go.mod checksum for {name} {version}")
print(f"BRIDGE_SOURCE_LOCK {len(modules)} public modules pinned; project built separately")
PY
if [[ $1 == --source-only ]]; then exit 0; fi

: "${JAVA_HOME:?JDK 21 required}"
: "${RUNNER_TEMP:?Isolated runner scratch required}"
if [[ $1 == --runner || $1 == --stage-package ]]; then
    : "${ANDROID_HOME:?Preinstalled Android SDK required}"
    export ANDROID_NDK_HOME="$ANDROID_HOME/ndk/30.0.16248370"
    sdk="$ANDROID_HOME/platforms/android-37.0/android.jar"
    tools="$ANDROID_HOME/build-tools/37.0.0"
    [[ -x "$tools/d8" && -x "$tools/dexdump" && -d "$ANDROID_NDK_HOME/toolchains" && -f "$sdk" ]] ||
        { echo 'BLOCKED_BRIDGE: preinstalled SDK37.0, build tools 37.0.0 or NDK r30 missing' >&2; exit 2; }
fi
work=$(mktemp -d "$RUNNER_TEMP/fingmi593-bridge.XXXXXXXX")
cleanup() {
    if [[ -d "$work/modcache" ]]; then
        find -P "$work/modcache" -type d -exec chmod u+w -- {} +
    fi
    rm -rf -- "$work"
}
trap cleanup EXIT
mkdir "$work/intake" "$work/dex"
# Prepare the Java evidence before any tooling fetch. Only synthetic data is exported.
if [[ $1 == --go-handoff ]]; then
    launcher="$PWD/scripts/mpv-surface-probe/progressive-host-no-inet.py"
    isolated=(python3 -I "$launcher")
    policy=tv-extension/src/main/java/com/fingmi593/policy
    editor=scripts/settings-trust-save-check
    mkdir "$work/module"
    while read -r _ source; do
        cp --parents -- "$source" "$work/module/"
    done < <(sed 's|  \./|  native-bridge/|' "$here/native-source.sha256")
    staged="$work/module/native-bridge"
    (cd "$staged" && sha256sum -c --status "$here/native-source.sha256")
    cp "$here/clipboard_test.go" "$staged/bridge/"
    python3 -I "$editor/extract-methods.py" . "$work/EditorProjection.java" --host-owner
    "${isolated[@]}" "$JAVA_HOME/bin/java" -m jdk.compiler/com.sun.tools.javac.Main \
        -source 17 -target 17 -encoding UTF-8 -Xlint:all,-classfile,-options -Werror -proc:none \
        -d "$work/classes" "$policy/"{SettingsEpoch,ChannelRules,BuiltInStations,DraftInput}.java \
        "$work/EditorProjection.java" "$editor/host/EditorOwnerContract.java"
    "${isolated[@]}" "$JAVA_HOME/bin/java" -Dfile.encoding=UTF-8 -cp "$work/classes" \
        com.fingmi593.tv.EditorOwnerContract --synthetic-handoff "$staged/bridge/testdata/clipboard.tsv"
fi
# The only networked Go commands run outside the checkout with a copy of
# go.mod/go.sum. Never request the local project as a remote module.
cp native-bridge/go.{mod,sum} "$work/intake/"
export GOENV=off GOWORK=off GOFLAGS='' GOMODCACHE="$work/modcache" GOCACHE="$work/gocache"
export GOPROXY=https://proxy.golang.org GOSUMDB=sum.golang.org GOVCS='*:off'
export GOPRIVATE= GONOPROXY= GONOSUMDB= GOINSECURE=
unset GOROOT
goroot=$(cd "$work/intake" && GOTOOLCHAIN=go1.27.5 go env GOROOT)
export PATH="$goroot/bin:$JAVA_HOME/bin:$PATH" GOTOOLCHAIN=local
[[ "$(go version)" == "go version go1.27.5 linux/amd64" ]] || { echo 'Go 1.27.5 required' >&2; exit 2; }
go version
(
    cd "$work/intake"
    # A no-argument download only populates the immediate graph. gomobile
    # additionally lists the full Go graph and tidies its generated modules,
    # which need .info metadata and the checksummed test dependencies.
    mapfile -t pinned < <(awk '$2 !~ /\/go\.mod$/ {print $1 "@" $2}' go.sum)
    go mod download "${pinned[@]}"
    # verify walks historical go.mod edges as well as the selected archives.
    go list -mod=readonly -m -json all > "$work/modules.json"
    GOPROXY=off go mod verify
    echo "BRIDGE_INTAKE ${#pinned[@]} checksummed archives"
)
cmp native-bridge/go.mod "$work/intake/go.mod"
cmp native-bridge/go.sum "$work/intake/go.sum"

# Stop here for the Go-only check. The original table and native sources stay locked;
# the extra test and the Java-generated sidecar exist only in the staged module.
if [[ $1 == --go-handoff ]]; then
    export GOPROXY=off
    cd "$staged"
    "${isolated[@]}" "$goroot/bin/go" test -mod=readonly -buildvcs=false -count=1 -timeout=3m \
        -v -run '^(TestShares|TestTVClipboard)$' ./bridge
    sha256sum -c --status "$here/native-source.sha256"
    exit 0
fi

# The generated Android modules directly require every selected module.
# go list -m all only gets .info for some graph leaves (e.g. cel.dev/expr).
# Populate their .mod files using a disposable, signed full-graph download.
# Never feed its extended go.sum back to the project or offline binder.
mkdir "$work/graph"
cp native-bridge/go.{mod,sum} "$work/graph/"
(
    cd "$work/graph"
    go mod download all
    go list -m -f '{{if .Version}}{{.Path}} {{.Version}}{{end}}' all | sed '/^$/d' > "$work/public-requires"
    export GOPROXY=off
    go mod verify
    go list -mod=readonly -m -f '{{if .Version}}{{.GoMod}}{{end}}' all > paths
    count=0
    while IFS= read -r path; do
        [[ -n "$path" ]] || continue
        [[ -s "$path" ]] || { echo 'Missing selected Go module descriptor' >&2; exit 2; }
        count=$((count + 1))
    done < paths
    ((count > 0))
    echo "BRIDGE_GRAPH $count selected public descriptors"
)
cmp native-bridge/go.mod "$work/graph/go.mod"

# An indirect version that is pruned in the application can be required by
# the generated gobind go.mod. Mirror gomobile's parseModuleVersions for the
# PUBLIC graph: every selected version becomes a direct requirement. This
# pulls older, unselected go.mod files through the authenticated public
# proxy without ever sending the project's private module name. No tidy or
# extra sums are applied to the checked-in graph or to the offline binder.
mkdir "$work/projection"
(
    cd "$work/projection"
    {
        printf 'module gobind\n\ngo 1.27.5\n\nrequire (\n'
        cat "$work/public-requires"
        printf ')\n'
    } > go.mod
    cp "$work/graph/go.sum" .
    go list -mod=mod -m -json all > "$work/projected.json"
    go mod download all
    go mod graph > "$work/projected-edges"
    export GOPROXY=off
    go mod verify
    go mod graph > "$work/verified-edges"
    cmp "$work/projected-edges" "$work/verified-edges"
    go list -mod=readonly -m -f '{{if .Version}}{{.Path}} {{.Version}}{{end}}' all |
        sed '/^$/d' | sort > selected
    # MVS on this throwaway graph may advance previously pruned descriptors
    # (e.g. go-spew). They are not requirements of the source. Compare all
    # locked application requirements, not the temporary graph's leaves.
    awk '$2 ~ /^v/ {print $1, $2}' "$work/intake/go.mod" | sort -u > pinned
    test "$(wc -l < pinned)" = 56
    comm -23 pinned selected > displaced
    if [[ -s displaced ]]; then cat displaced >&2; exit 2; fi
    # Sentinel edge pruned by the application but required by gobind.
    grep -Fxq 'github.com/go-logr/stdr@v1.2.2 github.com/go-logr/logr@v1.2.2' "$work/verified-edges"
    echo "BRIDGE_GRAPH_DIRECT $(wc -l < selected) versions, $(wc -l < "$work/verified-edges") offline edges; all 56 project pins unchanged"
)

if [[ $1 == --stage-package ]]; then
    # Compile the pinned, unchanged application dependency only. This mode is
    # never a substitute for the Go/Java diagnostic or evidence from it.
    bash "$here/replay.sh" --package-only "$GOMODCACHE/cache/download" "$work/rebuilt"
else
    bash "$here/replay.sh" "$GOMODCACHE/cache/download" "$work/rebuilt"
    echo 'NATIVE_CHECK 44/44 synthetic imports plus rejection cases (host Go); exact AAR + source receipt'
fi
aar="$work/rebuilt/bridge.aar"
unzip -p "$aar" classes.jar > "$work/bridge.jar"
for abi in armeabi-v7a arm64-v8a; do
    if [[ $abi == arm64-v8a ]]; then arch=AArch64; else arch=ARM; fi
    so="$work/$abi.so"
    unzip -p "$aar" "jni/$abi/libgojni.so" > "$so"
    readelf -h "$so" | grep -E "Machine:[[:space:]]+$arch[[:space:]]*$"
    readelf -lW "$so" | awk '$1=="LOAD" {count++;if($NF!="0x4000")bad=1} END {exit bad||!count}'
    sha256sum "$so"
    echo "BRIDGE_LINK $abi API24 16KiB; not an installed runtime"
done
if [[ $1 == --stage-package ]]; then
    mkdir -m 700 "$RUNNER_TEMP/fingmi593-owned"
    install -m 600 "$aar" "$RUNNER_TEMP/fingmi593-owned/bridge.aar"
    echo 'APP_BUILD_INPUT bridge.aar exact pinned archive; no runtime checks executed'
    exit 0
fi
tv=app/src/leanback/java/com/fingmi593/tv
"$JAVA_HOME/bin/javac" --release 21 -encoding UTF-8 -proc:none \
    -cp "$sdk:$work/bridge.jar" -d "$work/classes" \
    tv-extension/src/main/java/com/fingmi593/policy/*.java \
    "$tv"/{TvXraySettings,TvXrayStore,TvXrayService}.java
"$JAVA_HOME/bin/jar" --create --file "$work/editor.jar" -C "$work/classes" .
"$tools/d8" --release --min-api 24 --lib "$sdk" --classpath "$work/bridge.jar" \
    --output "$work/dex" "$work/editor.jar"
"$tools/dexdump" "$work/dex/classes.dex" > "$work/classes.txt"
for owned in tv/TvXraySettings tv/TvXrayStore tv/TvXrayService policy/DraftInput policy/ChannelRules; do
    grep -Fq "Lcom/fingmi593/$owned;" "$work/classes.txt"
done
sha256sum "$work/dex/classes.dex"
echo 'EDITOR_DEX API37.0/min24 settings, storage, service and policy; no APK or device'

# Same-run handoff only, after the exact bridge and both ABI receipts.
if [[ ${FINGMI_STAGE_BRIDGE:-} == 1 ]]; then
    mkdir -m 700 "$RUNNER_TEMP/fingmi593-owned"
    install -m 600 "$aar" "$RUNNER_TEMP/fingmi593-owned/bridge.aar"
fi
