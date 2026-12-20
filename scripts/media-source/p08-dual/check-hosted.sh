#!/bin/bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
python3 -I -B -u test-dual-device-wire.py
python3 -I -B -u test-dual-case.py
python3 -I -B -u test-hosted.py
python3 -I -B -u check-publication-contrast.py
python3 -I -B -u test-display-preflight.py
