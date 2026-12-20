#!/bin/bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
for script in test-seek-preview-ledger.py test-focused-preview-case.py test-stock-timebar-driver.py test-hosted-timebar.py; do
    python3 -I -B -u "$script"
done
