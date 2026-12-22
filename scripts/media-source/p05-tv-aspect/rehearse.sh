#!/bin/bash
# Independent check for a normal TV aspect-mode QA candidate only.
set -euo pipefail
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")"; pwd -P)
src=$(realpath -- "$1")
reference=$(realpath -- "$2")
staging=$(mktemp -d "$here/verify-XXXXXXXX")
trap 'rm -rf -- "$staging"' EXIT
python3 -I -B "$here/check.py"
python3 -B "$here/check-java.py"
python3 -B "$here/make-scale-fixture.py" validate "$here/atlas-scale-long.mkv"
python3 -I -B "$here/test-travel.py"
python3 -I -B "$here/test-wire.py"
python3 -I -B "$here/test-stock-trial.py"
python3 -I -B "$here/project-scale.py" "$src" "$staging/whole"
cmp "$src/AndroidManifest.xml" "$staging/whole/AndroidManifest.xml"
java -m jdk.compiler/com.sun.tools.javac.Main -source 17 -target 17 -Xlint:-options \
    -classpath "$reference" -d "$staging/classes" "$staging/whole"/*.java \
    "$here/ScaleDpadHost.java" "$here/ScaleActorHost.java" "$here/ScaleWholeHost.java" "$here/ScaleColdHost.java"
for t in ScaleDpadHost ScaleActorHost ScaleWholeHost ScaleColdHost; do
    java -cp "$staging/classes:$reference" "org.fingmi593.wholeproof.$t"
done
find "$staging/classes" -name '*.class' | wc -l | sed 's/^/P05_RATIO_PUBLIC_API_REFERENCE_CLASSES /'
cp -R -- "$src" "$staging/changed-base"
python3 - "$staging/changed-base/WholeProof.java" <<'PIN'
from pathlib import Path
import sys
f=Path(sys.argv[1]); raw=f.read_bytes()
assert raw.startswith(b"package")
f.write_bytes(b"P"+raw[1:])  # Same size, wrong stock blob; cannot be mistaken for the length guard.
PIN
if python3 -I -B "$here/project-scale.py" "$staging/changed-base" "$staging/refused" >"$staging/error" 2>&1 ||
    test -e "$staging/refused"; then
    echo 'P05_ASPECT_CHANGED_BASE_MISTAKENLY_ADMITTED' >&2
    exit 1
fi
grep -Fq P05_PROJECTION_PIN "$staging/error"
printf '%s\n' "P05_ASPECT_CHANGED_BASE_REFUSED" "P05_NO_SIGNING_NO_DEVICE_NO_REMOTE"
