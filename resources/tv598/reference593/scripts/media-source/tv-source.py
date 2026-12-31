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


AUDIO = "androidx.media3.exoplayer.audio.TvAudioOutput"


def session(src):
    # Stock 1.11.1 publishes a completion or an error, no paused callback.
    # Preserve the original ownership checks at both completion and handoff.
    src = one(src, """        @Override
        public void onPreloadPaused(@NonNull MediaItem mediaItem) {
            onPreloadReady(mediaItem);
        }

""", "")
    src = one(src, "    private final DecoderManager decoderManager;",
              "    " + AUDIO + " audioOutput() { return renderers.audioOutput(); }\n\n    private final DecoderManager decoderManager;")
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
    return one(src, "    private MediaSource newMediaSource(MediaItem item) {",
               "    MediaSource newMediaSource(MediaItem item) {")


def engine(src):
    src = one(src, "this.navigation.getPlayer().addListener(listener);",
              "this.navigation.getPlayer().addListener(listener);\n        this.navigation.observe(listener);")
    # TV audio sink diagnostics retain typed numeric context without exception text.
    src = one(src, """        String message = String.valueOf(error.getMessage());
        int end = message.offsetByCodePoints(0, Math.min(1024, message.codePointCount(0, message.length())));""",
        """        String detail = "other";
        if (error instanceof AudioSink.InitializationException failure) {
            detail = "init state=" + failure.audioTrackState + " recoverable=" + failure.isRecoverable;
        } else if (error instanceof AudioSink.WriteException failure) {
            detail = "write code=" + failure.errorCode + " recoverable=" + failure.isRecoverable;
        }""")
    src = one(src, '                + " error=" + message.substring(0, end) + (end < message.length() ? " [truncated]" : ""));',
                   '                + " diagnostic=" + detail);')
    src = one(src, "        this.effect.setPlayer(player);", "        this.effect.setPlayer(player, session.audioOutput());")
    src = one(src, "        playerView.setBackendPlayer(player);", "        " + OUTPUT + "playerView).backend(player);")
    src = one(src, "    private void onAudioOutputChanged() {", "    public " + AUDIO + " audioOutput() { return session.audioOutput(); }\n\n    private void onAudioOutputChanged() {")
    for action, callback in (("initialized", "Initialized"), ("released", "Released")):
        sig = "public void onAudioTrack" + callback + "(@NonNull EventTime eventTime, @NonNull AudioSink.AudioTrackConfig audioTrackConfig) {"
        before = sig + "\n        onAudioOutputChanged();"
        src = one(src, before, sig + "\n        audioOutput()." + action + "(audioTrackConfig);\n        onAudioOutputChanged();")
    src = one(src, "return AudioSubtitleTranslation.getOutputError(translationTap.getStatus());",
              """return AudioSubtitleTranslation.getOutputError(switch (audioOutput().processing()) {
            case androidx.media3.exoplayer.audio.TvAudioOutput.PASSTHROUGH -> androidx.media3.common.audio.PlaybackPcmCapture.Status.PASSTHROUGH;
            case androidx.media3.exoplayer.audio.TvAudioOutput.OTHER -> androidx.media3.common.audio.PlaybackPcmCapture.Status.UNSUPPORTED_OUTPUT;
            default -> translationTap.getStatus();
        });""")
    for name in ("getSubtitleOffsets()", "setSubtitleOffsets(offsets)"):
        src = one(src, "player." + name, "session.libassPlaybackSession()." + name)
    owner = "androidx.media3.exoplayer.text.OpenSidecars"
    src = one(src, "    private EndTrimMediaSource endingSource;",
              "    private EndTrimMediaSource endingSource;\n    private final " + owner + " sidecars;")
    src = one(src, "        this.player = session.player();",
              "        this.player = session.player();\n        this.sidecars = new " + owner +
              "(player, this::reloadSubtitleSource);")
    src = one(src, "        subtitles.release();", "        sidecars.close();\n        subtitles.release();")
    src = one(src, "        subtitles.prepareForNewMedia();",
              "        sidecars.reset();\n        subtitles.prepareForNewMedia();")
    for line in ("        ExoPreloadAdmission prior = preloadAdmission;", "        clearPreload();\n        preload.stop();"):
        src = one(src, "        cancelPendingSubtitleSelection();\n" + line,
                  "        sidecars.reset();\n" + line)
    src = one(src, "player.setMediaSource(source, startPositionMs);\n        preload.start(player, item);",
              "player.setMediaSource(source, startPositionMs);\n        preload.start(player, ExoPreloadAdmission.scopedRoute(item) == null ? source.getMediaItem() : item);")
    src = one(src, """        return switch (player.getSideloadedSubtitleSupport()) {
            case DYNAMIC_ADDITION -> addSideloadedSubtitle(sub, onCompleted);
            case MEDIA_ITEM_CONFIGURATION -> SubtitleAddition.MEDIA_ITEM_CONFIGURATION;
            case UNAVAILABLE -> SubtitleAddition.REJECTED;
        };""", """        return sidecarSupported() ? addSideloadedSubtitle(sub, onCompleted)
                : SubtitleAddition.MEDIA_ITEM_CONFIGURATION;""")
    src = one(src, "player.addSideloadedSubtitle(subtitle, true, true, group -> onCompleted.accept(group != null))",
              "sidecars.submit(subtitle, true, selection -> onCompleted.accept(selection != null))")
    src = one(src, "player.cancelPendingSideloadedSubtitleSelection();", "sidecars.cancelSelection();")
    src = one(src, "player.canAddSideloadedSubtitle()", "sidecarSupported()")
    src = one(src, """        return player.addSideloadedSubtitle(subtitle, false, group -> onCompleted.accept(group == null ? null : new TrackSelectionOverride(group, 0)));""",
              """        return sidecarSupported() && sidecars.submit(subtitle, false, onCompleted::accept);
    }

    private boolean sidecarSupported() {
        MediaItem current = player.getCurrentMediaItem();
        return endingSource != null && !navigation.isStarted() && sidecars.supported() && current != null &&
                current.localConfiguration != null && com.fongmi.android.tv.player.media.ConcatenatingUrl
                        .parse(current.localConfiguration.uri.toString()).isEmpty();
    }

    private boolean reloadSubtitleSource(MediaItem item) {
        if (!sidecarSupported()) return false;
        var source = new EndTrimMediaSource(session.newMediaSource(item), endingSource.getEndTrimDurationMs());
        // Keep any independently reserved next item in the playlist. Build a
        // new source because replaceMediaItem alone would drop our trim wrapper.
        int current = player.getCurrentMediaItemIndex();
        long resume = player.getContentPosition();
        player.addMediaSource(current + 1, source);
        try {
            player.seekTo(current + 1, resume);
        } catch (RuntimeException failure) {
            if (player.getCurrentMediaItemIndex() == current && player.getMediaItemAt(current + 1) == item)
                player.removeMediaItem(current + 1);
            throw failure;
        }
        if (player.getCurrentMediaItem() != item) {
            if (player.getMediaItemCount() > current + 1 && player.getMediaItemAt(current + 1) == item)
                player.removeMediaItem(current + 1);
            return false;
        }
        endingSource = source;
        player.removeMediaItem(current);
        preload.start(player, item);
        return true;""")
    return src


def media_source(src):
    # The ordinary RTSP/RTSPT path stays untouched. Never let a scoped
    # RTSP item reach the default (direct) Media3 socket factory.
    src = one(src, "        MediaSource.Factory factory = createMediaSourceFactory(mediaItem, transcript);",
              """        var route = ExoPreloadAdmission.scopedRoute(mediaItem);
        if (route != null) {
            MediaSource ownedRtsp = com.fingmi593.tv.TvPlaybackProxy.rtsp(mediaItem, route.calls());
            if (ownedRtsp != null) return subtitleTranscriptSession.bindToSource(ownedRtsp, transcript);
        }
        MediaSource.Factory factory = createMediaSourceFactory(mediaItem, transcript);""")
    # Explicit overrides belong to the entire source (including delayed content
    # sniffing and concatenated children), not a discarded default factory.
    src = one(src, "import androidx.media3.common.util.LocalClearKeyLicense;\n", "")
    src = one(src, """        ExtractorsFactory extractorsFactory = createDefaultExtractorsFactory().setMp4ClearKeys(
                LocalClearKeyLicense.parse(mediaItem.localConfiguration.drmConfiguration));""",
              "        ExtractorsFactory extractorsFactory = createDefaultExtractorsFactory();")
    src = one(src, "    private final DefaultMediaSourceFactory defaultMediaSourceFactory;",
              """    private final DefaultMediaSourceFactory defaultMediaSourceFactory;
    private DrmSessionManagerProvider tvDrm;
    private LoadErrorHandlingPolicy tvErrors;""")
    for name, slot in (("DrmSessionManagerProvider", "tvDrm"), ("LoadErrorHandlingPolicy", "tvErrors")):
        arg = name[0].lower() + name[1:]
        head = "public MediaSource.Factory set" + name + "(@NonNull " + name + " " + arg + ") {"
        src = one(src, head + "\n        return this;", head + "\n        " + slot + " = " + arg + ";\n        return this;")
    # OpenSidecars re-creates the MediaItem, so each new SubtitleTranscript
    # registers its actual external list. Do not call private mutable hooks.
    src = one(src, "import androidx.media3.exoplayer.source.WrappingMediaSource;\n", "")
    src = one(src, """        return new WrappingMediaSource(builder.build()) {
            @Override
            public SideloadedSubtitleSupport getSideloadedSubtitleSupport() {
                return SideloadedSubtitleSupport.MEDIA_ITEM_CONFIGURATION;
            }
        };""", "        return builder.build();")
    src = one(src, "        DefaultMediaSourceFactory.SideloadedSubtitleReplacementListener replacementListener = transcript::replaceExternalSubtitle;\n", "")
    src = one(src, "            replacementListener = components::replaceExternalSubtitle;\n", "")
    src = one(src, """        boolean live = Integer.valueOf(MediaMetadata.MEDIA_TYPE_TV_CHANNEL).equals(mediaItem.mediaMetadata.mediaType);
        MediaSource.Factory factory = new DefaultMediaSourceFactory(dataSourceFactory, extractorsFactory)
                .setProgressiveLiveEnabled(live)
                .setSubtitleParserFactory(subtitleParserFactory)
                .enableSideloadedSubtitleAddition(transcript::registerExternalSubtitle, replacementListener);
        return new ContentTypeResolvingMediaSource.Factory(factory, dataSourceFactory);""",
              """        ExtractorsFactory selectedExtractors = extractorsFactory;
        var tvFactory = new ContentTypeResolvingMediaSource.Factory(
                owner -> new DefaultMediaSourceFactory(owner, selectedExtractors)
                        .setSubtitleParserFactory(subtitleParserFactory), dataSourceFactory)
                .setTvCueBreakCaptions(subtitleParserFactory);
        if (tvDrm != null) tvFactory.setDrmSessionManagerProvider(tvDrm);
        if (tvErrors != null) tvFactory.setLoadErrorHandlingPolicy(tvErrors);
        return tvFactory;""")
    src = one(src, "import androidx.media3.extractor.mkv.MatroskaExtractor;",
              "import androidx.media3.extractor.mkv.CueIndex;")
    src = one(src, "@Nullable MatroskaExtractor.CueIndex cueIndex", "@Nullable CueIndex cueIndex")
    src = one(src, "var extractors = createDefaultExtractorsFactory().setMatroskaCueIndex(cueIndex);",
              "ExtractorsFactory extractors = cueIndex == null ? createDefaultExtractorsFactory() : cueIndex.extractors();")
    src = one(src, "new DefaultExtractorsFactory().setMatroskaExtractorFlagsForHttpSources(MatroskaExtractor.FLAG_DEFER_SEEK_FOR_CUES)",
              "new DefaultExtractorsFactory()")
    # A scoped/authenticated item keeps the existing owner-aware URI factory.
    # No global RTMP Media3 extension: the direct factory is on this item only.
    src = one(src, "        DataSource.Factory dataSourceFactory = createDataSourceFactoryForMediaItem(mediaItem);",
              """        DataSource.Factory plainRtmp = TvPlainRtmpSource.forItem(mediaItem);
        DataSource.Factory dataSourceFactory = plainRtmp != null ? plainRtmp : createDataSourceFactoryForMediaItem(mediaItem);""")
    src = one(src, "import androidx.media3.common.MediaMetadata;\n", "")
    return one(src, "new ContentTypeResolvingMediaSource.Factory(new DefaultMediaSourceFactory(dataSource, extractors), dataSource)",
               "new ContentTypeResolvingMediaSource.Factory(owner -> new DefaultMediaSourceFactory(owner, extractors), dataSource)")


def prefetch(src):
    src = one(src, "MimeTypes.APPLICATION_OCTET_STREAM", '"application/octet-stream"')
    return one(src, "import androidx.media3.extractor.mkv.MatroskaExtractor.CueIndex;",
               "import androidx.media3.extractor.mkv.CueIndex;")


def live_metadata_wake(src):
    return one(src, """        MediaItem current = player.getCurrentMediaItem();
        if (current != null) player.replaceMediaItem(player.getCurrentMediaItemIndex(), current.buildUpon().setMediaMetadata(metadata).build());""",
               """        MediaItem current = player.getCurrentMediaItem();
        if (current == null) return;
        // An ordinary EPG title change can be applied in-place by Media3.
        // Only hand the exact existing retry state to the exact replacement.
        var before = wakeRetryScope();
        MediaItem replacement = current.buildUpon().setMediaMetadata(metadata).build();
        player.replaceMediaItem(player.getCurrentMediaItemIndex(), replacement);
        if (before != null && before.item() == current &&
                Objects.equals(current.localConfiguration, replacement.localConfiguration)) {
            var after = wakeRetryScope();
            if (after != null && after.item() == replacement) networkWakeRetry.metadataUpdated(before, after);
        }""")


def network_wake_retry(src):
    src = one(src, """            return other != null && foregroundOwner == other.foregroundOwner && player == other.player && item == other.item && source == other.source &&
                    Objects.equals(route, other.route) && occurrence.equals(other.occurrence) && attempt == other.attempt;
        }""", """            return other != null && item == other.item && sameAttempt(other);
        }

        boolean sameAttempt(Scope other) {
            return other != null && foregroundOwner == other.foregroundOwner && player == other.player && source == other.source &&
                    Objects.equals(route, other.route) && occurrence.equals(other.occurrence) && attempt == other.attempt;
        }""")
    return one(src, "    record Pending(Scope scope, Object owner, PlaybackException failure) {}",
        """    static final class Pending {
        private Scope scope;
        private final Object owner;
        private final PlaybackException failure;

        Pending(Scope scope, Object owner, PlaybackException failure) {
            this.scope = scope;
            this.owner = owner;
            this.failure = failure;
        }

        Scope scope() { return scope; }
        Object owner() { return owner; }
        PlaybackException failure() { return failure; }
    }

    /** Transfer only after PlayerManager installed an exact metadata-only replacement. */
    void metadataUpdated(Scope before, Scope after) {
        if (!before.sameAttempt(after) || before.item() == after.item() ||
                !before.item().mediaId.equals(after.item().mediaId)) return;
        if (before.same(playing)) playing = after;
        if (before.same(spent)) spent = after;
        // Keep the already scheduled expiry token and the original failure.
        if (pending != null && before.same(pending.scope())) pending.scope = after;
    }""")


def manager(src):
    src = live_metadata_wake(src)
    src = one(src, """        public void onTracksChanged(@NonNull Tracks tracks) {
            if (tracks.isEmpty()) return;""",
              """        public void onTracksChanged(@NonNull Tracks tracks) {
            if (tracks.isEmpty()) {
                // MPV builds new TrackGroup owners when the same item gets a
                // fresh Surface. Re-resolve saved choices against the new catalog.
                MediaItem current = player.getCurrentMediaItem();
                if (initTrack && engine != null && engine.getType() == PlayerEngine.Type.MPV
                        && spec != null && spec.getScopedCalls() == null
                        && player.getPlaybackState() == Player.STATE_BUFFERING
                        && current != null && Objects.equals(current.mediaId, spec.getKey())
                        && player.getCurrentTracks().equals(tracks)) {
                    initTrack = false;
                    trackSelectionRestorer.clear();
                }
                return;
            }""")
    src = one(src, "private final Player.Listener listener = new Player.Listener() {",
              "private final Player.Listener listener = new DiscMenuController.Listener() {")
    src = one(src, "return player.getCurrentMediaEditions();",
              "DiscMenuController owner = getDiscMenuController();\n        return owner == null ? List.of() : owner.editions();")
    src = one(src, "player.selectEdition(edition);",
              "DiscMenuController owner = getDiscMenuController();\n        if (owner != null) owner.selectEdition(edition);")
    src = one(src, "for (MediaEdition edition : player.getCurrentMediaEditions())",
              "for (MediaEdition edition : manager.getCurrentMediaEditions())")
    src = one(src, "!player.getDiscMenuState().navigationPlaybackOngoing",
              "(getDiscMenuController() == null || !getDiscMenuController().isNavigationPlayback())")
    src = one(src, "return player.isCommandAvailable(Player.COMMAND_GET_TEXT_OFFSET) ? player.getTextOffsetMs() : 0;",
              "return supportsSubtitleOffsets() ? getSubtitleOffsets().primaryMs : 0;")
    src = one(src, "if (player.isCommandAvailable(Player.COMMAND_SET_TEXT_OFFSET)) player.setTextOffsetMs(offsetMs);",
              "if (supportsSubtitleOffsets()) setSubtitleOffsets(new SubtitleOffsets(offsetMs, getSubtitleOffsets().secondaryMs));")
    src = one(src, """    public long getAudioOffsetMs() {
        return player.isCommandAvailable(Player.COMMAND_GET_AUDIO_OFFSET) ? player.getAudioOffsetMs() : 0;
    }

    public void setAudioOffsetMs(long offsetMs) {
        if (player.isCommandAvailable(Player.COMMAND_SET_AUDIO_OFFSET)) player.setAudioOffsetMs(offsetMs);
    }""", """    public boolean exoOutputReady() {
        return engine instanceof ExoPlayerEngine exo && exo.audioOutput().processing() != androidx.media3.exoplayer.audio.TvAudioOutput.UNAVAILABLE;
    }

    public boolean supportsAudioOffset() {
        return engine instanceof ExoPlayerEngine || player instanceof androidx.media3.exoplayer.audio.TvAudioOutput.Offset;
    }

    public long getAudioOffsetMs() {
        if (engine instanceof ExoPlayerEngine exo) return exo.audioOutput().getAudioOffsetMs();
        return player instanceof androidx.media3.exoplayer.audio.TvAudioOutput.Offset owner ? owner.getAudioOffsetMs() : 0;
    }

    public void setAudioOffsetMs(long offsetMs) {
        if (offsetMs < -10000 || offsetMs > 10000) return;
        if (engine instanceof ExoPlayerEngine exo) exo.audioOutput().setAudioOffsetMs(offsetMs);
        else if (player instanceof androidx.media3.exoplayer.audio.TvAudioOutput.Offset owner) owner.setAudioOffsetMs(offsetMs);
    }""")
    src = one(src, "    private void setPlayer(Player player) {", """    private final androidx.media3.exoplayer.TvChapters tvChapters = new androidx.media3.exoplayer.TvChapters();

    private void setPlayer(Player player) {
        tvChapters.clear();""")
    src = one(src, "return player.getCurrentMediaChapters();", "return tvChapters.get(player);")
    src = one(src, "return player.selectChapter(chapter);", "return tvChapters.select(player, chapter);")
    src = one(src, """        @Override
        public void onMediaChaptersChanged(@NonNull List<MediaChapter> chapters) {
            callback.onMediaOptionsChanged();
        }

""", "")
    src = one(src, "            if (sourceChanged) onSubtitleSourceChanged();", """            if (events.contains(Player.EVENT_MEDIA_ITEM_TRANSITION)) tvChapters.clear();
            if (sourceChanged) onSubtitleSourceChanged();
            if (sourceChanged || events.contains(Player.EVENT_PLAYBACK_STATE_CHANGED)) callback.onMediaOptionsChanged();""")
    src = one(src, "import androidx.media3.common.PlayerTransferState.PlaybackSettings;",
              "import androidx.media3.common.TvPlayerTransferState.PlaybackSettings;")
    return one(src, "player.isCommandAvailable(Player.COMMAND_GET_TEXT_OFFSET) ? manager.getSubtitleOffsets() : null",
               "manager.supportsSubtitleOffsets() ? manager.getSubtitleOffsets() : null")


def tv_playback_control_ownership(src):
    # Offsets belong to the currently admitted media, not the Exo session
    # or a retired MPV item. A retry of the same ordinary item keeps its
    # offsets; a new item, including a consumed preload, begins at zero.
    # Keep protected/scoped routing and its existing controls untouched.
    src = one(src, """        boolean playWhenReady = player.getPlayWhenReady();
        AudioEpisodeTranslation episode = audioEpisodeTranslation;""",
              """        SubtitleOffsets tvNextOffsets = null;
        if (spec.getScopedCalls() == null) {
            tvNextOffsets = !newMedia && current != null && Objects.equals(current.mediaId, spec.getKey())
                    && supportsSubtitleOffsets() ? getSubtitleOffsets() : SubtitleOffsets.ZERO;
        }
        boolean playWhenReady = player.getPlayWhenReady();
        AudioEpisodeTranslation episode = audioEpisodeTranslation;""")
    src = one(src, "        loadMediaItem(startPositionMs, newMedia, prepare, playWhenReady);",
              "        loadMediaItem(startPositionMs, newMedia, prepare, playWhenReady, tvNextOffsets);")
    src = one(src, """    private void loadMediaItem(long startPositionMs, boolean newMedia, boolean prepare, boolean playWhenReady) {
        if (!prepare) {
            browseItemReady = engine.setMediaItem(spec, startPositionMs);
            player.setPlayWhenReady(playWhenReady);
        } else if (browsePreparing || !newMedia) {
            prepareMediaItem(startPositionMs, playWhenReady);
        } else {
            engine.start(spec, startPositionMs);
        }
    }

    private void prepareMediaItem(long startPositionMs, boolean playWhenReady) {
        if (engine.setMediaItem(spec, startPositionMs)) {
            player.setPlayWhenReady(playWhenReady);
            player.prepare();
        }
        browsePreparing = false;
    }""",
              """    private void loadMediaItem(long startPositionMs, boolean newMedia, boolean prepare, boolean playWhenReady,
                               @Nullable SubtitleOffsets tvNextOffsets) {
        if (!prepare) {
            browseItemReady = engine.setMediaItem(spec, startPositionMs);
            if (browseItemReady && tvNextOffsets != null) setSubtitleOffsets(tvNextOffsets);
            player.setPlayWhenReady(playWhenReady);
        } else if (browsePreparing || !newMedia) {
            prepareMediaItem(startPositionMs, playWhenReady, tvNextOffsets);
        } else if (tvNextOffsets == null) {
            engine.start(spec, startPositionMs);
        } else if (engine.setMediaItem(spec, startPositionMs)) {
            // Set only after admission succeeded, before preparing or playing.
            setSubtitleOffsets(tvNextOffsets);
            player.prepare();
            player.play();
        }
    }

    private void prepareMediaItem(long startPositionMs, boolean playWhenReady,
                                  @Nullable SubtitleOffsets tvNextOffsets) {
        if (engine.setMediaItem(spec, startPositionMs)) {
            if (tvNextOffsets != null) setSubtitleOffsets(tvNextOffsets);
            player.setPlayWhenReady(playWhenReady);
            player.prepare();
        }
        browsePreparing = false;
    }""")
    src = one(src, """        spec = next;
        retainSubtitlePublications();
        beginPlaybackAttempt(true);""", """        spec = next;
        if (next.getScopedCalls() == null) setSubtitleOffsets(SubtitleOffsets.ZERO);
        retainSubtitlePublications();
        beginPlaybackAttempt(true);""")

    # Media3's public Player reports effective volume, not the previous
    # gain remembered by unmute(). Observe that gain in the existing TV
    # owner, never carry it across a new playback or a scoped route.
    src = one(src, "    private String playbackId;",
              """    private String playbackId;
    private record TvGain(Player owner, String playback, String mediaId, float gain) {}
    private TvGain tvGain;
    private Player.Listener tvVolumeListener;
    private Runnable tvCancelPendingControls;

    private void tvCancelControls() {
        if (tvCancelPendingControls != null) tvCancelPendingControls.run();
        tvCancelPendingControls = null;
        if (tvVolumeListener != null) player.removeListener(tvVolumeListener);
        tvVolumeListener = null;
    }

    private void tvWatchVolume(Player owner) {
        // onEvents can coalesce SET + MUTE into a single zero. Observe the
        // individual change too, bound to this owner and playback attempt.
        tvVolumeListener = new Player.Listener() {
            @Override public void onVolumeChanged(float volume) {
                if (this == tvVolumeListener && volume > 0f && owner == player
                        && owner.isCommandAvailable(Player.COMMAND_GET_VOLUME) && owner.getVolume() == volume) {
                    tvObserveVolume(owner);
                }
            }
        };
        owner.addListener(tvVolumeListener);
    }

    @Nullable
    private MediaItem tvVolumeItem(Player target) {
        if (target == null || target != player || spec == null || spec.getScopedCalls() != null
                || playbackId == null || !target.isCommandAvailable(Player.COMMAND_GET_VOLUME)
                || !target.isCommandAvailable(Player.COMMAND_GET_CURRENT_MEDIA_ITEM)) return null;
        MediaItem item = target.getCurrentMediaItem();
        return item != null && Objects.equals(item.mediaId, spec.getKey()) ? item : null;
    }

    public void tvObserveVolume(Player target) {
        MediaItem item = tvVolumeItem(target);
        if (item == null) return;
        float gain = target.getVolume();
        if (gain > 0f && gain <= 1f) tvGain = new TvGain(target, playbackId, item.mediaId, gain);
    }

    @Nullable
    private TvGain tvMutedGain(Player target) {
        MediaItem item = tvVolumeItem(target);
        TvGain saved = tvGain;
        return item != null && saved != null && saved.owner() == target
                && Objects.equals(saved.playback(), playbackId) && Objects.equals(saved.mediaId(), item.mediaId)
                && target.getVolume() == 0f ? saved : null;
    }

    public float tvUnmuteGain(Player target) {
        TvGain saved = tvMutedGain(target);
        return saved == null ? Float.NaN : saved.gain();
    }

    private void tvCarryMutedGain(float gain) {
        MediaItem item = tvVolumeItem(player);
        if (item != null && gain > 0f && gain <= 1f) {
            tvGain = new TvGain(player, playbackId, item.mediaId, gain);
        }
    }""")
    for signature in ("public void release()", "private void stopPlayback()", "public void clearMediaItems()",
                      "public void clear()", "private void replaceEngine(PlayerEngine replacement)",
                      "private void beginPlaybackAttempt(boolean newMedia)"):
        anchor = "    " + signature + " {"
        src = one(src, anchor, anchor + "\n        tvCancelControls();")
    src = one(src, """        playbackAttempt++;
        logPlaybackAttempt();""", """        playbackAttempt++;
        if (spec != null && spec.getScopedCalls() == null) tvWatchVolume(player);
        logPlaybackAttempt();""")
    src = one(src, """    private void resetPlaybackAttempt() {
        playbackId = UUID.randomUUID().toString();""", """    private void resetPlaybackAttempt() {
        tvGain = null;
        playbackId = UUID.randomUUID().toString();""")
    # Only the ordinary, same-item restart can initialize an unpublished replacement.
    src = one(src, """        ensureEngine(spec.checkUa());
        boolean engineTypeChanged""", """        ensureEngine(spec.checkUa(), tvVolumeItem(player) != null ? snapshot.settings() : null);
        boolean engineTypeChanged""")
    src = one(src, "    private void ensureEngine(PlaySpec spec) {", """    private void ensureEngine(PlaySpec spec) {
        ensureEngine(spec, null);
    }

    private void ensureEngine(PlaySpec spec, @Nullable PlaybackSettings transfer) {""")
    src = one(src, "        replaceEngine(PlayerEngineFactory.create(spec, listener));",
              """        PlayerEngine replacement = PlayerEngineFactory.create(spec, listener);
        if (transfer != null) {
            try {
                Player fresh = replacement.getPlayer();
                float mutedGain = transfer.mutedGain();
                // ExoUtil initializes playWhenReady=true even on an empty engine.
                // Only a positively identified, unpublished idle owner may be
                // paused to seed its remembered gain before making it silent.
                // The existing snapshot restores the user's actual play intent.
                if (mutedGain > 0f && fresh.getPlaybackState() == Player.STATE_IDLE
                        && fresh.isCommandAvailable(Player.COMMAND_GET_CURRENT_MEDIA_ITEM)
                        && fresh.getCurrentMediaItem() == null
                        && fresh.isCommandAvailable(Player.COMMAND_GET_VOLUME)
                        && fresh.isCommandAvailable(Player.COMMAND_SET_VOLUME)
                        && fresh.getVolume() > 0f && fresh.getVolume() != mutedGain
                        && fresh.getPlayWhenReady() && fresh.isCommandAvailable(Player.COMMAND_PLAY_PAUSE)) {
                    fresh.setPlayWhenReady(false);
                }
                transfer.prepareReplacement(fresh);
            } catch (RuntimeException error) {
                replacement.release();
                throw error;
            }
        }
        replaceEngine(replacement);""")
    src = one(src, """    private record PlaybackSnapshot(long positionMs, PlaybackSettings settings, int selectedIsoEditionIndex) {""",
              """    private record PlaybackSnapshot(long positionMs, PlaybackSettings settings, int selectedIsoEditionIndex,
                                    String playback, String mediaId) {""")
    src = one(src, """            return new PlaybackSnapshot(manager.getPosition(), PlaybackSettings.fromPlayer(player, offsets), getSelectedIsoEditionIndex(manager, player));""",
              """            MediaItem item = manager.tvVolumeItem(player);
            return new PlaybackSnapshot(manager.getPosition(), PlaybackSettings.fromPlayer(player, offsets, manager.tvUnmuteGain(player)),
                    getSelectedIsoEditionIndex(manager, player), manager.playbackId, item == null ? null : item.mediaId);""")
    src = one(src, """            settings.applyTo(manager.player, manager.supportsSubtitleOffsets() ? manager::setSubtitleOffsets : null);""",
              """            if (manager.player == null) return;
            if (mediaId != null) {
                if (!Objects.equals(playback, manager.playbackId) || manager.spec == null
                        || manager.spec.getScopedCalls() != null || !Objects.equals(mediaId, manager.spec.getKey())) return;
                if (manager.player.isCommandAvailable(Player.COMMAND_GET_CURRENT_MEDIA_ITEM)) {
                    MediaItem item = manager.player.getCurrentMediaItem();
                    if (item != null && !Objects.equals(mediaId, item.mediaId)) return;
                }
                manager.tvCarryMutedGain(settings.mutedGain());
            }
            if (manager.tvCancelPendingControls != null) manager.tvCancelPendingControls.run();
            manager.tvCancelPendingControls = settings.applyCancellable(manager.player,
                    manager.supportsSubtitleOffsets() ? manager::setSubtitleOffsets : null);""")
    return one(src, """            if (player != PlayerManager.this.player) return;
            boolean sourceChanged =""", """            if (player != PlayerManager.this.player) return;
            if (events.contains(Player.EVENT_VOLUME_CHANGED)) tvObserveVolume(player);
            boolean sourceChanged =""")


def tv_playback_control_session(src):
    src = one(src, """        @Override
        protected State getState() {
            State state = player.getTimeshift().getState(super.getState());""",
              """        @Override
        protected ListenableFuture<?> handleSetVolume(float volume, @C.VolumeOperationType int operation) {
            Player target = getPlayer();
            if (!hasExternalPlayback()) {
                player.tvObserveVolume(target);
                if (operation == C.VOLUME_OPERATION_TYPE_UNMUTE) {
                    float gain = player.tvUnmuteGain(target);
                    if (gain > 0f && gain <= 1f) {
                        // Never briefly unmute at the replacement engine default.
                        target.setVolume(gain);
                        return Futures.immediateVoidFuture();
                    }
                }
            }
            return super.handleSetVolume(volume, operation);
        }

        @Override
        protected State getState() {
            State state = player.getTimeshift().getState(super.getState());""")
    return one(src, """            return state.buildUpon().setAvailableCommands(commands.build()).build();""",
              """            State.Builder builder = state.buildUpon().setAvailableCommands(commands.build());
            if (!hasExternalPlayback() && state.volume == 0f) {
                float gain = player.tvUnmuteGain(getPlayer());
                if (gain > 0f && gain <= 1f) builder.setUnmuteVolume(gain);
            }
            return builder.build();""")


