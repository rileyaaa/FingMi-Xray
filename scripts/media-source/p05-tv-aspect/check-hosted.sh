#!/bin/bash
# Normal fixture and finite receipt checks only; no ADB, APK, signing or external requests.
set -euo pipefail
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
base=$(dirname -- "$here")
python3 -I -B "$here/check.py"
python3 -B "$here/check-java.py"
python3 -B "$here/make-scale-fixture.py" validate "$here/atlas-scale-long.mkv"
python3 -I -B "$here/test-travel.py"
python3 -I -B "$here/test-wire.py"
python3 -I -B "$base/p05-aspect-cold/test-compact-aspect.py"
python3 -I -B "$base/p05-aspect-cold/test-release-handoff.py"
python3 -I -B "$here/test-stock-trial.py"
python3 -I -B "$here/test-lane.py"
python3 -I -B "$here/test-receipt.py"
python3 -I -B "$here/test-display-scope.py" "$base/p08-dual"
python3 -I -B "$here/test-builder.py" "$base"
python3 -I -B "$here/test-hosted-aspect.py" "$base" "$base/tv-ci-receipt.py"
