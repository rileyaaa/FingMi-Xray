#!/usr/bin/env bash
# Local owned-module compilation, not a replacement for Android app/TV acceptance.
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
: "${JAVA_HOME:?JDK 21 is required}"
: "${ANDROID_HOME:?Path containing official API 37.0 SDK is required}"
: "${FINGMI_AAR:?Path to a generated 593 Xray AAR is required}"
: "${FINGMI_TEST_DEPS:?Directory of the pinned Maven JVM test dependencies is required}"

temp="$(mktemp -d)"
trap 'rm -rf -- "$temp"' EXIT
unzip -p "$FINGMI_AAR" classes.jar > "$temp/classes.jar"
[ -f "$ANDROID_HOME/platforms/android-37.0/android.jar" ]
deps="$FINGMI_TEST_DEPS/okhttp-jvm-5.5.1.jar:$FINGMI_TEST_DEPS/kotlin-stdlib-2.1.21.jar:$FINGMI_TEST_DEPS/okio-jvm-3.18.1.jar"
mapfile -t sources < <(find tv-extension/src -type f -name '*.java' | LC_ALL=C sort)
tv=app/src/leanback/java/com/fingmi593/tv
"$JAVA_HOME/bin/javac" --release 17 -encoding UTF-8 \
    -cp "$ANDROID_HOME/platforms/android-37.0/android.jar:$temp/classes.jar:$deps" -d "$temp/java" \
    "${sources[@]}" "$tv/TvXraySettings.java" "$tv/TvXrayStore.java" "$tv/TvXrayService.java" \
    "$tv/TvPlaybackPipe.java" "$tv/ScopedHttpRequests.java" "$tv/TvNetworkRecovery.java" "$tv/ProtectedStrmReader.java" "$tv/ProtectedStrmLoader.java" \
    app/src/main/java/com/fongmi/android/tv/playback/live/LiveSourceAdmission.java
"$JAVA_HOME/bin/java" -cp "$temp/java:$deps" com.fingmi593.policy.PolicyContract
"$JAVA_HOME/bin/java" -cp "$temp/java:$deps" com.fingmi593.tv.ScopedHttpRequestsContract
"$JAVA_HOME/bin/java" -cp "$temp/java:$deps" com.fingmi593.tv.ProtectedStrmContract
"$JAVA_HOME/bin/java" -cp "$temp/java:$deps" com.fongmi.android.tv.playback.live.LiveSourceAdmissionContract
"$JAVA_HOME/bin/java" -cp "$temp/java:$deps" com.fingmi593.tv.ProtectedStrmLoaderContract
python3 -B - <<'PY' | "$JAVA_HOME/bin/java" -cp "$temp/java:$deps" com.fingmi593.policy.DraftFixtureContract
import base64
import json
from pathlib import Path

with Path("native-bridge/bridge/testdata/shares.json").open(encoding="utf-8") as fixture:
    cases=json.load(fixture)
seen=set()
for index, case in enumerate(cases, 1):
    if case["id"] in seen:
        raise ValueError("duplicate synthetic fixture")
    seen.add(case["id"])
    print(f"case-{index}", base64.b64encode(case["link"].encode("utf-8")).decode("ascii"), sep="\t")
PY
"$JAVA_HOME/bin/java" scripts/Fingmi593StrmWiring.java