def panel(src):
    src = one(src, "if (exo.getAudioProcessingSupport() != ExoPlayer.AUDIO_PROCESSING_UNAVAILABLE) return true;",
              "if (player.exoOutputReady()) return true;")
    src = one(src, """return eventSource.isCommandAvailable(Player.COMMAND_GET_AUDIO_OFFSET)
                && eventSource.isCommandAvailable(Player.COMMAND_SET_AUDIO_OFFSET);""",
              "return player.supportsAudioOffset();")
    # A queued TV slider event must belong to the displayed band layout and
    # the still-current panel, not a new output route or a closed sheet.
    src = one(src, "    private boolean released;", """    private boolean released;
    private long bandRevision;
    private final java.util.IdentityHashMap<Slider, Object> sliderOwners = new java.util.IdentityHashMap<>();

    private boolean ownsPanel() {
        return !released && eventSource == player.getPlayer();
    }""")
    src = one(src, "        released = true;", """        released = true;
        bandRevision++;
        sliderOwners.clear();""")
    src = one(src, "        bandViews.clear();", """        bandRevision++;
        bandViews.clear();""")
    src = one(src, """        Slider slider = item.slider;
        int stepSize = getStepSize();""", """        Slider slider = item.slider;
        long revision = bandRevision;
        AudioEffectBands displayedBands = bands;
        int stepSize = getStepSize();""")
    src = one(src, """            if (!fromUser) return;
            previewOriginal(false);
            float snapped = SliderUtil.snap(source, value);
            item.value.setText(formatLevel(snapped));""", """            if (!fromUser || !ownsPanel() || bandRevision != revision || bands != displayedBands
                    || index >= bandViews.size() || bandViews.get(index) != item) return;
            previewOriginal(false);
            float snapped = SliderUtil.snap(source, value);
            item.value.setText(formatLevel(snapped));""")
    src = one(src, """    private void setupOptionSlider(ViewSettingSliderBinding item, int titleRes, int min, int max, int stepSize, int initial, LabelFormatter formatter, IntConsumer setter) {
        Slider slider = item.slider;""", """    private void setupOptionSlider(ViewSettingSliderBinding item, int titleRes, int min, int max, int stepSize, int initial, LabelFormatter formatter, IntConsumer setter) {
        Slider slider = item.slider;
        Object owner = new Object();
        sliderOwners.put(slider, owner);""")
    src = one(src, """            if (!fromUser) return;
            previewOriginal(false);
            float snapped = SliderUtil.snap(source, value);
            item.value.setText(formatter.getFormattedValue(snapped));""", """            if (!fromUser || !ownsPanel() || sliderOwners.get(source) != owner) return;
            previewOriginal(false);
            float snapped = SliderUtil.snap(source, value);
            item.value.setText(formatter.getFormattedValue(snapped));""")
    src = one(src, """        Slider slider = binding.offset.slider;
        binding.offset.title.setText(R.string.audio_offset);""", """        Slider slider = binding.offset.slider;
        Object owner = new Object();
        sliderOwners.put(slider, owner);
        binding.offset.title.setText(R.string.audio_offset);""")
    src = one(src, "            if (!fromUser || !ownsAudioOffsetView()) return;",
              "            if (!fromUser || !ownsAudioOffsetView() || sliderOwners.get(source) != owner) return;")
    for header in (
        "    private void onAudioPassThroughChanged(CompoundButton button, boolean enabled) {",
        "    private void onPresetChecked(ChipGroup group, List<Integer> checkedIds) {",
        "    private void onChannelModeChecked(ChipGroup group, List<Integer> checkedIds) {",
        "    private void onLoudnessChanged(CompoundButton button, boolean enabled) {",
        "    private void onReset(View view) {",
    ):
        src = one(src, header, header + "\n        if (!ownsPanel()) return;")
    src = one(src, "    private boolean onResetLong(View view) {",
              "    private boolean onResetLong(View view) {\n        if (!ownsPanel()) return true;")
    src = one(src, """    private void previewOriginal(boolean original) {
        if (previewOriginal == original) return;""", """    private void previewOriginal(boolean original) {
        if (original && !ownsPanel()) return;
        if (previewOriginal == original) return;""")
    src = one(src, """        if (!isPlayerAvailable()) return;
        player.previewAudioSetting(original);
        updateControls();""", """        // On release, clean up the original player only. A replacement
        // sheet or renderer must not inherit the retired panel's comparison.
        if (!isPlayerAvailable() || eventSource != player.getPlayer()) return;
        player.previewAudioSetting(original);
        if (!released) updateControls();""")
    return one(src, """    private Runnable observeAudioOffset() {
        return null;
    }""", """    private Runnable observeAudioOffset() {
        return eventSource instanceof androidx.media3.mpvplayer.MpvPlayer mpv
                ? mpv.observeAudioOffset(this::syncOffsetSlider) : null;
    }""")


def effects(src):
    src = one(src, "    public void setPlayer(ExoPlayer player) {",
              "    private " + AUDIO + " audioOutput;\n\n    public void setPlayer(ExoPlayer player, " + AUDIO + " output) {\n        this.audioOutput = output;")
    if src.count("player.getAudioProcessingSupport()") != 3 or src.count("ExoPlayer.AUDIO_PROCESSING_SUPPORTED") != 3:
        raise ValueError("Review ExoPlayer audio support sites")
    src = src.replace("player.getAudioProcessingSupport()", "audioOutput.processing()")
    src = src.replace("ExoPlayer.AUDIO_PROCESSING_SUPPORTED", AUDIO + ".PCM")
    src = one(src, "ExoPlayer.AUDIO_PROCESSING_UNAVAILABLE", AUDIO + ".UNAVAILABLE")
    src = one(src, "ExoPlayer.AUDIO_PROCESSING_UNSUPPORTED_PASSTHROUGH", AUDIO + ".PASSTHROUGH")
    src = one(src, "player.isSkipSilenceSupported()", "audioOutput.supportsSkipSilence()")
    src = one(src, "return player.getVideoEffectsSupport() == ExoPlayer.VIDEO_EFFECTS_SUPPORTED;",
              "return player != null && VideoAdjustmentController.support(player) == VideoAdjustmentController.SUPPORTED;")
    return one(src, """        return switch (player.getVideoEffectsSupport()) {
            case ExoPlayer.VIDEO_EFFECTS_SUPPORTED -> 0;
            case ExoPlayer.VIDEO_EFFECTS_UNSUPPORTED_DRM -> R.string.error_video_effect_drm;
            case ExoPlayer.VIDEO_EFFECTS_UNSUPPORTED_TUNNELING -> R.string.error_video_effect_tunnel;""",
               """        if (player == null) return R.string.error_video_effect_unsupported;
        return switch (VideoAdjustmentController.support(player)) {
            case VideoAdjustmentController.SUPPORTED -> 0;
            case VideoAdjustmentController.DRM -> R.string.error_video_effect_drm;
            case VideoAdjustmentController.TUNNEL -> R.string.error_video_effect_tunnel;""")


def mpv_app(src):
    # Private Leanback services have no UI, runtime refresh or storage scan.
    src = one(src, 'final String service = getPackageName() + ":fingmi_xray";',
              'final String service = getPackageName() + ":fingmi_xray";\n'
              '        final String draft = getPackageName() + ":fingmi_draft";\n'
              '        final String latency = getPackageName() + ":fingmi_latency";')
    src = one(src, 'return service.equals(Application.getProcessName());',
              'return service.equals(Application.getProcessName()) || draft.equals(Application.getProcessName()) || latency.equals(Application.getProcessName());')
    src = one(src, 'return service.equals(info.processName);',
              'return service.equals(info.processName) || draft.equals(info.processName) || latency.equals(info.processName);')
    src = one(src, "import androidx.media3.mpvplayer.MpvLibrary;\n", "")
    src = one(src, "import com.fongmi.android.tv.player.mpv.MpvUtil;\n", "")
    return one(src, "        MpvLibrary.setLibraryLoader(MpvUtil::loadRuntime);\n", "")


def mpv_selector(src):
    src = one(src, "import com.github.catvod.utils.RuntimeModule;", "import androidx.media3.mpvplayer.MpvLibrary;")
    return one(src, "RuntimeModule.MPV.isInstalled()", "MpvLibrary.isAvailable()")


def mpv_engine(src):
    # The TV API is Media3 Consumer; the isolated session uses the JDK interface.
    # A bound method reference preserves direct callback delivery, including null.
    for call in ("observeSubtitleText(selection, listener", "observeBitmapSubtitleOutput(selection, listener",
                 "addSubtitleUnselected(subtitle, onCompleted"):
        src = one(src, f"return player.{call});", f"return player.{call}::accept);")
    return one(src, "public DiscMenuController getDiscMenuController() {\n        return player;",
               "public DiscMenuController getDiscMenuController() {\n        return player.disc();")


def mpv_util(src):
    # The hardware Vulkan flag is still the existing MPV motion prerequisite.
    # Output selection, however, also requires support in the bundled backend.
    src = one(src, """    public static boolean isMotionEnabled() {""", """    public static boolean isVulkanOutputSupported() {
        return com.fingmi593.tv.TvMpvOutputCapability.supportsVulkan(isVulkanSupported());
    }

    public static boolean isMotionEnabled() {""")
    src = one(src, """vulkanSupported && (OutputSetting.isMpvVulkan() || motion), vulkanSupported);""",
              """com.fingmi593.tv.TvMpvOutputCapability.supportsVulkan(vulkanSupported) && (OutputSetting.isMpvVulkan() || motion), vulkanSupported);""")
    src = one(src, "player.addListener(listener);", "player.addListener(listener);\n        player.disc().observe(listener);")
    # The native producer cannot originate network requests. The actual App
    # DataSource, not a second MPV TLS stack or loopback client, owns each URL.
    src = one(src, """        builder.setProxyUrl("http://127.0.0.1:" + Proxy.getPort() + "/proxy?");
        builder.addTlsCaFileFromAsset(App.get(), ASSET_CA_FILE, Path.files(ASSET_CA_FILE)).addAndroidSubtitleOptions(App.get(), buildSubtitleOptions(font));""",
              "        builder.setSubtitleOptions(buildSubtitleOptions(font));")
    src = one(src, "            builder.setSystemCaptionStyle();",
              """            CaptionStyleCompat system = SubtitleSetting.getStyle();
            builder.setCustomStyle(system.foregroundColor, system.backgroundColor,
                    system.edgeType, system.edgeColor, system.edgeWidth, system.shadowOffset);""")
    src = one(src, "        builder.setPosition(100.0);",
              """        builder.setLayout(SUBTITLE_REFERENCE_HEIGHT * SubtitleSetting.DEFAULT_TEXT_SIZE_FRACTION,
                SUBTITLE_BOTTOM_MARGIN);
        builder.setPosition(100.0);""")
    # The dedicated legacy module health check in ModuleViewModel still owns
    # loadRuntime(). Never route the bundled player to an external module.
    src = one(src, """        if (RuntimeModule.MPV.isInstalled()) return true;
        Notify.show(ResUtil.getString(R.string.error_module_missing, RuntimeModule.MPV.title));
        return false;""", "        return isAvailable();")
    return one(src, """            boolean available = MpvPlayer.isAvailable();
            if (available) runtimeError = null;
            return available;""", """            androidx.media3.mpvplayer.MpvLibrary.requireBundled();
            runtimeError = null;
            return true;""")


OUTPUT = "androidx.media3.ui.TvPlayerOutput.of("


def command(src):
    src = one(src, 'if (!subtitle && (!player.isCommandAvailable(Player.COMMAND_SET_AUDIO_OFFSET) || (parsed.mode.equals("add") || parsed.values != null) && !player.isCommandAvailable(Player.COMMAND_GET_AUDIO_OFFSET))) return Result.UNAVAILABLE;',
              "if (!subtitle && !manager.supportsAudioOffset()) return Result.UNAVAILABLE;")
    src = one(src, "if (!isMillis(offset)) return Result.UNAVAILABLE;",
              "if (!isMillis(offset) || Math.abs(offset) > (subtitle ? "
              "com.fongmi.android.tv.utils.SubtitleOffsetUtil.MAX_OFFSET_MS : 10000)) return Result.UNAVAILABLE;")
    if src.count("playerView.getVideoSurfaceView()") != 2:
        raise ValueError("Review command view ownership")
    owner = OUTPUT + "playerView)."
    src = src.replace("playerView.getVideoSurfaceView()", owner + "surface()")
    for old, new in (("getVideoTransform()", "transform()"), ("setVideoTransform(", "transform("),
                     ("getVideoAspectRatioOverride()", "aspect()"), ("setVideoAspectRatioOverride(", "aspect(")):
        src = one(src, "playerView." + old, owner + new)
    return src


def background_resume_owner(src):
    # Only the TV source projection gets this observer. The normal pause, same
    # item/player checks and scoped route check are deliberately unchanged.
    stale = "pendingResume = null;"
    if src.count(stale) != 9:
        raise ValueError("Review changed TV pending-resume retirement sites")
    src = src.replace(stale, "takePendingPlaybackResume();")
    consume = "PlaybackResume resume = pendingResume;\n        takePendingPlaybackResume();"
    if src.count(consume) != 2:
        raise ValueError("Review changed TV pending-resume consumption sites")
    src = src.replace(consume, "PlaybackResume resume = takePendingPlaybackResume();")
    src = one(src, """        if (!isFinishing() && current != null && current.getPlayWhenReady() && canResume(current) && current.getCurrentMediaItem() != null) pendingResume = new PlaybackResume(current, current.getCurrentMediaItem(), player().getScopedPlaybackCalls());
        player().pause();""", """        PlaybackResume captured = null;
        if (!isFinishing() && current != null && current.getPlayWhenReady() && canResume(current) && current.getCurrentMediaItem() != null) {
            takePendingPlaybackResume();
            captured = new PlaybackResume(current, current.getCurrentMediaItem(), player().getScopedPlaybackCalls(), this::onBackgroundPlaybackRestarted);
            pendingResume = captured;
        }
        player().pause();
        // Observe only new actions on this exact player, after our own pause.
        if (captured != null && captured.calls() == null && pendingResume == captured) current.addListener(captured);""")
    src = one(src, """    private record PlaybackResume(Player player, MediaItem item, okhttp3.Call.Factory calls) {
        boolean matches(Player current) {""", """    private PlaybackResume takePendingPlaybackResume() {
        PlaybackResume resume = pendingResume;
        pendingResume = null;
        if (resume != null && resume.calls() == null) resume.player().removeListener(resume);
        return resume;
    }

    private void onBackgroundPlaybackRestarted(PlaybackResume resume) {
        // A system MediaSession Play can be followed by Pause before the TV
        // returns. This Activity must not override that last explicit intent.
        if (pendingResume == resume && isNativePlaybackCurrent() && resume.matches(player().getPlayer())) takePendingPlaybackResume();
    }

    private record PlaybackResume(Player player, MediaItem item, okhttp3.Call.Factory calls,
                                  java.util.function.Consumer<PlaybackResume> restarted) implements Player.Listener {
        @Override public void onPlayWhenReadyChanged(boolean playing, int reason) {
            if (playing && reason == Player.PLAY_WHEN_READY_CHANGE_REASON_USER_REQUEST) restarted.accept(this);
        }

        boolean matches(Player current) {""")
    return src



def output(src):
    src = one(src, "MediaController.Listener, Player.Listener, ServiceConnection",
              "MediaController.Listener, DiscMenuController.Listener, ServiceConnection")
    src = one(src, "player().getPlayer().getDiscMenuState()", "discMenu().state()")
    src = one(src, "onDiscMenuStateChanged(current.getDiscMenuState());", "onDiscMenuStateChanged(discMenuState());")
    src = one(src, "!current.getDiscMenuState().navigationPlaybackOngoing", "!discMenuState().navigationPlaybackOngoing")
    # Disc callbacks are now directly delivered by the playback owner, not a private Player.Events flag.
    src = one(src, "Player.EVENT_PLAYBACK_STATE_CHANGED, Player.EVENT_DISC_MENU_STATE_CHANGED, Player.EVENT_MEDIA_ITEM_TRANSITION",
              "Player.EVENT_PLAYBACK_STATE_CHANGED, Player.EVENT_MEDIA_ITEM_TRANSITION")
    src = one(src, "getPlayerView().dispatchDiscMenuTouchEvent(event);", OUTPUT + "getPlayerView()).discTouch(event);")
    for view, count in (("playerView", 1), ("getPlayerView()", 2)):
        for menu in ("null", "discMenu()"):
            old = view + ".setDiscMenuController(" + menu + ");"
            if src.count(old) != count:
                raise ValueError("Review disc view binding")
            src = src.replace(old, OUTPUT + view + ").discMenu(" + menu + ", this);")
    if src.count("playerView.setRender(render);") != 1 or src.count("playerView.setPlayer(player);") != 1:
        raise ValueError("Review render ownership")
    # Only the three TV playback layouts opt out of the built-in video layer.
    layouts = REPO / "app/src/leanback/res/layout"
    for name in ("activity_live", "activity_cast", "activity_video"):
        xml = (layouts / (name + ".xml")).read_text()
        if xml.count("<androidx.media3.ui.PlayerView") != 1 or xml.count('app:surface_type="none"') != 1:
            raise ValueError("Review changed TV PlayerView surface owner: " + name)
    src = one(src, """        Player previous = playerView.getPlayer();
        boolean renderChanged = (playerView.getVideoSurfaceView() instanceof TextureView) != (render == OutputSetting.RENDER_TEXTURE);
        if (previous != null && previous != player && renderChanged) playerView.setPlayer(null);
        playerView.setRender(render);
        playerView.setPlayer(player);""",
              "        " + OUTPUT + "playerView).bind(player, render == OutputSetting.RENDER_TEXTURE, mpvTextureOwner, renewVodItem);")
    src = one(src, "bindPlayerOutput(playerView, player, OutputSetting.getRender());",
              "bindPlayerOutput(playerView, player, OutputSetting.getRender(), "
              "player instanceof androidx.media3.mpvplayer.MpvPlayer, this instanceof VideoActivity);")
    src = one(src, "private static void bindPlayerOutput(PlayerView playerView, Player player, int render)",
              "private static void bindPlayerOutput(PlayerView playerView, Player player, int render, boolean mpvTextureOwner, boolean renewVodItem)")
    src = one(src, "playerView.setPlayer(null);", OUTPUT + "playerView).unbind();")
    src = one(src, "getPlayerView().getVideoSurfaceView()", OUTPUT + "getPlayerView()).surface()")
    for old, new in (("isDebugViewVisible()", "debugVisible()"), ("toggleDebugView()", "toggleDebug()")):
        call = "getPlayerView()." + old
        if src.count(call) != 2:
            raise ValueError("Review debug overlay owner")
        src = src.replace(call, OUTPUT + "getPlayerView())." + new)
    return background_resume_owner(src)


def comments(src):
    # Preserve PlaybackActivity's per-playback Call.Factory identity checks, URI
    # policy and order of operations. Only the former private controller API changes.
    for client, expected in (("OkHttp.player()", 3), ("owned", 1)):
        call = "danmakuController.setOkHttpClient(" + client + ")"
        if src.count(call) != expected:
            raise ValueError("Review changed comment playback scope")
        src = src.replace(call, "danmakuController.setSourceFactory("
                          "new androidx.media3.datasource.okhttp.OkHttpDataSource.Factory(" + client + "))")
    return output(src)


def overlay(src):
    src = one(src, "previous.removeSubtitleView(current);", OUTPUT + "previous).removeSubtitleView(current);")
    return one(src, "view.addSubtitleView(captions);", OUTPUT + "view).addSubtitleView(captions);")


def local_scripts(src):
    # Keep App-side storage, migrations and user selection. Pass only a typed
    # plan snapshot to the player. No wrapper path or script bytes reach libmpv.
    return one(src, "    static synchronized File prepareRunner(Item item, String generation) throws IOException {",
               """    static synchronized androidx.media3.mpvplayer.TvButtons.Entry localPlan(Item item, String generation) throws IOException {
        if (!item.enabled) throw new IOException("Disabled playback action");
        String text = item.command;
        if (!item.isCommand()) {
            migrate(item);
            File source = item.source();
            File folder = new File(new File(Path.tv().getCanonicalFile(), "mpv/lua"), item.id);
            File file = new File(folder, item.fileName);
            if (!file.equals(source.getCanonicalFile()) || !file.isFile()) throw new IOException("Missing local playback action");
            try (InputStream input = new java.io.FileInputStream(file)) {
                text = readText(input);
            }
        }
        return new androidx.media3.mpvplayer.TvButtons.Entry(item.id, generation, item.fileName, text, item.isCommand(), item.automatic);
    }

    static synchronized File prepareRunner(Item item, String generation) throws IOException {""")


def script_session(src):
    src = one(src, "import java.io.File;", "import androidx.media3.mpvplayer.TvButtons;")
    if src.count("Map<File, MpvScripts.Item>") != 2:
        raise ValueError("Review changed script map ownership")
    src = src.replace("Map<File, MpvScripts.Item>", "Map<TvButtons.Entry, MpvScripts.Item>")
    src = one(src, "File file = MpvScripts.prepareStartup(item, generation).getAbsoluteFile();",
              "TvButtons.Entry file = MpvScripts.localPlan(item, generation);")
    src = one(src, "File runnerFile = MpvScripts.prepareRunner(item, runner.generation);",
              "TvButtons.Entry runnerFile = MpvScripts.localPlan(item, runner.generation);")
    src = one(src, "player.loadScript(runnerFile.getAbsolutePath(), runner::onLoaded)",
              "player.tvButtons().loadScript(runnerFile, runner::onLoaded)")
    for action, count in (("setLogListener", 2), ("setStartupScripts", 1), ("getScriptData", 2),
                          ("getInputBindings", 1), ("unloadScript", 2), ("runScriptBinding", 1)):
        anchor = "player." + action + "("
        if src.count(anchor) != count:
            raise ValueError("Changed TV script lifecycle " + action)
        src = src.replace(anchor, "player.tvButtons()." + action + "(")
    src = one(src, "for (Runner runner : runners.values()) runner.release(false);",
              "for (Runner runner : runners.values()) runner.release(true);\n        player.tvButtons().clearStartup();")
    return src


def player_engine(src):
    # The closed HLS helper affected only engine ownership and speculative preload.
    # Route manifests and unknown HTTP types to the owner's Media3 loader.
    src = one(src, "import androidx.media3.exoplayer.hls.CmgConfiguration;",
              "import androidx.media3.exoplayer.source.TvMediaPolicy;")
    src = one(src, "return CmgConfiguration.fromMediaUri(spec.getUri()) != null;",
              """var uri = spec.getUri();
        return TvMediaPolicy.rtsp(uri.getScheme()) ||
                TvMediaPolicy.manifest(uri.getScheme(), uri.getLastPathSegment(), spec.getFormat());""")
    if src.count("isCmg(") != 3:
        raise ValueError("Review engine and preload policy together")
    return src.replace("isCmg(", "requiresSourceOwner(")


def media_item(src):
    src = one(src, "import androidx.media3.common.util.LocalClearKeyLicense;\n", "")
    src = one(src, "UUID scheme = LocalClearKeyLicense.parse(drm.getKey()).isEmpty() ? drm.getUUID() : C.CLEARKEY_UUID;",
              "UUID scheme = drm.getUUID();")
    if src.count(".setAdblock(") != 1:
        raise ValueError("Unexpected TV filtering preference")
    return one(src, """                .setMediaMetadata(spec.getMetadata())
                .setAdblock(Setting.isAdblock())""",
               """                .setMediaMetadata(androidx.media3.exoplayer.source.TvCueParser.snapshot(
                        spec.getMetadata(), Setting.isAdblock()))""")


def module_health(src):
    # The module screen can validate the installed BD-J payload, not claim that
    # a disc's Java application can run in the clean, title-only UDF backend.
    src = one(src, "import androidx.media3.exoplayer.iso.BdjRuntime;\n", "")
    src = one(src, "module == RuntimeModule.BDJ || module == RuntimeModule.MPV ? R.string.module_environment_ready",
              "module == RuntimeModule.MPV ? R.string.module_environment_ready")
    src = one(src, "case BDJ -> BdjRuntime.prepare(getApplication(), signal);",
              """case BDJ -> {
                String revision = module.requireRevision();
                String installed = module.getPackageContext().getApplicationInfo().sourceDir;
                signal.throwIfCanceled();
                module.validate(new File(installed));
                signal.throwIfCanceled();
                RuntimeModule.refresh();
                if (!revision.equals(module.requireRevision()) ||
                        !installed.equals(module.getPackageContext().getApplicationInfo().sourceDir)) {
                    throw new IOException(getApplication().getString(R.string.module_test_changed));
                }
            }""")
    return one(src, "module == RuntimeModule.BDJ ? BdjRuntime.getStatus(getApplication()).restartRequired : module.isRestartRequired()",
               "module.isRestartRequired()")


def secondary_caption_canvas(src):
    before = '''    private void applySecondarySubtitleStyle(SubtitleView subtitleView) {
        SubtitleSetting.applyStyle(subtitleView);
        subtitleView.setBottomPosition(SubtitleSetting.getBottomPosition(true));
    }'''
    after = '''    private void applySecondarySubtitleStyle(SubtitleView subtitleView) {
        SubtitleSetting.applyStyle(subtitleView);
        // This lane already uses an absolute top position via the bottom shift.
        // Do not count the default bottom padding twice for unpositioned text.
        subtitleView.setBottomPaddingFraction(0f);
        subtitleView.setBottomPosition(SubtitleSetting.getBottomPosition(true));
    }'''
    return one(src, before, after)


def subtitle_offset_panel(src):
    src = one(src, """    private Runnable observeSubtitleOffsets() {
        return null;
    }""", """    private Runnable observeSubtitleOffsets() {
        return observedSource instanceof androidx.media3.mpvplayer.MpvPlayer mpv
                ? mpv.observeSubtitleOffsets(this::onSubtitleOffsetsSettled) : null;
    }""")
    src = one(src, "    private boolean released;", "    private boolean released;\n    private long sliderBinding;")
    src = one(src, """    void bind() {
        if (released) return;
""", """    void bind() {
        if (released) return;
        sliderBinding++;
""")
    src = one(src, """        item.slider.addOnChangeListener((slider, value, fromUser) -> {
            if (fromUser) setOffset(Math.round(value), primary);
        });""", """        long owner = sliderBinding;
        item.slider.addOnChangeListener((slider, value, fromUser) -> {
            // A TV slider callback can arrive after changing tabs or rebinding
            // an otherwise identical subtitle track. Never move a hidden control.
            if (fromUser && !released && owner == sliderBinding && slider == item.slider
                    && slider.isAttachedToWindow() && slider.isShown() && slider.isEnabled())
                setOffset(Math.round(value), primary);
        });""")
    return one(src, """    void release() {
        released = true;
""", """    void release() {
        released = true;
        sliderBinding++;
        binding.timeOffset.slider.clearOnChangeListeners();
        binding.secondaryOffset.slider.clearOnChangeListeners();
""")


def local_strm(src):
    return one(src, r'''        return Path.readOrThrow(Path.open(UriUtil.uri(url), "Unable to open STRM file")).split("\\R", 2)[0];''',
               r'''        String target = Path.readOrThrow(Path.open(UriUtil.uri(url), "Unable to open STRM file")).split("\\R", 2)[0];
        // A UTF-8 byte-order mark is file encoding, not part of the playback address.
        return target.startsWith("\uFEFF") ? target.substring(1) : target;''')


def tv_live_child_http_status(src):
    # A built-in Live JSON list can fetch a child M3U after the top-level
    # request succeeded. An error response from that child is not a list.
    src = one(src, "import java.util.HashMap;", "import java.io.IOException;\nimport java.util.HashMap;")
    return one(src, """            if (live.getUrl().startsWith("proxy://") && !response.isSuccessful()) throw new ExtractException(text);
            if (response.isSuccessful()) live.setAuth(Auth.capture(live.getUrl(), headers, response.request().url().toString(), response.request().header(HttpHeaders.AUTHORIZATION)));""",
               """            if (!response.isSuccessful()) {
                if (live.getUrl().startsWith("proxy://")) throw new ExtractException(text);
                throw new IOException();
            }
            live.setAuth(Auth.capture(live.getUrl(), headers, response.request().url().toString(), response.request().header(HttpHeaders.AUTHORIZATION)));""")


def live_config(src):
    src = one(src, "import com.google.gson.JsonObject;", "import com.google.gson.JsonElement;\nimport com.google.gson.JsonObject;")
    # A failed HTTP response must not replace a usable TV catalog, even
    # when the provider returned a syntactically valid cached playlist.
    # Keep explicit JSON errors and deliberately empty 2xx declarations.
    before = '''        String json = content.text();
        if (Json.isObj(json)) return checkJson(config, Json.parse(json).getAsJsonObject(), request);
        return parseText(config, content, request);'''
    after = '''        String json = content.text();
        if (json.trim().isEmpty()) throw new IOException();
        if (Json.isObj(json)) {
            JsonObject object = Json.parse(json).getAsJsonObject();
            if (!content.successful() && !object.has("msg")) throw new IOException();
            return checkJson(config, object, request);
        }
        if (!content.successful()) throw new IOException();
        return parseText(config, content, request);'''
    src = one(src, before, after)
    # Prepare a built-in JSON catalogue without holding the selection lock.
    # Legacy configurations with remote list options or a source module keep
    # their existing load sequence; the normal inline list has neither.
    src = one(src, "    private TextPublication textPublication;",
              "    private TextPublication textPublication;\n    private long catalogOrder;")
    src = one(src, "            textPublication = null;", "            textPublication = null;\n            catalogOrder = 0;")
    src = one(src, "            textPublication = new TextPublication(request, live);",
              "            textPublication = new TextPublication(request, live);\n            catalogOrder = request.order();")
    if src.count("newerTextPublished(request)") != 6:
        raise ValueError("Expected exactly six TV live catalogue ownership checks")
    src = src.replace("newerTextPublished(request)", "newerCatalogPublished(request)")
    src = one(src, """    private boolean newerTextPublished(Read request) {
        return textPublication != null && textPublication.request().order() > request.order();
    }""", """    private boolean newerCatalogPublished(Read request) {
        return catalogOrder > request.order();
    }""")
    src = one(src, "return publishLoad(request.current(), () -> newerCatalogPublished(request)\n                && textPublication.request()",
              "return publishLoad(request.current(), () -> newerCatalogPublished(request)\n                && textPublication != null && textPublication.request()")
    src = one(src, """        parseConfig(config, object);
        return null;
    }

    private Live parseDepot(""", """        if (isInlineCatalog(object)) {
            Live live = publishInlineCatalog(config, object, request);
            maybeBootText(live, request.current());
        } else {
            parseConfig(config, object);
        }
        return null;
    }

    private static boolean isInlineCatalog(JsonObject object) {
        return Json.safeString(object, "spider").isEmpty() && emptyOption(object, "headers")
                && emptyOption(object, "proxy") && emptyOption(object, "rules") && emptyOption(object, "hosts");
    }

    private static boolean emptyOption(JsonObject object, String key) {
        JsonElement value = object.get(key);
        // Placeholders emitted by ordinary JSON serializers are no-op lists.
        // A non-empty list, an external path, null or malformed input still uses the old decoder.
        return value == null || (value.isJsonArray() && value.getAsJsonArray().size() == 0);
    }

    private Live publishInlineCatalog(Config config, JsonObject object, Read request) {
        List<Live> prepared = Json.safeListElement(object, "lives").stream()
                .map(e -> Live.objectFrom(e, "")).distinct().collect(Collectors.toCollection(ArrayList::new));
        Map<String, Live> saved = Live.findAll().stream().collect(Collectors.toMap(Live::getName, Function.identity()));
        prepared.forEach(item -> item.sync(saved.get(item.getName())));
        List<String> nextAds = Json.safeListString(object, "ads");
        return publishLoad(request.current(), () -> {
            if (newerCatalogPublished(request)) return null;
            setRules(new ArrayList<>());
            setAds(nextAds);
            setLives(prepared);
            Live selected = prepared.isEmpty() ? new Live() : prepared.stream()
                    .filter(item -> item.getName().equals(config.getHome())).findFirst().orElse(prepared.get(0));
            applyHome(config, selected, false);
            textPublication = null;
            catalogOrder = request.order();
            return selected;
        });
    }

    private Live parseDepot(""")
    # A retired Live Depot cannot delete history after a newer selection.
    # On success, prune only the resolved Live parent, not a VOD or Wall
    # entry that happens to use the same address.
    return one(src, "        if (publishLoad(request.current(), () -> !newerCatalogPublished(request))) Config.delete(config.getUrl());",
               """        publishLoad(request.current(), () -> {
            if (!newerCatalogPublished(request)) Config.delete(config.getUrl(), LIVE);
            return null;
        });""")


def vod_commit_base(src):
    # TV VOD and Live edits retain a row ID until the new catalogue loads.
    # The prior and current Config can therefore be equal by ID even after a
    # selection change. Serialize persisted selection with the normal load
    # lock; callbacks still run outside it. Wall and shared sources are unchanged.
    before = """        if (config.equals(this.config)) config.update();
        String notice = showNotice == null ? config.getNotice() : null;"""
    after = """        if (config.getType() == VOD || config.getType() == LIVE) {
            synchronized (loadLock) {
                if (Thread.currentThread().isInterrupted() || !current.getAsBoolean()) return;
                if (config.equals(this.config)) config.update();
            }
        } else if (config.equals(this.config)) config.update();
        String notice = showNotice == null ? config.getNotice() : null;"""
    return one(src, before, after)


