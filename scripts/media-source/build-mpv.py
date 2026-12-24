"""Build a paired open TV MPV session against our FFmpeg extension. Not an upstream replacement receipt."""
import argparse
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import stat
import subprocess
import tarfile
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent
APP = SCRIPTS.parent / "app/src/leanback/java/com/fingmi593/tv"
CONCAT = SCRIPTS.parent / "app/src/main/java/com/fongmi/android/tv/player/media/ConcatenatingUrl.java"
PROBE = SCRIPTS / "mpv-surface-probe"
FF = runpy.run_path(str(HERE / "build-ffmpeg.py"))
archive, checked, require = FF["archive"], FF["checked"], FF["require"]
ABIS = FF["ABIS"]
FONT = "fonts-dejavu-core_2.37-8_all.deb"
LOCK = HERE / "mpv.lock"
FRIBIDI_CHECKOUT = (
    "1de5e8073d035388b71d0b2d452b1da1f8caeea8a7702997b401fe1b6250727f",
    "fribidi-1.0.18.tar.xz",
    "https://github.com/fribidi/fribidi/releases/download/v1.0.18/fribidi-1.0.18.tar.xz",
)
FRIBIDI_BYTES = 1_222_656
UDFREAD_CHECKOUT = (
    "bb477cbd4cfbfc7787d9d05b71ee5e70430f5cfebf1297497f7e83547958050f",
    "libudfread-1.2.0.tar.xz",
    "https://download.videolan.org/pub/videolan/libudfread/libudfread-1.2.0.tar.xz",
)
UDFREAD_BYTES = 28_732
OWNER = "com/fingmi593/tv/"
TEXT = "androidx/media3/common/text/"
TEXT_TYPES = ("SubtitleOffsets", "SubtitleContent", "WebvttWriter")
PCM = tuple("androidx/media3/common/audio/" + key for key in (
    "AudioChannelMode", "AudioEffectParameters", "PcmSoundStage",
    "TimedPcmBuffer", "Pcm16MonoConverter", "AudioPcmSource", "PlaybackPcmCapture", "BufferedPlaybackPcmCapture"
)) + ("androidx/media3/exoplayer/audio/CapturingAudioProcessor", "androidx/media3/exoplayer/audio/PcmEffectProcessor")
READER = "androidx/media3/exoplayer/text/SubtitleFileInput"
HISTORY = tuple("androidx/media3/exoplayer/text/" + key for key in (
    "TranscriptBuffer", "TranscriptLoads", "TranscriptSources"))
ADAPTERS = ("androidx/media3/common/VideoTransform",
            "androidx/media3/datasource/ProgressiveIsoCache",
            "androidx/media3/datasource/IsoUri",
            "androidx/media3/exoplayer/iso/IsoDiscPreparation",
            "androidx/media3/exoplayer/iso/IsoNavigationPlayerController",
            "androidx/media3/mpvplayer/MpvPlayer",
            "androidx/media3/mpvplayer/TvButtonPlan", "androidx/media3/mpvplayer/TvButtons",
            "androidx/media3/exoplayer/audio/TvAudioOutput",
            "androidx/media3/ui/TvSurfaceBinding",
            "androidx/media3/ui/TvPlayerOutput",
            "androidx/media3/ui/danmaku/Danmaku",
            "androidx/media3/ui/danmaku/DanmakuConfig",
            "androidx/media3/ui/danmaku/DanmakuXml",
            "androidx/media3/ui/danmaku/DanmakuLanes",
            "androidx/media3/ui/danmaku/DanmakuOverlay",
            "androidx/media3/ui/danmaku/DanmakuPlayerViewController",
            "androidx/media3/ui/TvSeekWindow", "androidx/media3/ui/PlayerSeekView",
            "androidx/media3/exoplayer/TvChapters", "androidx/media3/exoplayer/ChapterCatalog",
            TEXT + "SubtitleSelectionState",
            "androidx/media3/common/util/AndroidFontConfig",
            "androidx/media3/exoplayer/libass/LibassFontFile",
            "androidx/media3/exoplayer/libass/LibassConfiguration",
            "androidx/media3/exoplayer/libass/AssCanvas",
            "androidx/media3/exoplayer/libass/AssTimeline",
            "androidx/media3/exoplayer/libass/AssFrames",
            "androidx/media3/exoplayer/libass/CueOwners",
            "androidx/media3/exoplayer/libass/LibassPlaybackSession",
            "androidx/media3/exoplayer/libass/LibassSubtitleController",
            "androidx/media3/ui/libass/LibassPlayerViewController",
            "androidx/media3/exoplayer/libass/AssTranscode",
            "androidx/media3/exoplayer/trackselection/AudioPreloadSlot",
            "androidx/media3/exoplayer/trackselection/PreloadAudioTrackSelection",
            "androidx/media3/exoplayer/trackselection/CaptionChoice",
            "androidx/media3/exoplayer/text/SecondaryTextOutput",
            "androidx/media3/exoplayer/trackselection/SecondaryTextTrackSelector",
            "androidx/media3/decoder/ffmpeg/FfmpegMotionInterpolationController",
            "androidx/media3/exoplayer/DecoderMode",
            "androidx/media3/exoplayer/DecoderSelection",
            "androidx/media3/exoplayer/trackselection/DecodeTrackSelector",
            "androidx/media3/exoplayer/DecoderManager",
            "androidx/media3/decoder/ffmpeg/FfmpegMotionRenderersFactory",
            "androidx/media3/decoder/ffmpeg/OpenTvRenderers",
            "androidx/media3/exoplayer/source/ManifestPrefix",
            "androidx/media3/exoplayer/source/TvMediaPolicy", "androidx/media3/exoplayer/source/TvPlatformDrm",
            "androidx/media3/exoplayer/source/TvCueBreaks", "androidx/media3/exoplayer/source/TvCueParser",
            "androidx/media3/exoplayer/source/ContentTypeResolvingMediaSource",
            "androidx/media3/exoplayer/source/EndTrimMediaSource",
            "androidx/media3/exoplayer/source/PlaybackBounds",
            "androidx/media3/exoplayer/source/preload/PreloadSlot",
            "androidx/media3/exoplayer/source/preload/PreloadedMediaItemQueue",
            "androidx/media3/exoplayer/source/preload/DiskPreloadWindow",
            "androidx/media3/exoplayer/source/preload/DiskPreloadManager",
            "androidx/media3/exoplayer/text/PublicationQueue",
            "androidx/media3/exoplayer/text/OpenSidecars",
            "androidx/media3/exoplayer/text/MatroskaSubtitleFileReader",
            "androidx/media3/exoplayer/text/EmbeddedAss",
            "androidx/media3/exoplayer/text/EmbeddedWindows",
            "androidx/media3/exoplayer/text/SubtitleTrackInfo",
            "androidx/media3/exoplayer/text/MpvCaptionHistory",
            "androidx/media3/exoplayer/text/SubtitleTranscript",
            "androidx/media3/exoplayer/text/SubtitleTranscriptParserFactory",
            "androidx/media3/exoplayer/text/SubtitleTranscriptSession",
            "androidx/media3/exoplayer/audio/ExoAudioEffectController",
            "androidx/media3/extractor/mkv/CueIndex",
            "androidx/media3/extractor/mkv/CueMapCache",
            "androidx/media3/transformer/AudioClipReader",
            "androidx/media3/transformer/ClipRange",
            "androidx/media3/transformer/ClipMonoProcessor",
            "androidx/media3/exoplayer/hls/HlsClipWindow",
            "androidx/media3/exoplayer/hls/HlsPlaybackTimeline",
            "androidx/media3/common/TvPlayerTransferState",
            "androidx/media3/common/HandoffWindow",
            "androidx/media3/common/CatchUpWindow",
            "androidx/media3/common/TimeshiftTimeline",
            "androidx/media3/effect/VideoAdjustment",
            "androidx/media3/effect/VideoAdjustmentController",
            "androidx/media3/common/util/TrackRing",
            "androidx/media3/common/util/TrackSelectionUtil",
            "androidx/media3/common/util/TrackChoice",
            "androidx/media3/common/util/TrackSelectionMatcher",
            "androidx/media3/common/util/TrackRestoreQueue",
            "androidx/media3/common/util/TrackSelectionRestorer",
            "androidx/media3/exoplayer/text/DefaultSubtitleContentLoader",
            "androidx/media3/mpvplayer/MpvSubtitleContentLoader",
            "androidx/media3/mpvplayer/MpvEdl",
            "androidx/media3/mpvplayer/MpvEdlParts")
