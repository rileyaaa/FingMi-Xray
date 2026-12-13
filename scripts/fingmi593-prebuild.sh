#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Opt-in Gradle pre-build only. Never assemble, sign, upload or release.
set -euo pipefail
umask 077
cd -- "$(dirname -- "$0")/.."
pin=acd53f1edaf02f1a8ff99879f8a34b302661a057d9b063ae9e35b552f804d20a
grep -Fxq "distributionSha256Sum=$pin" gradle/wrapper/gradle-wrapper.properties
grep -Fxq 'toolchainVendor=JETBRAINS' gradle/gradle-daemon-jvm.properties
grep -Fxq 'toolchainVersion=21' gradle/gradle-daemon-jvm.properties
[[ ! -e local.properties && ! -L local.properties ]] || { echo 'Use a clean checkout' >&2; exit 2; }
case "$*" in
    --inputs-only) echo 'GRADLE_SOURCE_LOCK 9.7.1, daemon JBR21; no Gradle execution'; exit 0 ;;
    --runner|--components) ;;
    *) echo "usage: $0 --inputs-only|--runner|--components" >&2; exit 2 ;;
esac
: "${JAVA_HOME:?JDK 21 required}"
: "${RUNNER_TEMP:?Isolated runner scratch required}"
: "${ANDROID_HOME:?Preinstalled Android SDK required}"
work=$(mktemp -d "$RUNNER_TEMP/fingmi593-gradle.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
# Check the runner against the existing Stage 28 receipt. Only the nine
# public Google Maven files not supplied by this branch are fetched.
python3 -I - "$work/nine" <<'PY'
import runpy
import sys
from pathlib import Path
from urllib.request import urlopen

root = Path(sys.argv[1])
gate = runpy.run_path("scripts/fingmi593-official-agp.py")
pins = gate["read_lock"]((Path("scripts") / gate["LOCK_NAME"]).read_bytes())
present, need = gate["inspect"](Path("m2").absolute(), pins)
if len(present) != 6 or len(need) != 9:
    raise SystemExit("Unexpected Stage 28 input set")
for key in sorted(need):
    pin = pins[key]
    url = "https://dl.google.com/dl/android/maven2/" + str(pin.relative)
    with urlopen(url, timeout=40) as response:
        if response.status != 200 or response.geturl() != url:
            raise SystemExit(f"Unexpected origin for {pin.relative}")
        data = response.read(pin.size + 1)
    if len(data) != pin.size or gate["sha"](data) != pin.digest:
        raise SystemExit(f"Unexpected official bytes for {pin.relative}")
    path = root / pin.relative
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as out:
        out.write(data)
PY
python3 -I -B scripts/test-fingmi593-official-agp.py --real-nine "$work/nine"
cp -R -- m2/. "$work/nine/"
python3 -I scripts/fingmi593-official-agp.py "$work/nine" --stage "$work/canary"

zip="$work/gradle.zip"
curl --fail --silent --show-error --location --proto '=https' --proto-redir '=https' \
    --max-time 180 --output "$zip" \
    https://github.com/gradle/gradle-distributions/releases/download/v9.7.1/gradle-9.7.1-bin.zip
printf '%s  %s\n' "$pin" "$zip" | sha256sum -c -
# This first task set is intentionally offline and isolated. It expects
# rejection of unapproved AARs and is not an app compile.
bash scripts/test-fingmi593-media-gradle.sh "$zip" "$work/guard"
# The real build still uses the repository's own plugin resolution and
# JetBrains 21 daemon criteria. Do not substitute fixture dependencies.
export GRADLE_USER_HOME="$work/product-home"
cat > "$work/receipt.gradle" <<'GRADLE'
gradle.settingsEvaluated {
    def vendor = System.getProperty("java.vendor")
    def version = System.getProperty("java.version")
    println("PREBUILD_JVM ${vendor} ${version}")
    if (!vendor.contains("JetBrains") || JavaVersion.current() != JavaVersion.VERSION_21) {
        throw new GradleException("A genuine JetBrains 21 daemon is required")
    }
}
GRADLE
tasks=(:tv-extension:classes :nodejs:externalNativeBuildDebug)
if [[ $1 == --runner ]]; then
    tasks+=(:app:preLeanbackDebugBuild)
else
    tasks+=(:{catvod,chaquo,nodejs,quickjs,thunder}:compileDebugJavaWithJavac)
    echo 'COMPONENTS_ONLY: app media gate remains blocked; no app task, APK or player verification'
fi
echo "PREBUILD_593 ${tasks[*]}; no SDK download or assembly"
run_gradle() {
    "$work/guard/tool/gradle-9.7.1/bin/gradle" --no-daemon --console=plain \
        --no-build-cache --no-configuration-cache --max-workers=2 \
        -Pandroid.builder.sdkDownload=false --init-script "$work/receipt.gradle" --continue "$@" "${tasks[@]}"
}
# A previously resolved buildSrc POM returned a transient not-found on Central.
# Retry only that metadata miss, once, without switching repository or version.
log="$work/gradle.log"
run_logged_gradle() {
    local status
    run_gradle "$@" 2>&1 | tee "$log" && return 0
    status=$?
    # The independent fixture step otherwise asks the same Central host again immediately.
    if [[ ${GITHUB_ACTIONS:-} == true && -n ${GITHUB_ENV:-} ]] &&
       grep -Eq "Could not (GET|HEAD) 'https://repo[.]maven[.]apache[.]org/maven2/[^']+'[.] Received status code 429 " "$log"; then
        echo 'FINGMI_CENTRAL_LIMIT=1' >> "$GITHUB_ENV"
    fi
    return "$status"
}
run_logged_gradle || {
    status=$?
    if [[ $1 != --components ]] ||
       ! grep -Fq "Execution failed for task ':buildSrc:compileGroovy'" "$log" ||
       ! grep -Fq 'Could not find org.apache.commons:commons-compress:1.28.0.' "$log" ||
       ! grep -Fxq '       - https://repo.maven.apache.org/maven2/org/apache/commons/commons-compress/1.28.0/commons-compress-1.28.0.pom' "$log" ||
       grep -Eiq '401|403|429|forbidden|unauthorized|certificate|permission denied' "$log"; then
        exit "$status"
    fi
    echo 'COMPONENTS_RETRY buildSrc commons-compress 1.28.0 metadata; same Gradle inputs, once'
    sleep 5
    run_logged_gradle --refresh-dependencies
}
if [[ $1 == --runner ]]; then
    echo 'PREBUILD_593 returned without an approved media set; inspect the pre-build dependency' >&2
    exit 1
fi
echo 'COMPONENTS_ONLY compile passed; not an app build'