def vod_selection(src):
    # submitLoad already calls noticeLoad while holding loadLock. Never
    # hold noticeLock while trying to obtain it in the opposite order.
    before = """        synchronized (noticeLock) {
            invalidateLoadSelection();
            this.config = config;
            noticeInvalidatedThrough = ++noticeOrder;
        }
        return this;"""
    after = """        changeLoadSelection(() -> {
            synchronized (noticeLock) {
                this.config = config;
                noticeInvalidatedThrough = ++noticeOrder;
            }
        });
        return this;"""
    src = one(src, before, after)
    src = one(src, """    private VodConfig clear(boolean exiting) {
        invalidateLoadSelection();
        ads = null;
        doh = null;
        home = null;
        wall = null;
        parse = null;
        sites = null;
        flags = null;
        rules = null;
        parses = null;
        if (exiting) BaseLoader.get().destroy();""","""    private VodConfig clear(boolean exiting) {
        // Retire the selection before returning, even if no replacement
        // will be loaded. Keep runtime disposal outside the load monitor.
        changeLoadSelection(() -> {
            ads = null;
            doh = null;
            home = null;
            wall = null;
            parse = null;
            sites = null;
            flags = null;
            rules = null;
            parses = null;
        });
        if (exiting) BaseLoader.get().destroy();""")

    # The recursive direct-catalogue branch changes the selected Config
    # before the normal durable completion. Keep each already-prepared
    # selection/write under its owner; neither network fetch nor runtime
    # work belongs inside the load monitor.
    src = one(src, """    protected void load(Config config) throws Throwable {
        // A successful synchronous load can supersede an older queued async notice.""",
        """    protected void load(Config config) throws Throwable {
        BooleanSupplier owner = loadOwner();
        if (this.config != config || !owner.getAsBoolean()) return;
        loadSynchronously(config, owner);
    }

    @Override
    protected void loadSynchronously(Config config, BooleanSupplier current) throws Throwable {
        // A successful synchronous load can supersede an older queued async notice.""")
    src = one(src, "        readConfig(config);", "        readConfig(config, current);")
    src = one(src, "ParsedNotice result = readConfig(input);", "ParsedNotice result = readConfig(input, isCurrent);")
    src = one(src, "private ParsedNotice readConfig(Config config) throws Throwable {",
                  "private ParsedNotice readConfig(Config config, BooleanSupplier current) throws Throwable {")
    src = one(src, "return checkJson(config, Json.parse(json).getAsJsonObject(), loaded);",
                  "return checkJson(config, Json.parse(json).getAsJsonObject(), loaded, current);")
    src = one(src, "private ParsedNotice checkJson(Config config, JsonObject object, NodeRuntimeApi.LoadedConfig loaded) throws Throwable {",
                  "private ParsedNotice checkJson(Config config, JsonObject object, NodeRuntimeApi.LoadedConfig loaded, BooleanSupplier current) throws Throwable {")
    src = one(src, "return parseDepot(config, items);",
                  "return parseDepot(config, items, current, loaded == null);")
    return one(src, """    private ParsedNotice parseDepot(Config config, List<Depot> items) throws Throwable {
        List<Config> configs = new ArrayList<>();
        for (Depot item : items) configs.add(Config.find(item, VOD));
        Config child = configs.get(0);
        synchronized (noticeLock) {
            this.config = child;
        }
        ParsedNotice result = readConfig(child);
        Config.delete(config.getUrl());
        return result;
    }""", """    private ParsedNotice parseDepot(Config config, List<Depot> items, BooleanSupplier current, boolean direct) throws Throwable {
        List<Config> configs = new ArrayList<>();
        for (Depot item : items) configs.add(direct ? publishLoad(current, () -> Config.find(item, VOD)) : Config.find(item, VOD));
        Config child = configs.get(0);
        Runnable selectChild = () -> {
            synchronized (noticeLock) {
                this.config = child;
            }
        };
        if (direct) publishLoad(current, () -> {
            selectChild.run();
            return null;
        });
        else selectChild.run();
        ParsedNotice result = readConfig(child, current);
        if (direct) publishLoad(current, () -> {
            Config.delete(config.getUrl(), VOD);
            return null;
        });
        else Config.delete(config.getUrl(), VOD);
        return result;
    }""")



def wall_config(src):
    # Leanback-only workspace: do not publish a new file or type until decode
    # and preview creation succeeded for the current selection.
    src = one(src, 'import java.io.FileOutputStream;', """import java.io.FileOutputStream;
import java.io.IOException;
import java.io.UncheckedIOException;
import java.util.function.BooleanSupplier;
import com.github.catvod.utils.Prefers;
import com.fongmi.android.tv.db.AppDatabase;""")
    src = one(src, "    public static WallConfig get() {", """    private boolean manualSelection;
    private volatile Config acceptedWallpaper;

    public static WallConfig get() {""")
    src = one(src, 'get().config(config).load(callback);', 'get().config(config).loadOwned(config, callback);')
    src = one(src, "    public WallConfig init() {", """    /** A user-selected custom wallpaper becomes visible only after its file is accepted. */
    public static void selectCustom(Config selected, Callback callback) {
        WallConfig wall = get();
        if (selected.isEmpty()) {
            wall.clearCustom(callback);
            return;
        }
        wall.changeLoadSelection(() -> {
            wall.config(selected);
            wall.manualSelection = true;
            try {
                wall.loadOwned(selected, callback);
            } finally {
                wall.manualSelection = false;
            }
        });
    }

    /** The normal built-in selection wins over a pending custom import. */
    public void selectBuiltIn() {
        changeLoadSelection(() -> {
            cancel();
            restoreAcceptedWallpaper();
            Setting.putWall(Setting.getWall() == 4 ? 1 : Setting.getWall() + 1);
            Setting.putWallType(0);
        });
        ConfigEvent.wall();
    }

    private void clearCustom(Callback callback) {
        callback.start();
        try {
            changeLoadSelection(() -> {
                cancel();
                Config prior = getConfig();
                int mode = Setting.getWall(), type = Setting.getWallType();
                boolean had = Prefers.getPrefers().contains("config_2");
                String pref = Prefers.getString("config_2");
                try {
                    if (mode == 0) Setting.putWall(1);
                    Setting.putWallType(0);
                    AppDatabase.get().runInTransaction(() -> {
                        if (!prior.isEmpty()) Config.delete(prior.getUrl(), WALL);
                        Prefers.put("config_2", "");
                    });
                    acceptedWallpaper = Config.create(WALL).url("");
                    restoreAcceptedWallpaper();
                } catch (RuntimeException failure) {
                    try {
                        Setting.putWall(mode);
                        Setting.putWallType(type);
                        if (had) Prefers.put("config_2", pref);
                        else Prefers.remove("config_2");
                        restoreAcceptedWallpaper();
                    } catch (RuntimeException rollback) { failure.addSuppressed(rollback); }
                    throw failure;
                }
            });
            ConfigEvent.wall();
            callback.success();
        } catch (RuntimeException failure) {
            callback.error(ResUtil.getString(com.fongmi.android.tv.R.string.error_config_get));
        }
    }

    @Override
    public Config getConfig() {
        Config accepted = acceptedWallpaper;
        return accepted == null ? defaultConfig() : accepted;
    }

    private void restoreAcceptedWallpaper() {
        this.config = getConfig();
        this.sync = !config.isEmpty() && config.getUrl().equals(VodConfig.get().getWall());
    }

    @Override
    protected boolean persistCompletedSelection() {
        return false; // Published with the validated wallpaper pair.
    }

    public WallConfig init() {""")
    src = one(src, "        return config(Config.wall());", """        Config saved = defaultConfig();
        changeLoadSelection(() -> {
            acceptedWallpaper = saved;
            restoreAcceptedWallpaper();
        });
        return this;""")
    src = one(src, "        return Config.wall();", """        // An explicit ordinary clear wins over other unselected history on
        // cold start. Existing installations without that preference keep
        // the latest saved wallpaper selection.
        return Prefers.getPrefers().contains("config_2") && Prefers.getString("config_2").isEmpty()
                ? Config.create(WALL).url("") : Config.wall();""")
    src = one(src, """        this.config = config;
        if (config.isEmpty()) return this;
        this.sync = config.getUrl().equals(VodConfig.get().getWall());
        return this;""", """        changeLoadSelection(() -> {
            this.config = config;
            if (!config.isEmpty()) this.sync = config.getUrl().equals(VodConfig.get().getWall());
        });
        return this;""")
    src = one(src, """    @Override
    protected void load(Config config) throws Throwable {
        File file = Path.wall(0);
        checkUrl(config.getUrl(), file);
        setWallType(file);
        setSnapshot(file);
    }""", """    @Override
    protected void load(Config config) throws Throwable {
        prepareWallpaper(config, loadOwner(), false, false);
    }

    @Override
    protected void loadSynchronously(Config config, BooleanSupplier current) throws Throwable {
        prepareWallpaper(config, current, false, false);
    }

    @Override
    protected NoticeLoad noticeLoad() {
        boolean activateCustom = manualSelection;
        return (config, current) -> {
            prepareWallpaper(config, current, activateCustom, true);
            return null;
        };
    }

    private void prepareWallpaper(Config config, BooleanSupplier current, boolean activateCustom, boolean persist) throws Throwable {
        if (config.isEmpty()) return; // no custom source is an ordinary built-in selection
        File parent = Path.wall(0).getAbsoluteFile().getParentFile();
        if (parent == null || !parent.equals(Path.wallCache().getAbsoluteFile().getParentFile()))
            throw new IOException("Invalid wallpaper destination");
        File source = null, preview = null;
        try {
            source = File.createTempFile("tv-wall-source-", ".tmp", parent);
            preview = File.createTempFile("tv-wall-preview-", ".tmp", parent);
            checkUrl(config.getUrl(), source);
            setSnapshot(source, preview);
            int type = isGif(source) ? 1 : isVideo(source) ? 2 : 0;
            File acceptedSource = source;
            File acceptedPreview = preview;
            publishLoad(current, () -> {
                try {
                    replaceWallpaper(acceptedSource, acceptedPreview, type, activateCustom, config, persist);
                } catch (IOException e) {
                    throw new UncheckedIOException(e);
                }
                return null;
            });
        } catch (Throwable failure) {
            if (current.getAsBoolean() && !Thread.currentThread().isInterrupted()) {
                publishLoad(current, () -> {
                    restoreAcceptedWallpaper();
                    return null;
                });
            }
            throw failure;
        } finally {
            if (preview != null) preview.delete();
            if (source != null) source.delete();
        }
    }

    private void replaceWallpaper(File source, File preview, int type, boolean activateCustom, Config selected, boolean persist) throws IOException {
        File image = Path.wallCache(), media = Path.wall(0);
        File oldImage = null, oldMedia = null;
        boolean imageAttempted = false, mediaAttempted = false;
        boolean keepImageBackup = false, keepMediaBackup = false;
        int oldMode = Setting.getWall(), oldType = Setting.getWallType();
        boolean hadPref = Prefers.getPrefers().contains("config_2");
        String oldPref = Prefers.getString("config_2");
        try {
            oldImage = backupWallpaperFile(image);
            oldMedia = backupWallpaperFile(media);
            imageAttempted = true;
            Path.move(preview, image);
            mediaAttempted = true;
            Path.move(source, media);
            // Automatic source refresh may prepare a custom cache but must
            // never replace the explicitly selected built-in image.
            if (activateCustom || oldMode == 0) Setting.putWallType(type);
            if (activateCustom) Setting.putWall(0);
            if (persist) persistWallpaperSelection(selected);
            acceptedWallpaper = selected;
        } catch (IOException | RuntimeException failed) {
            if (mediaAttempted) {
                try { restoreWallpaperFile(media, oldMedia); }
                catch (IOException | RuntimeException restore) { keepMediaBackup = true; failed.addSuppressed(restore); }
            }
            if (imageAttempted) {
                try { restoreWallpaperFile(image, oldImage); }
                catch (IOException | RuntimeException restore) { keepImageBackup = true; failed.addSuppressed(restore); }
            }
            try {
                Setting.putWall(oldMode);
                Setting.putWallType(oldType);
                if (persist) {
                    if (hadPref) Prefers.put("config_2", oldPref);
                    else Prefers.remove("config_2");
                }
            } catch (RuntimeException restore) { failed.addSuppressed(restore); }
            throw failed;
        } finally {
            if (oldImage != null && !keepImageBackup) oldImage.delete();
            if (oldMedia != null && !keepMediaBackup) oldMedia.delete();
        }
    }

    private void persistWallpaperSelection(Config selected) {
        // Keep a real row ID for active history protection, including a newly
        // validated source. Never insert the provisional row before decode.
        AppDatabase.get().runInTransaction(() -> {
            if (selected.getId() == 0) {
                for (Config row : Config.getAll(WALL)) {
                    if (!selected.getUrl().equals(row.getUrl())) continue;
                    selected.setId(row.getId());
                    if (selected.getName() == null || selected.getName().isEmpty()) selected.name(row.getName());
                    break;
                }
                if (selected.getId() == 0) selected.insert();
                if (selected.getId() <= 0) throw new IllegalStateException("Wallpaper row not saved");
            }
            selected.update();
        });
    }

    private File backupWallpaperFile(File file) throws IOException {
        if (!file.exists()) return null;
        if (!file.isFile()) throw new IOException("Invalid wallpaper destination");
        File backup = File.createTempFile("tv-wall-previous-", ".tmp", file.getAbsoluteFile().getParentFile());
        try {
            Path.writeAtomically(backup, file);
            return backup;
        } catch (IOException | RuntimeException failure) {
            backup.delete();
            throw failure;
        }
    }

    private void restoreWallpaperFile(File target, File backup) throws IOException {
        if (backup == null) Path.deleteIfExists(target);
        else Path.move(backup, target);
    }""")
    src = one(src, """    private void setWallType(File file) {
        Setting.putWallType(0);
        if (isGif(file)) Setting.putWallType(1);
        else if (isVideo(file)) Setting.putWallType(2);
    }

""", '')
    src = one(src, 'private void setSnapshot(File file) throws Throwable {', 'private void setSnapshot(File file, File preview) throws Throwable {')
    src = one(src, """        try (FileOutputStream fos = new FileOutputStream(Path.wallCache())) {
            bitmap.compress(Bitmap.CompressFormat.JPEG, 100, fos);
        } finally {""", """        try (FileOutputStream fos = new FileOutputStream(preview)) {
            if (!bitmap.compress(Bitmap.CompressFormat.JPEG, 100, fos))
                throw new IOException("Unable to prepare wallpaper preview");
            fos.getFD().sync();
        } finally {""")
    return src


def tv_wallpaper_view(src):
    # The TV background view must not leave buffered or paused wallpaper
    # media alive behind another activity or a built-in wallpaper selection.
    src = one(src, '    private ExoPlayer player;', """    private ExoPlayer player;
    private boolean resumed;""")
    src = one(src, """        if (player != null && player.isPlaying()) {
            player.stop();
            player.clearMediaItems();
        }""", """        if (player != null && player.getMediaItemCount() > 0) {
            // A buffered or paused wallpaper still owns a media item and can resume later.
            player.stop();
            player.clearMediaItems();
        }""")
    src = one(src, '        if (isBuiltIn(wall, type)) loadRes(WALL_PAPERS[wall]);', '        if (isBuiltIn(wall)) loadRes(WALL_PAPERS[wall]);')
    src = one(src, """        video.setPlayer(player);
        video.setVisibility(VISIBLE);
        binding.image.setImageDrawable(cache());
        player.setMediaItem(MediaItem.fromUri(Uri.fromFile(file)));
        player.prepare();""", """        video.setPlayer(resumed ? player : null);
        video.setVisibility(VISIBLE);
        binding.image.setImageDrawable(cache());
        player.setMediaItem(MediaItem.fromUri(Uri.fromFile(file)));
        player.setPlayWhenReady(resumed);
        player.prepare();""")
    src = one(src, """        if (drawable != null) binding.image.setImageDrawable(drawable);
        else loadImage();""", """        if (drawable != null) {
            binding.image.setImageDrawable(drawable);
            if (!resumed) drawable.pause();
        } else loadImage();""")
    src = one(src, '        player.setPlayWhenReady(true);', '        player.setPlayWhenReady(false);')
    src = one(src, """    private int getWallColor() {
        int wall = Setting.getWall();
        int type = Setting.getWallType();
        if (isBuiltIn(wall, type)) return WALL_COLORS[wall];""", """    private int getWallColor() {
        int wall = Setting.getWall();
        if (isBuiltIn(wall)) return WALL_COLORS[wall];""")
    src = one(src, """    private boolean isBuiltIn(int wall, int type) {
        return type == TYPE_RES && wall > 0 && wall < WALL_PAPERS.length;
    }""", """    private boolean isBuiltIn(int wall) {
        // Non-zero selections are built-in resources; the custom file lives at index zero.
        return wall > 0 && wall < WALL_PAPERS.length;
    }""")
    src = one(src, """    private static final int TYPE_RES = 0;
""", '')
    src = one(src, """    public void onResume(@NonNull LifecycleOwner owner) {
        if (drawable != null) drawable.start();""", """    public void onResume(@NonNull LifecycleOwner owner) {
        resumed = true;
        if (drawable != null) drawable.start();""")
    src = one(src, """    public void onPause(@NonNull LifecycleOwner owner) {
        if (drawable != null) drawable.pause();""", """    public void onPause(@NonNull LifecycleOwner owner) {
        resumed = false;
        if (drawable != null) drawable.pause();""")
    src = one(src, """    public void onDestroy(@NonNull LifecycleOwner owner) {
        EventBus.getDefault().unregister(this);""", """    public void onDestroy(@NonNull LifecycleOwner owner) {
        resumed = false;
        EventBus.getDefault().unregister(this);""")
    return src


def live_guide_gap_times(src):
    # A calendar gap must not be normalized into an airing at a different
    # wall time. Keep the original earlier-offset behavior for overlaps.
    src = one(src, "import java.time.LocalDateTime;", "import java.time.Instant;\nimport java.time.LocalDateTime;")
    src = one(src, "        if (item.getEndTime() < item.getStartTime()) item.checkDay(zoneId);",
        """        if (item.getEndTime() < item.getStartTime()) {
            var onNextDay = Instant.ofEpochMilli(end).atZone(zoneId).toLocalDateTime().plusDays(1);
            if (zoneId.getRules().getValidOffsets(onNextDay).isEmpty()) return false;
            item.checkDay(zoneId);
        }""")
    return one(src, "            return LocalDateTime.parse(source, fmt).atZone(zoneId).toInstant().toEpochMilli();",
        """            var local = LocalDateTime.parse(source, fmt);
            if (zoneId.getRules().getValidOffsets(local).isEmpty()) return null;
            return local.atZone(zoneId).toInstant().toEpochMilli();""")


def live_guide_single_airing(src):
    # Provider rows can overlap, including a previous day's overnight
    # programme and today's first entry. The existing getInRange and
    # getEpgData already choose the first sorted airing. Only that airing
    # is the current row; explicit replay selection can mark another one.
    return one(src, "        for (EpgData item : getList()) item.setSelected(item.isInRange(now));",
        """        boolean selected = false;
        for (EpgData item : getList()) {
            boolean current = !selected && item.isInRange(now);
            item.setSelected(current);
            selected |= current;
        }""")


def live_guide_click_airing(src):
    # A guide can remain open across the actual programme boundary. Its
    # painted "selected" flag belongs to the earlier snapshot, not the
    # playback decision. Bind the ordinary click to the current cached row
    # and either the active replay airing or the actual first current airing.
    src = one(src, """    public boolean selectEpg(EpgData data, long startPositionMs) {
        Channel channel = state.getChannel();
        if (channel == null || data == null) return false;
        if (data.isSelected()) return requestCatchup(data, startPositionMs);""",
        """    public boolean selectEpg(EpgData data, long startPositionMs) {
        return selectEpg(data, startPositionMs, data != null && data.isSelected());
    }

    private boolean selectEpg(EpgData data, long startPositionMs, boolean sameAiring) {
        Channel channel = state.getChannel();
        if (channel == null || data == null) return false;
        if (sameAiring) return requestCatchup(data, startPositionMs);""")
    src = one(src, """        if (channel == null || state.getChannel() != channel) return;
        // A refresh may have recomputed the live row before the UI callback.
        restoreCatchupSelection(channel);
        LivePlayRequest pending = state.getActiveRequest();
        if (pending != null && !canResumePosition()) {""",
        """        if (channel == null || item == null || state.getChannel() != channel) return;
        EpgData liveAiring;
        synchronized (channel) {
            Epg guide = channel.getData(host.getZoneId());
            // The earlier row click may be delivered after a day/provider refresh.
            if (item.isFuture() || guide.getList().stream().noneMatch(row -> row == item)) return;
            int current = guide.getInRange();
            liveAiring = current >= 0 && current < guide.getList().size() ? guide.getList().get(current) : null;
        }
        LivePlayRequest pending = state.getActiveRequest();
        boolean replay = pending != null && pending.isCatchup()
                && pending.getChannel() == channel && pending.matches(channel);
        EpgData active = replay ? pending.getCatchupData() : liveAiring;
        boolean sameAiring = active != null && (replay ? active.sameAiring(item) : active == item);
        // Restore the actual active airing before deciding whether this click
        // can reuse its playback position, even after a quiet time boundary.
        if (replay) restoreCatchupSelection(channel);
        else if (active == null || !active.isSelected() || item.isSelected() != sameAiring) {
            host.renderEpgSelection(active == null ? new EpgData() : active);
        }
        if (pending != null && !canResumePosition()) {""")
    return one(src, """        selectEpg(item, position);
    }

    public void onEpgChanged(EpgData data) {""", """        selectEpg(item, position, sameAiring);
    }

    public void onEpgChanged(EpgData data) {""")


def live_guide_cache_owner(src):
    # Direct TV service/browse requests enter the same positive HTTP gate as
    # session-owned playback guides. Keep the original client for each route.
    src = one(src, """        if (calls == null) return OkHttp.string(url);
        try (var response = calls.newCall(new okhttp3.Request.Builder().url(url).build()).execute()) {""",
        """        try (var response = (calls == null ? OkHttp.newCall(url)
                : calls.newCall(new okhttp3.Request.Builder().url(url).build())).execute()) {""")
    # The response can already be decoded when the active guide's HTTP
    # client is retired. Let the owner linearize only the short cache write.
    src = one(src, """    public static void getPlaybackEpg(Channel item, ZoneId zoneId, okhttp3.Call.Factory calls, Consumer<Epg> publish) {
        LocalDate date = LocalDate.now(zoneId);""",
        """    public static void getPlaybackEpg(Channel item, ZoneId zoneId, okhttp3.Call.Factory calls, Consumer<Epg> publish) {
        getPlaybackEpg(item, zoneId, calls, publish, Runnable::run);
    }

    public static void getPlaybackEpg(Channel item, ZoneId zoneId, okhttp3.Call.Factory calls,
                                      Consumer<Epg> publish, Consumer<Runnable> commit) {
        LocalDate date = LocalDate.now(zoneId);""")
    src = one(src, "            fetchEpgDay(item, zoneId, date.plusDays(offset), calls);",
        "            fetchEpgDay(item, zoneId, date.plusDays(offset), calls, commit);")
    src = one(src, """    private static void fetchEpgDay(Channel item, ZoneId zoneId, LocalDate dayDate, okhttp3.Call.Factory calls) {
        String date = dayDate.format(Formatters.DATE);""",
        """    private static void fetchEpgDay(Channel item, ZoneId zoneId, LocalDate dayDate, okhttp3.Call.Factory calls) {
        fetchEpgDay(item, zoneId, dayDate, calls, Runnable::run);
    }

    private static void fetchEpgDay(Channel item, ZoneId zoneId, LocalDate dayDate,
                                    okhttp3.Call.Factory calls, Consumer<Runnable> commit) {
        String date = dayDate.format(Formatters.DATE);""")
    return one(src, """        // The source or cached day can change while the response is in flight.
        synchronized (item) {
            if (!source.equals(item.getEpg()) || !key.equals(item.getTvgId())) return;
            // An in-flight response may fill an empty day, never replace existing programmes.
            for (Epg cached : item.getDataList()) {
                if (!cached.equal(date)) continue;
                if (!key.equals(cached.getKey()) || !cached.getList().isEmpty() || day.getList().isEmpty()) return;
            }
            item.setData(day);
        }""",
        """        // Recheck source and cached day only after the guide owner has
        // admitted this short write. HTTP reads and decoding stay outside.
        commit.accept(() -> {
            synchronized (item) {
                if (!source.equals(item.getEpg()) || !key.equals(item.getTvgId())) return;
                // An in-flight response may fill an empty day, never replace existing programmes.
                for (Epg cached : item.getDataList()) {
                    if (!cached.equal(date)) continue;
                    if (!key.equals(cached.getKey()) || !cached.getList().isEmpty() || day.getList().isEmpty()) return;
                }
                item.setData(day);
            }
        });""")


def live_guide_view_owner(src):
    src = one(src, """            LiveApi.getPlaybackEpg(item, zone, owner, update -> App.post(() -> {
                if (guideTicket == ticket && ticket.isCurrent() && playbackEpg == owner) epg.setValue(update);
            }));""",
        """            LiveApi.getPlaybackEpg(item, zone, owner, update -> App.post(() -> {
                if (guideTicket == ticket && ticket.isCurrent() && playbackEpg == owner) epg.setValue(update);
            }), owner::commit);""")
    return one(src, """        synchronized void close() {
            closed = true;
            for (var call : calls) call.cancel();""",
        """        synchronized void commit(Runnable action) {
            if (!closed && !Thread.currentThread().isInterrupted()) action.run();
        }

        synchronized void close() {
            closed = true;
            for (var call : calls) call.cancel();""")


def private_playback_error_fields(src):
    # For the TV build, a playback URL or exception message is not a public
    # diagnostic identifier. Keep error codes, categories and numeric fields.
    src = one(src, """        detail.addProperty("message", limited(message, MAX_TEXT_LENGTH));
        detail.addProperty("messageTruncated", message != null && message.length() > MAX_TEXT_LENGTH);""",
        """        detail.addProperty("message", message == null || message.isEmpty() ? "" : "[redacted]");
        detail.addProperty("messageTruncated", false);""")
    src = one(src, """        body.addProperty("url", limited(url, MAX_URL_LENGTH));
        body.addProperty("urlTruncated", url != null && url.length() > MAX_URL_LENGTH);""",
        """        body.addProperty("url", url == null || url.isEmpty() ? "" : "[redacted]");
        body.addProperty("urlTruncated", false);""")
    # Format.toLogString includes source-provided id, labels and custom data.
    # TV error snapshots retain constrained technical fields, not free text.
    src = one(src, """        String text = Format.toLogString(format);
        body.addProperty("format", limited(text, MAX_TEXT_LENGTH));
        body.addProperty("formatTruncated", text.length() > MAX_TEXT_LENGTH);
        addText(body, "sampleMimeType", format.sampleMimeType);
        addText(body, "codecs", format.codecs);
        addText(body, "language", format.language);""",
        """        body.addProperty("format", "[structured]");
        body.addProperty("formatTruncated", false);
        addText(body, "sampleMimeType", technicalMime(format.sampleMimeType));
        addText(body, "codecs", technicalCodecs(format.codecs));
        addText(body, "language", technicalLanguage(format.language));""")
    return one(src, "    private static void addText(JsonObject body, String name, String value) {",
        """    private static String technicalMime(String value) {
        if (value == null) return null;
        if (value.length() > 64) return "[redacted]";
        String mime = value.toLowerCase(java.util.Locale.ROOT);
        return switch (mime) {
            case "audio/mp4a-latm", "audio/mpeg", "audio/ac3", "audio/eac3", "audio/eac3-joc",
                 "audio/ac4", "audio/vnd.dts", "audio/vnd.dts.hd", "audio/true-hd", "audio/opus",
                 "audio/vorbis", "audio/flac", "audio/raw", "audio/alac", "audio/iamf",
                 "video/avc", "video/hevc", "video/av01", "video/x-vnd.on2.vp8",
                 "video/x-vnd.on2.vp9", "video/dolby-vision", "video/mp4v-es", "video/mpeg2",
                 "video/mpeg", "video/wvc1", "text/vtt", "application/x-subrip",
                 "application/ttml+xml", "application/pgs", "text/x-ssa", "application/dvbsubs",
                 "application/cea-608", "application/cea-708", "application/x-quicktime-tx3g" -> mime;
            default -> "[redacted]";
        };
    }

    private static String technicalCodecs(String value) {
        if (value == null) return null;
        if (value.length() > 96) return "[redacted]";
        String[] entries = value.split(",", -1);
        if (entries.length > 4) return "[redacted]";
        for (int i = 0; i < entries.length; i++) {
            String token = entries[i].trim().toLowerCase(java.util.Locale.ROOT);
            if (!token.matches("[a-z0-9-]{2,12}([.][0-9a-z]{1,8}){0,8}")) return "[redacted]";
            int dot = token.indexOf('.');
            String family = dot < 0 ? token : token.substring(0, dot);
            // Keep family only; never copy a provider's profile/level text.
            entries[i] = switch (family) {
                case "avc1", "avc3", "h264" -> "avc";
                case "hev1", "hvc1", "hevc", "h265" -> "hevc";
                case "dvh1", "dvhe" -> "dolby-vision";
                case "av01", "av1" -> "av1";
                case "vp08", "vp8" -> "vp8";
                case "vp09", "vp9" -> "vp9";
                case "mp4a" -> "mp4a";
                case "ac-3", "ec-3", "ac-4", "dtsc", "dtsh", "dtsl", "dtsx",
                     "opus", "vorbis", "mp3", "flac", "pcm", "alac" -> family;
                default -> "";
            };
            if (entries[i].isEmpty()) return "[redacted]";
        }
        return String.join(",", entries);
    }

    private static String technicalLanguage(String value) {
        if (value == null) return null;
        if (value.length() > 24 || !value.matches("(?i)[a-z]{2,3}(-[a-z]{4})?(-[a-z]{2}|-[0-9]{3})?"))
            return "[redacted]";
        int subtag = value.indexOf('-');
        String primary = (subtag < 0 ? value : value.substring(0, subtag)).toLowerCase(java.util.Locale.ROOT);
        return switch (primary) {
            case "zh", "zho", "chi" -> "zh";
            case "en", "eng" -> "en";
            case "ja", "jpn" -> "ja";
            case "ko", "kor" -> "ko";
            case "es", "spa" -> "es";
            case "fr", "fra", "fre" -> "fr";
            case "de", "deu", "ger" -> "de";
            case "ru", "rus" -> "ru";
            case "pt", "por" -> "pt";
            case "und" -> "und";
            default -> "[redacted]";
        };
    }

    private static void addText(JsonObject body, String name, String value) {""")


def vod_automatic_fallback_policy(src):
    src = one(src, """    private void fallbackToNextLineOrSource() {
        if (!host.isSiteChangeable()) return;""", """    private void fallbackToNextLineOrSource() {
        if (host.isHostFinishing() || !host.isSiteChangeable()) return;""")
    return one(src, """    private boolean fallbackToNextLine() {
        int position = state.getFlagPosition() + 1;
        if (position >= state.getFlags().size()) return false;
        Flag flag = state.getFlags().get(position);
        host.showSwitchLine(flag);
        controller.selectFlag(flag);
        return true;
    }""", """    private boolean fallbackToNextLine() {
        for (int i = state.getFlagPosition() + 1; i < state.getFlags().size(); i++) {
            if (controller.autoSelectMatchingLine(state.getFlags().get(i))) return true;
        }
        return false;
    }""")


def vod_automatic_fallback_player(src):
    return one(src, """    public void selectFlag(Flag item) {
        selectFlag(item, false);
    }""", """    public void selectFlag(Flag item) {
        selectFlag(item, false);
    }

    boolean autoSelectMatchingLine(Flag flag) {
        if (flag.isSelected() || host.isHostFinishing()) return false;
        History history = state.getHistory();
        if (!ownsHistory(history)) return false;
        String label = history.getVodRemarks();
        Episode target = uniqueFallbackEpisode(flag, label);
        if (target == null || target.isSelected()) return false;
        Flag previous = state.getFlag();
        preloader.clear();
        if (host.isHostFinishing() || !ownsHistory(history) || !label.equals(history.getVodRemarks())
                || !state.hasFlags() || state.getFlag() != previous
                || state.getFlags().stream().noneMatch(row -> row == flag)) return true;
        bindFlag(flag);
        if (!ownsFallbackChoice(history, label, flag, target)) return true;
        host.showSwitchLine(flag);
        if (!ownsFallbackChoice(history, label, flag, target)) return true;
        // The stored label can differ only by a verified episode number. Keep
        // the same progression policy as a genuine seamless line change.
        history.setVodRemarks(target.getName());
        selectEpisode(target);
        return true;
    }

    private boolean ownsFallbackChoice(History history, String label, Flag flag, Episode target) {
        return !host.isHostFinishing() && ownsHistory(history)
                && label.equals(history.getVodRemarks()) && state.hasFlags() && state.getFlag() == flag
                && flag.getEpisodes().stream().anyMatch(row -> row == target);
    }

    private static Episode uniqueFallbackEpisode(Flag flag, String label) {
        if (label == null || !visibleFallbackLabel(label)) return null;
        int number = Util.getNumber(label);
        boolean numericAlias = number >= 0 && explicitEpisodeOrdinal(label);
        Episode choice = null;
        int best = 0;
        boolean tied = false;
        for (Episode row : flag.getEpisodes()) {
            if (row.getUrl().isEmpty()) continue;
            if (!visibleFallbackLabel(row.getName())) continue;
            int score = row.getScore(label, number);
            // The existing 100/80 exact-label or episode-number signals are
            // usable. A sole row, an ordinal, or partial text is not proof.
            if (score < 80 || score < best) continue;
            if (score == 80 && (!numericAlias || !explicitEpisodeOrdinal(row.getName()))) continue;
            if (score == best) tied = true;
            else {
                best = score;
                choice = row;
                tied = false;
            }
        }
        return tied ? null : choice;
    }

    private static boolean visibleFallbackLabel(String label) {
        return label.codePoints().anyMatch(c -> !Character.isWhitespace(c) && !Character.isSpaceChar(c));
    }

    private static boolean explicitEpisodeOrdinal(String label) {
        // Using short unqualified episode aliases prevents S09E02 and S01E02
        // from matching just because the generic parser found the same number.
        String text = label.trim();
        return text.length() <= 32
                && text.matches("(?i)(?:(?:episode|ep|e) *[0-9]{1,4}|第 *[0-9]{1,4} *[集話话]|[0-9]{1,4})");
    }""")