SESSION = "libfingmi593-open-session.so"
AUDIO = "fingmi593-ffmpeg-audio-open.aar"
LIBS = {"libmpv.so", "libass.so", "libplacebo.so", "libc++_shared.so", SESSION}
BRIDGE = ("MpvOwnedBridge", "MpvProgressiveInput")
NOTICE = b"""FingMi 5.9.3 source-built session and modified mpv, not an official AAR.
Based on mpv 0.41.0 (GPL-2.0-or-later); see Copyright and all source patches.
Includes libplacebo, glad, libass, HarfBuzz, FriBidi, FreeType and VideoLAN libudfread 1.2.0 (LGPL-2.1-or-later).
Portions of this software are copyright (c) 1996-2026 The FreeType Project
(www.freetype.org). All rights reserved.
This AAR requires the paired open FFmpeg extension and the App owner classes.
This is a private build input. Do not distribute without corresponding sources and notices.
"""


def sha(data):
    return hashlib.sha256(data).hexdigest()


def locked_checkout(pin, name, url, *, spec=FRIBIDI_CHECKOUT, count=FRIBIDI_BYTES, label="FRIBIDI"):
    # Only explicitly selected upstream bytes. No additional network locations
    # or alternate archive types; full offline input mode retains priority.
    if (pin, name, url) != spec:
        return None
    try:
        parent = os.open(HERE / "locked-upstream", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except FileNotFoundError:
        return None
    except OSError:
        raise ValueError(label + "_CHECKOUT_DIRECTORY") from None
    try:
        try:
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=parent)
        except FileNotFoundError:
            return None
        except OSError:
            raise ValueError(label + "_CHECKOUT_FILE") from None
        with os.fdopen(fd, "rb") as file:
            info = os.fstat(file.fileno())
            require(stat.S_ISREG(info.st_mode) and info.st_size == count, label + "_CHECKOUT_SIZE")
            data = file.read(count + 1)
        require(len(data) == count, label + "_CHECKOUT_SIZE")
        return checked(data, pin, name)
    finally:
        os.close(parent)


