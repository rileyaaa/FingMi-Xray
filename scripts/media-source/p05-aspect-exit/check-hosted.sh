#!/bin/bash
# Exit-only tests, fake transport; never invoke Android or a real signer from preflight.
set -euo pipefail
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
root=$(dirname -- "$here")
python3 -I -B "$here/test-shape.py"
python3 -I -B "$here/test-builder-entry.py"
python3 -I -B "$here/test-exit-witness.py"
python3 -I -B "$here/test-tail-adapter.py"
python3 -I -B "$here/test-stock-hooks.py" "$root"
python3 -I -B "$here/test-settings-route.py"
python3 -I -B "$here/test-hosted-exit.py"