def live_empty_guide_retry_data(src):
    return one(src, "    private int width;", """    private int width;

    private static final long TV_EMPTY_GUIDE_TTL_MS = 60_000;
    private transient long nextConfirmedEmptyGuideFetch;

    public boolean hasUsableTvGuide(long now) {
        return !getList().isEmpty() || now < nextConfirmedEmptyGuideFetch;
    }

    public void markConfirmedEmptyTvGuide(long now) {
        if (getList().isEmpty()) nextConfirmedEmptyGuideFetch = now + TV_EMPTY_GUIDE_TTL_MS;
    }""")


def live_empty_guide_retry_api(src):
    src = one(src, """                for (Epg cached : item.getDataList()) {
                    if (!cached.equal(date)) continue;
                    if (!key.equals(cached.getKey()) || !cached.getList().isEmpty() || day.getList().isEmpty()) return;
                }
                item.setData(day);""", """                long now = android.os.SystemClock.elapsedRealtime();
                for (Epg cached : item.getDataList()) {
                    if (!cached.equal(date)) continue;
                    if (!key.equals(cached.getKey()) || !cached.getList().isEmpty()) return;
                    // Don't extend the TTL while the existing empty result is still usable.
                    // Replace it after expiry instead of modifying the old guide instance.
                    if (day.getList().isEmpty() && cached.hasUsableTvGuide(now)) return;
                }
                day.markConfirmedEmptyTvGuide(now);
                item.setData(day);""")
    return one(src, """    private static boolean hasDay(Channel item, String date) {
        return item.getDataList().stream().anyMatch(epg -> epg.equal(date));
    }""", """    private static boolean hasDay(Channel item, String date) {
        long now = android.os.SystemClock.elapsedRealtime();
        return item.getDataList().stream().anyMatch(epg -> epg.equal(date) && epg.hasUsableTvGuide(now));
    }""")




def tv_resume_session_activity(src):
    return one(src, """            if (current.getPlaybackState() == Player.STATE_ENDED && isIsoPlaybackOngoing()) current.setPlayWhenReady(true);
            else player().play();""",
               """            if (current.getPlaybackState() == Player.STATE_ENDED && isIsoPlaybackOngoing()) current.setPlayWhenReady(true);
            else {
                var owner = mService;
                player().play();
                if (resume.calls() == null && mService == owner && isBindingOwner() && isOwner()
                        && resume.matches(current) && resume.pauseRevision() == owner.directSessionPauseRevision()) {
                    owner.observeDirectResume(current, resume.directPlaybackId());
                }
            }""")


def tv_resume_session_service(src):
    # The platform session can keep a stale position across loading changes.
    # Publish at most two genuine return-to-play checkpoints through Media3. Media3
    # reads its own PlayerWrapper position and owns the platform PlaybackState.
    src = one(src, "    private void releaseSession() {", """    private Runnable pendingResumeCheckpoint;

    private void cancelResumeCheckpoint() {
        if (pendingResumeCheckpoint != null) App.removeCallbacks(pendingResumeCheckpoint);
        pendingResumeCheckpoint = null;
    }

    public void observeDirectResume(Player target, String occurrence) {
        if (session == null || player.isReleased() || target != player.getPlayer()
                || occurrence == null || !occurrence.equals(player.getPlaybackId())
                || player.getScopedPlaybackCalls() != null || player.isLive() || hasExternalPlayback()
                || !target.getPlayWhenReady() || !target.isCommandAvailable(Player.COMMAND_GET_CURRENT_MEDIA_ITEM)) return;
        MediaItem item = target.getCurrentMediaItem();
        long position = target.getCurrentPosition();
        if (item == null || position < 0) return;
        long attempt = player.getPlaybackAttempt();
        long revision = directSessionPauseRevision();
        var owner = session;
        cancelResumeCheckpoint();
        pendingResumeCheckpoint = new Runnable() {
            private boolean rechecked;
            private long lastPosition = position;

            @Override public void run() {
                if (pendingResumeCheckpoint != this) return;
                pendingResumeCheckpoint = null;
                if (session != owner || player.isReleased() || target != player.getPlayer()
                        || !occurrence.equals(player.getPlaybackId()) || player.getPlaybackAttempt() != attempt
                        || revision != directSessionPauseRevision() || player.getScopedPlaybackCalls() != null
                        || hasExternalPlayback() || player.isLive() || !target.getPlayWhenReady()
                        || !target.isCommandAvailable(Player.COMMAND_GET_CURRENT_MEDIA_ITEM)
                        || item != target.getCurrentMediaItem()) return;
                // A short initial advance can precede normal playback, or
                // coincide with the first PLAYING notification. Keep one
                // bounded follow-up, including when the first sample moved.
                if (!rechecked) {
                    rechecked = true;
                    pendingResumeCheckpoint = this;
                    App.post(this, 1500);
                }
                if (!target.isPlaying()) return;
                long currentPosition = target.getCurrentPosition();
                if (currentPosition <= lastPosition) return;
                lastPosition = currentPosition;
                Bundle extras = new Bundle(owner.getSessionExtras());
                extras.putLong("com.fingmi593.tv.lastResumeProgressElapsedMs", android.os.SystemClock.elapsedRealtime());
                owner.setSessionExtras(extras);
            }
        };
        App.post(pendingResumeCheckpoint, 1500);
    }

    private void releaseSession() {
        cancelResumeCheckpoint();""")
    return one(src, "    private final Player.Listener listener = new Player.Listener() {", """    private final Player.Listener listener = new Player.Listener() {
        @Override public void onPlayWhenReadyChanged(boolean ready, int reason) {
            if (!ready) cancelResumeCheckpoint();
        }

        @Override public void onPositionDiscontinuity(Player.PositionInfo previous, Player.PositionInfo next, int reason) {
            cancelResumeCheckpoint();
        }
""")


def tv_background_explicit_pause_service(src):
    src = one(src, "    private long navigationGeneration;", """    private long navigationGeneration;
    private long directSessionPauseRevision;

    public long directSessionPauseRevision() {
        return directSessionPauseRevision;
    }""")
    return one(src, """            if (hasExternalPlayback()) dispatchPlayPause(playWhenReady);
            else getPlayer().setPlayWhenReady(playWhenReady);""", """            if (hasExternalPlayback()) dispatchPlayPause(playWhenReady);
            else {
                Player target = getPlayer();
                // A controller can explicitly pause our already auto-paused item.
                // Media3 has no changed-state event in that case.
                if (!playWhenReady && target == player.getPlayer() && player.getScopedPlaybackCalls() == null) {
                    directSessionPauseRevision++;
                }
                target.setPlayWhenReady(playWhenReady);
            }""")


def tv_catalog_playback_lifecycle(src):
    src = one(src, '        return "http".equalsIgnoreCase(scheme) || "https".equalsIgnoreCase(scheme);',
              '        return "http".equalsIgnoreCase(scheme) || "https".equalsIgnoreCase(scheme)\n'
              '                || com.fingmi593.tv.TvPlaybackProxy.accepts(url);')
    # A finishing screen or retired catalog must never claim another TV
    # screen's playback binding, even when its service becomes ready late.
    src = one(src, "        bindPlaybackService();", "        if (!isFinishing() && mayActivatePlayback()) bindPlaybackService();")
    src = one(src, "    private boolean canActivate() {", """    protected boolean mayActivatePlayback() {
        return true;
    }

    private boolean canActivate() {""")
    src = one(src, "return mService != null && !isFinishing() && getLifecycle().getCurrentState().isAtLeast(Lifecycle.State.STARTED);",
                     "return mService != null && !isFinishing() && mayActivatePlayback() && getLifecycle().getCurrentState().isAtLeast(Lifecycle.State.STARTED);")
    return one(src, """        super.onResume();
        claimBinding();""", """        super.onResume();
        if (isFinishing() || !mayActivatePlayback()) return;
        claimBinding();""")


def tv_background_explicit_pause_activity(src):
    src = one(src, """            captured = new PlaybackResume(current, current.getCurrentMediaItem(), player().getScopedPlaybackCalls(), this::onBackgroundPlaybackRestarted);""",
        """            captured = new PlaybackResume(current, current.getCurrentMediaItem(), player().getScopedPlaybackCalls(),
                    mService.directSessionPauseRevision(), this::onBackgroundPlaybackRestarted);""")
    src = one(src, """    private record PlaybackResume(Player player, MediaItem item, okhttp3.Call.Factory calls,
                                  java.util.function.Consumer<PlaybackResume> restarted)""",
        """    private record PlaybackResume(Player player, MediaItem item, okhttp3.Call.Factory calls,
                                  long pauseRevision, java.util.function.Consumer<PlaybackResume> restarted)""")
    return one(src, """            if (!resume.matches(current) || current.getPlayWhenReady() || !canResume(current)) return;
            // A service or profile change can retire the route while the same media is still attached.""",
        """            if (!resume.matches(current) || current.getPlayWhenReady() || !canResume(current)) return;
            if (resume.calls() == null && resume.pauseRevision() != mService.directSessionPauseRevision()) return;
            // A service or profile change can retire the route while the same media is still attached.""")



def tv_direct_resume_content_owner(src):
    # MediaItem.mediaId is the history key of the series, not necessarily
    # its current episode. Equal mediaId/localConfiguration can survive a
    # preloaded episode transition. Keep an ordinary direct resume decision
    # with the logical playback identity captured at pause.
    src = one(src, """            captured = new PlaybackResume(current, current.getCurrentMediaItem(), player().getScopedPlaybackCalls(),
                    mService.directSessionPauseRevision(), this::onBackgroundPlaybackRestarted);""",
              """            var calls = player().getScopedPlaybackCalls();
            captured = new PlaybackResume(current, current.getCurrentMediaItem(), calls,
                    mService.directSessionPauseRevision(), calls == null ? player().getPlaybackId() : null,
                    this::onBackgroundPlaybackRestarted);""")
    src = one(src, "                                  long pauseRevision, java.util.function.Consumer<PlaybackResume> restarted)",
              "                                  long pauseRevision, String directPlaybackId, java.util.function.Consumer<PlaybackResume> restarted)")
    return one(src, "            if (resume.calls() == null && resume.pauseRevision() != mService.directSessionPauseRevision()) return;",
               """            if (resume.calls() == null && (resume.pauseRevision() != mService.directSessionPauseRevision()
                    || !Objects.equals(resume.directPlaybackId(), player().getPlaybackId()))) return;""")



def tv_incognito_history_order(src):
    src = one(src, "        if (Setting.isIncognito()) history.delete();",
              "        if (Setting.isIncognito()) forgetIncognitoHistory(history);")
    src = one(src, """        Task.executeSerial(() -> {
            copy.merge().save();
            if (exit) RefreshEvent.history();
        });""", """        writeHistory(copy, exit, true);""")
    write = """        Task.executeSerial(() -> {
            copy.save();
            if (exit) RefreshEvent.history();
        });"""
    if src.count(write) != 2:
        raise ValueError("Review ordinary TV and disc visit writes")
    src = src.replace(write, "        writeHistory(copy, exit, false);")
    src = one(src, """        Task.executeSerial(() -> {
            copy.save();
            if (refresh) RefreshEvent.history();
        });""", """        writeHistory(copy, refresh, false);""")
    return one(src, """public class VodHistoryPolicy {
""", """public class VodHistoryPolicy {

    private record HistoryWriteKey(int cid, String item) {}
    private static final class HistoryWriteFence {
        int pending;
        boolean retired;
    }
    private static final java.util.Map<HistoryWriteKey, HistoryWriteFence> historyWrites = new java.util.HashMap<>();

    private static HistoryWriteKey writeKey(History history) {
        return new HistoryWriteKey(history.getCid(), history.getKey());
    }

    private static void forgetIncognitoHistory(History history) {
        HistoryWriteFence previous;
        synchronized (historyWrites) {
            previous = historyWrites.remove(writeKey(history));
        }
        if (previous == null) {
            history.delete();
            return;
        }
        // Only writes for this exact history row share this fence.
        // An in-progress write finishes before the existing immediate
        // deletion; queued older writes cannot resurrect the forgotten row.
        synchronized (previous) {
            previous.retired = true;
            history.delete();
        }
    }

    private static void retireHistoryWrite(HistoryWriteKey key, HistoryWriteFence fence) {
        synchronized (historyWrites) {
            if (--fence.pending == 0) historyWrites.remove(key, fence);
        }
    }

    private static void writeHistory(History snapshot, boolean refresh, boolean merge) {
        HistoryWriteKey key = writeKey(snapshot);
        HistoryWriteFence fence;
        synchronized (historyWrites) {
            fence = historyWrites.computeIfAbsent(key, ignored -> new HistoryWriteFence());
            fence.pending++;
        }
        try {
            Task.executeSerial(() -> {
                try {
                    synchronized (fence) {
                        if (fence.retired) return;
                        if (merge) snapshot.merge().save();
                        else snapshot.save();
                    }
                    if (refresh) RefreshEvent.history();
                } finally {
                    retireHistoryWrite(key, fence);
                }
            });
        } catch (java.util.concurrent.RejectedExecutionException rejected) {
            retireHistoryWrite(key, fence);
            throw rejected;
        }
    }
""")


def tv_history_replace_owner(src):
    return one(src, """        history.replace(newKey);
        Keep.replace(oldKey, newKey);""", """        history.withHistoryStore(() -> {
            VodHistoryPolicy.forgetHistory(history);
            history.setKey(newKey);
            Keep.replace(oldKey, newKey);
            return true;
        });""")


def tv_history_write_ownership(src):
    src = one(src, "        if (Setting.isIncognito()) forgetIncognitoHistory(history);",
              "        if (Setting.isIncognito()) forgetHistory(history);")
    src = one(src, "    private static void forgetIncognitoHistory(History history) {",
              """    public static History forgetHistory(History history) {
        history.withHistoryStore(() -> {
            forgetCurrentHistory(history);
            return true;
        });
        return history;
    }

    private static void forgetCurrentHistory(History history) {""")
    # Actual store ownership must be rechecked at write execution, not just
    # enqueue. Copy preserves its original store token.
    src = one(src, """                    synchronized (fence) {
                        if (fence.retired) return;
                        if (merge) snapshot.merge().save();
                        else snapshot.save();
                    }
                    if (refresh) RefreshEvent.history();""", """                    boolean written = snapshot.withHistoryStore(() -> {
                        synchronized (fence) {
                            if (fence.retired) return false;
                            if (merge) snapshot.merge().save();
                            else snapshot.save();
                            return true;
                        }
                    });
                    if (written && refresh) RefreshEvent.history();""")
    src = one(src, "        HistoryWriteKey key = writeKey(snapshot);", """        if (!snapshot.ownsHistoryStore()) return;
        HistoryWriteKey key = writeKey(snapshot);""")
    # A normal new detail request needs the restored row, not an old in-memory
    # visit carried across a completed restore.
    return one(src, "        if (history == null) {", """        if (history != null && !history.ownsHistoryStore()) history = null;
        if (history == null) {""")


def tv_vod_ordinary_status(src):
    src = one(src, """            String json = node ? loaded.json() : Decoder.getJson(UrlUtil.convert(config.getUrl()), TAG);""",
        """            Decoder.Content response = node ? null : Decoder.load(UrlUtil.convert(config.getUrl()), TAG);
            String json = node ? loaded.json() : response.text();""")
    return one(src, """            return checkJson(config, Json.parse(json).getAsJsonObject(), loaded, current);""",
        """            JsonObject object = Json.parse(json).getAsJsonObject();
            // A server-side HTTP failure may carry syntactically valid stale
            // data. Do not let ordinary failed catalogues choose a profile.
            // Keep the existing explicit provider message error path.
            if (!node && !response.successful() && !object.has("msg")) throw new java.io.IOException();
            return checkJson(config, object, loaded, current);""")



def tv_ordinary_vod_live_sync(live):
    return one(live, "    private Live parseDepot(", """    private record VodLiveHandoff(Live selected, BooleanSupplier current) { }

    boolean adoptOrdinaryVodLives(Config vod, JsonObject object, BooleanSupplier vodCurrent) {
        if (!isInlineCatalog(object)) return false;
        if (!vodCurrent.getAsBoolean()) return true;
        BooleanSupplier priorLive = loadOwner();
        long order = readOrder.incrementAndGet();
        List<Live> prepared = null;
        if (needSync(vod.getUrl())) {
            prepared = Json.safeListElement(object, "lives").stream()
                    .map(e -> Live.objectFrom(e, "")).distinct().collect(Collectors.toCollection(ArrayList::new));
            Map<String, Live> items = Live.findAll().stream().collect(Collectors.toMap(Live::getName, Function.identity()));
            prepared.forEach(live -> live.sync(items.get(live.getName())));
        }
        List<Live> ready = prepared;
        VodLiveHandoff active = publishLoad(() -> true, () -> {
            if (!vodCurrent.getAsBoolean()) return null;
            // Keep the linked source available in Live history without choosing it.
            Config linked = Config.find(vod, LIVE).save();
            if (ready == null || !priorLive.getAsBoolean() || !needSync(vod.getUrl())
                    || catalogOrder > order || !vodCurrent.getAsBoolean()) return null;
            // Persisting the regular Live selection and replacing the visible rows
            // must be one Live-owned operation, not config().parse() on two owners.
            config(linked.update());
            setLives(ready);
            Live selected = ready.isEmpty() ? new Live() : ready.stream()
                    .filter(item -> item.getName().equals(linked.getHome())).findFirst().orElse(ready.get(0));
            applyHome(linked, selected, false);
            textPublication = null;
            catalogOrder = order;
            return new VodLiveHandoff(selected, currentLoad(linked));
        });
        if (active != null) maybeBootText(active.selected(), active.current());
        return true;
    }

    private Live parseDepot(""")


def tv_vod_live_handoff(src):
    src = one(src, "        ParsedNotice result = parseConfig(config, object);",
              "        ParsedNotice result = parseConfig(config, object, loaded == null, current);")
    src = one(src, """    private ParsedNotice parseConfig(Config config, JsonObject object) {
        initList(object);
        initLive(config, object);""", """    private ParsedNotice parseConfig(Config config, JsonObject object, boolean ordinary, BooleanSupplier current) {
        initList(object);
        initLive(config, object, ordinary, current);""")
    return one(src, """    private void initLive(Config config, JsonObject object) {
        if (Json.isEmpty(object, "lives")) return;
        Config temp""", """    private void initLive(Config config, JsonObject object, boolean ordinary, BooleanSupplier current) {
        if (Json.isEmpty(object, "lives")) return;
        if (ordinary && LiveConfig.get().adoptOrdinaryVodLives(config, object, current)) return;
        Config temp""")


def tv_direct_vod_option_publication(src):
    # Ordinary URL options can be overtaken by another selection while
    # reading a linked list. Retain the established read/apply order as
    # later reads may rely on an earlier header or proxy; never hold the
    # selection lock across fetching or decoding an options document.
    src = one(src, """        initList(object);
        initLive(config, object, ordinary, current);""", """        if (ordinary) initOwnedOptions(object, current);
        else initList(object);
        initLive(config, object, ordinary, current);""")
    # A plain inline catalogue still has a second publication boundary after
    # the option reads and optional linked Live state. A retired whole source
    # must not replace the current site's home/parse or wallpaper metadata.
    # No external spider loading is brought into the selection lock.
    src = one(src, """        initLive(config, object, ordinary, current);
        initWall(config, object);""", """        initLive(config, object, ordinary, current);
        if (ordinary && Json.safeString(object, "spider").isEmpty())
            return publishLoad(current, () -> publishCatalogue(config, object));
        return publishCatalogue(config, object);
    }

    private ParsedNotice publishCatalogue(Config config, JsonObject object) {
        initWall(config, object);""")
    return one(src, "    private void initList(JsonObject object) {", """    private void initOwnedOptions(JsonObject object, BooleanSupplier current) {
        var headers = Header.arrayFrom(fetchArray(object, "headers"));
        applyOption(current, () -> setHeaders(headers));
        var proxy = Proxy.arrayFrom(fetchArray(object, "proxy"));
        applyOption(current, () -> setProxy(proxy));
        var rules = Rule.arrayFrom(fetchArray(object, "rules"));
        applyOption(current, () -> setRules(rules));
        var doh = Doh.arrayFrom(fetchArray(object, "doh"));
        applyOption(current, () -> setDoh(doh));
        var flags = Json.safeListString(object, "flags");
        applyOption(current, () -> setFlags(flags));
        var hosts = Json.safeListString(object, "hosts");
        applyOption(current, () -> setHosts(hosts));
        var ads = Json.safeListString(object, "ads");
        applyOption(current, () -> setAds(ads));
    }

    private void applyOption(BooleanSupplier current, Runnable publication) {
        publishLoad(current, () -> {
            publication.run();
            return null;
        });
    }

    private void initList(JsonObject object) {""")


def vod_detail_preload_owner(src):
    # A normal detail refresh may replace the episode ordering while the
    # original player is still active. Cancel its old adjacent queue first;
    # a late preload result must not jump over a newly inserted episode.
    src = one(src, """    private void detailLoaded(Vod item) {
        VodPlayRequest activeRequest = state.getActiveRequest();
        History history = applyDetail(item);
        if (state.hasFlags()) restoreDetail(activeRequest, history);
        else if (!host.getVodPlayId().isEmpty()) showMissingEpisode(history, R.string.error_episode_not_found);
        else fallbackPolicy.emptyFlag();
    }""", """    private void detailLoaded(Vod item) {
        VodPlayRequest activeRequest = state.getActiveRequest();
        boolean continuing = activeRequest != null && state.getPlayingRequest() == activeRequest;
        if (continuing) preloader.clear();
        History history = applyDetail(item);
        if (state.hasFlags()) restoreDetail(activeRequest, history);
        else if (!host.getVodPlayId().isEmpty()) showMissingEpisode(history, R.string.error_episode_not_found);
        else fallbackPolicy.emptyFlag();
        // reverseEpisode already rebuilds the queue for reverse display.
        // Otherwise restart only for the exact still-selected playing item.
        if (continuing && !history.isRevSort() && state.getPlayingRequest() == activeRequest
                && !host.isHostFinishing() && host.hasPlaybackSession() && state.hasEpisode()
                && activeRequest.matches(host.getVodKey(), state.getFlag(), state.getEpisode()))
            preloader.update(state.getQuality());
    }""")
    src = one(src, "    private boolean manualEndingTriggered;",
        """    private boolean manualEndingTriggered;
    private DeferredCatalogueDetail deferredCatalogueDetail;
    private record DeferredCatalogueDetail(VodPlayRequest request, VodDetailResult detail) {}""")
    # An Exo queue can already have advanced before the normal discontinuity
    # callback reaches the controller. Do not discard that live media owner.
    src = one(src, """        if (detail == null || !detail.matches(host.getVodKey(), host.getVodId())) return;
        Result result = detail.result();""",
        """        if (detail == null || !detail.matches(host.getVodKey(), host.getVodId())) return;
        if (host.hasUncommittedCataloguePreload()) {
            var pending = state.getPreload();
            deferredCatalogueDetail = pending != null && !pending.isPending()
                    ? new DeferredCatalogueDetail(pending.request(), detail) : null;
            return;
        }
        deferredCatalogueDetail = null;
        Result result = detail.result();""")
    src = one(src, """        publishPlaybackMetadata(episode);
        preloader.update(preload.result());
    }""",
        """        publishPlaybackMetadata(episode);
        preloader.update(preload.result());
        DeferredCatalogueDetail deferred = deferredCatalogueDetail;
        if (deferred == null || deferred.request() != request || state.getPlayingRequest() != request) {
            deferredCatalogueDetail = null;
        } else {
            // The manager still has normal post-transition work to finish.
            // Replay on the next UI turn, and only if nothing replaced this token.
            com.fongmi.android.tv.App.post(() -> {
                if (deferredCatalogueDetail != deferred) return;
                deferredCatalogueDetail = null;
                if (state.getPlayingRequest() == request && !host.isHostFinishing())
                    onDetailResult(deferred.detail());
            });
        }
    }""")
    for method in ("public void reset()", "public void requestDetail()", "public void redirectPush(String url)",
                   "public void selectEpisode(Episode item)", "private void requestPlayer(Flag flag, Episode episode, long startPositionMs)"):
        src = one(src, "    " + method + " {", "    " + method + " {\n        deferredCatalogueDetail = null;")
    return src


def vod_catalogue_host(src):
    return one(src, "    void clearPreload();", """    void clearPreload();

    default boolean hasUncommittedCataloguePreload() {
        return false;
    }""")


def vod_catalogue_manager(src):
    return one(src, "    public void clearPreload() {", """    public boolean hasUncommittedCataloguePreload() {
        return queuedPreload != null && engine instanceof ExoPlayerEngine exo && exo.isCurrentPreload();
    }

    public void clearPreload() {""")



def tv_backup_source_base(src):
    # A valid restored source archive is a normal source ownership boundary.
    # All three short source-publication locks follow the existing VOD ->
    # Live -> Wall order; no network read or new source load runs here.
    # A failed database restore leaves the previous request identity intact.
    src = one(src, """        } else if (config.equals(this.config)) config.update();
        String notice = showNotice""", """        } else {
            synchronized (loadLock) {
                if (Thread.currentThread().isInterrupted() || !current.getAsBoolean()) return;
                if (config.equals(this.config)) config.update();
            }
        }
        String notice = showNotice""")
    if src.count("if (config.equals(this.config)) config.update();") != 2:
        raise ValueError("Expected both ordinary TV durable selection branches")
    src = src.replace("if (config.equals(this.config)) config.update();",
                      "if (persistCompletedSelection() && config.equals(this.config)) config.update();")
    src = one(src, "    private void markLoadCompleted(int id, Object selection) {", """    /** Wallpaper publishes its validated file pair and durable selection together. */
    protected boolean persistCompletedSelection() {
        return true;
    }

    private void markLoadCompleted(int id, Object selection) {""")
    return one(src, """    /** Retire readiness when a source selection is reset or replaced outside the task queue. */""", """    protected static void restoreSelections(Runnable restore) {
        BaseConfig vod = VodConfig.get(), live = LiveConfig.get(), wall = WallConfig.get();
        synchronized (vod.loadLock) {
            synchronized (live.loadLock) {
                synchronized (wall.loadLock) {
                    restore.run();
                    vod.invalidateLoadSelection();
                    live.invalidateLoadSelection();
                    wall.invalidateLoadSelection();
                }
            }
        }
    }

    /** Retire readiness when a source selection is reset or replaced outside the task queue. */""")


def tv_vod_backup_source(src):
    return one(src, "    public VodConfig init() {", """    public static void restoreSourceState(Runnable restore) {
        restoreSelections(restore);
    }

    public VodConfig init() {""")


def tv_live_depot_restore(src):
    # Creating a Depot's child history entry is a database publication too.
    # A request retired by another selection or a successful restore must
    # never reinsert that old history row after the boundary.
    return one(src, "        for (Depot item : items) configs.add(Config.find(item, LIVE));", """        for (Depot item : items) {
            Config child = publishLoad(request.current(), () ->
                    newerCatalogPublished(request) ? null : Config.find(item, LIVE));
            if (child == null) return null;
            configs.add(child);
        }""")


def tv_live_station_base(src):
    # Source identity survives a cancellation of the current HTTP task, but
    # not a changed selection or a successful profile restore.
    return one(src, "    /** Publish only already prepared source state, serialized with cancellation/submission. */", """    protected final BooleanSupplier selectionOwner() {
        synchronized (loadLock) {
            Object selection = loadSelection;
            return () -> loadSelection == selection;
        }
    }

    /** Publish only already prepared source state, serialized with cancellation/submission. */""")


def tv_live_station_owner(src):
    src = one(src, "    private Live home;", """    private Live home;
    private BooleanSupplier homeSelection;""")
    src = one(src, "            home = null;", """            home = null;
            homeSelection = null;""")
    src = one(src, """    public void setKeep(Channel channel) {
        if (home != null && !channel.getGroup().isHidden()) home.keep(channel).save();
    }""", """    public void setKeep(Channel channel) {
        if (channel == null) return;
        Group group = channel.getGroup();
        if (group == null || group.isHidden()) return;
        // An old visible controller can still refresh between worker
        // publication of B and the normal UI reset. Groups from distinct
        // feeds may compare equal by title. Only the actual published list
        // and still-current selection may update its own last station.
        try {
            publishLoad(() -> true, () -> {
                Live current = home;
                if (current != null && homeSelection != null && homeSelection.getAsBoolean()) {
                    for (Group owned : new ArrayList<>(current.getGroups())) {
                        if (owned != group) continue;
                        current.keep(channel).save();
                        break;
                    }
                }
                return null;
            });
        } catch (java.util.concurrent.CancellationException retired) {
            // A retired caller cannot write the bookmark. Normal playback
            // selection and error handling remain with its existing owner.
        }
    }""")
    src = one(src, """    private void applyHome(Config config, Live live, boolean save) {
        home = live;
        home.setSelected(true);
        config.setHome(home.getName());
        if (save) config.save();
        getLives().forEach(item -> item.setSelected(home));
    }""", """    private void applyHome(Config config, Live live, boolean save) {
        publishLoad(() -> true, () -> {
            home = live;
            homeSelection = selectionOwner();
            home.setSelected(true);
            config.setHome(home.getName());
            if (save) config.save();
            getLives().forEach(item -> item.setSelected(home));
            return null;
        });
    }""")
    return src


def tv_history_store_owner(src):
    # Room and Gson both ignore transient fields. This is an in-memory
    # ownership token, not an archive or schema change.
    src = one(src, "    private transient long saveTime;", """    private transient long saveTime;
    private static final java.util.concurrent.locks.ReentrantReadWriteLock historyStore =
            new java.util.concurrent.locks.ReentrantReadWriteLock();
    private static volatile Object currentStore = new Object();
    private transient Object store = currentStore;

    /** A visible TV source-history list belongs to one restored database state. */
    public static final class StoreAccess {
        private final Object owner = currentStore;

        public boolean isCurrent() {
            return owner == currentStore;
        }

        public boolean use(java.util.function.BooleanSupplier action) {
            return withHistoryStore(owner, action);
        }
    }

    public static StoreAccess captureStoreAccess() {
        return new StoreAccess();
    }

    public boolean ownsHistoryStore() {
        return store == currentStore;
    }

    public boolean withHistoryStore(java.util.function.BooleanSupplier action) {
        return withHistoryStore(store, action);
    }

    private static boolean withHistoryStore(Object owner, java.util.function.BooleanSupplier action) {
        var lock = historyStore.readLock();
        lock.lock();
        try {
            return owner == currentStore && action.getAsBoolean();
        } finally {
            lock.unlock();
        }
    }

    public static void restoreHistoryStore(Runnable transaction) {
        var lock = historyStore.writeLock();
        lock.lock();
        try {
            transaction.run();
            currentStore = new Object();
        } finally {
            lock.unlock();
        }
    }

    public void clearOwnedStore() {
        Object owner = store;
        int cid = getCid();
        Task.executeSerial(() -> withHistoryStore(owner, () -> {
            delete(cid);
            return true;
        }));
    }""")
    return one(src, "        History item = new History();", """        History item = new History();
        item.store = store;""")


def tv_history_store_backup(src):
    src = one(src, "        database.runInTransaction(() -> {", "        History.restoreHistoryStore(() -> database.runInTransaction(() -> {")
    return one(src, "            database.getHistoryDao().insertOrUpdate(getHistory());\n        });",
               "            database.getHistoryDao().insertOrUpdate(getHistory());\n        }));")


