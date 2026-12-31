package com.fongmi.android.tv.player.exo;

import android.app.ActivityManager;
import android.util.Log;

import androidx.annotation.Nullable;
import androidx.media3.common.C;
import androidx.media3.common.DolbyVisionOutputPolicy;
import androidx.media3.common.Format;
import androidx.media3.common.MediaItem;
import androidx.media3.common.PriorityTaskManager;
import androidx.media3.common.TrackSelectionOverride;
import androidx.media3.common.Tracks;
import androidx.media3.common.audio.AudioProcessor;
import androidx.media3.decoder.ffmpeg.FfmpegMotionInterpolationController;
import androidx.media3.exoplayer.DecoderManager;
import androidx.media3.exoplayer.DecoderMode;
import androidx.media3.exoplayer.ExoPlayer;
import androidx.media3.exoplayer.libass.LibassConfiguration;
import androidx.media3.exoplayer.libass.LibassPlaybackSession;
import androidx.media3.exoplayer.libass.LibassSubtitleController;
import androidx.media3.exoplayer.source.MediaSource;
import androidx.media3.exoplayer.source.preload.DefaultPreloadManager;
import androidx.media3.exoplayer.source.preload.MediaSourceFactorySupplier;
import androidx.media3.exoplayer.source.preload.NextMediaItemPreload;
import androidx.media3.exoplayer.source.preload.PreloadException;
import androidx.media3.exoplayer.text.SecondaryTextOutput;
import androidx.media3.exoplayer.text.SubtitleTranscriptSession;
import androidx.media3.exoplayer.trackselection.DecodeTrackSelector;
import androidx.media3.exoplayer.trackselection.DefaultTrackSelector;
import androidx.media3.exoplayer.trackselection.PreloadAudioTrackSelection;
import androidx.media3.exoplayer.trackselection.SecondaryTextTrackSelector;
import androidx.media3.exoplayer.trackselection.TrackSelector;
import androidx.media3.exoplayer.upstream.DefaultLoadErrorHandlingPolicy;

import com.fongmi.android.tv.App;
import com.fongmi.android.tv.bean.Track;
import com.fongmi.android.tv.player.subtitle.ExternalFont;
import com.fongmi.android.tv.player.subtitle.SubtitleFileContent;
import com.fongmi.android.tv.player.subtitle.SubtitleTranslation;
import com.fongmi.android.tv.player.track.TrackUtil;
import com.fongmi.android.tv.setting.OutputSetting;
import com.fongmi.android.tv.setting.PlayerSetting;
import com.fongmi.android.tv.setting.PreloadSetting;
import com.fongmi.android.tv.setting.SubtitleSetting;

import com.google.common.base.Function;
import com.google.common.base.Supplier;

import java.io.File;

final class ExoPlayerSession {

    private static final String TAG = ExoPlayerSession.class.getSimpleName();
    private static final int MAX_PRELOAD_BUFFER_BYTES = 64 * 1024 * 1024;
    private static final int LIBASS_MAX_RENDER_PIXELS = 3840 * 2160;
    private static final int LIBASS_LOW_RAM_MAX_RENDER_PIXELS = 1920 * 1080;
    private static final int LIBASS_MAX_BITMAP_CACHE_SIZE_MB = 48;
    private static final int LIBASS_MAX_GLYPH_COUNT = 4096;
    private static final long PRELOAD_DURATION_MS = 10_000;

    private final DecoderManager decoderManager;
    private final androidx.media3.decoder.ffmpeg.OpenTvRenderers renderers;
    @Nullable private ExoPreloadAdmission activePreload;