def inputs(root, source):
    dest = root / "inputs"
    dest.mkdir()
    for line in LOCK.read_text().splitlines() + (HERE / "disc.lock").read_text().splitlines():
        pin, name, url = line.split()
        require(re.fullmatch(r"[A-Za-z0-9._-]+", name) and name not in {".", ".."}, name)
        if source:
            body = (source / name).read_bytes()
        else:
            if (pin, name, url) == FRIBIDI_CHECKOUT:
                body = locked_checkout(pin, name, url)
            elif (pin, name, url) == UDFREAD_CHECKOUT:
                body = locked_checkout(pin, name, url, spec=UDFREAD_CHECKOUT, count=UDFREAD_BYTES, label="UDFREAD")
            else:
                body = None
            if body is None:
                body = subprocess.check_output(["curl", "-q", "--proto", "=https", "--proto-redir", "=https",
                                                "--fail", "--silent", "--show-error", "--location",
                                                "--max-time", "120", "--max-filesize", "32000000", url])
            else:
                print("MPV_SOURCE_CHECKOUT", name, len(body), pin, flush=True)
        (dest / name).write_bytes(checked(body, pin, name))
    # Read one pinned fixture from Debian's public package; never install it or ship its font.
    raw = subprocess.check_output(["dpkg-deb", "--fsys-tarfile", dest / FONT])
    with tarfile.open(fileobj=BytesIO(raw)) as pkg:
        data = pkg.extractfile("./usr/share/fonts/truetype/dejavu/DejaVuSans.ttf").read()
    font = root / "DejaVuSans.ttf"
    font.write_bytes(checked(data, "57f73e11f51999432bf7ab22ce55b6f945d5eca1bf824404cfa9ec2e3718c84e", FONT))
    print("MPV_INPUTS 13 playback and 2 optical SHA-256 pins; font and authoring wheel test-only", flush=True)
    return dest, font


def compile_guava(sdk):
    # CuesWithTiming.cues has an ImmutableList descriptor. Only read the builder
    # toolchain's API here. The App resolves its runtime libraries separately.
    tools = sdk.parents[2] / "cmdline-tools/latest/lib"
    candidates = sorted(tools.rglob("guava*.jar"))
    mvn = shutil.which("mvn")
    if mvn:
        candidates.extend(sorted((Path(mvn).resolve().parents[1] / "lib").glob("guava*.jar")))
    for jar in candidates:
        jar = jar.resolve()
        if not (jar.is_relative_to("/usr") or jar.is_relative_to("/opt")):
            continue
        with ZipFile(jar) as api:
            if "com/google/common/collect/ImmutableList.class" in api.namelist():
                print("COMPILE_ONLY_GUAVA", jar.name, sha(jar.read_bytes()), flush=True)
                return jar
    raise ValueError("Guava API unavailable in installed builder tools")


def pinned_guava(jar):
    # The JVM compiler needs the JRE Guava API (Function extends the Java
    # interface), not the separate Android runtime artifact. The existing
    # Maven graph has already locked and admitted both; change neither runtime
    # selection nor the producer's compiled source.
    name = "guava-33.4.0-jre.jar"
    require(jar is not None and jar.name == name and jar == jar.resolve(strict=True),
            "Missing pinned media-package Guava")
    pin, = [fields[0] for row in (HERE / "assemble-maven.lock").read_text().splitlines()
            if (fields := row.split()) and fields[-1].endswith("/" + name)]
    checked(jar.read_bytes(), pin, name)
    with ZipFile(jar) as data:
        require("com/google/common/collect/ImmutableList.class" in data.namelist(), "Pinned Guava API unavailable")
    return jar