def tv_backup_integrity(src):
    # Both official 563 and 593 Backup.create emit these five persisted
    # tables and the preference map. Missing arrays must not mean
    # "delete every row" when the archive is supposed to be a full backup.
    src = one(src, """        Backup backup = new Backup();
        backup.setPrefers(Prefers.getPrefers().getAll());
        backup.setSite(AppDatabase.get().getSiteDao().findAll());
        backup.setLive(AppDatabase.get().getLiveDao().findAll());
        backup.setKeep(AppDatabase.get().getKeepDao().findAll());
        backup.setConfig(AppDatabase.get().getConfigDao().findAll());
        backup.setHistory(AppDatabase.get().getHistoryDao().findAll());
        return backup;""", """        Backup backup = new Backup();
        AppDatabase database = AppDatabase.get();
        database.runInTransaction(() -> {
            backup.setPrefers(new HashMap<>(Prefers.getPrefers().getAll()));
            backup.setSite(database.getSiteDao().findAll());
            backup.setLive(database.getLiveDao().findAll());
            backup.setKeep(database.getKeepDao().findAll());
            backup.setConfig(database.getConfigDao().findAll());
            backup.setHistory(database.getHistoryDao().findAll());
        });
        return backup;""")
    src = one(src, "    public void restore() {", """    private record ConfigKey(int type, String url) {}

    private static <T> boolean uniqueRows(List<T> rows, java.util.function.Function<T, String> key) {
        java.util.HashSet<String> seen = new java.util.HashSet<>();
        for (T row : rows) {
            if (row == null) return false;
            String id = key.apply(row);
            if (id == null || !seen.add(id)) return false;
        }
        return true;
    }

    public boolean isRestorableArchive() {
        if (config == null || config.isEmpty() || site == null || live == null ||
                keep == null || history == null || prefers == null) return false;
        // Config.update writes URL strings. A different type silently loses
        // the selected source when Prefers.getString falls back on cold start.
        for (int type = 0; type <= 2; type++) {
            String key = "config_" + type;
            if (prefers.containsKey(key) && !(prefers.get(key) instanceof String)) return false;
        }
        java.util.HashSet<Integer> ids = new java.util.HashSet<>();
        java.util.HashSet<ConfigKey> keys = new java.util.HashSet<>();
        for (Config row : config) {
            if (row == null || row.getId() <= 0 || row.getType() < 0 || row.getType() > 2 ||
                    row.getUrl() == null || row.getUrl().trim().isEmpty() ||
                    !ids.add(row.getId()) || !keys.add(new ConfigKey(row.getType(), row.getUrl()))) return false;
        }
        // Do not infer that a history/keep must have a strictly positive
        // catalog ID: local playback and historical records are legitimate.
        // The database's real primary keys, rather than display names, must
        // however be present and unique in a full archive.
        return uniqueRows(site, Site::getKey) && uniqueRows(live, Live::getName) &&
                uniqueRows(keep, Keep::getKey) && uniqueRows(history, History::getKey);
    }

    public void restore() {
        if (!isRestorableArchive()) throw new IllegalArgumentException("Invalid TV backup");""")
    src = one(src, "public class Backup {", """public class Backup {

    @SerializedName("tvImports")
    private com.google.gson.JsonElement tvImports;""")
    src = one(src, "        return backup;", """        if (backup.isRestorableArchive()) {
            backup.tvImports = com.fingmi593.tv.TvSourceArchive.capture(backup.getConfig());
        }
        return backup;""")
    src = one(src, """        AppDatabase database = AppDatabase.get();
        History.restoreHistoryStore(""", """        com.fingmi593.tv.TvSourceArchive.restore(tvImports, getConfig(), getPrefers(), values -> {
            if (!isRestorableArchive()) throw new IllegalArgumentException("Conflicting restored sources");
            com.fingmi593.tv.TvRestorePreferences.run(values, this::restoreTables);
        });
    }

    private void restoreTables(Runnable commitPreferences) {
        AppDatabase database = AppDatabase.get();
        History.restoreHistoryStore(""")
    start = src.index("        }));", src.index("    private void restoreTables("))
    end = src.index("    public List<Site> getSite()", start)
    if "getPrefers().forEach(Backup::restorePreference);" not in src[start:end]:
        raise ValueError("Review TV preference restore owner")
    return src[:start] + """            commitPreferences.run();
        }));
    }

""" + src[end:]


def tv_backup_manager_integrity(src):
    src = one(src, "            boolean success = save();", """            boolean success;
            try {
                success = save();
            } catch (RuntimeException error) {
                Log.w(TAG, "Backup save failed (" + error.getClass().getSimpleName() + ")");
                success = false;
            }""")
    src = one(src, "        return !backup.getConfig().isEmpty() && Archive.gzipCompress(",
              "        return backup.isRestorableArchive() && Archive.gzipCompress(")
    return one(src, "        boolean valid = !backup.getConfig().isEmpty();",
               "        boolean valid = backup.isRestorableArchive();")


def tv_backup_selection_owner(src):
    # BackupManager's ordinary TV worker already serializes save and restore.
    # Keep the daily pathname/retention and archive validation unchanged;
    # associate displayed rows with the occurrence and validate inside the
    # same serial queue before restoring or deleting.
    src = one(src, '    private static final int MAX_BACKUPS = 7;',
              """    private static final int MAX_BACKUPS = 7;
    private static final java.util.concurrent.atomic.AtomicLong backupRevision = new java.util.concurrent.atomic.AtomicLong();""")
    src = one(src, """        return backup.isRestorableArchive() && Archive.gzipCompress(backup.toString().getBytes(StandardCharsets.UTF_8), file);""",
              """        if (!backup.isRestorableArchive()) return false;
        byte[] payload = backup.toString().getBytes(StandardCharsets.UTF_8);
        boolean saved = payload.length <= MAX_ARCHIVE_BYTES && !Thread.currentThread().isInterrupted()
                && Archive.gzipCompress(payload, file);
        if (saved) backupRevision.incrementAndGet();
        return saved;""")
    src = one(src, """    private static boolean restore(File file) {
        Backup backup = Backup.objectFrom(Archive.readGzip(file));""", """    private static boolean restore(File file) {
        return restoreArchive(file, null);
    }

    private static boolean restoreArchive(File file, TvBackupSelection selection) {
        Backup backup = Backup.objectFrom(readArchive(file));""")
    src = one(src, "        if (valid) VodConfig.restoreSourceState(backup::restore);", """        if (valid) VodConfig.restoreSourceState(() -> {
            // Decoding and waiting on source locks can outlive the displayed occurrence.
            if (Thread.currentThread().isInterrupted()
                    || (selection != null && !selection.matches(backupRevision.get()))) {
                throw new java.util.concurrent.CancellationException();
            }
            backup.restore();
        });""")
    src = one(src, "    private static void post(Callback callback, boolean success) {", """    private static final int MAX_ARCHIVE_BYTES = 32 * 1024 * 1024;

    private static String readArchive(File file) {
        try (var input = new java.util.zip.GZIPInputStream(new java.io.BufferedInputStream(new java.io.FileInputStream(file)));
             var out = new java.io.ByteArrayOutputStream()) {
            byte[] chunk = new byte[32768];
            int n;
            while ((n = input.read(chunk)) != -1) {
                if (Thread.currentThread().isInterrupted() || n > MAX_ARCHIVE_BYTES - out.size()) return "";
                out.write(chunk, 0, n);
            }
            return StandardCharsets.UTF_8.newDecoder().decode(java.nio.ByteBuffer.wrap(out.toByteArray())).toString();
        } catch (IOException invalid) {
            return "";
        }
    }

    private static void post(Callback callback, boolean success) {""")
    # The restore dialog lists on the UI thread. Legacy migration is a
    # rename that can replace the target, so keep it in the same serial
    # worker as successful backup publication, restore and delete. A
    # legacy file is still selectable by its actual pathname until moved.
    src = one(src, "    public static List<File> getFiles() {\n        migrate();",
              "    public static List<File> getFiles() {")
    src = one(src, "    private static void trim() {",
              "    private static void trim() {\n        migrate();")
    return one(src, "    public static List<File> getFiles() {", """    public static List<TvBackupSelection> getSelections() {
        List<File> files = getFiles();
        long revision = backupRevision.get();
        List<TvBackupSelection> selections = new ArrayList<>();
        for (File file : files) {
            TvBackupSelection selection = TvBackupSelection.capture(file, revision);
            if (selection != null) selections.add(selection);
        }
        return selections;
    }

    public static void restoreSelection(TvBackupSelection selection, Callback callback) {
        Task.executeSerial(() -> {
            boolean restored = false;
            try {
                if (selection != null && selection.matches(backupRevision.get())) restored = restoreArchive(selection.file(), selection);
            } catch (RuntimeException error) {
                Log.w(TAG, "Backup restore failed (" + error.getClass().getSimpleName() + ")");
            }
            post(callback, restored);
        });
    }

    public static void deleteSelection(TvBackupSelection selection, Callback callback) {
        Task.executeSerial(() -> {
            boolean deleted = false;
            try {
                if (selection != null && selection.matches(backupRevision.get())) {
                    Path.deleteIfExists(selection.file());
                    deleted = !selection.file().exists();
                    if (deleted) backupRevision.incrementAndGet();
                }
            } catch (IOException | RuntimeException error) {
                Log.w(TAG, "Backup delete failed (" + error.getClass().getSimpleName() + ")");
            }
            post(callback, deleted);
        });
    }

    public static List<File> getFiles() {""")


def tv_backup_manager(src):
    src = one(src, "import com.fongmi.android.tv.App;", "import com.fongmi.android.tv.App;\nimport com.fongmi.android.tv.api.config.VodConfig;")
    return one(src, "        if (valid) backup.restore();", "        if (valid) VodConfig.restoreSourceState(backup::restore);")


def tv_imported_source_files(src):
    src = one(src, "import com.fongmi.android.tv.App;",
              "import com.fingmi593.tv.TvImportedFile;\nimport com.fongmi.android.tv.App;")
    src = one(src, """    private static void resolveFileUri(Uri uri, BooleanSupplier current, Consumer<Uri> callback, Runnable onFailure) {
        try {
            Uri file = resolveFileUri(uri);
            App.post(() -> {
                if (current.getAsBoolean()) callback.accept(file);
            });
        } catch (IOException | SecurityException | IllegalArgumentException e) {
            App.post(() -> {
                if (!current.getAsBoolean()) return;
                Notify.show(Notify.getError(R.string.error_file_open, e));
                onFailure.run();
            });
        }
    }

    private static Uri resolveFileUri(Uri uri) throws IOException {
        File file = getLocalFile(uri);
        return file == null ? materialize(uri, getCacheFile(uri)) : Uri.fromFile(file);
    }""", """    private static void resolveFileUri(Uri uri, BooleanSupplier current, Consumer<Uri> callback, Runnable onFailure) {
        try {
            File local = getLocalFile(uri);
            if (local != null) {
                App.post(() -> {
                    if (current.getAsBoolean()) callback.accept(Uri.fromFile(local));
                });
                return;
            }
            String name = getFileName(uri);
            TvImportedFile staged = TvImportedFile.stage(Path.files("tv-imported-sources"),
                    Crypto.md5(uri.toString()), name == null ? "file" : name,
                    file -> Path.writeAtomically(file, uri));
            App.post(() -> {
                Uri accepted;
                try (staged) {
                    if (!current.getAsBoolean()) return;
                    accepted = Uri.fromFile(staged.publish());
                } catch (IOException | SecurityException | IllegalArgumentException e) {
                    tvImportFailure(current, onFailure);
                    return;
                }
                callback.accept(accepted);
            });
        } catch (IOException | SecurityException | IllegalArgumentException e) {
            App.post(() -> tvImportFailure(current, onFailure));
        }
    }

    private static void tvImportFailure(BooleanSupplier current, Runnable onFailure) {
        if (!current.getAsBoolean()) return;
        Notify.show(R.string.error_file_open);
        onFailure.run();
    }""")
    src = one(src, """    private static File getCacheFile(Uri uri) {
        String name = getFileName(uri);
        File dir = new File(getCacheDir(), Crypto.md5(uri.toString()));
        return new File(dir, name == null ? "file" : name);
    }

""", "")
    return one(src, """    private static Uri materialize(Uri uri, File target) throws IOException {
        Path.writeAtomically(target, uri);
        return Uri.fromFile(target);
    }

""", "")


def tv_source_cache_ownership(src):
    # Earlier TV imports point at this old chooser directory. Preserve it
    # during normal cache clearing: histories can still refer to any version.
    # Future content imports live in the private files directory.
    src = one(src, """                Download.clearCache(Path.cache());
                App.post(callback::success);""",
              """                try (java.io.Closeable retained = Download.retain(FileChooser.getCacheDir())) {
                    Download.clearCache(Path.cache());
                }
                App.post(callback::success);""")
    return one(src, """            String usage = byteCountToDisplaySize(Path.size(Path.cache()));""",
               """            String usage = byteCountToDisplaySize(Math.max(0L,
                    Path.size(Path.cache()) - Path.size(FileChooser.getCacheDir())));""")




def tv_external_font_picker_owner(src):
    # The existing font-load generation begins after selection. Bind normal
    # permission and file results to the UI that requested them, before
    # FileChooser can persist permission or enqueue a font read.
    src = one(src, "    private int loadGeneration;",
              """    private int loadGeneration;
    @Nullable private Object permissionRequest;
    @Nullable private ChipGroup pickerOwner;
    private int pickerGeneration;
    private boolean pickerPending;""")
    src = one(src, "result -> FileChooser.getUri(result, this::openFont)",
              "this::onPickerResult")
    src = one(src, """    void release() {
        loadGeneration++;""",
              """    void release() {
        loadGeneration++;
        permissionRequest = null;
        // Keep the outstanding result slot until Android returns or cancels
        // it. Do not hold an obsolete View or launch a competing picker.
        pickerOwner = null;""")
    src = one(src, """    private void onImport(View view) {
        PermissionUtil.requestFile(fragment, granted -> {
            if (granted) FileChooser.from(launcher).show(MIME_TYPES);
        });
    }""", """    private void onImport(View view) {
        ChipGroup owner = group;
        int generation = loadGeneration;
        if (!ownsPicker(generation, owner) || loading || permissionRequest != null || pickerPending) return;
        Object request = new Object();
        permissionRequest = request;
        PermissionUtil.requestFile(fragment, granted -> {
            if (permissionRequest != request) return;
            permissionRequest = null;
            if (!granted || !ownsPicker(generation, owner) || loading || pickerPending) return;
            pickerPending = true;
            pickerOwner = owner;
            pickerGeneration = generation;
            try {
                FileChooser.from(launcher).show(MIME_TYPES);
            } catch (IllegalStateException | android.content.ActivityNotFoundException e) {
                pickerPending = false;
                pickerOwner = null;
                Notify.show(R.string.error_file_open);
            }
        });
    }

    private boolean ownsPicker(int generation, ChipGroup owner) {
        return owner != null && group == owner && generation == loadGeneration && fragment.isAdded();
    }

    private void onPickerResult(androidx.activity.result.ActivityResult result) {
        if (!pickerPending) return;
        pickerPending = false;
        ChipGroup owner = pickerOwner;
        pickerOwner = null;
        if (!ownsPicker(pickerGeneration, owner) || loading) return;
        FileChooser.getUri(result, this::openFont);
    }""")
    return one(src, """    private void openFont(Uri uri) {
        if (!fragment.isAdded() || loading) return;""",
              """    private void openFont(Uri uri) {
        if (group == null || !fragment.isAdded() || loading) return;""")


def tv_danmaku_offset_owner(src):
    # A retained settings panel may outlive the current episode on the same
    # PlayerManager. General preferences must use its live per-content offset,
    # not restore the previous episode's value. Only explicit timing controls
    # can supply a new offset, and a stale slider reloads instead.
    src = one(src, "    private long timeOffsetMs;",
              """    private Long pendingTimeOffsetMs;
    private String timeOffsetOwner;
    private boolean released;""")
    src = one(src, "        this.timeOffsetMs = player.getDanmakuConfig().timeOffsetMs;\n", "")
    src = one(src, """    void release() {
        binding.tabGroup.clearOnButtonCheckedListeners();""",
              """    void release() {
        released = true;
        pendingTimeOffsetMs = null;
        binding.tabGroup.clearOnButtonCheckedListeners();""")
    src = one(src, "        setupMs(timing.timeOffsetSlider, timing.timeOffsetValue, timeOffsetMs, value -> timeOffsetMs = value);",
              """        timeOffsetOwner = player.getPlaybackId();
        long offset = pendingTimeOffsetMs == null ? player.getDanmakuConfig().timeOffsetMs : pendingTimeOffsetMs;
        setupMs(timing.timeOffsetSlider, timing.timeOffsetValue, offset, this::selectTimeOffset);""")
    if src.count("        timeOffsetMs = 0;") != 2:
        raise ValueError("Review TV danmaku reset sites")
    src = src.replace("        timeOffsetMs = 0;", "        pendingTimeOffsetMs = 0L;")
    return one(src, """    private void applyConfig() {
        if (!player.isReleased()) player.setDanmakuConfig(DanmakuSetting.getConfig().buildUpon().setTimeOffsetMs(timeOffsetMs).build());
    }""", """    private void selectTimeOffset(long value) {
        if (released || player.isReleased()) return;
        if (!java.util.Objects.equals(timeOffsetOwner, player.getPlaybackId())) {
            pendingTimeOffsetMs = null;
            // Wait until the normal Slider listener has returned before rebinding.
            binding.timing.timeOffsetSlider.post(() -> {
                if (!released && !player.isReleased()) bindTiming();
            });
            return;
        }
        pendingTimeOffsetMs = value;
    }

    private void applyConfig() {
        Long requested = pendingTimeOffsetMs;
        pendingTimeOffsetMs = null;
        if (released || player.isReleased()) return;
        long offset = requested != null && java.util.Objects.equals(timeOffsetOwner, player.getPlaybackId())
                ? requested : player.getDanmakuConfig().timeOffsetMs;
        player.setDanmakuConfig(DanmakuSetting.getConfig().buildUpon().setTimeOffsetMs(offset).build());
    }""")


def tv_danmaku_setting_control_owner(src):
    # The dialog releases its panel even while its real controls remain bound
    # (for example when the previous playback owner disappears). Never let
    # these callbacks persist preferences from an obsolete panel or binding.
    src = one(src, "    private boolean released;",
              '''    private boolean released;
    private final java.util.IdentityHashMap<View, Object> controlOwners = new java.util.IdentityHashMap<>();''')
    src = one(src, "    void bind() {\n", "    void bind() {\n        if (!activePanel()) return;\n")
    src = one(src, "        released = true;\n        pendingTimeOffsetMs = null;",
              "        released = true;\n        controlOwners.clear();\n        pendingTimeOffsetMs = null;")
    src = one(src, "    void onFontSelected(@Nullable ExternalFont.Item font) {\n",
              "    void onFontSelected(@Nullable ExternalFont.Item font) {\n        if (!activePanel()) return;\n")
    src = one(src, '''    private void bindReset() {
        binding.reset.setOnClickListener(this::onReset);
        binding.reset.setOnLongClickListener(this::onResetLong);
    }''', '''    private boolean activePanel() {
        return !released && !player.isReleased();
    }

    private Object bindControl(View control) {
        Object owner = new Object();
        controlOwners.put(control, owner);
        return owner;
    }

    private boolean acceptsControl(View control, View source, Object owner) {
        return activePanel() && source == control && controlOwners.get(control) == owner;
    }

    private void bindReset() {
        Object owner = bindControl(binding.reset);
        binding.reset.setOnClickListener(view -> {
            if (acceptsControl(binding.reset, view, owner)) onReset(view);
        });
        binding.reset.setOnLongClickListener(view -> acceptsControl(binding.reset, view, owner) && onResetLong(view));
    }''')
    src = one(src, "    private void showTab(int index) {\n",
              "    private void showTab(int index) {\n        if (!activePanel()) return;\n")
    src = one(src, "        float clamped = SliderUtil.snap(slider, initial);",
              "        Object owner = bindControl(slider);\n        float clamped = SliderUtil.snap(slider, initial);")
    src = one(src, "            if (!fromUser) return;",
              "            if (!fromUser || !acceptsControl(slider, source, owner)) return;")
    src = one(src, "            setter.accept(snapped);\n            label.setText",
              "            setter.accept(snapped);\n            if (!acceptsControl(slider, source, owner)) return;\n            label.setText")
    src = one(src, "        button.setOnCheckedChangeListener(null);",
              "        Object owner = bindControl(button);\n        button.setOnCheckedChangeListener(null);")
    src = one(src, "        button.setOnCheckedChangeListener((source, checked) -> {\n            setter.accept(checked);\n            if (after != null) after.run();\n            applyConfig();",
              '''        button.setOnCheckedChangeListener((source, checked) -> {
            if (!acceptsControl(button, source, owner)) return;
            setter.accept(checked);
            if (!acceptsControl(button, source, owner)) return;
            if (after != null) after.run();
            if (acceptsControl(button, source, owner)) applyConfig();''')
    src = one(src, "        group.setOnCheckedStateChangeListener(null);",
              "        Object owner = bindControl(group);\n        group.setOnCheckedStateChangeListener(null);")
    return one(src, "            if (checkedIds.isEmpty()) return;\n            onChange.accept(modeForChip.applyAsInt(checkedIds.get(0)));\n            applyConfig();",
               '''            if (checkedIds.isEmpty() || !acceptsControl(group, source, owner)) return;
            onChange.accept(modeForChip.applyAsInt(checkedIds.get(0)));
            if (acceptsControl(group, source, owner)) applyConfig();''')


def tv_search_result_row_owner(src, item_type):
    # The stock subtitle/danmaku ViewHolder reads its mutable boundItem in
    # onClick. Android can dispatch a queued OK against that holder after a
    # replacement search/detail has rebound it to another result. Keep normal
    # append/paging intact, but retire input on list reset, rebind and recycle.
    adapter_type = {"SubtitleSearchItem": "SubtitleAdapter", "Danmaku": "DanmakuAdapter"}[item_type]
    src = one(src, "    public void clear() {", '''    private long rowsRevision;

    public boolean containsItem(@ITEM@ item) {
        return item != null && mItems.stream().anyMatch(current -> current == item);
    }

    public void clear() {
        rowsRevision++;'''.replace("@ITEM@", item_type))
    src = one(src, "        holder.boundItem = item;", "        holder.bindInput(item);")
    src = one(src, "    public class ViewHolder extends RecyclerView.ViewHolder implements View.OnClickListener {", '''    @Override
    public void onViewRecycled(@NonNull ViewHolder holder) {
        holder.retireInput();
        super.onViewRecycled(holder);
    }

    @Override
    public void onViewDetachedFromWindow(@NonNull ViewHolder holder) {
        holder.cancelInput();
        super.onViewDetachedFromWindow(holder);
    }

    public class ViewHolder extends RecyclerView.ViewHolder {''')
    src = one(src, "        private @ITEM@ boundItem;".replace("@ITEM@", item_type), "        private Object bindingOwner;")
    src = one(src, "            itemView.setOnClickListener(this);\n", "")
    return one(src, '''        @Override
        public void onClick(View view) {
            int position = getBindingAdapterPosition();
            if (position < 0 || position >= mItems.size() || mItems.get(position) != boundItem) return;
            listener.onItemClick(boundItem);
        }''', '''        private void bindInput(@ITEM@ item) {
            retireInput();
            Object owner = new Object();
            bindingOwner = owner;
            long revision = rowsRevision;
            itemView.setOnClickListener(view -> {
                int position = getBindingAdapterPosition();
                if (bindingOwner != owner || revision != rowsRevision || getBindingAdapter() != @ADAPTER@.this
                        || view != itemView || !view.isAttachedToWindow() || !view.isShown() || !view.isEnabled()
                        || !view.hasWindowFocus() || position < 0 || position >= mItems.size()
                        || mItems.get(position) != item) return;
                listener.onItemClick(item);
            });
        }

        private void cancelInput() {
            itemView.cancelPendingInputEvents();
            itemView.setPressed(false);
        }

        private void retireInput() {
            bindingOwner = null;
            cancelInput();
            itemView.setOnClickListener(null);
        }'''.replace("@ITEM@", item_type).replace("@ADAPTER@", adapter_type))


def tv_search_result_dialog_owner(src, item_type):
    # While a detail/download or replacement search hides the list, a late
    # row callback must not initiate another operation. Preserve the existing
    # playback and provider/endpoint checks, then use the current visible list.
    before = {"SubtitleSearchItem": "checkSearchPlayback", "Danmaku": "checkSearchEndpoint"}[item_type]
    return one(src, '''    public void onItemClick(@ITEM@ item) {
        if (!@CHECK@()) return;'''.replace("@ITEM@", item_type).replace("@CHECK@", before),
        '''    public void onItemClick(@ITEM@ item) {
        if (binding == null || binding.recycler.getAdapter() != adapter || !binding.recycler.isAttachedToWindow()
                || !binding.recycler.isShown() || !binding.recycler.isEnabled() || !binding.recycler.hasWindowFocus()
                || !adapter.containsItem(item) || !@CHECK@()) return;'''.replace("@ITEM@", item_type).replace("@CHECK@", before))


def tv_danmaku_search_owner(src):
    # Explicit empty search retires an old search and selectable rows, not the
    # already playing danmaku. Keep the existing player and endpoint guards.
    src = tv_search_result_dialog_owner(src, "Danmaku")
    src = one(src, """        if (keyword.isEmpty()) return;""",
              """        if (keyword.isEmpty()) {
            clearResults();
            return;
        }""")
    return one(src, "Notify.show(TextUtils.isEmpty(e.getMessage()) ? ResUtil.getString(R.string.error_empty) : e.getMessage());",
        "Notify.show(e instanceof java.net.SocketTimeoutException ? R.string.error_play_timeout : R.string.error_play_url);")


def tv_subtitle_service_owner(src):
    # A source's JSON map may explicitly contain null or a blank optional
    # token. Never crash normal TV subtitle settings or enable an empty key.
    # Preserve a real locally entered or configured token byte-for-byte.
    return one(src, """        return token.isEmpty() ? configuredToken : token;""",
               """        if (!token.isEmpty()) return token;
        return configuredToken == null || configuredToken.trim().isEmpty() ? "" : configuredToken;""")


def tv_subtitle_search_owner(src):
    # An explicit replacement search retires pending detail/download work,
    # even when the replacement has an empty keyword or no available service.
    # Only the TV projection changes; the existing API generation and route
    # guards still own all asynchronous completion.
    src = tv_search_result_dialog_owner(src, "SubtitleSearchItem")
    src = one(src, """    private void search() {
        List<Option> ready = resolveSearchSources();
        if (!checkSearchPlayback() || getKeyword().isEmpty()) return;
        if (ready.isEmpty()) openServices();
        else search(ready);
    }""", """    private void search() {
        List<Option> ready = resolveSearchSources();
        if (!checkSearchPlayback()) return;
        if (getKeyword().isEmpty()) {
            clearSearch();
            return;
        }
        if (ready.isEmpty()) {
            clearSearch();
            openServices();
        } else search(ready);
    }""")
    # A provider or failed download may include its complete URL or request
    # data in an exception. Keep the TV message localized, never provider text.
    return one(src, "Notify.show(TextUtils.isEmpty(e.getMessage()) ? ResUtil.getString(R.string.error_empty) : e.getMessage());",
        "Notify.show(e instanceof java.net.SocketTimeoutException ? R.string.error_play_timeout : R.string.error_subtitle_add);")



def tv_translation_row_owner(src):
    # Only the generated TV adapter. A RecyclerView row can be rebound or
    # retired while a normal remote click/hold is pending. STATUS-only refresh
    # of the same service must not recreate the input or reset its focus.
    src = one(src, '''        if (sort != null && moving == null && canReorder()) {
            originalPosition = indexOf(service);''', '''        int position = indexOf(service);
        if (sort != null && moving == null && position >= 0 && canReorder()) {
            originalPosition = position;''')
    src = one(src, '''        T service = services.get(position);
        ItemTranslationServiceBinding binding = holder.binding;
        binding.serviceName.setText(label.applyAsInt(service));
        bindStatus(binding, service);
        binding.getRoot().setOnClickListener(view -> {
            if (moving == null) open.accept(service);
        });
        if (sort != null) binding.getRoot().setOnLongClickListener(view -> startMove(service));''', '''        T service = services.get(position);
        ItemTranslationServiceBinding binding = holder.binding;
        holder.retireInput();
        Object owner = new Object();
        holder.owner = owner;
        holder.service = service;
        binding.serviceName.setText(label.applyAsInt(service));
        bindStatus(binding, service);
        binding.getRoot().setOnClickListener(view -> {
            if (moving == null && ownsRow(holder, view, owner, service)) open.accept(service);
        });
        if (sort != null) binding.getRoot().setOnLongClickListener(view -> {
            if (ownsRow(holder, view, owner, service)) startMove(service);
            return true;
        });''')
    src = one(src, '''        if (payloads.contains(STATUS)) bindStatus(holder.binding, services.get(position));
        else onBindViewHolder(holder, position);
    }

    private void bindStatus''', '''        if (payloads.contains(STATUS) && holder.owner != null && holder.service == services.get(position))
            bindStatus(holder.binding, services.get(position));
        else onBindViewHolder(holder, position);
    }

    private boolean ownsRow(ViewHolder holder, View view, Object owner, T service) {
        int position = holder.getBindingAdapterPosition();
        return holder.owner == owner && holder.service == service && holder.getBindingAdapter() == this
                && view == holder.itemView && view.isAttachedToWindow() && view.isShown() && view.isEnabled()
                && position >= 0 && position < services.size() && services.get(position) == service;
    }

    @Override
    public void onViewRecycled(@NonNull ViewHolder holder) {
        holder.retireInput();
        super.onViewRecycled(holder);
    }

    @Override
    public void onViewDetachedFromWindow(@NonNull ViewHolder holder) {
        holder.cancelInput();
        super.onViewDetachedFromWindow(holder);
    }

    private void bindStatus''')
    return one(src, '''        private final ItemTranslationServiceBinding binding;

        ViewHolder''', '''        private final ItemTranslationServiceBinding binding;
        private Object owner;
        private Enum<?> service;

        private void cancelInput() {
            itemView.cancelPendingInputEvents();
            itemView.setPressed(false);
        }

        private void retireInput() {
            owner = null;
            service = null;
            cancelInput();
        }

        ViewHolder''')


def tv_local_picker_urls(src):
    # Picker results are real file Uris. Preserve the decoded absolute path
    # outside the primary volume as well as the existing relative primary
    # spelling: convert() will percent-encode it exactly once for local reads.
    # Do not change the server's access rules or any non-file URL.
    return one(src, """        if (!ContentResolver.SCHEME_FILE.equalsIgnoreCase(uri.getScheme()) || TextUtils.isEmpty(path) || !path.startsWith(root + File.separator)) return uri.toString();
        return "file://" + path.substring(root.length() + 1);""",
        """        if (!ContentResolver.SCHEME_FILE.equalsIgnoreCase(uri.getScheme()) || TextUtils.isEmpty(path) || !path.startsWith(File.separator)) return uri.toString();
        return "file://" + (path.startsWith(root + File.separator) ? path.substring(root.length() + 1) : path);""")


def tv_scrub_window_owner(src):
    # The stock time bar can finish a delayed preview as its window loses
    # focus. Only the TV projection needs this remote-control ownership.
    src = one(src,
              "        if (controller == null || !isNativePlaybackCurrent()) return () -> false;",
              "        if (controller == null || !hasWindowFocus() || !isNativePlaybackCurrent()) return () -> false;")
    src = one(src,
              "        return () -> id != null && engine != null && mController == controller && isNativePlaybackCurrent()",
              "        return () -> hasWindowFocus() && id != null && engine != null && mController == controller && isNativePlaybackCurrent()")
    return one(src, """            if (seek != null && !playbackReplaced && isBindingOwner()) scrubCommit = position -> {
                if (webView == view && !playbackReplaced && isBindingOwner()) seek.accept(position);
            };""",
                    """            if (seek != null && hasWindowFocus() && !playbackReplaced && isBindingOwner()) scrubCommit = position -> {
                if (hasWindowFocus() && webView == view && !playbackReplaced && isBindingOwner()) seek.accept(position);
            };""")


def tv_local_danmaku_document_owner(src):
    # Ordinary local text file actions opt into a one-outstanding-request
    # contract. Existing displayed-row and other track selection contracts
    # keep their original begin/consume semantics.
    return one(src, "        boolean consume(PlayerManager player) {", """        boolean beginLocalPicker(Fragment fragment, PlayerManager player) {
            return expected == null && begin(fragment, player);
        }

        boolean hasLocalPicker() {
            return expected != null;
        }

        boolean matchesLocalPicker(PlayerManager player) {
            return expected != null && player != null && expected.equals(player.getDocumentId());
        }

        void cancelLocalPicker() {
            expected = null;
        }

        boolean consume(PlayerManager player) {""")