    androidx.media3.exoplayer.audio.TvAudioOutput audioOutput() { return renderers.audioOutput(); }
    private final LibassSubtitleController libassSubtitleController;
    private final LibassPlaybackSession libassPlaybackSession;
    private final SubtitleTranscriptSession subtitleTranscriptSession;
    private final MediaSourceFactorySupplier mediaSourceFactorySupplier;
    private final DefaultPreloadManager preloadManager;
    private final NextMediaItemPreload nextPreload;
    private final PreloadAudioTrackSelection preloadAudioSelection = new PreloadAudioTrackSelection();
    private boolean audioPassThrough;
    private @DolbyVisionOutputPolicy.Mode int dolbyVisionOutputPolicy;
    private final boolean decoderPrewarmingEnabled;
    private final int initialMotionFps;
    private final ExoPlayer player;
    private final FfmpegMotionInterpolationController motionController;

    ExoPlayerSession(AudioProcessor audioProcessor, PriorityTaskManager priorityTaskManager) {
        this.audioPassThrough = OutputSetting.isAudioPassThrough();
        this.dolbyVisionOutputPolicy = OutputSetting.getDolbyVisionOutputPolicy();
        this.initialMotionFps = OutputSetting.getMotionFps();
        this.decoderPrewarmingEnabled = PreloadSetting.shouldPrewarmDecoder();
        DecoderMode audioMode = DecoderMode.fromCommonDecoderMode(PlayerSetting.getDecoderMode(PlayerSetting.ENGINE_EXO, C.TRACK_TYPE_AUDIO));
        DecoderMode videoMode = DecoderMode.fromCommonDecoderMode(PlayerSetting.getDecoderMode(PlayerSetting.ENGINE_EXO, C.TRACK_TYPE_VIDEO));
        this.decoderManager = new DecoderManager(audioMode, videoMode);
        String audioDecoder = PlayerSetting.getPreferredDecoderName(PlayerSetting.ENGINE_EXO, C.TRACK_TYPE_AUDIO);
        String videoDecoder = PlayerSetting.getPreferredDecoderName(PlayerSetting.ENGINE_EXO, C.TRACK_TYPE_VIDEO);
        if (!audioDecoder.isEmpty()) decoderManager.setPreferredDecoderName(C.TRACK_TYPE_AUDIO, audioDecoder);
        if (!videoDecoder.isEmpty()) decoderManager.setPreferredDecoderName(C.TRACK_TYPE_VIDEO, videoDecoder);
        this.decoderManager.setTunnelingEnabled(OutputSetting.isTunnelingEnabled());
        TrackSelector.Factory decodeTrackSelectorFactory = context -> createTrackSelector();
        SecondaryTextTrackSelector.Factory secondaryTextTrackSelectorFactory = new SecondaryTextTrackSelector.Factory(decodeTrackSelectorFactory);
        SecondaryTextOutput secondaryTextOutput = new SecondaryTextOutput();
        this.libassPlaybackSession = createLibassPlaybackSession();
        this.subtitleTranscriptSession = new SubtitleTranscriptSession();
        this.subtitleTranscriptSession.setLoader(new SubtitleFileContent());
        this.mediaSourceFactorySupplier = ExoMediaSourceFactory.supplier(libassPlaybackSession, subtitleTranscriptSession, new DefaultLoadErrorHandlingPolicy());
        this.renderers = ExoUtil.buildRenderersFactory(audioProcessor, secondaryTextOutput, libassPlaybackSession, decoderManager, initialMotionFps, decoderPrewarmingEnabled);
        DefaultPreloadManager.Builder builder = createPreloadManagerBuilder(audioProcessor, secondaryTextTrackSelectorFactory, secondaryTextOutput);
        this.preloadManager = builder.build();
        this.player = ExoUtil.buildPlayer(builder, priorityTaskManager);
        this.nextPreload = new NextMediaItemPreload(player, preloadManager, this::onPreloadStarted, this::onPreloadRemoved);
        this.motionController = new FfmpegMotionInterpolationController(player);
        this.subtitleTranscriptSession.setPlayer(player);
        this.decoderManager.attach(player);
        this.libassSubtitleController = new LibassSubtitleController(player, libassPlaybackSession, secondaryTextTrackSelectorFactory, secondaryTextOutput, this::canAutoSelectSubtitle);
    }

