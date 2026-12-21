#!/bin/bash
# Local synthetic source, normal controls with fakes, isolated packaging boundaries.
set -euo pipefail
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
root=$(dirname -- "$here")
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
python3 -I -B "$here/test-shape.py"
python3 -I -B "$here/test-builder-entry.py"
python3 -I -B "$here/test-wire.py"
python3 -I -B "$here/test-window-qualified.py"
python3 -I -B "$here/test-journey.py"
python3 -I -B "$here/make-bounded.py" "$work/synthetic.mkv"
foreign="$root/p05-tv-aspect/atlas-scale-long.mkv"
echo "a6567ad8be5a5b2be818a5237f11118d155d578a2b299f037e7038d777bbfa37  $foreign" | sha256sum -c --status
/usr/bin/ffmpeg -nostdin -n -loglevel error -threads 1 -t 12 -i "$foreign" -map 0:v:0 -c copy -movflags frag_keyframe+empty_moov+default_base_moof "$work/known.mp4"
python3 -I -B "$here/test-loopback.py" "$root" "$work/synthetic.mkv" "$work/known.mp4"
python3 -I -B "$here/test-stock-runtime.py" "$work/synthetic.mkv" "$work/known.mp4"
python3 -I -B "$here/test-hosted-audio.py"
