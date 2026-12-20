#!/usr/bin/env bash
set -euo pipefail
umask 077
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
fixture=$(mktemp -d)
trap 'rm -rf -- "$fixture"' EXIT
python3 -I -B - "$here" "$fixture" <<'PY'
from pathlib import Path
from runpy import run_path
import sys
here,ref=map(Path,sys.argv[1:])
source=here.parent
project=run_path(str(here/"project.py"))
hosted=run_path(str(here/"hosted.py"))
(ref/"helper").mkdir()
for name in project["HELPER_TREE"]:
    (ref/"helper"/name).write_bytes((source/"media-proof-helper"/name).read_bytes())
for path in ("tv-ci-format-pair.py","tv-ci-format-pin.py","tv-ci-format-start.py","tv-ci-vod.py",
             "tv-ci-vod-codec.py","tv-ci-media-helper.py","fixtures/ordinary-av1-neutral-control.json",
             "v06-profile/session-release.py"):
    p=Path(path)
    (ref/p.name).write_bytes((source/p).read_bytes())
(ref/"P05-alternate.mp4").write_bytes(hosted["base_clip"](source))
PY
python3 -I -B -u "$here/test-observe.py" "$fixture"
python3 -I -B -u "$here/test-hosted.py"

python3 -I -B -u "$here/test-render-route.py"