    private boolean canAutoSelectSubtitle(Format format) {
        MediaItem.SubtitleConfiguration subtitle = subtitleTranscriptSession.getExternalSubtitle(format);
        return subtitle == null || !SubtitleTranslation.isTranslated(subtitle.id);
    }

    ExoPlayer player() {
        return player;
    }

    DecoderManager decoderManager() {
        return decoderManager;
    }

    FfmpegMotionInterpolationController motionController() {
        return motionController;
    }

    LibassPlaybackSession libassPlaybackSession() {
        return libassPlaybackSession;
    }

    SubtitleTranscriptSession subtitleTranscriptSession() {
        return subtitleTranscriptSession;
    }

    LibassSubtitleController libassSubtitleController() {
        return libassSubtitleController;
    }

    boolean hasSettingsChanged() {
        return hasPlaybackSettingsChanged() || decoderPrewarmingEnabled != PreloadSetting.shouldPrewarmDecoder();
    }

    boolean hasPlaybackSettingsChanged() {
        boolean outputChanged = isTunnelingEnabled() != OutputSetting.isTunnelingEnabled() || audioPassThrough != OutputSetting.isAudioPassThrough() || dolbyVisionOutputPolicy != OutputSetting.getDolbyVisionOutputPolicy();
        return outputChanged || getConfiguredMotionFps() != OutputSetting.getMotionFps();
    }

    void setDolbyVisionOutputPolicy(@DolbyVisionOutputPolicy.Mode int policy) {
        if (dolbyVisionOutputPolicy == policy) return;
        renderers.setDolbyVisionOutputPolicy(policy);
        // Runtime renderer update affects the active player; invalidate old prewarmed ownership.
        clearPreload();
        preloadManager.invalidate();
        dolbyVisionOutputPolicy = policy;
    }

    void setAudioPassThrough(boolean enabled) {
        if (audioPassThrough == enabled) return;
        renderers.setAudioPassthroughEnabled(enabled);
        clearPreload();
        preloadManager.invalidate();
        audioPassThrough = enabled;
    }

    void setTunnelingEnabled(boolean enabled) {
        decoderManager.setTunnelingEnabled(enabled);
    }

    private boolean isTunnelingEnabled() {
        return ((DefaultTrackSelector.Parameters) player.getTrackSelectionParameters()).tunnelingEnabled;
    }

    private DecodeTrackSelector createTrackSelector() {
        DecodeTrackSelector selector = preloadAudioSelection.createTrackSelector(App.get());
        decoderManager.registerTrackSelector(selector);
        ExoUtil.configureTrackSelector(selector);
        return selector;
    }

    private int getConfiguredMotionFps() {
        return motionController.isSupported() ? motionController.getTargetFps() : initialMotionFps;
    }

    void preload(ExoPreloadAdmission admission, long startPositionMs, long endingMs, Supplier<Boolean> canStart, Runnable onError) {
        clearPreload();
        activePreload = admission;
        MediaItem mediaItem = admission.item();
        nextPreload.preload(mediaItem, startPositionMs, endingMs,
                () -> activePreload == admission && admission.owns(mediaItem) && canStart.get(),
                error -> {
                    if (activePreload != admission || !admission.owns(error.mediaItem)) return;
                    clearPreload();
                    onPreloadError(error, onError);
                });
    }

    NextMediaItemPreload nextPreload() {
        return nextPreload;
    }

    private void onPreloadStarted(MediaItem mediaItem) {
        if (activePreload == null || !activePreload.owns(mediaItem)) return;
        preloadAudioSelection.set(mediaItem, findAudioPreference(mediaItem));
        libassPlaybackSession.setPreloadMediaItem(mediaItem);
    }

    private void onPreloadRemoved() {
        libassPlaybackSession.setPreloadMediaItem(null);
    }

    private void onPreloadError(PreloadException error, Runnable onError) {
        Log.w(TAG, "Preload failed", error);
        preloadAudioSelection.clear();
        onError.run();
    }

    void updatePreloadAudioPreference() {
        MediaItem item = nextPreload.getRegisteredMediaItem();
        if (item != null) preloadAudioSelection.update(item, findAudioPreference(item));
    }