def compile_owner(root, google, sdk, *, package_only=False, guava_jar=None):
    headers, classes = root / "jni", root / "classes"
    headers.mkdir()
    deps = [google / (key + ".jar") for key in ("common", "datasource", "annotation")]
    if sdk:
        deps.extend([google / "exoplayer.jar", google / "extractor.jar", google / "decoder.jar", google / "ui.jar", google / "effect.jar",
                     google / "exoplayer-hls.jar", google / "transformer.jar", google / "muxer.jar",
                     root / "audio/classes.jar", pinned_guava(guava_jar) if package_only else compile_guava(sdk)])
    cp = deps + ([sdk] if sdk else [])
    owner_types = ("MpvItemPlayer", "MpvTvInput", "MpvTvOutput", "MpvTvSession", "MpvTvAudioFocus", "MpvTvCaptions")
    players = [HERE / (name + ".java") for name in owner_types] if sdk else []
    src = SCRIPTS.parent / "open-media/src/main/java"
    keys = [TEXT + key for key in TEXT_TYPES] + [READER, *HISTORY, *PCM, "androidx/media3/common/DecoderMode", "androidx/media3/common/MediaChapter",
                                                      "androidx/media3/common/MediaEdition", "androidx/media3/datasource/DiscVolume",
                                                      "androidx/media3/common/DiscMenuState", "androidx/media3/common/DiscMenuController",
                                                       "androidx/media3/mpvplayer/MpvDecoderMode", "androidx/media3/mpvplayer/MpvLibrary",
                                                       "androidx/media3/mpvplayer/MpvConfigFileInspector", TEXT + "SubtitleFontFile",
                                                       "androidx/media3/common/DolbyVisionOutputPolicy",
                                                       "androidx/media3/mpvplayer/MpvAndroidOptions",
                                                       "androidx/media3/mpvplayer/MpvSubtitleOptions", "androidx/media3/mpvplayer/MpvPlayerConfig",
                                                       "androidx/media3/mpvplayer/video/MpvVideoEqualizer"]
    if sdk:
        keys.extend(ADAPTERS)
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-proc:none", "-source", "17",
                    "-target", "17", "-Xlint:-options", "-encoding", "UTF-8", "-cp", os.pathsep.join(map(str, cp)),
                    "-d", classes, "-h", headers, HERE / "MpvOpenSession.java", HERE / "MpvPlaybackWorker.java", HERE / "MpvPlaybackSlot.java", HERE / "MpvReadWindow.java", *players,
                    CONCAT, PROBE / "MpvTrackSnapshot.java",
                    *(APP / (key + ".java") for key in BRIDGE),
                    *(src / (key + ".java") for key in keys)], check=True)
    blobs = {p.relative_to(classes).as_posix(): p.read_bytes() for p in classes.rglob("*.class")}
    name = OWNER + "MpvOpenSession.class"
    # The App owns the other classes. Only the new lifecycle component belongs to the AAR.
    require(name in blobs and all(OWNER + k + ".class" in blobs for k in BRIDGE), "Missing App bridge")
    worker = OWNER + "MpvPlaybackWorker"
    session = {name: blobs.pop(name)}
    for key in list(blobs):
        if any(key == root + ".class" or key.startswith(root + "$") for root in (OWNER + "MpvOpenSession", worker, OWNER + "MpvPlaybackSlot", OWNER + "MpvReadWindow")):
            session[key] = blobs.pop(key)
    require(worker + ".class" in session and worker + "$Snapshot.class" in session, "Missing MPV playback worker")
    tracks = "com/fongmi/android/tv/probe/MpvTrackSnapshot"
    for key in (tracks + ".class", tracks + "$Track.class"):
        session[key] = blobs.pop(key)
    for owner_type in owner_types if sdk else ():
        item = OWNER + owner_type
        for key in list(blobs):
            if key == item + ".class" or key.startswith(item + "$"):
                session[key] = blobs.pop(key)
        require(item + ".class" in session, "Missing open Media3 owner " + owner_type)
    (root / "classes.jar").write_bytes(archive(session))
    captions = {key: blobs.pop(key) for key in list(blobs) if key.startswith("androidx/media3/")}
    expected = set(keys) | {"androidx/media3/common/DiscMenuController$Listener", "androidx/media3/common/DiscMenuController$OpenResult",
                            "androidx/media3/datasource/DiscVolume$Part", "androidx/media3/datasource/DiscVolume$Title",
                            "androidx/media3/datasource/DiscVolume$Blocks", "androidx/media3/mpvplayer/MpvAndroidOptions$Builder",
                            "androidx/media3/common/DolbyVisionOutputPolicy$Mode",
                            "androidx/media3/mpvplayer/MpvSubtitleOptions$Builder",
                            "androidx/media3/mpvplayer/MpvPlayerConfig$Builder",
                            "androidx/media3/common/MediaChapter$Provider",
                            "androidx/media3/exoplayer/text/TranscriptBuffer$Budget",
                            "androidx/media3/exoplayer/text/TranscriptBuffer$Row",
                            "androidx/media3/exoplayer/text/TranscriptLoads$Reader",
                            "androidx/media3/exoplayer/text/TranscriptLoads$Slot",
                            "androidx/media3/exoplayer/text/TranscriptSources$Binding",
                            TEXT + "SubtitleContent$Entry", TEXT + "SubtitleContent$State",
                            "androidx/media3/common/audio/TimedPcmBuffer$Chunk",
                            "androidx/media3/common/audio/AudioEffectParameters$Builder",
                            "androidx/media3/common/audio/PcmSoundStage$Band",
                            "androidx/media3/common/audio/AudioPcmSource$Stream",
                            "androidx/media3/common/audio/PlaybackPcmCapture$Status",
                            "androidx/media3/exoplayer/audio/CapturingAudioProcessor$1"}
    if sdk:
        expected.update(["androidx/media3/datasource/ProgressiveIsoCache$TitleSource",
                         "androidx/media3/mpvplayer/TvButtonPlan$Step",
                         "androidx/media3/mpvplayer/TvButtons$Entry", "androidx/media3/mpvplayer/TvButtons$Reporter",
                         "androidx/media3/mpvplayer/MpvPlayer$1",
                         "androidx/media3/mpvplayer/MpvPlayer$AudioPassthroughChange",
                         "androidx/media3/mpvplayer/MpvPlayer$Builder", "androidx/media3/mpvplayer/MpvPlayer$Update",
                         "androidx/media3/mpvplayer/MpvPlayer$VideoOutputOption",
                         "androidx/media3/exoplayer/audio/TvAudioOutput$ClockSink",
                         "androidx/media3/exoplayer/audio/TvAudioOutput$Offset",
                         "androidx/media3/ui/TvSurfaceBinding$Link",
                         "androidx/media3/ui/danmaku/DanmakuConfig$Builder",
                         "androidx/media3/ui/danmaku/DanmakuLanes$Row",
                         "androidx/media3/exoplayer/source/ContentTypeResolvingMediaSource$Factory",
                         "androidx/media3/exoplayer/source/ContentTypeResolvingMediaSource$Probe",
                         "androidx/media3/exoplayer/source/ContentTypeResolvingMediaSource$Replay",
                         "androidx/media3/exoplayer/source/ContentTypeResolvingMediaSource$OriginalTimeline",
                         "androidx/media3/exoplayer/source/EndTrimMediaSource$BoundedTimeline",
                         "androidx/media3/exoplayer/source/preload/DiskPreloadManager$Builder",
                         "androidx/media3/exoplayer/source/preload/DiskPreloadManager$Options",
                         "androidx/media3/exoplayer/source/preload/DiskPreloadManager$OptionsBuilder",
                         "androidx/media3/exoplayer/source/preload/DiskPreloadManager$Job",
                         "androidx/media3/exoplayer/source/preload/DiskPreloadManager$Job$Download",
                         "androidx/media3/exoplayer/libass/LibassFontFile$Face",
                         "androidx/media3/exoplayer/libass/LibassConfiguration$Builder",
                         "androidx/media3/exoplayer/libass/AssTimeline$Event",
                         "androidx/media3/exoplayer/libass/AssTimeline$Reader",
                         "androidx/media3/exoplayer/libass/AssFrames$Scene",
                         "androidx/media3/exoplayer/libass/AssFrames$Lane",
                         "androidx/media3/exoplayer/libass/AssFrames$Output",
                         "androidx/media3/exoplayer/libass/CueOwners$Tap",
                         "androidx/media3/exoplayer/libass/LibassPlaybackSession$MediaComponents",
                         "androidx/media3/exoplayer/libass/LibassPlaybackSession$Output",
                         "androidx/media3/exoplayer/libass/LibassPlaybackSession$Clock",
                         "androidx/media3/exoplayer/libass/LibassPlaybackSession$Timed",
                         "androidx/media3/exoplayer/libass/AssTranscode$Factory",
                         "androidx/media3/exoplayer/libass/AssTranscode$Parser",
                         "androidx/media3/exoplayer/libass/AssTranscode$ObservedTrack",
                         "androidx/media3/exoplayer/libass/AssTranscode$ObservedOutput",
                         "androidx/media3/exoplayer/libass/AssTranscode$ObservedExtractor",
                         "androidx/media3/exoplayer/libass/AssTranscode$Pending",
                         "androidx/media3/exoplayer/trackselection/SecondaryTextTrackSelector$Factory",
                         "androidx/media3/exoplayer/trackselection/SecondaryTextTrackSelector$Request",
                         "androidx/media3/exoplayer/trackselection/SecondaryTextTrackSelector$Activated",
                         "androidx/media3/decoder/ffmpeg/FfmpegMotionInterpolationController$Update",
                         "androidx/media3/decoder/ffmpeg/FfmpegMotionInterpolationController$OutputState",
                         "androidx/media3/decoder/ffmpeg/FfmpegMotionInterpolationController$FormatSupport",
                         "androidx/media3/decoder/ffmpeg/FfmpegMotionRenderersFactory$Lane",
                         "androidx/media3/decoder/ffmpeg/FfmpegMotionRenderersFactory$Sink",
                         "androidx/media3/decoder/ffmpeg/FfmpegMotionRenderersFactory$PlatformVideo",
                         "androidx/media3/extractor/mkv/CueMapCache$Snapshot",
                         "androidx/media3/extractor/mkv/CueIndex$Windows",
                         "androidx/media3/extractor/mkv/CueIndex$Indexed",
                         "androidx/media3/extractor/mkv/CueIndex$Indexed$1",
                         "androidx/media3/transformer/AudioClipReader$1",
                         "androidx/media3/exoplayer/hls/HlsClipWindow$Segments",
                         "androidx/media3/exoplayer/hls/HlsPlaybackTimeline$Update",
                         "androidx/media3/exoplayer/hls/HlsPlaybackTimeline$Parts",
                         "androidx/media3/exoplayer/hls/HlsPlaybackTimeline$Parsers",
                         "androidx/media3/effect/VideoAdjustment$Builder",
                         "androidx/media3/effect/VideoAdjustmentController$Filter",
                         "androidx/media3/effect/VideoAdjustmentController$Program",
                         "androidx/media3/common/TvPlayerTransferState$PlaybackSettings",
                         "androidx/media3/common/TvPlayerTransferState$PlaybackSettings$Deferred",
                         "androidx/media3/exoplayer/text/PublicationQueue$Request",
                         "androidx/media3/exoplayer/text/MatroskaSubtitleFileReader$Presentation",
                         "androidx/media3/exoplayer/text/EmbeddedWindows$Sink",
                         "androidx/media3/exoplayer/text/SubtitleTrackInfo$LiveOutput",
                         "androidx/media3/exoplayer/text/SubtitleTranscriptParserFactory$RecordingParser",
                         "androidx/media3/common/util/TrackSelectionRestorer$Selection",
                         "androidx/media3/mpvplayer/MpvEdl$Builder"])
    require(set(captions) == {key + ".class" for key in expected}, "Wrong open subtitle classes")
    for jar in deps:
        with ZipFile(jar) as api:
            duplicates = sorted(set(captions).intersection(api.namelist()))
            require(not duplicates, f"Duplicate open classes in {jar.name}: {duplicates}")
    (root / "fingmi593-text.jar").write_bytes(archive(captions))
    (root / "existing-app.jar").write_bytes(archive(blobs))
    if sdk and not package_only:
        check = root / "source-check"
        looks = CONCAT.parent.parent / "effect/video"
        classes_path = os.pathsep.join(map(str, [classes, *deps]))
        subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-proc:none", "-cp", classes_path,
                        "-d", check, HERE / "PlaybackBoundsCheck.java", HERE / "ManifestPrefixCheck.java",
                        HERE / "TrackRingCheck.java", HERE / "HandoffWindowCheck.java", HERE / "CatchUpWindowCheck.java",
                        HERE / "TvEffectsCheck.java", HERE / "HlsClipWindowCheck.java", HERE / "ClipRangeCheck.java",
                        HERE / "CueMapCacheCheck.java",
                        looks / "VideoEffectProfile.java", looks / "VideoEffectPreset.java",
                        HERE / "PreloadSlotCheck.java",
                        HERE / "PublicationQueueCheck.java", HERE / "DiskPreloadCheck.java"], check=True)
        subprocess.run(["java", "-cp", os.pathsep.join([str(check), classes_path]),
                        "androidx.media3.effect.TvEffectsCheck", root / "presets"], check=True)
        subprocess.run(["java", "-cp", os.pathsep.join([str(check), classes_path]),
                        "androidx.media3.exoplayer.hls.HlsClipWindowCheck"], check=True)
        subprocess.run(["java", "-cp", os.pathsep.join([str(check), classes_path]),
                        "androidx.media3.transformer.ClipRangeCheck"], check=True)
        subprocess.run(["java", "-cp", os.pathsep.join([str(check), classes_path]),
                        "androidx.media3.extractor.mkv.CueMapCacheCheck"], check=True)
        for name in ("util.TrackRingCheck", "HandoffWindowCheck", "CatchUpWindowCheck"):
            subprocess.run(["java", "-cp", os.pathsep.join([str(check), classes_path]),
                            "androidx.media3.common." + name], check=True)
        for name in ("PlaybackBoundsCheck", "ManifestPrefixCheck", "preload.PreloadSlotCheck", "preload.DiskPreloadCheck"):
            subprocess.run(["java", "-cp", os.pathsep.join([str(check), classes_path]),
                            "androidx.media3.exoplayer.source." + name], check=True)
        subprocess.run(["java", "-cp", os.pathsep.join([str(check), classes_path]),
                        "androidx.media3.exoplayer.text.PublicationQueueCheck"], check=True)
    return deps