def tv_ordinary_subtitle_picker(src):
    # The existing TrackDialog has other track and optical/admitted paths.
    # The optional new request slot is used solely by an ordinary direct
    # external text-subtitle action. The previous launcher/result and track
    # menus remain intact for every other route.
    src = one(src, "    private Uri pendingSubtitle;", """    private Uri pendingSubtitle;
    private final PlaybackDialog.DocumentTarget ordinarySubtitlePicker = new PlaybackDialog.DocumentTarget();
    private Uri pendingOrdinarySubtitle;""")
    src = one(src, '        if (savedInstanceState != null) pendingSubtitle = savedInstanceState.getParcelable("subtitle");',
              """        if (savedInstanceState != null) pendingSubtitle = savedInstanceState.getParcelable("subtitle");
        if (savedInstanceState != null) {
            ordinarySubtitlePicker.restore(savedInstanceState.getBundle("ordinarySubtitleTarget"));
            pendingOrdinarySubtitle = savedInstanceState.getParcelable("ordinarySubtitle");
        }""")
    src = one(src, '        outState.putParcelable("subtitle", pendingSubtitle);',
              """        outState.putParcelable("subtitle", pendingSubtitle);
        Bundle ordinary = new Bundle();
        ordinarySubtitlePicker.save(ordinary);
        outState.putBundle("ordinarySubtitleTarget", ordinary);
        outState.putParcelable("ordinarySubtitle", pendingOrdinarySubtitle);""")
    src = one(src, """        observeTranslationAvailability();
        applyPendingSubtitle();""",
              """        observeTranslationAvailability();
        applyPendingSubtitle();
        applyPendingOrdinarySubtitle();""")
    src = one(src, """    private void onChoose(View view) {
        if (!picker.begin(this, player)) return;""",
              """    private void onChoose(View view) {
        if (ordinarySubtitleTarget(player)) {
            onChooseOrdinarySubtitle();
            return;
        }
        if (!picker.begin(this, player)) return;""")
    return one(src, '    private void setSubtitle(Uri uri) {', """    private final ActivityResultLauncher<Intent> ordinarySubtitleLauncher = registerForActivityResult(
            new ActivityResultContracts.StartActivityForResult(), this::onOrdinarySubtitleResult);

    private boolean ordinarySubtitleTarget(PlayerManager target) {
        return target != null && type == C.TRACK_TYPE_TEXT && target.isVod() &&
                !target.isOpticalTrackPlayback() && target.getScopedPlaybackCalls() == null;
    }

    private void onChooseOrdinarySubtitle() {
        PlayerManager target = player;
        if (!ordinarySubtitleTarget(target) || pendingOrdinarySubtitle != null
                || !ordinarySubtitlePicker.beginLocalPicker(this, target)) return;
        try {
            FileChooser.from(ordinarySubtitleLauncher).show(new String[]{MimeTypes.APPLICATION_SUBRIP, MimeTypes.TEXT_SSA, MimeTypes.TEXT_VTT, MimeTypes.APPLICATION_TTML, "audio/*", "text/*", "application/octet-stream"});
        } catch (IllegalStateException | android.content.ActivityNotFoundException e) {
            ordinarySubtitlePicker.cancelLocalPicker();
            com.fongmi.android.tv.utils.Notify.show(R.string.error_file_open);
            return;
        }
        if (PlaybackDialog.isCurrentPlayer(this, target) && ordinarySubtitleTarget(target)
                && ordinarySubtitlePicker.matchesLocalPicker(target)) target.pause();
    }

    private void onOrdinarySubtitleResult(androidx.activity.result.ActivityResult result) {
        if (!ordinarySubtitlePicker.hasLocalPicker() || pendingOrdinarySubtitle != null) return;
        if (!isAdded()) {
            ordinarySubtitlePicker.cancelLocalPicker();
            return;
        }
        boolean[] accepted = {false};
        FileChooser.getUri(result, uri -> {
            accepted[0] = true;
            pendingOrdinarySubtitle = uri;
            applyPendingOrdinarySubtitle();
        });
        if (!accepted[0]) ordinarySubtitlePicker.cancelLocalPicker();
    }

    private void applyPendingOrdinarySubtitle() {
        PlayerManager target = player;
        if (pendingOrdinarySubtitle == null || !PlaybackDialog.isCurrentPlayer(this, target)) return;
        Uri uri = pendingOrdinarySubtitle;
        pendingOrdinarySubtitle = null;
        if (!ordinarySubtitlePicker.consume(target) || !ordinarySubtitleTarget(target)) return;
        target.setSub(Sub.from(FileUtil.getDisplayName(uri), uri.toString()));
        dismiss();
    }

    private void setSubtitle(Uri uri) {""")


def tv_local_danmaku_picker(src):
    src = one(src, """        if (!picker.begin(this, player)) return;
        FileChooser.from(launcher).show(new String[]{"text/*"});
        player.pause();""", """        PlayerManager target = player;
        if (pendingDanmaku != null || !picker.beginLocalPicker(this, target)) return;
        try {
            FileChooser.from(launcher).show(new String[]{"text/*"});
        } catch (android.content.ActivityNotFoundException | IllegalStateException e) {
            picker.cancelLocalPicker();
            com.fongmi.android.tv.utils.Notify.show(com.fongmi.android.tv.R.string.error_file_open);
            return;
        }
        if (PlaybackDialog.isCurrentPlayer(this, target) && picker.matchesLocalPicker(target)) target.pause();""")
    return one(src,
               "    private final ActivityResultLauncher<Intent> launcher = registerForActivityResult(new ActivityResultContracts.StartActivityForResult(), result -> FileChooser.getUri(result, this::setDanmaku));",
               """    private final ActivityResultLauncher<Intent> launcher = registerForActivityResult(new ActivityResultContracts.StartActivityForResult(), this::onLocalPickerResult);

    private void onLocalPickerResult(androidx.activity.result.ActivityResult result) {
        if (!picker.hasLocalPicker() || pendingDanmaku != null) return;
        if (!isAdded()) {
            picker.cancelLocalPicker();
            return;
        }
        // FileChooser.getUri delivers synchronously only for its existing
        // accepted file result. Cancel/empty/invalid results retire the request
        // without changing that URI validation or permission contract.
        boolean[] accepted = {false};
        FileChooser.getUri(result, uri -> {
            accepted[0] = true;
            setDanmaku(uri);
        });
        if (!accepted[0]) picker.cancelLocalPicker();
    }""")


def tv_danmaku_menu_owner(src):
    src = one(src, "    private PlayerManager player;", """    private PlayerManager player;
    private DanmakuMenu menuOwner;
    private Object rowsOwner;

    private record DanmakuMenu(PlayerManager manager, androidx.media3.common.Player engine,
                               String document, String playback, long attempt) {
        boolean matches(PlayerManager current) {
            return current != null && manager == current && engine == current.getPlayer()
                    && document.equals(current.getDocumentId()) && playback.equals(current.getPlaybackId())
                    && attempt == current.getPlaybackAttempt();
        }
    }""")
    src = one(src, """        this.player = player;
        if (player == null) return;
        var displayed = new PlaybackDialog.DocumentTarget();
        displayed.begin(this, player);
        DanmakuAdapter adapter = new DanmakuAdapter(item -> {
            if (!PlaybackDialog.isCurrentPlayer(this, player)) return;
            if (displayed.consume(player)) onItemClick(item);
            else bindPlayer(player);
        });""", """        this.player = player;
        rowsOwner = null;
        DialogDanmakuBinding render = binding;
        if (render == null || player == null) return;
        if (menuOwner == null && PlaybackDialog.isCurrentPlayer(this, player)) {
            var engine = player.getPlayer();
            String document = player.getDocumentId(), playback = player.getPlaybackId();
            if (engine != null && document != null && playback != null) {
                menuOwner = new DanmakuMenu(player, engine, document, playback, player.getPlaybackAttempt());
                for (View button : menuButtons(render)) {
                    button.cancelPendingInputEvents();
                    button.setPressed(false);
                }
            }
        }
        boolean matching = menuOwner != null && menuOwner.matches(player);
        for (View button : menuButtons(render)) {
            if (button.isEnabled() != matching) {
                button.cancelPendingInputEvents();
                button.setPressed(false);
                button.setEnabled(matching);
            }
        }
        if (!matching) {
            render.recycler.setVisibility(View.GONE);
            // A picker return already has its own document target; keep its
            // ordinary same-document return/recreation behavior unchanged.
            applyPendingDanmaku();
            return;
        }
        Object rowOwner = new Object();
        rowsOwner = rowOwner;
        var displayed = new PlaybackDialog.DocumentTarget();
        displayed.begin(this, player);
        DanmakuAdapter adapter = new DanmakuAdapter(item -> {
            if (rowsOwner != rowOwner || !ownsDanmakuMenu(render, player)) return;
            if (displayed.consume(player)) onItemClick(item);
            else bindPlayer(player);
        });""")
    src = one(src, """        binding.search.setOnClickListener(this::onSearch);
        binding.choose.setOnClickListener(this::onChoose);
        binding.setting.setOnClickListener(this::onSetting);
        binding.content.setOnClickListener(this::onContent);
    }""", """        bindMenuAction(binding.search, this::onSearch);
        bindMenuAction(binding.choose, this::onChoose);
        bindMenuAction(binding.setting, this::onSetting);
        bindMenuAction(binding.content, this::onContent);
    }

    private View[] menuButtons(DialogDanmakuBinding render) {
        return new View[] {render.search, render.choose, render.setting, render.content};
    }

    private void bindMenuAction(View button, View.OnClickListener action) {
        DialogDanmakuBinding render = binding;
        button.setOnClickListener(view -> {
            if (view == button && view.isAttachedToWindow() && view.isShown() && view.isEnabled()
                    && ownsDanmakuMenu(render, player)) action.onClick(view);
        });
    }

    private boolean ownsDanmakuMenu(DialogDanmakuBinding render, PlayerManager current) {
        return render != null && binding == render && player == current && menuOwner != null
                && menuOwner.matches(current) && PlaybackDialog.ownsSearchPlayback(this, current);
    }""")
    src = one(src, """        if (!PlaybackDialog.isCurrentPlayer(this, player)) return;
        player.toggleDanmaku(item);""", """        if (item == null || !ownsDanmakuMenu(binding, player)
                || player.getDanmakus().stream().noneMatch(current -> current == item)) return;
        player.toggleDanmaku(item);""")
    return one(src, """        binding = null;
        player = null;
        super.onDestroyView();""", """        rowsOwner = null;
        menuOwner = null;
        binding = null;
        player = null;
        super.onDestroyView();""")


def tv_live_navigation_and_bookmarks(src):
    # No active favourite row can exist after removing the last saved station.
    # Keep normal Across/local-wrap policy and never select from an old catalog.
    src = one(src, """    private void moveChannel(int delta) {
        Group group = state.getGroup();
        if (group == null || group.isEmpty()) return;
        int size = group.getChannel().size();
        int position = group.getPosition() + delta;
        boolean limit = position < 0 || position >= size;
        if (LiveSetting.isAcross() && limit) moveGroup(delta);
        else group.setPosition(limit ? wrap(position, size) : position);
        group = state.getGroup();
        if (group != null && !group.isEmpty()) selectChannel(group.current());
    }

    private void moveGroup(int delta) {
        int count = host.getGroupCount();
        if (count <= 1) return;
        Group current = state.getGroup();
        int position = host.getGroupPosition();
        // Focus can still point to the previous section between two remote presses.
        if (position < 0 || position >= count || host.getGroup(position) != current) {
            position = 0;
            while (position < count && host.getGroup(position) != current) position++;
            if (position == count) return;
        }
        for (int i = 0; i < count; i++) {
            position = wrap(position + delta, count);
            Group target = host.getGroup(position);
            if (target.skip() || target.isEmpty()) continue;
            target.setPosition(delta > 0 ? 0 : target.getChannel().size() - 1);
            if (target == current) return; // Wrap locally when no other section is playable.
            state.setGroup(target);
            host.renderGroupSelection(target);
            host.renderGroupChannels(target);
            return;
        }
    }""", """    private void moveChannel(int delta) {
        Group group = state.getGroup();
        if (group == null) return;
        int count = host.getGroupCount();
        int groupIndex = host.getGroupPosition();
        // The displayed selection may lag or a catalog may have been replaced.
        if (groupIndex < 0 || groupIndex >= count || host.getGroup(groupIndex) != group) {
            groupIndex = 0;
            while (groupIndex < count && host.getGroup(groupIndex) != group) groupIndex++;
            if (groupIndex == count) return;
        }
        int size = group.getChannel().size();
        int position = group.getPosition();
        if (size == 0) {
            // Deleting the last favourite does not stop its current stream.
            // With Across enabled the next/previous channel can leave the empty section.
            if (!LiveSetting.isAcross() || !moveGroup(delta, groupIndex)) return;
        } else if (position < 0 || position >= size) {
            group.setPosition(delta > 0 ? 0 : size - 1);
        } else {
            int next = position + delta;
            if (next >= 0 && next < size) group.setPosition(next);
            else if (!LiveSetting.isAcross() || !moveGroup(delta, groupIndex)) {
                group.setPosition(delta > 0 ? 0 : size - 1);
            }
        }
        group = state.getGroup();
        if (group != null && group.getPosition() >= 0 && group.getPosition() < group.getChannel().size()) {
            selectChannel(group.current());
        }
    }

    private boolean moveGroup(int delta, int position) {
        int count = host.getGroupCount();
        Group current = state.getGroup();
        for (int i = 0; i < count; i++) {
            position = wrap(position + delta, count);
            Group target = host.getGroup(position);
            if (target.skip() || target.isEmpty()) continue;
            target.setPosition(delta > 0 ? 0 : target.getChannel().size() - 1);
            if (target == current) return true;
            state.setGroup(target);
            host.renderGroupSelection(target);
            host.renderGroupChannels(target);
            return true;
        }
        return false;
    }""")
    return src


def tv_track_row_names(src):
    # Only the ordinary pinned TV render has immutable rows. Display a row
    # index when the public names are ambiguous; never mutate Track metadata
    # or its ordinal/selection, and never change the existing generic render.
    src = one(src, "    private final boolean pinnedRows;", """    private final boolean pinnedRows;
    private final boolean numberedRows;""")
    src = one(src, """        this.mItems = new ArrayList<>();
        this.pinnedRows = false;""", """        this.mItems = new ArrayList<>();
        this.pinnedRows = false;
        this.numberedRows = false;""")
    src = one(src, """        this.mItems = List.copyOf(items);
        this.pinnedRows = true;""", """        this.mItems = List.copyOf(items);
        this.pinnedRows = true;
        this.numberedRows = needsNumberedRows(mItems);""")
    src = one(src, "        holder.binding.text.setText(item.track().getName());",
                   "        holder.binding.text.setText(rowName(item, position));")
    return one(src, """    private static void bindRole(MaterialTextView view, @StringRes int role) {""",
                """    private static boolean needsNumberedRows(List<TrackItem> items) {
        java.util.Set<String> names = new java.util.HashSet<>();
        for (TrackItem item : items) {
            String name = visibleName(item.track().getName());
            if (name.isEmpty() || !names.add(name)) return true;
        }
        return false;
    }

    private static String visibleName(String name) {
        if (name == null) return "";
        int start = 0, end = name.length();
        // Provider labels may use ideographic or nonbreaking spaces.
        while (start < end) {
            int c = name.codePointAt(start);
            if (!Character.isWhitespace(c) && !Character.isSpaceChar(c)) break;
            start += Character.charCount(c);
        }
        while (end > start) {
            int c = name.codePointBefore(end);
            if (!Character.isWhitespace(c) && !Character.isSpaceChar(c)) break;
            end -= Character.charCount(c);
        }
        return name.substring(start, end);
    }

    private String rowName(TrackItem item, int position) {
        String name = item.track().getName();
        if (!numberedRows) return name;
        // Number the whole ambiguous inventory, otherwise a provider label
        // already containing a number could collide with a generated label.
        String number = String.valueOf(position + 1);
        String visible = visibleName(name);
        return visible.isEmpty() ? number : number + " · " + visible;
    }

    private static void bindRole(MaterialTextView view, @StringRes int role) {""")


def tv_local_subtitle_ownership(src):
    # The ordinary local player can still be opened when automatic sidecar
    # discovery is not permitted; this never grants or opens a different path.
    src = one(src, """    public static List<Sub> scan(String url) {
        return findFiles(url).stream().map(LocalSubtitleScanner::toSub).toList();
    }""", """    public static List<Sub> scan(String url) {
        try {
            return findFiles(url).stream().map(LocalSubtitleScanner::toSub).toList();
        } catch (SecurityException unavailable) {
            // Companion discovery is optional, not a requirement for the selected video.
            return List.of();
        }
    }""")
    src = one(src, """        Set<String> videoNames = new HashSet<>();
        videoNames.add(videoName);
        for (File file : regular) if (isMediaSource(file.getName())) videoNames.add(stem(file.getName()));

        List<File> matching = new ArrayList<>();
        List<File> fallback = new ArrayList<>();
        for (File subtitle : subtitles) {
            String owner = findOwner(stem(subtitle.getName()), videoNames);
            if (videoName.equals(owner)) matching.add(subtitle);
            else if (owner == null) fallback.add(subtitle);
        }
        List<File> selected = matching.isEmpty() ? fallback : matching;
        return selected.stream().sorted(Comparator.comparingInt((File file) -> stem(file.getName()).equals(videoName) ? 0 : 1).thenComparing(File::getName, String.CASE_INSENSITIVE_ORDER)).toList();
    }

    // Prefer the longest matching video stem; a subtitle for Movie.Part2
    // should not get attached to Movie even though both stems are prefixes.
    private static String findOwner(String name, Set<String> videoNames) {
        while (true) {
            if (videoNames.contains(name)) return name;
            int dot = name.lastIndexOf('.');
            if (dot < 0) return null;
            name = name.substring(0, dot);
        }
    }""", """        Set<String> videoNames = new HashSet<>();
        videoNames.add(videoName);
        for (File file : regular) if (isMediaSource(file.getName())) videoNames.add(stem(file.getName()));
        java.util.Map<String, Set<String>> foldedNames = new java.util.HashMap<>();
        for (String name : videoNames) {
            foldedNames.computeIfAbsent(fold(name), ignored -> new HashSet<>()).add(name);
        }

        List<File> matching = new ArrayList<>();
        List<File> fallback = new ArrayList<>();
        for (File subtitle : subtitles) {
            Set<String> owners = findOwners(stem(subtitle.getName()), videoNames, foldedNames);
            if (owners.size() == 1 && owners.contains(videoName)) matching.add(subtitle);
            else if (owners.isEmpty()) fallback.add(subtitle);
        }
        // Unnamed companions can be shared by container copies of one logical
        // title, but cannot be automatically assigned to a particular movie
        // when multiple distinct video stems are present.
        List<File> selected = matching.isEmpty() && videoNames.size() == 1 ? fallback : matching;
        return selected.stream().sorted(Comparator.comparingInt((File file) -> fold(stem(file.getName())).equals(fold(videoName)) ? 0 : 1)
                .thenComparing(File::getName, String.CASE_INSENSITIVE_ORDER).thenComparing(File::getName)).toList();
    }

    // Longest stem wins before case preference: an exact-case shorter stem
    // cannot take Movie.Part2's qualified subtitle. At the same stem length,
    // exact case wins; a folded match with several exact owners is ambiguous.
    private static Set<String> findOwners(String name, Set<String> videoNames, java.util.Map<String, Set<String>> foldedNames) {
        while (true) {
            if (videoNames.contains(name)) return Set.of(name);
            Set<String> owners = foldedNames.get(fold(name));
            if (owners != null) return owners;
            int dot = name.lastIndexOf('.');
            if (dot < 0) return Set.of();
            name = name.substring(0, dot);
        }
    }""")
    return one(src, """    private static String stem(String name) {
        return removeExtension(name).toLowerCase(Locale.ROOT);
    }""", """    private static String stem(String name) {
        return removeExtension(name);
    }

    private static String fold(String name) {
        return name.toLowerCase(Locale.ROOT);
    }""")


def tv_live_anonymous_bookmarks(src):
    # Keep raw/phone behavior unchanged. A blank name is not a persistent
    # station identity; the TV helper preserves named merge semantics.
    return one(src, """    public void applyKeepsToGroups(List<Group> items) {
        Set<String> key = Keep.getLive().stream().map(Keep::getKey).collect(Collectors.toSet());
        items.stream().filter(group -> !group.isKeep())
                .flatMap(group -> group.getChannel().stream())
                .filter(channel -> key.contains(channel.getName()))
                .forEach(channel -> items.get(0).add(channel));
    }""", """    public void applyKeepsToGroups(List<Group> items) {
        com.fongmi.android.tv.playback.live.TvLiveFavoriteKey.populate(items, Keep.getLive());
    }""")


def tv_live_anonymous_group(src):
    # A favorite grouping uses the same identity as its persisted bookmark,
    # while the ordinary provider's own rows retain their original semantics.
    return one(src, """        Channel exist = getChannel().stream().filter(item -> item.equals(channel)).findFirst().orElse(null);
        if (exist != null && isKeep()) exist.appendFavorite(channel);""", """        Channel exist = getChannel().stream().filter(item -> isKeep()
                ? com.fongmi.android.tv.playback.live.TvLiveFavoriteKey.sameRow(item, channel)
                : item.equals(channel)).findFirst().orElse(null);
        if (exist != null && isKeep()) {
            if (!channel.getName().isEmpty()) exist.appendFavorite(channel);
        }""")


def tv_live_favorite_resume(src):
    # When a playing favourite has been removed, its saved name and exact
    # line still identify an ordinary provider if and only if the match is unique.
    # This is a same-catalog lookup; never fetch another source or unlock a row.
    src = one(src, """        if (chosen == null) return new int[]{1, 0};
        if (unnamed) items.get(chosen[0]).getChannel().get(chosen[1]).setIndex(savedLine);
        return chosen;
    }

    public int[] findByChannelNumber""", """        if (!items.isEmpty() && items.get(0).isKeep()
                && items.get(0).getName().equals(splits[0]) && chosen == null) {
            int[] fallback = findRemovedFavorite(items, splits[1], splits[2]);
            if (fallback != null) return fallback;
        }
        if (chosen == null) return new int[]{1, 0};
        if (unnamed) items.get(chosen[0]).getChannel().get(chosen[1]).setIndex(savedLine);
        return chosen;
    }

    private int[] findRemovedFavorite(List<Group> items, String name, String line) {
        int[] match = null;
        int lineIndex = -1;
        for (int i = 1; i < items.size(); i++) {
            Group group = items.get(i);
            if (group.isKeep() || group.isHidden()) continue;
            List<Channel> rows = group.getChannel();
            for (int j = 0; j < rows.size(); j++) {
                Channel row = rows.get(j);
                if (!row.getName().equals(name)) continue;
                int index = row.findSavedLine(line);
                if (index < 0) continue;
                if (match != null) return null;
                match = new int[]{i, j};
                lineIndex = index;
            }
        }
        if (match != null) items.get(match[0]).getChannel().get(match[1]).setIndex(lineIndex);
        return match;
    }

    public int[] findByChannelNumber""")
    return src


def tv_video_output_panel_owner(src):
    # The TV settings sheet may outlive an engine handoff or a rebind.
    # Keep the existing capabilities and all player command checks; only a
    # currently displayed, enabled control may initiate an ordinary preference.
    src = one(src, "    private boolean released;", """    private boolean released;
    private final java.util.IdentityHashMap<Slider, Object> sliderOwners = new java.util.IdentityHashMap<>();

    private boolean ownsPanel() {
        return !released && eventSource != null && !player.isReleased() && eventSource == player.getVideoSettingEventSource();
    }

    private static boolean usable(View view) {
        return view != null && view.isAttachedToWindow() && view.isShown() && view.isEnabled();
    }""")
    src = one(src, "        released = true;", "        released = true;\n        sliderOwners.clear();")
    src = one(src, "        if (source != player.getVideoSettingEventSource()) return;",
              "        if (!ownsPanel() || source != eventSource) return;")
    src = one(src, """            updateControls();
            updateMpvOutput();
            motionPanel.updateMotion();""", """            bindTunneling();
            updateControls();
            updateMpvOutput();
            motionPanel.updateMotion();""")
    src = one(src, """        binding.tunnelRow.setVisibility(tunnelingAvailable ? View.VISIBLE : View.GONE);
        binding.tunnel.setChecked(OutputSetting.isTunnelingEnabled());""",
              """        binding.tunnel.setOnCheckedChangeListener(null);
        binding.tunnelRow.setVisibility(tunnelingAvailable ? View.VISIBLE : View.GONE);
        binding.tunnel.setEnabled(tunnelingAvailable);
        binding.tunnel.setChecked(OutputSetting.isTunnelingEnabled());""")
    src = one(src, """    private void onTunnelChanged(CompoundButton button, boolean enabled) {
        player.setTunnelingEnabled(enabled);
    }""", """    private void onTunnelChanged(CompoundButton button, boolean enabled) {
        if (!ownsPanel() || button != binding.tunnel || !usable(button) || !binding.tunnelRow.isShown()
                || !player.canSetTunneling()) return;
        player.setTunnelingEnabled(enabled);
        if (ownsPanel()) bindTunneling();
    }""")
    src = one(src, """    private void onDolbyVisionChecked(ChipGroup group, List<Integer> checkedIds) {
        if (checkedIds.isEmpty()) return;""", """    private void onDolbyVisionChecked(ChipGroup group, List<Integer> checkedIds) {
        if (!ownsPanel() || group != binding.dolbyVisionGroup || !usable(group) || checkedIds.isEmpty()) return;""")
    for method in ("onDolbyVisionFinished", "onMpvOutputFinished"):
        src = one(src, f"    private void {method}(@Nullable Throwable error) {{\n        if (released) return;",
                  f"    private void {method}(@Nullable Throwable error) {{\n        if (!ownsPanel()) return;")
    src = one(src, """    private void updateMpvControls() {
        updateDolbyVision();""", """    private void updateMpvControls() {
        if (!ownsPanel()) return;
        updateDolbyVision();""")
    src = one(src, """        if (canChange || pending != null) button.setEnabled(pending == null);
        button.setClickable(canChange && pending == null);""",
              """        boolean available = canChange && pending == null;
        button.setEnabled(available);
        button.setClickable(available);""")
    src = one(src, """    private void onMpvGpuNextClicked(View view) {
        setMpvVideoOutput""", """    private void onMpvGpuNextClicked(View view) {
        if (!ownsPanel() || view != binding.mpvOutput.mpvGpuNext || !usable(view)) return;
        setMpvVideoOutput""")
    src = one(src, """    private void onMpvVulkanClicked(View view) {
        setMpvVideoOutput""", """    private void onMpvVulkanClicked(View view) {
        if (!ownsPanel() || view != binding.mpvOutput.mpvVulkan || !usable(view)
                || !binding.mpvOutput.mpvVulkanRow.isShown() || !MpvUtil.isVulkanOutputSupported()) return;
        setMpvVideoOutput""")
    src = one(src, """        updateMpvOutputSwitch(binding.mpvOutput.mpvVulkan, vulkan, OutputSetting.isMpvVulkan(), canChange);
        binding.mpvOutput.mpvVulkanRow.setVisibility(MpvUtil.isVulkanSupported() ? View.VISIBLE : View.GONE);""",
              """        boolean vulkanSupported = MpvUtil.isVulkanOutputSupported();
        updateMpvOutputSwitch(binding.mpvOutput.mpvVulkan, vulkan, OutputSetting.isMpvVulkan(), canChange && vulkanSupported);
        binding.mpvOutput.mpvVulkanRow.setVisibility(vulkanSupported ? View.VISIBLE : View.GONE);""")
    src = one(src, """    private void onPresetChecked(ChipGroup group, List<Integer> checkedIds) {
        if (checkedIds.isEmpty())""", """    private void onPresetChecked(ChipGroup group, List<Integer> checkedIds) {
        if (!ownsPanel() || !usable(group)) return;
        if (checkedIds.isEmpty())""")
    src = one(src, """    private boolean onResetLong(View view) {
        resetAll();""", """    private boolean onResetLong(View view) {
        if (!ownsPanel() || view != binding.reset || !usable(view)) return true;
        resetAll();""")
    src = one(src, """    private void onReset(View view) {
        previewOriginal(false);""", """    private void onReset(View view) {
        if (!ownsPanel() || view != binding.reset || !usable(view)) return;
        previewOriginal(false);""")
    src = one(src, """        Slider slider = item.slider;
        slider.setContentDescription(item.title.getText());""", """        Slider slider = item.slider;
        Object owner = new Object();
        sliderOwners.put(slider, owner);
        slider.setContentDescription(item.title.getText());""")
    src = one(src, """            if (!fromUser) return;
            previewOriginal(false);""", """            if (!fromUser || !ownsPanel() || source != slider || !usable(source) || sliderOwners.get(source) != owner) return;
            previewOriginal(false);""")
    src = one(src, """    private void apply() {
        if (isPlayerAvailable()) player.refreshVideoSetting();""", """    private void apply() {
        if (ownsPanel()) player.refreshVideoSetting();""")
    src = one(src, """    private void previewOriginal(boolean original) {
        if (previewOriginal == original) return;""", """    private void previewOriginal(boolean original) {
        if (original && (!ownsPanel() || !usable(binding.compare))) return;
        if (previewOriginal == original) return;""")
    return one(src, """        if (!isPlayerAvailable()) return;
        player.previewVideoSetting(original);""", """        // Clear a held comparison on the original player during ordinary
        // close, but do not cancel a replacement player's own comparison.
        if (!isPlayerAvailable() || eventSource != player.getVideoSettingEventSource()) return;
        player.previewVideoSetting(original);""")


def tv_audio_output_active_view(src):
    src = one(src, """    private boolean ownsPanel() {
        return !released && eventSource == player.getPlayer();
    }""", """    private boolean ownsPanel() {
        return !released && eventSource != null && !player.isReleased() && eventSource == player.getPlayer();
    }""")
    return one(src, """    private void onAudioPassThroughChanged(CompoundButton button, boolean enabled) {
        if (!ownsPanel()) return;
        button.setEnabled(false);""", """    private void onAudioPassThroughChanged(CompoundButton button, boolean enabled) {
        if (!ownsPanel() || button != binding.audioPassThrough || !button.isAttachedToWindow()
                || !button.isShown() || !button.isEnabled() || isAudioPassThroughChanging()) return;
        button.setEnabled(false);""")


def tv_live_plain_catalog_shape(src):
    # An HTTP success alone does not identify a playlist. Retain explicit
    # empty M3U/TXT/group JSON declarations, but never publish an accidental
    # empty catalog parsed from an ordinary error page or a truncated entry.
    src = one(src, """        String json = content.text();
        if (json.trim().isEmpty())""", """        String json = withoutCatalogBom(content.text());
        if (json.trim().isEmpty())""")
    src = one(src, """    private Live parseText(Config config, Decoder.Content content, Read request) {
        Live live = new Live(UriUtil.getName(config.getUrl()), config.getUrl()).sync();""",
              """    private Live parseText(Config config, Decoder.Content content, Read request) throws IOException {
        String text = withoutCatalogBom(content.text());
        if (isHtmlCatalogResponse(text)) throw new IOException();
        Live live = new Live(UriUtil.getName(config.getUrl()), config.getUrl()).sync();""")
    src = one(src, """        LiveParser.text(live, content.text());
        return publishLoad""", """        LiveParser.text(live, text);
        boolean hasLines = live.getGroups().stream().flatMap(group -> group.getChannel().stream())
                .anyMatch(channel -> channel.getUrls().stream().anyMatch(line -> line != null && !line.trim().isEmpty()));
        if (!hasLines && !isExplicitEmptyCatalog(text)) throw new IOException();
        return publishLoad""")
    src = one(src, """        if (isInlineCatalog(object)) {
            Live live = publishInlineCatalog(config, object, request);""",
              """        if (isInlineCatalog(object)) {
            JsonElement declaration = object.get("lives");
            // Json.safeListElement accepts one object as well as an array.
            // Preserve both; an unrelated JSON error is not an empty live list.
            if (declaration == null || (!declaration.isJsonObject() && !declaration.isJsonArray())) throw new IOException();
            Live live = publishInlineCatalog(config, object, request);""")
    return one(src, "    private Live checkJson(Config config, JsonObject object, Read request) throws Throwable {",
              """    private static String withoutCatalogBom(String text) {
        return text.startsWith("\\uFEFF") ? text.substring(1) : text;
    }

    private static boolean isHtmlCatalogResponse(String text) {
        String first = text.trim().toLowerCase(java.util.Locale.ROOT);
        // Reject an unmistakable HTML document, even if its page text has a
        // comma and an http link that would look like a TXT row.
        return htmlTag(first, "<!doctype html") || htmlTag(first, "<html");
    }

    private static boolean htmlTag(String text, String start) {
        return text.startsWith(start) && (text.length() == start.length()
                || text.charAt(start.length()) == '>' || Character.isWhitespace(text.charAt(start.length())));
    }

    private static boolean isExplicitEmptyCatalog(String text) {
        if (Json.isArray(text)) {
            // The same group JSON format accepted by LiveParser.start().
            for (JsonElement item : Json.parse(text).getAsJsonArray()) {
                if (!item.isJsonObject()) return false;
                JsonElement channels = item.getAsJsonObject().get("channel");
                if (channels == null || !channels.isJsonArray() || channels.getAsJsonArray().size() != 0) return false;
            }
            return true;
        }
        boolean declared = false;
        for (String raw : text.replace("\\r\\n", "\\n").replace('\\r', '\\n').split("\\n")) {
            String line = raw.trim();
            if (line.isEmpty()) continue;
            if (line.startsWith("#EXTINF")) return false; // an unfinished station is not an explicit clear
            if (line.startsWith("#EXTM3U") && (line.length() == 7 || Character.isWhitespace(line.charAt(7))
                    || line.charAt(7) == ':' || line.charAt(7) == ',')) {
                declared = true;
                continue;
            }
            int comma = line.indexOf(',');
            if ("#genre#".equals(line) || (comma >= 0 && "#genre#".equals(line.substring(comma + 1).trim()))) {
                declared = true;
                continue;
            }
            if (line.startsWith("#")) continue;
            int eq = line.indexOf('=');
            if (eq >= 0 && switch (line.substring(0, eq)) {
                case "ua", "parse", "click", "header", "format", "origin", "referer", "forceKey" -> true;
                default -> false;
            }) continue;
            return false;
        }
        return declared;
    }

    private Live checkJson(Config config, JsonObject object, Read request) throws Throwable {""")


