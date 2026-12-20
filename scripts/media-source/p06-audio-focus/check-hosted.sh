#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
for test in test-snapshot.py test-focus-evidence.py test-pulse-drive.py test-legacy-cadence.py test-hosted.py test-receipt-scope.py; do
  python3 -I -B "$root/$test"
done