def native(root, ff, ndk, src, font, *, package_only=False):
    options = dict(os.environ, ANDROID_NDK_HOME=str(ndk), FINGMI593_ANDROID_AUDIO="1",
                   FINGMI593_OPEN_TV_DECODERS="1", FINGMI593_PCM_TAP="1", FINGMI593_FRAME_TAG="1", FINGMI593_OWNED_SEGMENTS="1")
    native_ff = ff / "native"
    ass, mp = root / "ass", root / "mpv"
    flags = ["--package-only"] if package_only else []
    for step, args in (("ass-open-spike", [src, native_ff, font, ass]),
                       ("mpv-open-spike", [src, native_ff, ass, mp])):
        subprocess.run(["bash", SCRIPTS / f"fingmi593-{step}.sh", *flags, *args], check=True, env=options)
    if not package_only:
        subprocess.run(["bash", SCRIPTS / "fingmi593-mpv-open-video.sh", mp, font, root / "pixel-test"],
                       check=True, env=options)
        subprocess.run(["bash", HERE / "ass/host.sh", ass, mp, Path(os.environ["JAVA_HOME"]) / "include",
                        font, root / "caption-test"], check=True)
        subprocess.run(["bash", HERE / "test-session.sh", native_ff, mp, ff / "inputs/google",
                        Path(os.environ["JAVA_HOME"]) / "include", root / "session-test"], check=True)
    # This is a single in-process producer handoff bound to sources, not admission
    # of arbitrary external prebuilt content and not an official-product approval.
    payload = (mp / "AV-COHORT.json").read_bytes()
    pinned = (mp / "AV-COHORT.sha256").read_text().strip()
    require(sha(payload) == pinned and json.loads(payload)["profile"] == "mpegts+spdif", "Mismatched producer")
    options.update(FINGMI593_OPEN_SESSION="1", FINGMI593_NATIVE_AV_PROFILE="mpegts+spdif",
                   FINGMI593_OWNED_AUDIO_EXPERIMENT="1", FINGMI593_NATIVE_AV_COHORT_SHA256=pinned)
    subprocess.run(["bash", PROBE / "link-owned-android-progressive.sh", ndk, native_ff, mp, root / "linked",
                    root / "jni/com_fingmi593_tv_MpvOwnedBridge.h"], env=options, check=True)


