#!/usr/bin/env bash
set -euo pipefail
root=scripts/media-source
lane="$root/l06-guide-same-station"
python3 -I -B -u "$lane/test-same-channel-proof.py"
python3 -I -B -u "$lane/test-owned-navigation.py" "$root/tv-ci-media-proof.py"
python3 -I -B -u "$lane/test-owned-release.py" "$root/v06-profile/session-release.py"
python3 -I -B -u "$lane/test-owned-range.py"
python3 -I -B -u "$lane/test-normal-entry.py" "$root/tv-ci-live-import.py"
python3 -I -B -u "$lane/test-stock-import-pid.py"
python3 -I -B -u "$lane/test-same-channel-journey.py"
python3 -I -B -u "$lane/test-loopback-ledger.py"
python3 -I -B -u "$lane/test-batch-and-route.py"
