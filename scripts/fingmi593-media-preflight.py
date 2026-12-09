"""Verify the approved local 593 Media3 producer input. No fetch, runtime or APK step."""
import hashlib
import io
import json
from pathlib import Path
import re
import sys
from zipfile import BadZipFile, ZipFile

TV_SOURCE = "cdc311120b03c310f8b475ae89108b6e178a052d"
RECEIPT_NAME = "fingmi593-media-inputs.json"
NATIVE_ARCHIVES = {"lib-mpvplayer-release.aar", "lib-decoder-ffmpeg-release.aar"}
INHERITED_ARCHIVES = {"hook-release.aar", "tvbus-release.aar"}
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
MAX_CLASSES = 64 * 1024 * 1024


class Blocked(ValueError):
    """A failed input check; never contains raw archive paths or user data."""


def inspect(receipt: Path):
    if not receipt.is_file():
        raise Blocked("exact lawful 593 media input receipt missing")
    if receipt.is_symlink() or receipt.name != RECEIPT_NAME:
        raise Blocked("invalid input receipt filename")
    with receipt.open(encoding="utf-8") as stream:
        raw = json.load(stream)
    if not isinstance(raw, dict) or set(raw) != {"schema", "tv_source", "source_receipt", "archives"} or raw["schema"] != 1:
        raise Blocked("invalid input receipt")
    if raw["tv_source"] != TV_SOURCE:
        raise Blocked("wrong TV source")
    if not isinstance(raw["source_receipt"], str) or not 12 <= len(raw["source_receipt"].strip()) <= 4096:
        raise Blocked("origin and permission evidence required")
    # This describes an independent approval record; a self-written receipt or a
    # successful check does not prove licensing, ownership or native compatibility.
    archives = raw["archives"]
    if not isinstance(archives, list) or not 2 <= len(archives) <= 64:
        raise Blocked("invalid archive list")
    recorded = {}
    for item in archives:
        if not isinstance(item, dict) or set(item) != {"file", "sha256"}:
            raise Blocked("invalid archive record")
        name, digest = item["file"], item["sha256"]
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9._-]+\.aar", name) or name in recorded or name in INHERITED_ARCHIVES:
            raise Blocked("invalid or duplicate archive filename")
        if not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest):
            raise Blocked("invalid archive digest")
        recorded[name] = digest
    if not NATIVE_ARCHIVES.issubset(recorded):
        raise Blocked("exact MPV / FFmpeg input archives missing")
    directory = receipt.parent
    observed = {path.name: path for path in directory.glob("*.aar")}
    if set(observed) != set(recorded):
        raise Blocked("actual and receipted archive sets differ")

    members = set()
    for name, digest in recorded.items():
        path = observed[name]
        if path.is_symlink() or not path.is_file():
            raise Blocked("symlink or non-file archive")
        with path.open("rb") as artifact:
            if hashlib.file_digest(artifact, "sha256").hexdigest() != digest:
                raise Blocked("archive digest mismatch")
            artifact.seek(0)
            with ZipFile(artifact) as aar:
                entries = [entry for entry in aar.infolist() if entry.filename == "classes.jar"]
                if len(entries) > 1 or (entries and entries[0].file_size > MAX_CLASSES):
                    raise Blocked("invalid classes.jar")
                if entries:
                    with ZipFile(io.BytesIO(aar.read(entries[0]))) as jar:
                        members.update(jar.namelist())
    missing = GATE - members
    if missing:
        raise Blocked("missing known API sentinels: " + ", ".join(sorted(missing)))
    return len(recorded)


def main():
    try:
        if len(sys.argv) != 2:
            raise Blocked("exact lawful 593 media input receipt missing")
        count = inspect(Path(sys.argv[1]))
    except Blocked as fault:
        raise SystemExit("BLOCKED_MEDIA593: " + str(fault)) from None
    except (OSError, BadZipFile, TypeError, ValueError):
        raise SystemExit("BLOCKED_MEDIA593: unreadable receipt or malformed archive") from None
    print("PASS_MEDIA593_INPUT_IDENTITY_ONLY", count, "still requires actual Android Java/native compile")


if __name__ == "__main__":
    main()