def licenses(ass, mp):
    entries = {"META-INF/MPV-NOTICE.txt": NOTICE, "META-INF/mpv.lock": LOCK.read_bytes()}
    for name in ("mpv-0.41.0/Copyright", "mpv-0.41.0/LICENSE.GPL", "mpv-0.41.0/LICENSE.LGPL",
                 "libplacebo-7.351.0/LICENSE", "libplacebo-7.351.0/3rdparty/glad/LICENSE"):
        entries["META-INF/licenses/" + name] = (mp / "src" / name).read_bytes()
    for name in ("libass-0.17.5/COPYING", "harfbuzz-12.3.2/COPYING", "fribidi-1.0.18/COPYING",
                 "freetype-2.15.0/docs/FTL.TXT"):
        entries["META-INF/licenses/" + name] = (ass / "src" / name).read_bytes()
    for row in (mp / "MPV_SOURCE_PATCH_SHA256SUMS").read_text().splitlines():
        pin, name = row.split()
        require(name.startswith("mpv-surface-probe/") and name.count("/") == 1, "Wrong patch entry")
        entries["META-INF/mpv-source/" + name] = checked((SCRIPTS / name).read_bytes(), pin, name)
    return entries


def caption_symbols(header, elf, abi):
    required = set(re.findall(r"JNICALL (Java_androidx_media3_exoplayer_libass_AssCanvas_\w+)", header))
    exported = set(re.findall(r"GLOBAL\s+DEFAULT\s+\d+\s+(Java_\w+)", elf))
    deps = set(re.findall(r"Shared library: \[([^\]]+)\]", elf))
    require(len(required) == 5 and required == exported, "Unexpected caption JNI " + abi)
    require("libass.so" in deps and deps <= {"libass.so", "libc.so", "libdl.so", "libm.so"},
            "Unexpected caption dependencies " + repr(deps))
    for symbol in ("ass_add_font", "ass_set_fonts", "ass_read_memory", "ass_process_codec_private",
                   "ass_process_chunk", "ass_render_frame", "ass_set_cache_limits"):
        require(symbol in elf, "Missing caption dependency: " + symbol)


