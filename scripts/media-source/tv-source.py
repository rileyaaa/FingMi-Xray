"""Materialize a separate source set for public Media3 without editing the official set."""
import argparse
import hashlib
from pathlib import Path
import shutil

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
EXO = Path("com/fongmi/android/tv/player/exo")
# ExoUtil's private inner renderer is replaced as a unit, not partially patched.
# Refuse any upstream edit to that file until it has been reviewed.
UTIL_SHA = "102e7e88bd987e6004f0694adcb683caeea343443b7bb36f4a871e9c8fb46916"
FACTORY = "androidx.media3.decoder.ffmpeg.OpenTvRenderers"


def one(src, before, after):
    if src.count(before) != 1:
        raise ValueError("Expected exactly one TV binding for " + before[:85])
    return src.replace(before, after)


def util(src):
    if hashlib.sha256(src.encode()).hexdigest() != UTIL_SHA:
        raise ValueError("Review changed ExoUtil before changing the renderer owner")
    start = src.index("    static RenderersFactory buildRenderersFactory()")
    base = one(src[:start], "import androidx.media3.decoder.ffmpeg.FfmpegMotionRenderersFactory;",
               "import " + FACTORY + ";")
    imports = [line for line in base.splitlines() if not line.startswith("import ") or
               line[:-1].split(".")[-1] in {"AudioAttributes", "MediaItem", "PriorityTaskManager", "AudioProcessor",
                   "OpenTvRenderers", "DecoderManager", "DefaultLoadControl", "ExoPlayer", "LoadControl",
                   "RenderersFactory", "PlayerId", "LibassPlaybackSession", "DefaultPreloadManager", "TextOutput",
                   "DecodeTrackSelector", "DefaultTrackSelector", "App", "TrackUtil", "OutputSetting", "SpeedSetting",
                   "PlayerSetting", "Auth", "Map"}]
    base = "\n".join(imports).replace("\n\n\n", "\n\n") + "\n"
    return base + """    static RenderersFactory buildRenderersFactory() {
        return buildRenderersFactory(null, null, null, null, 0, false);
    }

    static OpenTvRenderers buildRenderersFactory(AudioProcessor audioProcessor, TextOutput secondaryTextOutput,
            LibassPlaybackSession libassPlaybackSession, DecoderManager decoderManager, int motionFps,
            boolean decoderPrewarmingEnabled) {
        return new OpenTvRenderers(App.get(), audioProcessor, secondaryTextOutput, libassPlaybackSession,
                decoderManager, motionFps, decoderPrewarmingEnabled, OutputSetting.isAudioPassThrough(),
                OutputSetting.getDolbyVisionOutputPolicy());
    }
}
"""


def session(src):
    src = one(src, "    private final DecoderManager decoderManager;",
              "    private final DecoderManager decoderManager;\n    private final " + FACTORY + " renderers;")
    creator = ("ExoUtil.buildRenderersFactory(audioProcessor, secondaryTextOutput, libassPlaybackSession, "
               "decoderManager, initialMotionFps, decoderPrewarmingEnabled)")
    src = one(src, ".setRenderersFactory(" + creator + ")", ".setRenderersFactory(renderers)")
    src = one(src, "        DefaultPreloadManager.Builder builder =",
              "        this.renderers = " + creator + ";\n        DefaultPreloadManager.Builder builder =")
    for name in ("setDolbyVisionOutputPolicy(policy)", "setAudioPassthroughEnabled(enabled)"):
        if src.count(name + ";") != 2:
            raise ValueError("Unexpected output policy owner: " + name)
        src = one(src, f"preloadManager.{name};\n        player.{name};", f"renderers.{name};")
    return src


def engine(src):
    for name in ("getSubtitleOffsets()", "setSubtitleOffsets(offsets)"):
        src = one(src, "player." + name, "session.libassPlaybackSession()." + name)
    return src


def stage(dest):
    dest = dest.resolve()
    if dest.is_relative_to(REPO) or dest.exists():
        raise ValueError("Use a new external source directory")
    original = REPO / "app/src/main/java"
    changed = {EXO / "ExoUtil.java": util, EXO / "ExoPlayerSession.java": session,
               EXO / "ExoPlayerEngine.java": engine}
    files = {}
    for path, convert in changed.items():
        files[path] = convert((original / path).read_text())
    # No APK signing or packaging inputs are copied. Publish this source root only
    # when every anchor and every regular file has been processed.
    pending = dest.with_name(dest.name + ".partial")
    pending.mkdir(mode=0o700)
    for path in sorted(original.rglob("*")):
        if path.is_symlink():
            raise ValueError("Refusing a source symlink")
        if not path.is_file():
            continue
        name = path.relative_to(original)
        target = pending / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if name in files:
            target.write_text(files[name])
        else:
            shutil.copyfile(path, target)
    pending.rename(dest)
    return set(files)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    opts = parser.parse_args()
    for item in sorted(stage(opts.destination)):
        print("OPEN_TV_OWNER", item)