def tv_live_direct_group_json(src):
    # Direct group arrays use precisely the existing group parser used by
    # a child list. Do not feed JSON punctuation through the legacy TXT parser.
    return one(src, """        if (!live.getGroups().isEmpty()) return;
        Live rows = pendingRows(live);
        // A bare CR separates rows too; deleting it splices stations and their URLs.""",
              """        if (!live.getGroups().isEmpty()) return;
        if (text.startsWith("\\uFEFF")) text = text.substring(1);
        if (Json.isArray(text)) {
            json(live, text);
            return;
        }
        Live rows = pendingRows(live);
        // A bare CR separates rows too; deleting it splices stations and their URLs.""")


def tv_vod_active_line(src):
    return one(src, """    private void moveEpisode(int offset, boolean notify, boolean reversed) {
        if (!state.hasEpisode()) return;
        Episode item = state.getRelativeEpisode(offset);
        if (!item.isSelected()) selectEpisode(item);
        else if (notify && offset > 0) host.showNoNext(reversed);
        else if (notify) host.showNoPrev(reversed);
    }""", """    private void moveEpisode(int offset, boolean notify, boolean reversed) {
        VodPlayRequest active = state.getActiveRequest();
        if (active != null) {
            // The highlighted line can be browsing-only: an unmatched line
            // does not replace the currently playing or requested episode.
            Flag owner = state.findFlag(host.getVodKey(), active);
            Episode current = state.findEpisode(host.getVodKey(), owner, active);
            if (current == null) return;
            List<Episode> episodes = owner.getEpisodes();
            int next = episodes.indexOf(current) + offset;
            if (next >= 0 && next < episodes.size()) {
                if ((owner != state.getFlag() || !current.isSelected()) && !restorePlaybackSelection(active)) return;
                selectEpisode(episodes.get(next));
                return;
            }
        } else {
            if (!state.hasEpisode()) return;
            Episode item = state.getRelativeEpisode(offset);
            if (!item.isSelected()) {
                selectEpisode(item);
                return;
            }
        }
        if (notify && offset > 0) host.showNoNext(reversed);
        else if (notify) host.showNoPrev(reversed);
    }""")


def tv_vod_active_line_preload(src):
    return one(src, """        if (!state.hasEpisode() || !host.canPreloadNext()) return null;
        History history = state.getHistory();""", """        if (!state.hasEpisode() || !host.canPreloadNext()) return null;
        VodPlayRequest active = state.getPlayingRequest();
        // Browsing a line with no matching current episode must not queue
        // media from a different line or an unselected episode.
        if (active == null || !active.matches(host.getVodKey(), state.getFlag(), state.getEpisode())) return null;
        History history = state.getHistory();""")


def tv_vod_ordinary_retry_line(src):
    return one(src, """    private void reloadPlayback() {
        preloader.clear();
        host.stopPlaybackForRefresh();
        restorePlaybackSelection(state.getPlayingRequest());
        requestSelectedEpisode();
    }""", """    private void reloadPlayback() {
        boolean ordinary = !isResolvedPlayback();
        VodPlayRequest active = ordinary ? state.getActiveRequest() : null;
        preloader.clear();
        host.stopPlaybackForRefresh();
        if (ordinary) {
            // Retry the episode that was actually requested, not a
            // browsing-only line. Stopping must not supersede a newer request.
            if (state.getActiveRequest() != active) return;
            if (!restorePlaybackSelection(active) && active != null) {
                showMissingEpisode(state.getHistory(), R.string.error_episode_missing);
                return;
            }
        } else restorePlaybackSelection(state.getPlayingRequest());
        requestSelectedEpisode();
    }""")


def tv_chapter_row_identity(src):
    src = one(src, "    private final List<MediaChapter> mItems;",
              "    private final List<MediaChapter> mItems;\n    private long generation;")
    src = one(src, """    public ChapterAdapter addAll(List<MediaChapter> items) {
        mItems.clear();""", """    public ChapterAdapter addAll(List<MediaChapter> items) {
        generation++;
        mItems.clear();""")
    src = one(src, """        MediaChapter item = mItems.get(position);
        holder.binding.text.setSelected(item.selected);
        holder.binding.text.setText(getText(item));""", """        MediaChapter item = mItems.get(position);
        long owner = generation;
        holder.bind(item, position, owner);
        holder.binding.text.setSelected(item.selected);
        holder.binding.text.setText(getText(item));
        holder.itemView.setOnClickListener(view -> {
            int row = holder.getBindingAdapterPosition();
            if (view == holder.itemView && holder.getBindingAdapter() == this
                    && owner == generation && holder.owner == owner && holder.item == item
                    && holder.position == position && row == position && row >= 0 && row < mItems.size()
                    && mItems.get(row) == item && view.isAttachedToWindow() && view.isShown() && view.isEnabled())
                listener.onItemClick(item);
        });
    }

    @Override
    public void onViewRecycled(@NonNull ViewHolder holder) {
        holder.bind(null, RecyclerView.NO_POSITION, generation);
        holder.itemView.setOnClickListener(null);
        super.onViewRecycled(holder);""")
    return one(src, """    public class ViewHolder extends RecyclerView.ViewHolder implements View.OnClickListener {

        private final AdapterChapterBinding binding;

        public ViewHolder(@NonNull AdapterChapterBinding binding) {
            super(binding.getRoot());
            this.binding = binding;
            itemView.setOnClickListener(this);
        }

        @Override
        public void onClick(View view) {
            listener.onItemClick(mItems.get(getLayoutPosition()));
        }
    }""", """    public class ViewHolder extends RecyclerView.ViewHolder {

        private final AdapterChapterBinding binding;
        private MediaChapter item;
        private int position = RecyclerView.NO_POSITION;
        private long owner;

        private void bind(MediaChapter item, int position, long owner) {
            if (this.item == item && this.position == position && this.owner == owner) return;
            // A queued confirmation belongs to the displayed chapter, not
            // a different chapter later rebound at the same recycler slot.
            itemView.cancelPendingInputEvents();
            itemView.setPressed(false);
            this.item = item;
            this.position = position;
            this.owner = owner;
        }

        public ViewHolder(@NonNull AdapterChapterBinding binding) {
            super(binding.getRoot());
            this.binding = binding;
        }
    }""")



def tv_plain_http_catalog_tokens(src):
    # A direct HTTP fragment is part of the provider URL, not a new backup
    # line or a playlist format/group marker. Keep non-HTTP and advanced
    # declaration/inline-option parsing on the exact original path.
    src = one(src, '    private static final Pattern M3U = Pattern.compile("^(?!.*#genre#).*#EXTM3U.*", Pattern.MULTILINE);',
                  '    private static final Pattern M3U = Pattern.compile("^[\\t ]*#EXTM3U(?:[\\t ,:].*|$)", Pattern.MULTILINE);\n'
                  '    private static final Pattern TXT_ALT = Pattern.compile("#(?=[\\t ]*https?://)");\n'
                  '    private static final Pattern URI_HEAD = Pattern.compile("^[A-Za-z][A-Za-z0-9+.-]*://");')
    src = one(src, """    private static void txt(Live live, String text) {""",
              """    private static boolean plainHttpLine(String value) {
        String line = value.trim();
        return line.startsWith("http://") || line.startsWith("https://");
    }

    private static boolean plainHttpTxt(String value) {
        if (!plainHttpLine(value) || value.indexOf('|') >= 0) return false;
        for (String token : value.split("#", -1)) {
            String part = token.trim();
            if (URI_HEAD.matcher(part).find() && !plainHttpLine(part)) return false;
        }
        return true;
    }

    private static String[] plainHttpAlternatives(String value) {
        String[] urls = TXT_ALT.split(value, -1);
        for (int i = 0; i < urls.length; i++) {
            String line = urls[i].trim();
            int hash = line.indexOf('#');
            // Empty trailing separators were ignored by the existing TXT
            // format. Keep non-empty fragments exactly as supplied.
            if (hash >= 0 && line.substring(hash).chars().allMatch(ch -> ch == '#' || Character.isWhitespace(ch)))
                line = line.substring(0, hash).trim();
            urls[i] = line;
        }
        return urls;
    }

    private static void txt(Live live, String text) {""")
    src = one(src, """    private static void txt(Live live, String text) {
        Setting setting = Setting.create();""", """    private static void txt(Live live, String text) {
        Setting setting = Setting.create();
        boolean ordinary = true;""")
    src = one(src, """            if (setting.txtDirective(split[0])) {
                setting.check(line);
                continue;
            }
            if (line.contains("#genre#")) setting.clear();
            if (line.contains("#genre#")) live.getGroups().add(Group.create(split[0], live.isPass()));""", """            if (setting.txtDirective(split[0])) {
                ordinary = false;
                setting.check(line);
                continue;
            }
            boolean plain = ordinary && split.length > 1 && plainHttpTxt(split[1]);
            if (!plain && line.contains("#genre#")) {
                setting.clear();
                ordinary = true;
                live.getGroups().add(Group.create(split[0], live.isPass()));
            }""")
    src = one(src, '                for (String url : split[1].split("#")) {',
                  '                for (String url : plain ? plainHttpAlternatives(split[1]) : split[1].split("#")) {')
    src = one(src, """        Channel channel = Channel.create("");
        String pending = null;""", """        Channel channel = Channel.create("");
        String pending = null;
        boolean ordinary = true;""")
    src = one(src, """            if (setting.find(line)) {
                setting.check(line);""", """            if (setting.find(line)) {
                ordinary = false;
                setting.check(line);""")
    src = one(src, "                if (pending != null) setting.clear();",
                  "                if (pending != null) {\n                    setting.clear();\n                    ordinary = true;\n                }")
    src = one(src, """                if (parts.length > 1) setting.headers(parts[1]);
                channel.getUrls().add(parts[0]);
                setting.copy(channel).clear();""", """                if (parts.length > 1) setting.headers(parts[1]);
                channel.getUrls().add(ordinary && parts.length == 1 && plainHttpLine(parts[0]) ? parts[0].trim() : parts[0]);
                setting.copy(channel).clear();
                ordinary = true;""")
    return src


def tv_clock_owner(src):
    # The display / history clock is used by ordinary Home, Live, Video
    # and Cast. Each activity lifecycle owns at most one timer and one
    # pending main-thread delivery. Retired ticks cannot update a recreated
    # screen or record progress for a later playback owner.
    src = one(src, "    private Timer timer;", '''    private Timer timer;
    private long generation;
    private Tick pendingTick;
    private boolean released;''')
    src = one(src, '''    public Clock view(TextView view) {
        this.view = view;''', '''    public synchronized Clock view(TextView view) {
        if (!released) this.view = view;''')
    src = one(src, '''    public Clock format(String format) {
        this.format = DateTimeFormatter.ofPattern(format, Locale.getDefault());''',
              '''    public synchronized Clock format(String format) {
        if (!released) this.format = DateTimeFormatter.ofPattern(format, Locale.getDefault());''')
    src = one(src, '''    public void setCallback(Callback callback) {
        this.callback = callback;
    }

    public void start() {
        timer = new Timer();
        timer.schedule(new TimerTask() {
            @Override
            public void run() {
                App.post(() -> doJob());
            }
        }, 0, 1000);
    }

    private void doJob() {
        try {
            long time = System.currentTimeMillis();
            if (callback != null) callback.onTimeChanged(time);
            if (view != null) view.setText(format.format(LocalDateTime.now()));
        } catch (Exception ignored) {
        }
    }

    public Clock stop() {
        if (timer != null) timer.cancel();
        return this;
    }

    public void release() {
        if (timer != null) timer.cancel();
        if (callback != null) callback = null;
    }''', '''    public synchronized void setCallback(Callback callback) {
        if (!released) this.callback = callback;
    }

    public synchronized void start() {
        if (released) return;
        stop();
        long owner = generation;
        timer = new Timer();
        timer.schedule(new TimerTask() {
            @Override
            public void run() {
                enqueue(owner);
            }
        }, 0, 1000);
    }

    private synchronized void enqueue(long owner) {
        if (released || timer == null || generation != owner || pendingTick != null) return;
        pendingTick = new Tick(owner);
        App.post(pendingTick);
    }

    private final class Tick implements Runnable {
        private final long owner;
        private Tick(long owner) { this.owner = owner; }
        @Override public void run() { doJob(this); }
    }

    private synchronized void doJob(Tick tick) {
        if (released || timer == null || generation != tick.owner || pendingTick != tick) return;
        pendingTick = null;
        try {
            long time = System.currentTimeMillis();
            // Never derive history or playhead progress from the timer.
            // The existing callback continues to read the real player.
            if (callback != null) callback.onTimeChanged(time);
            if (!released && generation == tick.owner && timer != null && view != null)
                view.setText(format.format(LocalDateTime.now()));
        } catch (Exception ignored) {
        }
    }

    public synchronized Clock stop() {
        generation++;
        if (timer != null) timer.cancel();
        timer = null;
        if (pendingTick != null) App.removeCallbacks(pendingTick);
        pendingTick = null;
        return this;
    }

    public synchronized void release() {
        stop();
        released = true;
        callback = null;
        view = null;
        format = null;
    }''')
    return src


def tv_playback_content_rows(src):
    # Normal text transcript/danmaku rows seek to their own displayed time.
    # A held or queued TV confirm cannot inherit an asynchronously replaced
    # row, even when a different document has identical text and timestamps.
    src = one(src, "    private int active = RecyclerView.NO_POSITION;", """    private int active = RecyclerView.NO_POSITION;
    private long rowGeneration;
    private Object contentOwner;""")
    src = one(src, """    public void setItems(List<PlaybackContent> items, String keyword) {
        String query = keyword.trim();
        if (mItems.equals(items) && this.keyword.equals(query)) return;
        this.keyword = query;""", """    public void setItems(List<PlaybackContent> items, String keyword) {
        setItems(items, keyword, null);
    }

    public void setItems(List<PlaybackContent> items, String keyword, Object owner) {
        String query = keyword.trim();
        if (java.util.Objects.equals(contentOwner, owner) && mItems.equals(items) && this.keyword.equals(query)) return;
        contentOwner = owner;
        rowGeneration++;
        this.keyword = query;""")
    src = one(src, """        PlaybackContent item = mItems.get(position);
        bindTime(holder, item);
        bindContent(holder, item);
        bindState(holder, item);""", """        PlaybackContent item = mItems.get(position);
        Object owner = holder.bind(item, rowGeneration);
        long generation = rowGeneration;
        bindTime(holder, item);
        bindContent(holder, item);
        bindState(holder, item);
        holder.itemView.setOnClickListener(view -> {
            int row = holder.getBindingAdapterPosition();
            if (view == holder.itemView && holder.bindingOwner == owner && generation == rowGeneration
                    && holder.matches(item, generation) && holder.getBindingAdapter() == this
                    && view.isAttachedToWindow() && view.isShown() && view.isEnabled()
                    && row >= 0 && row < mItems.size() && mItems.get(row) == item) listener.onItemClick(item);
        });""")
    src = one(src, """        if (!payloads.isEmpty() && payloads.stream().allMatch(Boolean.TRUE::equals)) bindState(holder, mItems.get(position));
        else onBindViewHolder(holder, position);""", """        PlaybackContent item = mItems.get(position);
        if (holder.matches(item, rowGeneration) && !payloads.isEmpty() && payloads.stream().allMatch(Boolean.TRUE::equals)) bindState(holder, item);
        else onBindViewHolder(holder, position);""")
    src = one(src, """    public class ViewHolder extends RecyclerView.ViewHolder implements View.OnClickListener {""", """    @Override
    public void onViewRecycled(@NonNull ViewHolder holder) {
        holder.retire();
        holder.itemView.setOnClickListener(null);
        super.onViewRecycled(holder);
    }

    public class ViewHolder extends RecyclerView.ViewHolder {""")
    return one(src, """        private String secondaryDescription;

        public ViewHolder(@NonNull AdapterPlaybackContentBinding binding) {
            super(binding.getRoot());
            this.binding = binding;
            itemView.setOnClickListener(this);
        }

        @Override
        public void onClick(View view) {
            int position = getBindingAdapterPosition();
            if (position != RecyclerView.NO_POSITION) listener.onItemClick(mItems.get(position));
        }""", """        private String secondaryDescription;
        private PlaybackContent boundItem;
        private long generation;
        private Object bindingOwner;

        public ViewHolder(@NonNull AdapterPlaybackContentBinding binding) {
            super(binding.getRoot());
            this.binding = binding;
        }

        private boolean matches(PlaybackContent item, long owner) {
            return bindingOwner != null && boundItem == item && generation == owner;
        }

        private Object bind(PlaybackContent item, long owner) {
            if (!matches(item, owner)) {
                retire();
                boundItem = item;
                generation = owner;
                bindingOwner = new Object();
            }
            return bindingOwner;
        }

        private void retire() {
            boundItem = null;
            bindingOwner = null;
            itemView.cancelPendingInputEvents();
            itemView.setPressed(false);
        }""")


def tv_setting_sheet_launch(src, kind):
    # The ordinary existing FragmentManager check only sees committed
    # fragments. Keep show() asynchronous and reserve the specific sheet
    # kind until the transaction's normal on-commit callback.
    return one(src, """    public void show(FragmentActivity activity) {
        FragmentManager manager = activity.getSupportFragmentManager();
        if (manager.isStateSaved()) return;
        for (Fragment fragment : manager.getFragments()) if (fragment instanceof BottomSheet || fragment instanceof SideSheet) return;
        if (Util.isFullscreenLand(activity) || Util.isLeanback()) new SideSheet().show(manager, null);
        else new BottomSheet().show(manager, null);
    }""", f"""    public void show(FragmentActivity activity) {{
        TvPlaybackSheetLaunch.enqueue(activity, {kind}.class,
                fragment -> fragment instanceof BottomSheet || fragment instanceof SideSheet,
                () -> Util.isFullscreenLand(activity) || Util.isLeanback() ? new SideSheet() : new BottomSheet(),
                () -> {{}});
    }}""")


def tv_speed_setting_sheet_launch(src):
    return one(src, """    public void show(FragmentActivity activity) {
        FragmentManager manager = activity.getSupportFragmentManager();
        if (manager.isStateSaved()) return;
        for (Fragment fragment : manager.getFragments()) if (fragment instanceof BottomSheet || fragment instanceof SideSheet) return;
        DialogFragment dialog = Util.isFullscreenLand(activity) || Util.isLeanback() ? new SideSheet() : new BottomSheet();
        dialog.show(manager, null);
    }""", """    public void show(FragmentActivity activity) {
        TvPlaybackSheetLaunch.enqueue(activity, SpeedSettingDialog.class,
                fragment -> fragment instanceof BottomSheet || fragment instanceof SideSheet,
                () -> Util.isFullscreenLand(activity) || Util.isLeanback() ? new SideSheet() : new BottomSheet(),
                () -> {});
    }""")


def tv_decoder_setting_dialog_owner(src):
    src = tv_setting_sheet_launch(src, "DecoderSettingDialog")
    src = one(src, "import com.fongmi.android.tv.utils.ResUtil;",
              "import com.fongmi.android.tv.ui.activity.PlaybackActivity;\nimport com.fongmi.android.tv.utils.ResUtil;")
    src = one(src, "    public static final class BottomSheet extends BaseBottomSheetDialog {",
              """    private static DecoderSettingPanel createPanel(Fragment fragment, DialogDecoderModeBinding binding,
                                                    PlayerManager player, Runnable dismissStale) {
        return new DecoderSettingPanel(binding, player, dismissStale,
                () -> fragment.getView() == binding.getRoot()
                        && PlaybackDialog.isCurrentPlayer(fragment, player)
                        && ((PlaybackActivity) fragment.requireActivity()).ownsNativeTrackSelection(player));
    }

    public static final class BottomSheet extends BaseBottomSheetDialog {""")
    anchor = """            if (player == null) return;
            panel = new DecoderSettingPanel(binding, player, this::dismissAllowingStateLoss);"""
    replacement = """            if (player == null || binding == null) return;
            panel = createPanel(this, binding, player, this::dismissAllowingStateLoss);"""
    if src.count(anchor) != 2:
        raise ValueError("Review both TV decoder sheet owners")
    return src.replace(anchor, replacement)


def tv_decoder_setting_panel_owner(src):
    # A decoder change may recover an error by preparing the current item.
    # An old sheet must not apply its posted input to a new playback on the
    # same engine object. Keep the existing supported-mode and row guards.
    src = one(src, "    private final Runnable dismissStale;", """    private final Runnable dismissStale;
    private final java.util.function.BooleanSupplier ownsView;
    private final String documentId;
    private final String playbackId;
    private final long playbackAttempt;""")
    src = one(src, """    DecoderSettingPanel(DialogDecoderModeBinding binding, PlayerManager player, Runnable dismissStale) {""",
              """    DecoderSettingPanel(DialogDecoderModeBinding binding, PlayerManager player, Runnable dismissStale,
                        java.util.function.BooleanSupplier ownsView) {""")
    src = one(src, """        this.source = player.getPlayer();
        this.dismissStale = dismissStale;""",
              """        this.source = player.getPlayer();
        this.dismissStale = dismissStale;
        this.ownsView = ownsView;
        this.documentId = player.getDocumentId();
        this.playbackId = player.getPlaybackId();
        this.playbackAttempt = player.getPlaybackAttempt();""")
    src = one(src, """            SettingPanelViews.bindTabs(binding.tabGroup, getTabs(), index -> {
                trackType""",
              """            SettingPanelViews.bindTabs(binding.tabGroup, getTabs(), index -> {
                if (!ownsPlayer()) return;
                trackType""")
    src = one(src, """        if (source != null && source == player.getPlayer() && !player.isReleased()) return true;""",
              """        if (source != null && source == player.getPlayer() && !player.isReleased()
                && ownsView.getAsBoolean()
                && java.util.Objects.equals(documentId, player.getDocumentId())
                && java.util.Objects.equals(playbackId, player.getPlaybackId())
                && playbackAttempt == player.getPlaybackAttempt()) return true;""")
    src = one(src, """        if (shown) row.getRoot().setOnClickListener(view -> selectMode(current, mode));""",
              """        if (shown) row.getRoot().setOnClickListener(view -> selectMode(current, row, view, mode));""")
    src = one(src, """    private void selectMode(Rows current, DecoderMode mode) {
        if (rows != current || !ownsPlayer()) return;
        if (mode == player.getDecoderMode(current.trackType())) return;""",
              """    private void selectMode(Rows current, ViewDecoderModeRowBinding row, View view, DecoderMode mode) {
        if (rows != current || !ownsPlayer() || view != row.getRoot() || !view.isAttachedToWindow()
                || !view.isShown() || !view.isEnabled()) return;
        if (mode == player.getDecoderMode(current.trackType())
                || !player.getSupportedDecoderModes(current.trackType()).contains(mode)) return;""")
    return src


def tv_simple_playback_sheet_launch(src, kind):
    return one(src, f"""    public void show(FragmentActivity activity) {{
        FragmentManager manager = activity.getSupportFragmentManager();
        if (manager.isStateSaved()) return;
        for (Fragment fragment : manager.getFragments()) if (fragment instanceof {kind}) return;
        show(manager, null);
    }}""", f"""    public void show(FragmentActivity activity) {{
        TvPlaybackSheetLaunch.enqueue(activity, {kind}.class,
                fragment -> fragment instanceof {kind}, () -> this, () -> {{}});
    }}""")


def tv_content_sheet_launch(src):
    return one(src, """    public void show(FragmentActivity activity) {
        if (!(activity instanceof PlaybackActivity)) return;
        FragmentManager manager = activity.getSupportFragmentManager();
        if (manager.isStateSaved()) return;
        for (Fragment fragment : manager.getFragments()) if (fragment instanceof BottomSheet || fragment instanceof SideSheet) return;
        State state = new ViewModelProvider(activity).get(State.class);
        state.tab = type;
        showSheet(activity);
    }

    private static void showSheet(FragmentActivity activity) {
        FragmentManager manager = activity.getSupportFragmentManager();
        if (manager.isStateSaved()) return;
        for (Fragment fragment : manager.getFragments()) if (fragment instanceof BottomSheet || fragment instanceof SideSheet) return;
        if (PlaybackDialog.usesSideSheet(activity)) new SideSheet().show(manager, null);
        else new BottomSheet().show(manager, null);
    }""", """    public void show(FragmentActivity activity) {
        if (!(activity instanceof PlaybackActivity)) return;
        showSheet(activity, () -> new ViewModelProvider(activity).get(State.class).tab = type);
    }

    private static void showSheet(FragmentActivity activity) {
        showSheet(activity, () -> {});
    }

    private static void showSheet(FragmentActivity activity, Runnable prepare) {
        TvPlaybackSheetLaunch.enqueue(activity, PlaybackContentDialog.class,
                fragment -> fragment instanceof BottomSheet || fragment instanceof SideSheet,
                () -> PlaybackDialog.usesSideSheet(activity) ? new SideSheet() : new BottomSheet(),
                prepare);
    }""")


def tv_playback_content_state_owner(src):
    return one(src, "    public static final class State extends ViewModel {", """    public static final class State extends ViewModel {

        final TvPlaybackContentLease tvContentLease = new TvPlaybackContentLease();""")


def tv_playback_content_panel_owner(src):
    # This is the ordinary TV text content viewer only. No player/core,
    # protected source, optical observation, or signature path changes.
    src = one(src, "    private final Executor executor;", """    private final Executor executor;
    private final Object contentOwner = new Object();
    private boolean contentRetired;""")
    src = one(src, """    void start() {
        running = true;""", """    void start() {
        if (running && state.tvContentLease.isActive(contentOwner)) return;
        contentRetired = false;
        running = true;
        state.tvContentLease.activate(contentOwner);""")
    src = one(src, """    void stop() {
        running = false;""", """    void stop() {
        boolean owned = state.tvContentLease.isActive(contentOwner);
        contentRetired = true;
        running = false;""")
    src = one(src, """        PlayerManager player = player();
        if (player != null) player.setSubtitleContentEnabled(false);
        App.removeCallbacks(runnable, search);
        saveScroll();""", """        state.tvContentLease.stop(contentOwner);
        App.removeCallbacks(runnable, search);
        if (owned) saveScroll();""")
    src = one(src, """    private void update() {
        if (!running) return;""", """    private void update() {
        if (!running || !state.tvContentLease.isActive(contentOwner)) return;""")
    src = one(src, """            if (state.follow[state.tab]) scrollToCurrent(false);
        }
        App.post(runnable, 500);""", """            if (state.follow[state.tab]) scrollToCurrent(false);
        } else state.tvContentLease.update(contentOwner, null, false);
        App.post(runnable, 500);""")
    src = one(src, """    private void selectTab() {
        MaterialButton tab = state.tab == PlaybackContentDialog.SUBTITLE ? binding.subtitles : binding.danmaku;
        if (Util.isLeanback()) {
            binding.getRoot().post(() -> {
                tab.requestFocus();
                binding.tabs.check(tab.getId());
            });
        } else {""", """    private void selectTab() {
        int selected = state.tab;
        MaterialButton tab = selected == PlaybackContentDialog.SUBTITLE ? binding.subtitles : binding.danmaku;
        if (Util.isLeanback()) {
            binding.getRoot().post(() -> {
                if (!ownsContentView() || state.tab != selected || !tab.isAttachedToWindow() || !tab.isShown() || !tab.isEnabled()) return;
                tab.requestFocus();
                binding.tabs.check(tab.getId());
            });
        } else {""")
    src = one(src, """    private void showTab(int tab) {
        if (state.tab == tab) return;""", """    private boolean ownsContentView() {
        return !contentRetired && (!running || state.tvContentLease.isActive(contentOwner));
    }

    private void showTab(int tab) {
        if (!ownsContentView() || state.tab == tab) return;""")
    src = one(src, """    private void refresh(boolean force) {
        PlayerManager player = player();
        if (player == null) return;""", """    private void refresh(boolean force) {
        if (!ownsContentView()) return;
        PlayerManager player = player();
        if (player == null) {
            state.tvContentLease.update(contentOwner, null, false);
            return;
        }""")
    src = one(src, "        player.setSubtitleContentEnabled(running && isSubtitle);", "        state.tvContentLease.update(contentOwner, player, running && isSubtitle);")
    src = one(src, '        ContentContext context = new ContentContext(source, player.getKey() + "\\n" + player.getUrl(), state.tab, selections, timeOffset, player.getSubtitleOffsets(), source == null ? null : source.getCurrentTimeline());', '        ContentContext context = new ContentContext(source, player.getKey() + "\\n" + player.getUrl(), state.tab, selections, timeOffset, player.getSubtitleOffsets(), source == null ? null : source.getCurrentTimeline(),\n                player.getDocumentId(), player.getPlaybackId(), player.getPlaybackAttempt());')
    src = one(src, "        replaceItems(items, keyword);", "        replaceItems(items, keyword, context);")
    src = one(src, "    private void replaceItems(List<PlaybackContent> items, String keyword) {", "    private void replaceItems(List<PlaybackContent> items, String keyword, ContentContext context) {")
    src = one(src, "        adapter.setItems(items, keyword);", "        adapter.setItems(items, keyword, context);")
    src = one(src, """    private boolean isCurrent(ContentContext context) {
        PlayerManager player = player();""", """    private boolean isCurrent(ContentContext context) {
        if (!ownsContentView()) return false;
        PlayerManager player = player();""")
    src = one(src, "        if (context.source() != null && !Objects.equals(context.timeline(), context.source().getCurrentTimeline())) return false;", """        if (!Objects.equals(context.document(), player.getDocumentId()) || !Objects.equals(context.playback(), player.getPlaybackId())
                || context.attempt() != player.getPlaybackAttempt()) return false;
        if (context.source() != null && !Objects.equals(context.timeline(), context.source().getCurrentTimeline())) return false;""")
    src = one(src, "    private record ContentContext(Player source, String media, int tab, SubtitleSelections selections, long offset, SubtitleOffsets offsets, Timeline timeline) {", "    private record ContentContext(Player source, String media, int tab, SubtitleSelections selections, long offset, SubtitleOffsets offsets, Timeline timeline, String document, String playback, long attempt) {")
    return one(src, """    public void onItemClick(PlaybackContent item) {
        PlayerManager player = player();
        if (player == null || !isCurrent(renderedContext)) return;""", """    public void onItemClick(PlaybackContent item) {
        if (!running || !state.tvContentLease.isActive(contentOwner)) return;
        PlayerManager player = player();
        if (player == null || player.getPlayer() == null || !isCurrent(renderedContext)) return;""")


def tv_browser_document_generation(src):
    # Read only the existing ordinary browser's document epoch. No playback
    # navigation, page callbacks, renderer, WebView security policy or bridge
    # behavior is changed. A playback/released view has no browser document.
    return one(src, "    private int pageGeneration;", """    private int pageGeneration;

    public int tvBrowserDocumentGeneration() {
        return browserListener == null || released ? -1 : pageGeneration;
    }""")


