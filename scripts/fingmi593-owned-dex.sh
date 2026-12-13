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
source scripts/fingmi593-owned-inputs.sh
tools="$ANDROID_HOME/build-tools/37.0.0"
mkdir "$temp/dex"
"$JAVA_HOME/bin/javac" --release 21 -proc:none -encoding UTF-8 \
  -cp "$sdk:$deps" -d "$temp/classes" "${sources[@]}"
"$JAVA_HOME/bin/jar" --create --file "$temp/owned-java.jar" -C "$temp/classes" .
classpath=()
for lib in "${libs[@]}"; do classpath+=(--classpath "$lib"); done
"$tools/d8" --release --min-api 24 --lib "$sdk" "${classpath[@]}" \
  --output "$temp/dex" "$temp/owned-java.jar"
"$tools/dexdump" "$temp/dex/classes.dex" > "$temp/dex-classes.txt"
python3 -I -B - "$temp/dex/classes.dex" "$temp/dex-classes.txt" "${sources[@]}" <<'PY'
import hashlib
from pathlib import Path
import re
import sys

dex = Path(sys.argv[1]).read_bytes()
symbols = Path(sys.argv[2]).read_text()
classes = set(re.findall(r"Class descriptor\s*:\s*'L([^']+);'", symbols))
expected = {str(Path(p).with_suffix("")).split("/java/", 1)[1] for p in sys.argv[3:]}
missing = expected - classes
if missing or not classes or not dex.startswith(b"dex\n") or any(name.endswith("Contract") for name in classes):
    raise SystemExit(f"Incomplete or contaminated TV DEX: missing {sorted(missing)}")
print("PASS_593_ISOLATED_DEX_MIN24 SDK37, NOT_APK; definitions", len(expected),
      "bytes", len(dex), "sha256", hashlib.sha256(dex).hexdigest())
PY
