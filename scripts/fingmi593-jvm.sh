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
source scripts/fingmi593-owned-inputs.sh
mapfile -t tests < <(find tv-extension/src/test -type f -name '*.java' | LC_ALL=C sort)
"$JAVA_HOME/bin/javac" --release 17 -proc:none -encoding UTF-8 \
    -cp "$sdk:$deps" -d "$temp/java" "${sources[@]}" "${tests[@]}"
"$JAVA_HOME/bin/java" -cp "$temp/java:$deps" com.fingmi593.policy.PolicyContract
"$JAVA_HOME/bin/java" -cp "$temp/java:$deps" com.fingmi593.tv.ScopedHttpRequestsContract
"$JAVA_HOME/bin/java" -cp "$temp/java:$deps" com.fingmi593.tv.ProtectedStrmContract
"$JAVA_HOME/bin/java" -cp "$temp/java:$deps" com.fongmi.android.tv.playback.live.LiveSourceAdmissionContract
"$JAVA_HOME/bin/java" -cp "$temp/java:$deps" com.fingmi593.tv.ProtectedStrmLoaderContract
python3 -I scripts/fingmi593-draft-fixtures.py | "$JAVA_HOME/bin/java" -cp "$temp/java:$deps" com.fingmi593.policy.DraftFixtureContract
"$JAVA_HOME/bin/java" scripts/Fingmi593StrmWiring.java