def tv_web_document_results(src):
    # Ordinary TV WebActivity open/save-document callbacks only. Keep the
    # ActivityResult registrations and all browser, URI validation, upload,
    # download transport, storage permission, and Mobile sources unchanged.
    src = one(src, '    private static final String EXTRA_WEB = "web";', """    private static final String EXTRA_WEB = "web";
    private static final String TV_DOCUMENT_STATE = "tv_web_document_state";
    private boolean tvFileAwaiting;
    private boolean tvDownloadAwaiting;
    private BrowserWebView tvFileOwner;
    private String tvFilePage;
    private int tvFilePageGeneration = -1;""")
    src = one(src, """    protected void initView(Bundle savedInstanceState) {
        if (!initOptions""", """    protected void initView(Bundle savedInstanceState) {
        if (savedInstanceState != null) {
            Bundle documents = savedInstanceState.getBundle(TV_DOCUMENT_STATE);
            // Legacy state cannot identify an outstanding fixed launcher.
            // Reopen the ordinary browser instead of guessing which request
            // the framework's retained result belongs to.
            if (documents == null) {
                finish();
                return;
            }
            tvFileAwaiting = documents.getBoolean("file");
            tvDownloadAwaiting = documents.getBoolean("download");
        }
        if (!initOptions""")
    src = one(src, "    private void setSystemBars(int color) {", """    @Override
    protected void onSaveInstanceState(Bundle state) {
        super.onSaveInstanceState(state);
        Bundle documents = new Bundle();
        // Retain only outstanding-result drains, never the callback, page URL,
        // selected URI or download bytes across process recreation.
        documents.putBoolean("file", tvFileAwaiting);
        documents.putBoolean("download", tvDownloadAwaiting);
        state.putBundle(TV_DOCUMENT_STATE, documents);
    }

    private void setSystemBars(int color) {""")
    src = one(src, """        completeFileChooser(null);
        fileCallback = callback;
        try {
            FileChooser.from(fileLauncher).show(params.getAcceptTypes());
        } catch (RuntimeException e) {
            completeFileChooser(null);
            Notify.show(Notify.getError(R.string.error_file_open, e));
        }""", """        if (tvFileAwaiting) {
            // The same fixed launcher can still return the previous file.
            // Cancel both requests, but drain that old result before another
            // chooser is allowed to claim this callback slot.
            ValueCallback<Uri[]> previous = fileCallback;
            completeFileChooser(null);
            if (callback != previous) callback.onReceiveValue(null);
            return;
        }
        if (tvDownloadAwaiting || isFinishing() || isDestroyed() || webView == null || webView.getUrl() == null
                || webView.tvBrowserDocumentGeneration() < 0) {
            callback.onReceiveValue(null);
            return;
        }
        fileCallback = callback;
        tvFileOwner = webView;
        tvFilePage = webView.getUrl();
        tvFilePageGeneration = webView.tvBrowserDocumentGeneration();
        tvFileAwaiting = true;
        try {
            FileChooser.from(fileLauncher).show(params.getAcceptTypes());
        } catch (RuntimeException e) {
            tvFileAwaiting = false;
            completeFileChooser(null);
            Notify.show(Notify.getError(R.string.error_file_open, e));
        }""")
    src = one(src, """    private void onFileChooserResult(ActivityResult result) {
        Uri[] uris""", """    private void onFileChooserResult(ActivityResult result) {
        if (!tvFileAwaiting) return;
        tvFileAwaiting = false;
        if (fileCallback == null || isFinishing() || isDestroyed() || webView == null || webView != tvFileOwner
                || tvFilePage == null || !tvFilePage.equals(webView.getUrl())
                || tvFilePageGeneration < 0 || tvFilePageGeneration != webView.tvBrowserDocumentGeneration()) {
            completeFileChooser(null);
            return;
        }
        Uri[] uris""")
    src = one(src, """        if (fileCallback == null) return;
        ValueCallback<Uri[]> callback = fileCallback;
        fileCallback = null;
        callback.onReceiveValue(uris);""", """        ValueCallback<Uri[]> callback = fileCallback;
        fileCallback = null;
        tvFileOwner = null;
        tvFilePage = null;
        tvFilePageGeneration = -1;
        if (callback != null) callback.onReceiveValue(uris);""")
    src = one(src, """        if (this.download != null) {
            Notify.show(R.string.error_file_save);
            return;
        }
        this.download = download;
        try {
            downloadLauncher.launch(createDownloadIntent(download));
        } catch (RuntimeException e) {
            this.download = null;
            Notify.show(Notify.getError(R.string.error_file_save, e));
        }""", """        if (this.download != null || tvDownloadAwaiting || tvFileAwaiting || isFinishing() || isDestroyed() || webView == null) {
            Notify.show(R.string.error_file_save);
            return;
        }
        this.download = download;
        tvDownloadAwaiting = true;
        try {
            downloadLauncher.launch(createDownloadIntent(download));
        } catch (RuntimeException e) {
            tvDownloadAwaiting = false;
            this.download = null;
            Notify.show(Notify.getError(R.string.error_file_save, e));
        }""")
    return one(src, """    private void onDownloadResult(ActivityResult result) {
        BrowserWebView.Download download = this.download;
        this.download = null;
        if (download == null || result.getResultCode() != Activity.RESULT_OK || result.getData() == null) return;""", """    private void onDownloadResult(ActivityResult result) {
        if (!tvDownloadAwaiting) return;
        tvDownloadAwaiting = false;
        BrowserWebView.Download download = this.download;
        this.download = null;
        if (download == null || isFinishing() || isDestroyed()
                || result.getResultCode() != Activity.RESULT_OK || result.getData() == null) return;""")


def tv_subtitle_export_ownership(src):
    # A failed ordinary document launch or work submission must not pin a
    # translated caption, block the next export, or try an unauthorized path.
    src = one(src, "    @Nullable private PendingSubtitleExport pendingSubtitleExport;",
              """    @Nullable private PendingSubtitleExport pendingSubtitleExport;
    @Nullable private PendingSubtitleExport tvSubtitlePermission;""")
    src = one(src, '        if (pendingSubtitleExport != null || !SubtitleTranslation.isTranslated(subtitle.id) || !"file".equals(subtitle.uri.getScheme())) return;',
              '        if (isFinishing() || isDestroyed() || pendingSubtitleExport != null || tvSubtitlePermission != null || !SubtitleTranslation.isTranslated(subtitle.id) || !"file".equals(subtitle.uri.getScheme())) return;')
    src = one(src, """        } catch (ActivityNotFoundException e) {
            pendingSubtitleExport = null;
            exportSubtitleToDownloads(export, filename);
        }""", """        } catch (ActivityNotFoundException e) {
            if (pendingSubtitleExport != export) return;
            pendingSubtitleExport = null;
            exportSubtitleToDownloads(export, filename);
        } catch (RuntimeException e) {
            if (pendingSubtitleExport != export) return;
            pendingSubtitleExport = null;
            failSubtitleExport(export);
        }""")
    src = one(src, """    private void exportSubtitleToDownloads(PendingSubtitleExport export, String filename) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) saveSubtitleToDownloads(export, filename);
        else PermissionUtil.requestFile(this, granted -> onSubtitleExportPermission(export, filename, granted));
    }""", """    private void exportSubtitleToDownloads(PendingSubtitleExport export, String filename) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            saveSubtitleToDownloads(export, filename);
            return;
        }
        tvSubtitlePermission = export;
        try {
            PermissionUtil.requestFile(this, () -> tvOwnsSubtitlePermission(export),
                    granted -> onSubtitleExportPermission(export, filename, granted),
                    () -> tvFailSubtitlePermission(export));
        } catch (RuntimeException e) {
            tvFailSubtitlePermission(export);
        }
    }

    private void tvFailSubtitlePermission(PendingSubtitleExport export) {
        if (tvSubtitlePermission != export) return;
        if (!tvOwnsSubtitlePermission(export)) {
            tvReleaseSubtitlePermission();
            return;
        }
        tvSubtitlePermission = null;
        failSubtitleExport(export);
    }

    private boolean tvOwnsSubtitlePermission(PendingSubtitleExport export) {
        return tvSubtitlePermission == export && !isFinishing() && !isDestroyed();
    }

    private void tvReleaseSubtitlePermission() {
        PendingSubtitleExport export = tvSubtitlePermission;
        tvSubtitlePermission = null;
        if (export != null) SubtitleTranslation.releaseExport(export.id());
    }""")
    src = one(src, """    private void onSubtitleExportPermission(PendingSubtitleExport export, String filename, boolean granted) {
        if (granted) {""", """    private void onSubtitleExportPermission(PendingSubtitleExport export, String filename, boolean granted) {
        if (tvSubtitlePermission != export) return;
        if (!tvOwnsSubtitlePermission(export)) {
            tvReleaseSubtitlePermission();
            return;
        }
        tvSubtitlePermission = null;
        if (granted) {""")
    src = one(src, "        if (isFinishing() && pendingSubtitleExport != null) SubtitleTranslation.releaseExport(pendingSubtitleExport.id());",
              """        tvReleaseSubtitlePermission();
        if (isFinishing() && pendingSubtitleExport != null) SubtitleTranslation.releaseExport(pendingSubtitleExport.id());""")
    src = one(src, """    private void saveSubtitleToDownloads(PendingSubtitleExport export, String filename) {
        Task.execute(() -> writeSubtitleToDownloads(export, filename));
    }""", """    private void failSubtitleExport(PendingSubtitleExport export) {
        SubtitleTranslation.releaseExport(export.id());
        Notify.show(R.string.error_file_save);
    }

    private void submitSubtitleExport(PendingSubtitleExport export, Runnable work) {
        try {
            Task.execute(work);
        } catch (RuntimeException e) {
            failSubtitleExport(export);
        }
    }

    private void saveSubtitleToDownloads(PendingSubtitleExport export, String filename) {
        submitSubtitleExport(export, () -> writeSubtitleToDownloads(export, filename));
    }""")
    src = one(src, """            SubtitleExport.toDownloads(getContentResolver(), export.file(), filename);
            App.post(() -> Notify.show(R.string.content_translation_export_downloads));
        } catch (IOException | SecurityException e) {""", """            SubtitleExport.toDownloads(getContentResolver(), export.file(), filename);
            App.post(() -> Notify.show(R.string.content_translation_export_downloads));
        } catch (IOException | RuntimeException e) {""")
    src = one(src, "            Task.execute(() -> writeSubtitleExport(export, destination));",
              "            submitSubtitleExport(export, () -> writeSubtitleExport(export, destination));")
    return one(src, """            SubtitleExport.copy(getContentResolver(), export.file(), destination);
        } catch (IOException | SecurityException e) {""", """            SubtitleExport.copy(getContentResolver(), export.file(), destination);
        } catch (IOException | RuntimeException e) {""")


def tv_subtitle_permission_failure(src):
    # Preserve all existing permission entry points. Only this ordinary
    # export caller needs to observe a refused or unscheduled deferred request.
    anchor = "    public static void requestFile(Fragment fragment, Consumer<Boolean> callback) {"
    return one(src, anchor, """    public static void requestFile(FragmentActivity activity, BooleanSupplier current,
                                   Consumer<Boolean> callback, Runnable onFailure) {
        if (!current.getAsBoolean()) return;
        boolean requestAllFiles = canRequestAllFiles(activity);
        if (hasFilePermission(activity, requestAllFiles)) {
            callback.accept(true);
            return;
        }
        boolean posted = activity.getWindow().getDecorView().post(() -> {
            if (!isActive(activity, null) || !current.getAsBoolean()) return;
            try {
                requestFile(PermissionX.init(activity), requestAllFiles, granted -> {
                    if (current.getAsBoolean()) callback.accept(granted);
                });
            } catch (RuntimeException e) {
                if (current.getAsBoolean()) onFailure.run();
            }
        });
        if (!posted && current.getAsBoolean()) onFailure.run();
    }

""" + anchor)


def tv_guide_requested_day(src):
    # A provider's accepted daily XML may include the programme already in
    # progress at midnight. Preserve it without claiming a missing day exists.
    return one(src, "            return date == null ? days.values().iterator().next() : days.getOrDefault(date, new Epg());",
               """            if (date == null) return days.values().iterator().next();
            Epg today = days.get(date);
            if (today == null) return new Epg();
            long midnight = LocalDate.parse(date, Formatters.DATE).atStartOfDay(zoneId).toInstant().toEpochMilli();
            List<EpgData> carry = new ArrayList<>();
            for (Epg other : days.values()) {
                if (other == today) continue;
                for (EpgData row : other.getList()) {
                    if (row.getStartTime() < midnight && row.getEndTime() > midnight) carry.add(copyEntry(row));
                }
            }
            if (carry.isEmpty()) return today;
            carry.addAll(today.getList());
            record Airing(String title, long start, long end) {}
            Set<Airing> seen = new HashSet<>();
            carry.removeIf(row -> !seen.add(new Airing(row.getTitle(), row.getStartTime(), row.getEndTime())));
            carry.sort(Comparator.comparingLong(EpgData::getStartTime));
            today.setList(carry);
            return today;""")


def tv_guide_requested_day_merge(src):
    # A later separately loaded yesterday must not repeat the very same
    # programme already contained in its accepted neighbour's daily result.
    return one(src, """        list.addAll(today.getList());
        list.sort(Comparator.comparingLong(EpgData::getStartTime));""",
               """        list.addAll(today.getList());
        record Airing(String title, long start, long end) {}
        java.util.Set<Airing> seen = new java.util.HashSet<>();
        list.removeIf(row -> !seen.add(new Airing(row.getTitle(), row.getStartTime(), row.getEndTime())));
        list.sort(Comparator.comparingLong(EpgData::getStartTime));""")


def tv_subtitle_cache_publications(src):
    # The ordinary cache cleaner already honors Download's local retain table.
    # A published caption or accepted export must share that lifetime guard.
    src = one(src, "import com.github.catvod.runtime.OcrRuntime;",
              "import com.github.catvod.net.Download;\nimport com.github.catvod.runtime.OcrRuntime;")
    src = one(src, "import java.io.File;", "import java.io.Closeable;\nimport java.io.File;")
    src = one(src, "    private static final Map<String, File> EXPORT_FILES = new HashMap<>();",
              """    private static final Map<String, File> EXPORT_FILES = new HashMap<>();
    private static final Map<File, Closeable> TV_CAPTION_CACHE_PINS = new HashMap<>();""")
    src = one(src, """    private boolean retainPublication(File temporary, File file) throws IOException {
        synchronized (PLAYBACK_FILES) {
            if (!file.isFile()) Path.move(temporary, file);
            if (!publications.add(file)) return false;
            PLAYBACK_FILES.merge(file, 1, Integer::sum);
            return true;
        }
    }""", """    private boolean retainPublication(File temporary, File file) throws IOException {
        synchronized (PLAYBACK_FILES) {
            try {
                tvRetainCaptionCache(file);
                if (!file.isFile()) Path.move(temporary, file);
                if (!publications.add(file)) return false;
                PLAYBACK_FILES.merge(file, 1, Integer::sum);
                return true;
            } finally {
                if (!PLAYBACK_FILES.containsKey(file) && !EXPORT_FILES.containsValue(file)) tvReleaseCaptionCache(file);
            }
        }
    }""")
    src = one(src, """    public static void retainExport(String id, File file) {
        synchronized (PLAYBACK_FILES) {
            EXPORT_FILES.put(id, file);
        }
    }""", """    public static boolean retainExport(String id, File file) {
        synchronized (PLAYBACK_FILES) {
            File previous = EXPORT_FILES.get(id);
            if (previous != null && !previous.equals(file)) return false;
            boolean accepted = false;
            try {
                tvRetainCaptionCache(file);
                if (!file.isFile()) return false;
                EXPORT_FILES.put(id, file);
                accepted = true;
                return true;
            } catch (IOException | SecurityException e) {
                return false;
            } finally {
                // A same-process recreation can find its own earlier export
                // lease after the source was removed. Retire only that exact
                // lease on refusal, not another id/file or a playback owner.
                if (!accepted && previous != null) EXPORT_FILES.remove(id, file);
                if (!PLAYBACK_FILES.containsKey(file) && !EXPORT_FILES.containsValue(file)) tvReleaseCaptionCache(file);
            }
        }
    }""")
    return one(src, """    private static void deleteUnowned(File file) {
        if (!PLAYBACK_FILES.containsKey(file) && !EXPORT_FILES.containsValue(file)) file.delete();
    }""", """    private static void deleteUnowned(File file) {
        if (PLAYBACK_FILES.containsKey(file) || EXPORT_FILES.containsValue(file)) return;
        try {
            file.delete();
        } finally {
            tvReleaseCaptionCache(file);
        }
    }

    private static void tvRetainCaptionCache(File file) throws IOException {
        if (!TV_CAPTION_CACHE_PINS.containsKey(file)) TV_CAPTION_CACHE_PINS.put(file, Download.retain(file));
    }

    private static void tvReleaseCaptionCache(File file) {
        Closeable pin = TV_CAPTION_CACHE_PINS.remove(file);
        if (pin != null) {
            try {
                pin.close();
            } catch (IOException ignored) {
                // The shared local-retain handle normally closes in memory.
            }
        }
    }""")


def tv_subtitle_export_cache_pin(src):
    # A restored document result still belongs to its old launch even if the
    # private source file is gone; consume that result without writing.
    src = one(src, """            SubtitleTranslation.retainExport(id, file);
            pendingSubtitleExport = new PendingSubtitleExport(id, file);""",
              """            pendingSubtitleExport = new PendingSubtitleExport(id, file, SubtitleTranslation.retainExport(id, file));""")
    src = one(src, """        PendingSubtitleExport export = new PendingSubtitleExport(UUID.randomUUID().toString(), file);
        SubtitleTranslation.retainExport(export.id(), file);""",
              """        String id = UUID.randomUUID().toString();
        if (!SubtitleTranslation.retainExport(id, file)) {
            Notify.show(R.string.error_file_save);
            return;
        }
        PendingSubtitleExport export = new PendingSubtitleExport(id, file, true);""")
    src = one(src, """        PendingSubtitleExport export = pendingSubtitleExport;
        pendingSubtitleExport = null;
        if (export == null) return;""",
              """        PendingSubtitleExport export = pendingSubtitleExport;
        pendingSubtitleExport = null;
        if (export == null) return;
        if (!export.retained()) {
            if (result.getResultCode() == Activity.RESULT_OK) Notify.show(R.string.error_file_save);
            return;
        }""")
    src = one(src, "    private record PendingSubtitleExport(String id, File file) {}",
              "    private record PendingSubtitleExport(String id, File file, boolean retained) {}")
    return one(src, "        if (isFinishing() && pendingSubtitleExport != null) SubtitleTranslation.releaseExport(pendingSubtitleExport.id());",
               "        if (isFinishing() && pendingSubtitleExport != null && pendingSubtitleExport.retained()) SubtitleTranslation.releaseExport(pendingSubtitleExport.id());")


def tv_ordinary_numeric_writes(src, setting):
    # Coordinate only the known ordinary TV numeric controls and the three paired preset/reset flags with backup
    # preference rollback. Do not change engine, routing, auth or unknown keys.
    keys = {
        "SubtitleSetting": (
            "subtitle_scale", "subtitle_bitmap_brightness", "subtitle_position",
            "subtitle_edge_width", "subtitle_shadow", "subtitle_secondary_position",
            "subtitle_foreground_opacity", "subtitle_background_opacity", "subtitle_edge_opacity",
            "subtitle_style", "subtitle_foreground_color", "subtitle_background_color",
            "subtitle_edge_type", "subtitle_edge_color", "subtitle_secondary_track"),
        "DanmakuSetting": (
            "danmaku_text_scale", "danmaku_transparency", "danmaku_shadow_transparency",
            "danmaku_stroke_width_multiplier", "danmaku_projection_offset_x", "danmaku_projection_offset_y",
            "danmaku_projection_transparency", "danmaku_scroll_area_ratio",
            "danmaku_line_spacing", "danmaku_scroll_gap_ratio", "danmaku_style_mode",
            "danmaku_color_mode", "danmaku_max_on_screen", "danmaku_max_scroll_lines",
            "danmaku_max_top_lines", "danmaku_max_bottom_lines", "danmaku_duration", "danmaku_fixed_duration"),
        "SpeedSetting": ("speed_long_press",),
        "VideoSetting": (
            "video_saturation", "video_contrast", "video_brightness", "video_sharpness",
            "video_shadow", "video_gamma", "video_hue", "video_temperature", "video_preset", "video_enabled"),
        "AudioSetting": (
            "audio_preset", "audio_stability", "audio_dialogue", "audio_boost",
            "audio_preamp", "audio_center_gain", "audio_balance", "audio_channel_mode", "audio_enabled", "audio_loudness"),
        "PlayerSetting": ("size", "scale", "buffer", "KEY_BACKGROUND"),
        "Setting": ("wall", "wall_type", "theme_color", "wall_color"),
        "PreloadSetting": ("preload_threads", "preload_size", "preload_time"),
        "LiveSetting": ("scale_live",),
    }
    for key in keys[setting]:
        token = key if key == "KEY_BACKGROUND" else f'"{key}"'
        if key == "KEY_BACKGROUND" and 'KEY_BACKGROUND = "background";' not in src:
            raise ValueError("Review ordinary background setting key")
        before = f"Prefers.put({token},"
        if before not in src:
            raise ValueError("Missing ordinary TV numeric setting writer " + key)
        src = src.replace(before, f"com.fingmi593.tv.TvRestorePreferences.putOrdinaryControl({token},")
    return src


def tv_font_permission_failure(src):
    # The ordinary Fragment font picker needs the same deferred failure
    # outcome as the Activity export caller, without changing other callers.
    anchor = "    public static void requestNotify(FragmentActivity activity) {"
    return one(src, anchor, """    public static void requestFile(Fragment fragment, BooleanSupplier current,
                                   Consumer<Boolean> callback, Runnable onFailure) {
        if (!current.getAsBoolean()) return;
        FragmentActivity activity = fragment.requireActivity();
        if (!isActive(activity, fragment)) {
            onFailure.run();
            return;
        }
        boolean requestAllFiles = canRequestAllFiles(activity);
        if (hasFilePermission(activity, requestAllFiles)) {
            if (current.getAsBoolean()) callback.accept(true);
            return;
        }
        boolean posted = activity.getWindow().getDecorView().post(() -> {
            if (!current.getAsBoolean()) return;
            if (!isActive(activity, fragment)) {
                onFailure.run();
                return;
            }
            try {
                requestFile(PermissionX.init(fragment), requestAllFiles, granted -> {
                    if (current.getAsBoolean()) {
                        if (isActive(activity, fragment)) callback.accept(granted);
                        else onFailure.run();
                    }
                });
            } catch (RuntimeException e) {
                if (current.getAsBoolean()) onFailure.run();
            }
        });
        if (!posted && current.getAsBoolean()) onFailure.run();
    }

""" + anchor)


def tv_external_font_picker_failures(src):
    src = one(src, """    void bind(ChipGroup group, @Nullable ExternalFont.Item selected) {
        this.group = group;""", """    void bind(ChipGroup group, @Nullable ExternalFont.Item selected) {
        if (this.group != group) permissionRequest = null;
        this.group = group;""")
    src = one(src, """        Task.execute(() -> readFonts(selected, generation));""",
              """        try {
            Task.execute(() -> readFonts(selected, generation));
        } catch (RuntimeException e) {
            if (generation == loadGeneration) onLoadFailed(e);
        }""")
    src = one(src, """        PermissionUtil.requestFile(fragment, granted -> {
            if (permissionRequest != request) return;
            permissionRequest = null;
            if (!granted || !ownsPicker(generation, owner) || loading || pickerPending) return;
            pickerPending = true;
            pickerOwner = owner;
            pickerGeneration = generation;
            try {
                FileChooser.from(launcher).show(MIME_TYPES);
            } catch (IllegalStateException | android.content.ActivityNotFoundException e) {
                pickerPending = false;
                pickerOwner = null;
                Notify.show(R.string.error_file_open);
            }
        });""", """        java.util.function.BooleanSupplier current = () -> permissionRequest == request && ownsPicker(generation, owner);
        Runnable failed = () -> {
            if (permissionRequest != request) return;
            permissionRequest = null;
            if (ownsPicker(generation, owner)) Notify.show(R.string.error_file_open);
        };
        try {
            PermissionUtil.requestFile(fragment, current, granted -> {
                if (!current.getAsBoolean()) return;
                permissionRequest = null;
                if (!granted || loading || pickerPending) return;
                pickerPending = true;
                pickerOwner = owner;
                pickerGeneration = generation;
                try {
                    FileChooser.from(launcher).show(MIME_TYPES);
                } catch (RuntimeException e) {
                    if (pickerPending && pickerOwner == owner && pickerGeneration == generation) {
                        pickerPending = false;
                        pickerOwner = null;
                        Notify.show(R.string.error_file_open);
                    }
                }
            }, failed);
        } catch (RuntimeException e) {
            failed.run();
        }""")
    src = one(src, """    private void openFont(Uri uri) {
        if (group == null || !fragment.isAdded() || loading) return;
        loading = true;
        render();
        progressVisible = true;
        Notify.progress(fragment.requireContext());
        int generation = loadGeneration;
        Task.execute(() -> {
            if (subtitles) readOriginalFont(uri, generation);
            else importFontFile(uri, generation);
        });
    }""", """    private void openFont(Uri uri) {
        ChipGroup owner = group;
        int generation = loadGeneration;
        if (!ownsPicker(generation, owner) || loading) return;
        loading = true;
        try {
            render();
            Notify.progress(fragment.requireContext());
            progressVisible = true;
            Task.execute(() -> {
                if (subtitles) readOriginalFont(uri, generation);
                else importFontFile(uri, generation);
            });
        } catch (RuntimeException e) {
            if (ownsPicker(generation, owner)) onImportFailed(e);
        }
    }""")
    return one(src, """            postResult(generation, () -> onOriginalFontRead(faces));
        } catch (IOException | SecurityException e) {""",
               """            postResult(generation, () -> onOriginalFontRead(faces));
        } catch (IOException | RuntimeException e) {""")


def stage(dest):
    dest = dest.resolve()
    if dest.is_relative_to(REPO) or dest.exists():
        raise ValueError("Use a new external source directory")
    original = REPO / "app/src/main/java"
    app = EXO.parent.parent
    changed = {app / "App.java": mpv_app,
               app / "utils/Clock.java": tv_clock_owner,
               app / "utils/FileChooser.java": tv_imported_source_files,
               app / "utils/PermissionUtil.java": lambda s: tv_font_permission_failure(tv_subtitle_permission_failure(s)),
               app / "player/subtitle/SubtitleTranslation.java": tv_subtitle_cache_publications,
               app / "player/media/LocalSubtitleScanner.java": tv_local_subtitle_ownership,
               app / "ui/adapter/TrackAdapter.java": tv_track_row_names,
               app / "utils/UrlUtil.java": tv_local_picker_urls,
               app / "utils/FileUtil.java": tv_source_cache_ownership,
               app / "api/config/BaseConfig.java": lambda s: tv_live_station_base(tv_backup_source_base(vod_commit_base(s))),
               app / "db/BackupManager.java": lambda s: tv_backup_selection_owner(tv_backup_manager_integrity(tv_backup_manager(s))),
               app / "bean/History.java": tv_history_store_owner,
               app / "bean/Backup.java": lambda s: tv_backup_integrity(tv_history_store_backup(s)),
               app / "api/config/VodConfig.java": lambda s: tv_vod_backup_source(tv_direct_vod_option_publication(tv_vod_live_handoff(tv_vod_ordinary_status(vod_selection(s))))),
               app / "playback/vod/VodFallbackPolicy.java": vod_automatic_fallback_policy,
               app / "playback/vod/VodHistoryPolicy.java": lambda s: tv_history_write_ownership(tv_incognito_history_order(s)),
               app / "playback/vod/VodPlaybackController.java": lambda s: tv_vod_ordinary_retry_line(tv_vod_active_line(tv_history_replace_owner(vod_detail_preload_owner(vod_automatic_fallback_player(s))))),
               app / "playback/vod/VodPreloader.java": tv_vod_active_line_preload,
               app / "playback/vod/VodPlaybackHost.java": vod_catalogue_host,
               app / "api/config/LiveConfig.java": lambda s: tv_live_anonymous_bookmarks(tv_live_plain_catalog_shape(tv_live_favorite_resume(tv_live_station_owner(tv_live_depot_restore(tv_ordinary_vod_live_sync(live_config(s))))))),
               app / "bean/Group.java": tv_live_anonymous_group,
               app / "api/parser/LiveParser.java": lambda s: tv_plain_http_catalog_tokens(tv_live_direct_group_json(tv_live_child_http_status(s))),
               app / "api/parser/EpgParser.java": tv_guide_requested_day,
               app / "bean/Channel.java": tv_guide_requested_day_merge,
               app / "api/LiveApi.java": lambda s: live_empty_guide_retry_api(live_guide_cache_owner(s)),
               app / "bean/Epg.java": lambda s: live_guide_single_airing(live_empty_guide_retry_data(live_guide_gap_times(s))),
               app / "playback/live/LivePlaybackController.java": lambda src: tv_live_navigation_and_bookmarks(live_guide_click_airing(src)),
               app / "model/LiveViewModel.java": live_guide_view_owner,
               app / "api/config/WallConfig.java": wall_config,
               app / "ui/custom/CustomWallView.java": tv_wallpaper_view,
               app / "player/extractor/Strm.java": local_strm,
               app / "model/ModuleViewModel.java": module_health,
               EXO.parent / "PlaybackLog.java": private_playback_error_fields,
               EXO.parent / "engine/PlayerEngineFactory.java": player_engine,
               EXO.parent / "media/MediaItemFactory.java": media_item,
               EXO / "ExoCommand.java": command,
               EXO / "ExoSubtitleController.java": secondary_caption_canvas,
               app / "ui/custom/BrowserWebView.java": tv_browser_document_generation,
               app / "ui/activity/WebActivity.java": tv_web_document_results,
               app / "ui/activity/PlaybackActivity.java": lambda s: tv_subtitle_export_cache_pin(tv_subtitle_export_ownership(tv_resume_session_activity(tv_scrub_window_owner(tv_catalog_playback_lifecycle(tv_direct_resume_content_owner(tv_background_explicit_pause_activity(comments(s)))))))),
               app / "service/PlaybackService.java": lambda s: tv_resume_session_service(tv_playback_control_session(tv_background_explicit_pause_service(s))),
               app / "ui/custom/LiveSubtitleOverlay.java": overlay,
               app / "setting/PlayerSetting.java": lambda s: tv_ordinary_numeric_writes(mpv_selector(s), "PlayerSetting"),
               app / "setting/SubtitleSetting.java": lambda s: tv_ordinary_numeric_writes(s, "SubtitleSetting"),
               app / "setting/DanmakuSetting.java": lambda s: tv_ordinary_numeric_writes(s, "DanmakuSetting"),
               app / "setting/SpeedSetting.java": lambda s: tv_ordinary_numeric_writes(s, "SpeedSetting"),
               app / "setting/VideoSetting.java": lambda s: tv_ordinary_numeric_writes(s, "VideoSetting"),
               app / "setting/AudioSetting.java": lambda s: tv_ordinary_numeric_writes(s, "AudioSetting"),
               app / "setting/Setting.java": lambda s: tv_ordinary_numeric_writes(s, "Setting"),
               app / "setting/PreloadSetting.java": lambda s: tv_ordinary_numeric_writes(s, "PreloadSetting"),
               app / "setting/LiveSetting.java": lambda s: tv_ordinary_numeric_writes(s, "LiveSetting"),
               app / "ui/dialog/PlayerEngineDialog.java": mpv_selector,
               app / "ui/dialog/AudioSettingPanel.java": lambda src: tv_audio_output_active_view(panel(src)),
               app / "ui/dialog/VideoSettingPanel.java": tv_video_output_panel_owner,
               app / "ui/dialog/SubtitleOffsetPanel.java": subtitle_offset_panel,
               app / "ui/adapter/ChapterAdapter.java": tv_chapter_row_identity,
               app / "ui/adapter/TranslationServiceAdapter.java": tv_translation_row_owner,
               app / "ui/adapter/PlaybackContentAdapter.java": tv_playback_content_rows,
               app / "ui/dialog/SpeedSettingDialog.java": tv_speed_setting_sheet_launch,
               app / "ui/dialog/DecoderSettingDialog.java": tv_decoder_setting_dialog_owner,
               app / "ui/dialog/DecoderSettingPanel.java": tv_decoder_setting_panel_owner,
               app / "ui/dialog/AudioSettingDialog.java": lambda s: tv_setting_sheet_launch(s, "AudioSettingDialog"),
               app / "ui/dialog/VideoSettingDialog.java": lambda s: tv_setting_sheet_launch(s, "VideoSettingDialog"),
               app / "ui/dialog/SubtitleSettingDialog.java": lambda s: tv_setting_sheet_launch(s, "SubtitleSettingDialog"),
               app / "ui/dialog/DanmakuSettingDialog.java": lambda s: tv_setting_sheet_launch(s, "DanmakuSettingDialog"),
               app / "ui/dialog/PlaybackContentDialog.java": lambda s: tv_content_sheet_launch(tv_playback_content_state_owner(s)),
               app / "ui/dialog/PlaybackContentPanel.java": tv_playback_content_panel_owner,
               app / "ui/adapter/SubtitleAdapter.java": lambda s: tv_search_result_row_owner(s, "SubtitleSearchItem"),
               app / "ui/adapter/DanmakuAdapter.java": lambda s: tv_search_result_row_owner(s, "Danmaku"),
               app / "ui/dialog/SubtitleSearchDialog.java": lambda s: tv_simple_playback_sheet_launch(tv_subtitle_search_owner(s), "SubtitleSearchDialog"),
               app / "ui/dialog/DanmakuSearchDialog.java": lambda s: tv_simple_playback_sheet_launch(tv_danmaku_search_owner(s), "DanmakuSearchDialog"),
               app / "ui/dialog/PlaybackDialog.java": tv_local_danmaku_document_owner,
               app / "ui/dialog/TrackDialog.java": tv_ordinary_subtitle_picker,
               app / "ui/dialog/DanmakuDialog.java": lambda s: tv_simple_playback_sheet_launch(tv_local_danmaku_picker(tv_danmaku_menu_owner(s)), "DanmakuDialog"),
               app / "ui/dialog/DanmakuSettingPanel.java": lambda s: tv_danmaku_setting_control_owner(tv_danmaku_offset_owner(s)),
               app / "ui/dialog/ExternalFontSelector.java": lambda s: tv_external_font_picker_failures(tv_external_font_picker_owner(s)),
               app / "setting/SubtitleServiceSetting.java": tv_subtitle_service_owner,
               EXO.parent / "mpv/MpvScripts.java": local_scripts,
               EXO.parent / "mpv/MpvScriptSession.java": script_session,
               EXO.parent / "mpv/MpvUtil.java": mpv_util,
               EXO.parent / "mpv/MpvPlayerEngine.java": mpv_engine,
               EXO / "ExoUtil.java": util, EXO / "ExoPlayerSession.java": session,
               EXO / "ExoPlayerEngine.java": engine, EXO / "ExoMediaSourceFactory.java": media_source,
               EXO.parent / "subtitle/PrefetchedAudioSubtitleTranslation.java": prefetch,
               EXO.parent / "PlayerManager.java": lambda s: tv_playback_control_ownership(vod_catalogue_manager(manager(s))),
               EXO.parent / "NetworkWakeRetry.java": network_wake_retry, EXO / "ExoPlayerEffect.java": effects}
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
