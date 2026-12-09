"""Refuse a substitute/empty Media3 input. No downloads, network, keys or releases."""
import hashlib
import io
import json
from pathlib import Path
import re
import sys
from zipfile import ZipFile

GATE = {
    "androidx/media3/transformer/AudioClipReader.class",
    "androidx/media3/common/audio/BufferedPlaybackPcmCapture.class",
    "androidx/media3/exoplayer/libass/LibassPlaybackSession.class",
    "androidx/media3/exoplayer/iso/IsoDiscPreparation.class",
    "androidx/media3/exoplayer/source/preload/PreloadedMediaItemQueue.class",
    "androidx/media3/exoplayer/text/SubtitleTranscriptSession.class",
    "androidx/media3/mpvplayer/MpvEdl.class",
    "androidx/media3/mpvplayer/MpvPlayer.class",
}

def main():
    if len(sys.argv) != 2 or not Path(sys.argv[1]).is_file():
        raise SystemExit("BLOCKED_MEDIA593: exact lawful 593 media input receipt missing")
    manifest = Path(sys.argv[1]).resolve()
    raw = json.loads(manifest.read_text())
    if set(raw) != {"schema", "tv_source", "source_receipt", "archives"} or raw["schema"] != 1:
        raise SystemExit("BLOCKED_MEDIA593: invalid input receipt")
    if raw["tv_source"] != "cdc311120b03c310f8b475ae89108b6e178a052d":
        raise SystemExit("BLOCKED_MEDIA593: wrong TV source")
    if not isinstance(raw["source_receipt"], str) or len(raw["source_receipt"].strip()) < 12:
        raise SystemExit("BLOCKED_MEDIA593: origin and permission evidence required")
    members, used = set(), set()
    for file in raw["archives"]:
        name = file["file"]
        if not re.fullmatch(r"[A-Za-z0-9._-]+\.aar", name) or name in used:
            raise SystemExit("BLOCKED_MEDIA593: invalid bundle filename")
        used.add(name)
        path = manifest.parent / name
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != file["sha256"]:
            raise SystemExit("BLOCKED_MEDIA593: digest mismatch")
        with ZipFile(io.BytesIO(data)) as aar, ZipFile(io.BytesIO(aar.read("classes.jar"))) as jar:
            members.update(jar.namelist())
    missing = GATE - members
    if missing:
        raise SystemExit("BLOCKED_MEDIA593: missing known API sentinels: " + ", ".join(sorted(missing)))
    print("PASS_MEDIA593_INPUT_IDENTITY_ONLY", len(used), "still requires actual Android Java/native compile")

if __name__ == "__main__":
    main()
