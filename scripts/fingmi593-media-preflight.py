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
    "androidx/media3/exoplayer/libass/LibassPlaybackSession.class",
    "androidx/media3/exoplayer/iso/IsoDiscPreparation.class",
    "androidx/media3/exoplayer/source/preload/PreloadedMediaItemQueue.class",
    "androidx/media3/exoplayer/text/SubtitleTranscriptSession.class",
}

# These names come from the existing TV MpvPlayerEngine/MpvUtil, subtitle
# controller, and their immediate output/runtime collaborators. Their
# presence is not a substitute for the full source/implementation check.
MPV_TV_TYPES = {
    "androidx/media3/common/DecoderMode.class",
    "androidx/media3/common/DiscMenuController.class",
    "androidx/media3/common/DolbyVisionOutputPolicy.class",
    "androidx/media3/common/audio/AudioEffectParameters.class",
    "androidx/media3/common/audio/AudioPcmSource.class",
    "androidx/media3/common/audio/AudioPcmSource$Stream.class",
    "androidx/media3/common/audio/BufferedPlaybackPcmCapture.class",
    "androidx/media3/common/audio/PlaybackPcmCapture.class",
    "androidx/media3/common/audio/PlaybackPcmCapture$Status.class",
    "androidx/media3/common/audio/TimedPcmBuffer.class",
    "androidx/media3/common/text/SubtitleContent.class",
    "androidx/media3/common/text/SubtitleOffsets.class",
    "androidx/media3/common/text/SubtitleSelectionState.class",
    "androidx/media3/datasource/ProgressiveIsoCache.class",
    "androidx/media3/exoplayer/text/SubtitleTrackInfo.class",
    "androidx/media3/exoplayer/text/SubtitleTrackInfo$LiveOutput.class",
    "androidx/media3/mpvplayer/MpvAndroidOptions.class",
    "androidx/media3/mpvplayer/MpvAndroidOptions$Builder.class",
    "androidx/media3/mpvplayer/MpvDecoderMode.class",
    "androidx/media3/mpvplayer/MpvEdl.class",
    "androidx/media3/mpvplayer/MpvEdl$Builder.class",
    "androidx/media3/mpvplayer/MpvPlayer.class",
    "androidx/media3/mpvplayer/MpvPlayer$Builder.class",
    "androidx/media3/mpvplayer/MpvPlayer$VideoOutputOption.class",
    "androidx/media3/mpvplayer/MpvPlayerConfig.class",
    "androidx/media3/mpvplayer/MpvPlayerConfig$Builder.class",
    "androidx/media3/mpvplayer/MpvSubtitleOptions.class",
    "androidx/media3/mpvplayer/MpvSubtitleOptions$Builder.class",
    "androidx/media3/mpvplayer/video/MpvVideoEqualizer.class",
}
REQUIRED_TYPES = GATE | MPV_TV_TYPES
MAX_CLASSES = 64 * 1024 * 1024
MAX_RECEIPT = 128 * 1024


class Blocked(ValueError):
    """A failed input check; never contains raw archive paths or user data."""


def no_duplicate_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise Blocked("duplicate input receipt field")
        result[key] = value
    return result


def record_known_types(members, entries):
    for name in entries:
        if name in REQUIRED_TYPES:
            if name in members:
                raise Blocked("duplicate required Media3 class: " + name)
            members.add(name)


def inspect(receipt: Path, approved_sha256: str, on_classes=None):
    if not receipt.is_file():
        raise Blocked("exact lawful 593 media input receipt missing")
    if receipt.is_symlink() or receipt.name != RECEIPT_NAME:
        raise Blocked("invalid input receipt filename")
    if not re.fullmatch(r"[a-f0-9]{64}", approved_sha256):
        raise Blocked("approved media receipt SHA-256 missing or invalid")
    with receipt.open("rb") as stream:
        receipt_bytes = stream.read(MAX_RECEIPT + 1)
    if not receipt_bytes or len(receipt_bytes) > MAX_RECEIPT:
        raise Blocked("empty or oversized input receipt")
    if hashlib.sha256(receipt_bytes).hexdigest() != approved_sha256:
        raise Blocked("approved media receipt SHA-256 mismatch")
    raw = json.loads(receipt_bytes.decode("utf-8"), object_pairs_hook=no_duplicate_fields)
    if not isinstance(raw, dict) or set(raw) != {"schema", "tv_source", "source_receipt", "archives"} or \
            type(raw["schema"]) is not int or raw["schema"] != 1:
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
                    classes = aar.read(entries[0])
                    with ZipFile(io.BytesIO(classes)) as jar:
                        record_known_types(members, jar.namelist())
                    if on_classes is not None:
                        # Byte-identical data obtained from the exact approved
                        # archive descriptor, never extracted to its own name.
                        on_classes(classes)
    missing = REQUIRED_TYPES - members
    if missing:
        raise Blocked("missing known API sentinels: " + ", ".join(sorted(missing)))
    return tuple(sorted(recorded))


def main():
    try:
        if (len(sys.argv) not in (4, 5) or sys.argv[2] != "--expected-receipt-sha256" or
                (len(sys.argv) == 5 and sys.argv[4] != "--print-archive-names")):
            raise Blocked("exact lawful 593 media receipt and approved SHA-256 required")
        archives = inspect(Path(sys.argv[1]), sys.argv[3])
    except Blocked as fault:
        raise SystemExit("BLOCKED_MEDIA593: " + str(fault)) from None
    except (OSError, BadZipFile, TypeError, ValueError):
        raise SystemExit("BLOCKED_MEDIA593: unreadable receipt or malformed archive") from None
    if len(sys.argv) == 5:
        print(*archives, sep="\n")
    else:
        print("PASS_MEDIA593_INPUT_IDENTITY_ONLY", len(archives), "still requires actual Android Java/native compile")


if __name__ == "__main__":
    main()