    @Nullable
    private Function<Tracks, @org.jspecify.annotations.Nullable TrackSelectionOverride> findAudioPreference(MediaItem mediaItem) {
        Track track = Track.find(mediaItem.mediaId).stream().filter(item -> item.getType() == C.TRACK_TYPE_AUDIO && !item.isSecondary()).findFirst().orElse(null);
        return track == null ? null : tracks -> TrackUtil.findRestorationOverride(tracks, track);
    }

    MediaSource createMediaSource(MediaItem mediaItem) {
        preloadAudioSelection.clear();
        ExoPreloadAdmission prior = activePreload;
        if (prior != null && !prior.sameRequest(mediaItem)) clearPreload();
        MediaSource preloaded = nextPreload.getMediaSourceForPlayback(prior != null && prior.sameRequest(mediaItem) ? prior.item() : mediaItem);
        if (preloaded != null && prior != null && !prior.owns(preloaded.getMediaItem())) {
            clearPreload();
            preloaded = null;
        }
        return preloaded != null ? preloaded : mediaSourceFactorySupplier.get().createMediaSource(mediaItem);
    }

    MediaSource newMediaSource(MediaItem item) {
        return mediaSourceFactorySupplier.get().createMediaSource(item);
    }

    void clearPreload() {
        ExoPreloadAdmission previous = activePreload;
        activePreload = null;
        if (previous != null) previous.retire();
        preloadAudioSelection.clear();
        nextPreload.clear();
    }

    void onTrackRestoreRequested() {
        preloadAudioSelection.onTrackParametersRestored(player);
    }

    void release() {
        if (activePreload != null) activePreload.retire();
        activePreload = null;
        nextPreload.release();
        motionController.release();
        libassSubtitleController.close();
        subtitleTranscriptSession.close();
        preloadManager.release();
        decoderManager.detach();
        player.release();
        libassPlaybackSession.close();
    }

    private DefaultPreloadManager.Builder createPreloadManagerBuilder(AudioProcessor audioProcessor, SecondaryTextTrackSelector.Factory secondaryTextTrackSelectorFactory, SecondaryTextOutput secondaryTextOutput) {
        return new DefaultPreloadManager.Builder(App.get(), ignored -> DefaultPreloadManager.PreloadStatus.specifiedRangeLoaded(nextPreload.getStartPositionMs(), PRELOAD_DURATION_MS)).setMediaSourceFactorySupplier(mediaSourceFactorySupplier).setRenderersFactory(renderers).setTrackSelectorFactory(secondaryTextTrackSelectorFactory).setLoadControl(ExoUtil.buildLoadControl(MAX_PRELOAD_BUFFER_BYTES));
    }

    private static LibassPlaybackSession createLibassPlaybackSession() {
        File fontConfig = ExternalFont.prepareAndroidFontConfig();
        String fontConfigPath = fontConfig != null && fontConfig.length() > 0 ? fontConfig.getAbsolutePath() : null;
        ExternalFont.Item font = SubtitleSetting.getFont();
        String fontFamily = font == null ? null : font.familyName();
        String fontsDirectory = ExternalFont.getDirectory().getAbsolutePath();
        LibassConfiguration configuration = new LibassConfiguration.Builder().setFontConfig(fontConfigPath).setFontsDirectory(fontsDirectory).setDefaultFontFamily(fontFamily).setMaximumRenderPixels(getMaximumLibassRenderPixels()).setMaximumGlyphCount(LIBASS_MAX_GLYPH_COUNT).setMaximumBitmapCacheSizeMb(LIBASS_MAX_BITMAP_CACHE_SIZE_MB).build();
        return new LibassPlaybackSession(configuration);
    }

    private static int getMaximumLibassRenderPixels() {
        ActivityManager manager = App.get().getSystemService(ActivityManager.class);
        return manager != null && manager.isLowRamDevice() ? LIBASS_LOW_RAM_MAX_RENDER_PIXELS : LIBASS_MAX_RENDER_PIXELS;
    }

}
