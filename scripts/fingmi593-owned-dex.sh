#!/usr/bin/env bash
# Builds an in-process owned-class DEX only; this is neither a Gradle nor an APK build.
set -euo pipefail
cd -- "$(dirname -- "$0")/.."
: "${JAVA_HOME:?JDK 21 is required}"
: "${ANDROID_HOME:?Path containing official API 37.0 SDK and Build Tools 37.0.0 is required}"
: "${FINGMI_AAR:?Path to a generated 593 Xray AAR is required}"
: "${FINGMI_TEST_DEPS:?Directory of the pinned Maven JVM dependencies is required}"

temp="$(mktemp -d)"
trap 'rm -rf -- "$temp"' EXIT
sdk="$ANDROID_HOME/platforms/android-37.0/android.jar"
tools="$ANDROID_HOME/build-tools/37.0.0"
unzip -p "$FINGMI_AAR" classes.jar > "$temp/native-classes.jar"
okhttp="$FINGMI_TEST_DEPS/okhttp-jvm-5.5.1.jar"
stdlib="$FINGMI_TEST_DEPS/kotlin-stdlib-2.1.21.jar"
okio="$FINGMI_TEST_DEPS/okio-jvm-3.18.1.jar"
tv=app/src/leanback/java/com/fingmi593/tv
mapfile -t sources < <(find tv-extension/src/main -type f -name '*.java' | LC_ALL=C sort)
mkdir "$temp/dex"
"$JAVA_HOME/bin/javac" --release 21 -encoding UTF-8 \
  -cp "$sdk:$temp/native-classes.jar:$okhttp:$stdlib:$okio" -d "$temp/classes" \
  "${sources[@]}" "$tv"/{TvXraySettings,TvXrayStore,TvXrayService,TvPlaybackPipe,ScopedHttpRequests,TvNetworkRecovery,ProtectedStrmReader,ProtectedStrmLoader}.java \
  app/src/main/java/com/fongmi/android/tv/playback/live/LiveSourceAdmission.java
"$JAVA_HOME/bin/jar" --create --file "$temp/owned-java.jar" -C "$temp/classes" .
"$tools/d8" --release --min-api 24 --lib "$sdk" \
  --classpath "$temp/native-classes.jar" --classpath "$okhttp" --classpath "$stdlib" --classpath "$okio" \
  --output "$temp/dex" "$temp/owned-java.jar"
"$tools/dexdump" "$temp/dex/classes.dex" > "$temp/dex-classes.txt"
python3 -B - "$temp/dex/classes.dex" "$temp/dex-classes.txt" <<'PY'
import hashlib
from pathlib import Path
import sys

dex = Path(sys.argv[1]).read_bytes()
symbols = Path(sys.argv[2]).read_text()
expected = ("tv/TvNetworkRecovery", "tv/TvXraySettings", "tv/TvXrayStore", "tv/TvXrayService", "tv/TvPlaybackPipe", "tv/ProtectedStrmReader", "tv/ProtectedStrmLoader",
            "policy/ScreenWake", "policy/NetworkObservation", "policy/DraftInput", "policy/SettingWrites")
for suffix in expected:
    assert f"Lcom/fingmi593/{suffix};" in symbols, suffix
assert "Lcom/fongmi/android/tv/playback/live/LiveSourceAdmission;" in symbols
assert dex[:4] == b"dex\n" and "com/fingmi593/policy/PolicyContract;" not in symbols
print("PASS_593_ISOLATED_DEX_MIN24 SDK37, NOT_APK; bytes", len(dex), "sha256", hashlib.sha256(dex).hexdigest())
PY