def caption_library(root, ndk, abi):
    tools = ndk / "toolchains/llvm/prebuilt/linux-x86_64/bin"
    target = {"arm64-v8a": "aarch64-linux-android24", "armeabi-v7a": "armv7a-linux-androideabi24"}[abi]
    output = root / (abi + "-caption.so")
    subprocess.run([
        tools / (target + "-clang"), "-std=c17", "-fPIC", "-shared", "-O2", "-fvisibility=hidden",
        "-Wall", "-Wextra", "-Werror", "-Wno-unused-parameter",
        "-I", root / "jni", "-I", root / "ass" / abi / "prefix/include", HERE / "ass/canvas.c",
        "-Wl,--no-undefined", "-Wl,-z,relro,-z,now", "-Wl,-z,max-page-size=16384",
        "-Wl,-soname,libfingmi593-caption.so", "-L", root / "mpv" / abi / "prefix/lib", "-lass", "-o", output
    ], check=True)
    header = (root / "jni/androidx_media3_exoplayer_libass_AssCanvas.h").read_text()
    elf = subprocess.check_output([tools / "llvm-readelf", "-W", "-d", "--dyn-syms", output], text=True)
    caption_symbols(header, elf, abi)
    data = output.read_bytes()
    print("OPEN_ASS_JNI", abi, "5/5 JNI + libass", sha(data))
    return data


def build_disc(root, ndk, deps, *, package_only=False):
    disc = root / "disc"
    header = root / "jni/androidx_media3_datasource_DiscVolume.h"
    subprocess.run(["bash", HERE / "build-disc.sh", root / "inputs/libudfread-1.2.0.tar.xz",
                    header, disc, ndk], check=True)
    if package_only:
        return disc
    fixtures = disc / "fixture"
    fixtures.mkdir()
    subprocess.run(["python3", "-I", "-B", HERE / "disc-fixtures.py",
                    root / "inputs/pycdlib.whl", fixtures], check=True)
    classes = os.pathsep.join(map(str, [root / "classes", *deps]))
    subprocess.run(["java", "-m", "jdk.compiler/com.sun.tools.javac.Main", "-proc:none", "-cp", classes,
                    "-d", disc / "test", HERE / "DiscVolumeCheck.java", HERE / "DiscMenuCheck.java"], check=True)
    subprocess.run(["java", "-cp", str(disc / "test") + os.pathsep + classes,
                    "androidx.media3.common.DiscMenuCheck"], check=True)
    subprocess.run(["java", "-Xcheck:jni", "-cp", str(disc / "test") + os.pathsep + classes,
                    "androidx.media3.datasource.DiscVolumeCheck", disc / "linux-host/libfingmi593-disc.so",
                    fixtures], check=True)
    return disc


def bundle(root, ff, ndk, sdk, deps, *, package_only=False):
    mp, linked = root / "mpv", root / "linked"
    payload = licenses(root / "ass", mp)
    disc = build_disc(root, ndk, deps, package_only=package_only)
    cohort = (mp / "AV-COHORT.json").read_bytes()
    manifest = json.loads(cohort)["bindings"]
    payload.update({
        "AndroidManifest.xml": b'<manifest package="com.fingmi593.openmpv" '
            b'xmlns:android="http://schemas.android.com/apk/res/android"><uses-sdk android:minSdkVersion="24"/></manifest>',
        "classes.jar": (root / "classes.jar").read_bytes(),
        "proguard.txt": b"".join(f"-keep class com.fingmi593.tv.{c} {{ *; }}\n".encode()
                                  for c in ("MpvOpenSession", *BRIDGE)) +
                        b"-keep class androidx.media3.exoplayer.libass.AssCanvas { *; }\n" +
                        b"-keep class androidx.media3.datasource.DiscVolume { *; }\n",
        "META-INF/libudfread-COPYING.txt": (disc / "libudfread-1.2.0/COPYING").read_bytes(),
        "META-INF/disc-inputs.sha256": (HERE / "disc.lock").read_bytes(),
        "META-INF/ndk-NOTICE.txt": (ndk / "NOTICE").read_bytes(),
        "META-INF/AV-COHORT.json": cohort,
        "META-INF/FFMPEG-PAIR.sha256": (sha((ff / AUDIO).read_bytes()) + "  " + AUDIO + "\n").encode(),
    })
    sources = set()
    for key in ("MpvOpenSession", "MpvOwnedBridge"):
        header = (root / f"jni/com_fingmi593_tv_{key}.h").read_text()
        sources.update(re.findall(r"JNICALL (Java_com_fingmi593_tv_\w+)", header))
    require(len(sources) == 36, "Expected exactly 36 native methods")
    with ZipFile(ff / AUDIO) as audio:
        for abi in ABIS:
            folder = linked / abi
            approved = manifest[abi]["libraries"]
            require({f.name for f in folder.glob("*.so")} == LIBS | {"libffmpeg.so", "libffmpegJNI.so"},
                    "Unexpected dependency closure")
            for lib in ("libffmpeg.so", "libffmpegJNI.so"):
                data = checked(audio.read(f"jni/{abi}/{lib}"), approved[lib], lib)
                require(data == (folder / lib).read_bytes(), "FFmpeg AAR pair split: " + abi)
            video = audio.read(f"jni/{abi}/libfingmi593-video.so")
            require(video == (ff / (abi + "-video.so")).read_bytes(), "Video library mismatch " + abi)
            symbols = (folder / (SESSION + ".elf")).read_text()
            names = set(re.findall(r"GLOBAL\s+DEFAULT\s+\d+\s+(Java_com_fingmi593_tv_\w+)", symbols))
            require(sources == names, "Header/JNI mismatch " + abi)
            payload[f"jni/{abi}/libfingmi593-caption.so"] = caption_library(root, ndk, abi)
            for name in ("libfingmi593-udfread.so", "libfingmi593-disc.so"):
                payload[f"jni/{abi}/{name}"] = (disc / abi / name).read_bytes()
            for lib in sorted(LIBS):
                data = (folder / lib).read_bytes()
                if lib != SESSION:
                    checked(data, approved[lib], lib)
                payload[f"jni/{abi}/{lib}"] = data
    blob = archive(payload)
    dex, classes = root / "dex", root / "readback.jar"
    dex.mkdir()
    with ZipFile(BytesIO(blob)) as aar:
        require(set(aar.namelist()) == set(payload) and all(aar.read(k) == v for k, v in payload.items()),
                "Invalid MPV AAR")
        classes.write_bytes(aar.read("classes.jar"))
    tool = sdk.parents[2] / "build-tools/37.0.0/d8"
    subprocess.run([tool, "--min-api", "24", "--lib", sdk, *[i for p in deps for i in ("--classpath", p)],
                    "--output", dex, classes, root / "existing-app.jar", root / "fingmi593-text.jar"], check=True)
    data = (dex / "classes.dex").read_bytes()
    require(data.startswith(b"dex\n") and all(("L" + OWNER + key + ";").encode() in data
            for key in (*BRIDGE, "MpvOpenSession", "MpvPlaybackWorker", "MpvPlaybackSlot", "MpvItemPlayer", "MpvReadWindow", "MpvTvInput", "MpvTvOutput", "MpvTvSession", "MpvTvAudioFocus", "MpvTvCaptions")) and b"OpenSessionHostCheck" not in data, "DEX mismatch")
    require(all(("L" + TEXT + key + ";").encode() in data for key in TEXT_TYPES), "Text DEX mismatch")
    require(all(("L" + key + ";").encode() in data for key in (READER, *HISTORY, *PCM, *ADAPTERS,
                "androidx/media3/common/DolbyVisionOutputPolicy", "androidx/media3/mpvplayer/MpvAndroidOptions")), "Subtitle loader DEX mismatch")
    for token in ("prepareTimeline", "bindTimeline", "Landroidx/media3/mpvplayer/MpvEdl$Builder;",
                  "Lcom/fongmi/android/tv/player/media/ConcatenatingUrl;", "handleSetTrackSelectionParameters", "setSecondaryTextTrackSelectionOverride",
                  "getSubtitleSelectionState", "handleSetPlaybackParameters", "nativeTracks", "nativeChapterTitles",
                  "getCurrentMediaChapters", "selectChapter", "Landroidx/media3/common/MediaChapter;",
                  "nativeLoop", "handleSetRepeatMode", "nativeGain", "handleSetVolume", "nativeAudioDelay", "getAudioOffsetMs", "setAudioOffsetMs",
                  "nativeSelect", "nativeRate", "Lcom/fongmi/android/tv/probe/MpvTrackSnapshot;"):
        require(token.encode() in data, "Open player DEX missing " + token)
    print("OPEN_MEDIA3_PLAYER_D8 API24 speed/track/secondary", sha(classes.read_bytes()))
    print("OPEN_TEXT_D8 API24 reader+loader+mpv", sha((root / "fingmi593-text.jar").read_bytes()))
    out = root / "fingmi593-mpv-session-open.aar"
    out.write_bytes(blob)
    print("OPEN_MPV_AAR ARMv7+ARM64 DEX=API24 JNI=36/36 each; closure=7 each + Exo video, caption, UDF and 6/6 disc JNI;", out.name, len(blob), sha(blob))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path, help="Fresh external work directory")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--fetch", action="store_true")
    source.add_argument("--inputs", type=Path, help="Offline lock tree (open, google and mpv subdirectories)")
    parser.add_argument("--package-only", action="store_true")
    parser.add_argument("--package-guava", type=Path)
    args = parser.parse_args()
    require(args.package_only == (args.package_guava is not None), "Select the pinned media-package Guava explicitly")
    if args.package_only:
        pinned_guava(args.package_guava)
    root = args.work.resolve()
    root.mkdir(mode=0o700)
    src, font = inputs(root, args.inputs / "mpv" if args.inputs else None)
    sdk = Path(os.environ["ANDROID_HOME"]).resolve() / "platforms/android-37.0/android.jar"
    checked(sdk.read_bytes(), FF["SDK"], "Android SDK")
    ndk = sdk.parents[2] / "ndk/30.0.16248370"
    require("Pkg.Revision = 30.0.16248370" in (ndk / "source.properties").read_text().splitlines(), "NDK")
    ff = root / "audio"
    fetch = ["--inputs", args.inputs] if args.inputs else ["--fetch"]
    build_flags = ["--package-only"] if args.package_only else []
    subprocess.run(["python3", "-I", "-B", HERE / "build-ffmpeg.py", "combined", ff, *fetch, *build_flags], check=True)
    subprocess.run(["python3", "-I", "-B", HERE / "tv-source.py", root / "tv-sources"], check=True)
    if not args.package_only:
        subprocess.run(["java", HERE / "TvSourcesCheck.java", root / "tv-sources"], check=True)
    deps = compile_owner(root, ff / "inputs/google", sdk, package_only=args.package_only, guava_jar=args.package_guava)
    native(root, ff, ndk, src, font, package_only=args.package_only)
    bundle(root, ff, ndk, sdk, deps, package_only=args.package_only)


if __name__ == "__main__":
    main()
