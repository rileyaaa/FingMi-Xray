package com.fongmi.android.tv.player.exo;

import android.net.Uri;
import android.util.Log;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.media3.common.AudioAttributes;
import androidx.media3.common.C;
import androidx.media3.common.DecoderMode;
import androidx.media3.common.DiscMenuController;
import androidx.media3.common.DolbyVisionOutputPolicy;
import androidx.media3.common.Format;
import androidx.media3.common.MediaItem;
import androidx.media3.common.PlaybackException;
import androidx.media3.common.Player;
import androidx.media3.common.PriorityTaskManager;
import androidx.media3.common.TrackSelectionOverride;
import androidx.media3.common.text.SubtitleSelection.PrimaryResult;
import androidx.media3.common.Tracks;
import androidx.media3.common.audio.BufferedPlaybackPcmCapture;
import androidx.media3.common.text.CueGroup;
import androidx.media3.common.text.SubtitleContent;
import androidx.media3.common.text.SubtitleOffsets;
import androidx.media3.common.text.SubtitleSelectionState;
import androidx.media3.common.util.Consumer;
import androidx.media3.decoder.ffmpeg.FfmpegMotionInterpolationController;
import androidx.media3.exoplayer.ExoPlayer;
import androidx.media3.exoplayer.LiveWindowRecovery;
import androidx.media3.exoplayer.analytics.ActivePlaybackResources;
import androidx.media3.exoplayer.analytics.AnalyticsListener;
import androidx.media3.exoplayer.audio.CapturingAudioProcessor;
import androidx.media3.exoplayer.audio.AudioSink;
import androidx.media3.exoplayer.iso.IsoDiscPreparation;
import androidx.media3.exoplayer.iso.IsoNavigationPlayerController;
import androidx.media3.exoplayer.source.MediaSource;
import androidx.media3.exoplayer.text.SideloadedSubtitlePlayer.Support;
import androidx.media3.exoplayer.source.preload.PreloadedMediaItemQueue;
import androidx.media3.exoplayer.text.SubtitleTrackInfo;
import androidx.media3.exoplayer.util.EventLogger;
import androidx.media3.ui.PlayerView;

import com.fongmi.android.tv.App;
import com.fongmi.android.tv.R;
import com.fongmi.android.tv.player.audio.AudioSubtitleTranslation;
import com.fongmi.android.tv.player.audio.RealtimeAudioTranslation;
import com.fongmi.android.tv.player.effect.PlayerEffect;
import com.fongmi.android.tv.player.engine.PlayerEngine;
import com.fongmi.android.tv.player.extractor.SabrSource;
import com.fongmi.android.tv.player.media.MediaItemFactory;
import com.fongmi.android.tv.player.media.OpticalPlaybackAdmission;
import com.fongmi.android.tv.player.media.PlaySpec;
import com.fongmi.android.tv.server.LogSession;
import com.fongmi.android.tv.setting.OutputSetting;
import com.google.common.util.concurrent.Futures;
import com.google.common.util.concurrent.ListenableFuture;
import com.google.gson.JsonObject;

import java.util.List;

import okhttp3.WebSocket;

public class ExoPlayerEngine implements PlayerEngine, AnalyticsListener {

    private final ExoErrorMessageProvider provider;
    private final ExoSubtitleController subtitles;
    private final ExoPlayerSession session;
    private final ExoPlayerEffect effect;
    private final ExoDiskPreload preload;
    private final ExoPlayer player;
    private final AudioSubtitleTranslation audioTranslation;
    private final CapturingAudioProcessor translationTap;
    private final IsoNavigationPlayerController navigation;
    private final ActivePlaybackResources playbackResources = new ActivePlaybackResources(this::onAudioOutputChanged);
    private final Runnable updateLog = this::updateEventLogger;
    private final Runnable logListener = () -> App.post(updateLog);
    @Nullable private Runnable audioOutputListener;
    private EventLogger eventLogger;
    private ExoPreloadAdmission preloadAdmission;
    private long subtitleSelectionGeneration;
    private final androidx.media3.exoplayer.text.OpenSidecars sidecars;

    public androidx.media3.exoplayer.audio.TvAudioOutput audioOutput() { return session.audioOutput(); }

    @Override
    public void onAudioTrackInitialized(@NonNull EventTime eventTime, @NonNull AudioSink.AudioTrackConfig config) {
        audioOutput().initialized(config);
        onAudioOutputChanged();
    }

    @Override
    public void onAudioTrackReleased(@NonNull EventTime eventTime, @NonNull AudioSink.AudioTrackConfig config) {
        audioOutput().released(config);
        onAudioOutputChanged();
    }

    public ExoPlayerEngine(Player.Listener listener) {
        this(listener, RealtimeAudioTranslation::openSocket);
    }

    ExoPlayerEngine(Player.Listener listener, WebSocket.Factory translationSocket) {
        this.effect = new ExoPlayerEffect();
        PriorityTaskManager priorityTaskManager = new PriorityTaskManager();
        this.preload = new ExoDiskPreload(priorityTaskManager);
        this.provider = new ExoErrorMessageProvider();
        this.translationTap = new CapturingAudioProcessor(effect.getAudioProcessor());
        this.session = new ExoPlayerSession(translationTap, priorityTaskManager);
        this.player = session.player();
        this.sidecars = new androidx.media3.exoplayer.text.OpenSidecars(player, this::reloadSubtitleSource);
        this.translationTap.bindToPlayer(player);
        this.audioTranslation = new AudioSubtitleTranslation(player, new BufferedPlaybackPcmCapture(translationTap), translationSocket, this::getAudioTranslationOutputError);
        this.navigation = new IsoNavigationPlayerController(player);
        this.subtitles = new ExoSubtitleController(session, navigation.getPlayer());
        this.navigation.getPlayer().addListener(listener);
        this.navigation.observe(listener);
        this.player.addAnalyticsListener(this);
        this.player.addAnalyticsListener(playbackResources);
        this.effect.setPlayer(player, session.audioOutput());
        LogSession.get().addListener(logListener);
        updateEventLogger();
    }

    private void updateEventLogger() {
        boolean enabled = LogSession.get().isRunning();
        if (enabled && eventLogger == null) {
            eventLogger = new EventLogger("EventLogger-" + Integer.toHexString(System.identityHashCode(navigation.getPlayer())));
            player.addAnalyticsListener(eventLogger);
        } else if (!enabled && eventLogger != null) {
            player.removeAnalyticsListener(eventLogger);
            eventLogger = null;
        }
    }

    private void onAudioOutputChanged() {
        effect.applyAudioEffect();
        audioTranslation.onOutputChanged();
        if (audioOutputListener != null) audioOutputListener.run();
    }

    @Override
    public void setAudioOutputListener(@Nullable Runnable listener) {
        audioOutputListener = listener;
    }

    @Override
    public void onAudioSinkError(@NonNull EventTime eventTime, @NonNull Exception error) {
        if (eventLogger == null) return;
        String detail = "other";
        if (error instanceof AudioSink.InitializationException failure) {
            detail = "init state=" + failure.audioTrackState + " recoverable=" + failure.isRecoverable;
        } else if (error instanceof AudioSink.WriteException failure) {
            detail = "write code=" + failure.errorCode + " recoverable=" + failure.isRecoverable;
        }
        AudioAttributes attributes = player.getAudioAttributes();
        Log.e("TV-Playback", "player=" + Integer.toHexString(System.identityHashCode(navigation.getPlayer())) + " event=audioSinkError"
                + " elapsedRealtimeMs=" + eventTime.realtimeMs + " positionMs=" + eventTime.currentPlaybackPositionMs
                + " playerAudioSessionId=" + player.getAudioSessionId() + " tunnelingSettingEnabled=" + OutputSetting.isTunnelingEnabled()
                + " playerAudioUsage=" + attributes.usage + " playerAudioFlags=" + attributes.flags
                + " diagnostic=" + detail);
    }

    @Override
    public void onTracksChanged(@NonNull EventTime eventTime, @NonNull Tracks tracks) {
        effect.applyVideoEffect();
    }

    @Override
    public Type getType() {
        return Type.EXO;
    }

    @Override
    public boolean needsRebuild() {
        return session.hasSettingsChanged();
    }

    @Override
    public boolean canReuseForPreload() {
        return !session.hasPlaybackSettingsChanged();
    }

    @Override
    public ListenableFuture<Boolean> setDolbyVisionOutputPolicy(@DolbyVisionOutputPolicy.Mode int policy) {
        session.setDolbyVisionOutputPolicy(policy);
        return Futures.immediateFuture(false);
    }

    @Override
    public ListenableFuture<Void> setAudioPassThrough(boolean enabled) {
        session.setAudioPassThrough(enabled);
        return Futures.immediateVoidFuture();
    }

    public void updatePreloadAudioPreference() {
        session.updatePreloadAudioPreference();
    }

    public void setTunnelingEnabled(boolean enabled) {
        session.setTunnelingEnabled(enabled);
    }

    public boolean canRetryAfterTunnelingChange(@Nullable PlaybackException error, boolean enabled) {
        return session.decoderManager().canRetryAfterTunnelingChange(error, enabled);
    }

    @Override
    public Player getPlayer() {
        return navigation.getPlayer();
    }

    public ExoPlayer getExoPlayer() {
        return player;
    }

    @Override
    public int getAudioSubtitleTranslationError() {
        int error = getAudioTranslationOutputError();
        return error == AudioSubtitleTranslation.OUTPUT_PENDING ? R.string.audio_translation_pcm : error;
    }

    private int getAudioTranslationOutputError() {
        return AudioSubtitleTranslation.getOutputError(switch (audioOutput().processing()) {
            case androidx.media3.exoplayer.audio.TvAudioOutput.PASSTHROUGH -> androidx.media3.common.audio.PlaybackPcmCapture.Status.PASSTHROUGH;
            case androidx.media3.exoplayer.audio.TvAudioOutput.OTHER -> androidx.media3.common.audio.PlaybackPcmCapture.Status.UNSUPPORTED_OUTPUT;
            default -> translationTap.getStatus();
        });
    }

    @Override
    public AudioSubtitleTranslation getAudioSubtitleTranslation() {
        return audioTranslation;
    }

    public FfmpegMotionInterpolationController getMotionInterpolationController() {
        return session.motionController();
    }

    @Override
    public JsonObject getPlaybackLog() {
        return ExoPlaybackLog.snapshot(playbackResources);
    }

    @Override
    public DiscMenuController getDiscMenuController() {
        return navigation;
    }

    @Override
    public int getAudioChannelCount() {
        Format format = player.getAudioFormat();
        return format == null ? Format.NO_VALUE : format.channelCount;
    }

    @Override
    public PlayerEffect getEffect() {
        return effect;
    }

    @Override
    public void release() {
        audioTranslation.stop();
        LogSession.get().removeListener(logListener);
        App.removeCallbacks(updateLog);
        if (eventLogger != null) {
            Log.i("TV-Playback", "player=" + Integer.toHexString(System.identityHashCode(navigation.getPlayer())) + " event=engineRelease");
            player.removeAnalyticsListener(eventLogger);
            eventLogger = null;
        }
        cancelPendingSubtitleSelection();
        clearPreload();
        sidecars.close();
        subtitles.release();
        player.removeAnalyticsListener(this);
        player.removeAnalyticsListener(playbackResources);
        playbackResources.clear();
        preload.release();
        effect.release();
        navigation.close();
        session.release();
    }

    @Override
    public List<DecoderMode> getAvailableDecoderModes(@C.TrackType int trackType) {
        return session.decoderManager().getAvailableDecoderModes(App.get(), trackType);
    }

    @Override
    @Nullable
    public DecoderMode getDecoderMode(@C.TrackType int trackType) {
        return session.decoderManager().getDecoderMode(trackType);
    }

    @Override
    public void setDecoderMode(@C.TrackType int trackType, DecoderMode mode) {
        session.decoderManager().setDecoderMode(trackType, mode);
    }

    @Override
    public List<String> getDecoderNames(@C.TrackType int trackType) {
        return session.decoderManager().getDecoderNames(App.get(), trackType);
    }

    @Override
    public void setPreferredDecoderName(@C.TrackType int trackType, String name) {
        session.decoderManager().setPreferredDecoderName(trackType, name);
    }

    @Override
    public boolean canRetryAfterDecoderNameChange(@Nullable PlaybackException error, @C.TrackType int trackType) {
        return session.decoderManager().canRetryAfterDecoderNameChange(error, trackType);
    }

    @Override
    public boolean canRetryAfterDecoderChange(@Nullable PlaybackException error, @C.TrackType int trackType, DecoderMode mode) {
        return session.decoderManager().canRetryWithDecoderMode(error, trackType, mode);
    }

    @Override
    public void prepareForNewMedia() {
        cancelPendingSubtitleSelection();
        sidecars.reset();
        subtitles.prepareForNewMedia();
    }

    @Override
    public boolean setMediaItem(PlaySpec spec, long startPositionMs) {
        cancelPendingSubtitleSelection();
        sidecars.reset();
        MediaItem item = MediaItemFactory.from(spec);
        boolean iso = IsoDiscPreparation.isIso(item);
        var discAdmission = OpticalPlaybackAdmission.decide(item, spec.getScopedCalls(), spec.getAuth(), iso);
        if (discAdmission == OpticalPlaybackAdmission.Decision.REJECT) return false;
        cancelPendingSubtitleSelection();
        ExoPreloadAdmission prior = preloadAdmission;
        preloadAdmission = null;
        MediaSource source = navigation.prepareMediaSource(App.get(),
                session.createMediaSource(item), OpticalPlaybackAdmission.legacyInput(discAdmission,
                        () -> ExoMediaSourceFactory.createDataSourceFactory(spec.getHeaders(), spec.getAuth())));
        if (prior != null) prior.retire();
        if (source == null) return false;
        effect.clearAudioEffect();
        session.nextPreload().setPlaybackSource(source, startPositionMs, spec.getEnding(), !IsoDiscPreparation.isIso(item));
        preload.start(player, item);
        return true;
    }

    @Nullable
    @Override
    public SubtitleTrackInfo getSubtitleTrackInfo(TrackSelectionOverride selection) {
        return session.libassSubtitleController().getSubtitleTrackInfo(selection, session.subtitleTranscriptSession());
    }

    @Override
    public SubtitleTrackInfo.LiveOutput getSubtitleLiveOutput(TrackSelectionOverride selection) {
        return session.libassSubtitleController().getSubtitleLiveOutput(selection, session.subtitleTranscriptSession());
    }

    @Override
    public Runnable observeSubtitleText(TrackSelectionOverride selection, Consumer<String> listener) {
        return session.libassSubtitleController().observeSubtitleText(selection, session.subtitleTranscriptSession(), listener);
    }

    @Override
    public long getCurrentSubtitleEndTimeUs(TrackSelectionOverride selection, String text) {
        return session.libassSubtitleController().getCurrentSubtitleEndTimeUs(selection, session.subtitleTranscriptSession(), text);
    }

    @Override
    public Runnable observeBitmapSubtitleOutput(TrackSelectionOverride selection, Consumer<CueGroup> listener) {
        return session.libassSubtitleController().observeBitmapSubtitleOutput(selection, listener);
    }

    @Nullable
    @Override
    public Uri getExternalSubtitleUri(TrackSelectionOverride selection) {
        return session.subtitleTranscriptSession().getExternalSubtitleUri(selection);
    }

    @Override
    public Support getSubtitleAdditionSupport(boolean select) {
        return sidecarSupported() ? Support.DYNAMIC_ADDITION : Support.MEDIA_ITEM_CONFIGURATION;
    }

    @Override
    public boolean addSubtitleTrack(MediaItem.SubtitleConfiguration subtitle, boolean select, java.util.function.Consumer<@org.jspecify.annotations.Nullable TrackSelectionOverride> onCompleted) {
        long generation = subtitleSelectionGeneration;
        return sidecarSupported() && sidecars.submit(subtitle, select, selection -> {
            if (generation == subtitleSelectionGeneration) onCompleted.accept(selection);
        });
    }

    @Override
    public void cancelPendingSubtitleSelection() {
        subtitleSelectionGeneration++;
        sidecars.cancelSelection();
    }

    private boolean sidecarSupported() {
        MediaItem item = player.getCurrentMediaItem();
        return session.nextPreload().hasCurrentSource() && !navigation.isStarted() && sidecars.supported()
                && item != null && item.localConfiguration != null
                && !com.fongmi.android.tv.player.media.ConcatenatingUrl.matches(item.localConfiguration.uri.toString());
    }

    private boolean reloadSubtitleSource(MediaItem item) {
        if (!sidecarSupported() || !session.nextPreload().replaceCurrentSource(session.newMediaSource(item))) return false;
        preload.start(player, item);
        return true;
    }

    @Override
    public void setEnding(long endingMs) {
        session.nextPreload().setEndTrimDurationMs(endingMs);
        session.nextPreload().setCurrentEndTrimDurationMs(endingMs);
    }

    @Override
    public boolean isEndingManaged() {
        return session.nextPreload().isCurrentEndTrimActive();
    }

    @Override
    public long getOriginalDurationMs() {
        return session.nextPreload().getCurrentOriginalDurationMs();
    }

    @Override
    public boolean preload(PlaySpec spec, long startPositionMs, Runnable onError) {
        MediaItem item = MediaItemFactory.from(spec);
        boolean iso = IsoDiscPreparation.isIso(item);
        if (!navigation.canPreload(item) || iso || OpticalPlaybackAdmission.decide(item, spec.getScopedCalls(), spec.getAuth(), iso)
                == OpticalPlaybackAdmission.Decision.REJECT || spec.getScopedCalls() != null) return false;
        clearPreload();
        ExoPreloadAdmission admission = new ExoPreloadAdmission(item);
        preloadAdmission = admission;
        session.preload(admission, startPositionMs, spec.getEnding(),
                () -> preloadAdmission == admission && navigation.canPreload(item), () -> {
                    if (preloadAdmission != admission) return;
                    preloadAdmission = null;
                    onError.run();
                });
        return true;
    }

    @Override
    public boolean seekToNext() {
        ExoPreloadAdmission admission = preloadAdmission;
        int next = player.getNextMediaItemIndex();
        return admission != null && next != C.INDEX_UNSET && admission.owns(player.getMediaItemAt(next))
                && session.nextPreload().seekToNext();
    }

    public boolean isCurrentPreload() {
        return preloadAdmission != null && preloadAdmission.owns(player.getCurrentMediaItem());
    }

    @Override
    public boolean updatePreloadedStartPosition(long positionMs) {
        return preloadAdmission != null && session.nextPreload().setDefaultPositionMs(positionMs);
    }

    @Override
    public void consumePreload(Player.PositionInfo previousPosition, Player.PositionInfo position, Runnable onPromoted, Consumer<PreloadTransition> onPrepared) {
        ExoPreloadAdmission admission = preloadAdmission;
        MediaItem current = player.getCurrentMediaItem();
        if (admission == null || !admission.owns(current)) return;
        PreloadedMediaItemQueue.Transition transition = session.nextPreload().consume(previousPosition, position);
        if (transition == null || !admission.owns(transition.source.getMediaItem())) return;
        preloadAdmission = null;
        admission.retire();
        try {
            onPromoted.run();
            if (player.getCurrentMediaItem() != current) return;
            prepareForNewMedia();
            effect.applyAudioEffect();
            preload.start(player, transition.source.getMediaItem());
            onPrepared.accept(new PreloadTransition(transition.previousPositionMs, transition.previousDurationMs));
        } finally {
            if (player.getCurrentMediaItem() == current) transition.removePreviousMediaItem();
        }
    }

    @Override
    public void clearPreload() {
        ExoPreloadAdmission previous = preloadAdmission;
        preloadAdmission = null;
        if (previous != null) previous.retire();
        session.clearPreload();
    }

    @Override
    public void onTrackRestoreRequested() {
        session.onTrackRestoreRequested();
    }

    @Override
    public void bindPlayerView(PlayerView playerView) {
        androidx.media3.ui.TvPlayerOutput.of(playerView).backend(player);
        subtitles.bindPlayerView(playerView);
    }

    @Override
    public void applySubtitleStyle() {
        subtitles.applySubtitleStyle();
    }

    @Override
    public void setSubtitleOutputVisibility(boolean primaryVisible, boolean secondaryVisible) {
        subtitles.setSubtitleOutputVisibility(primaryVisible, secondaryVisible);
    }

    @Override
    public SubtitleSelectionState getSubtitleSelectionState() {
        return subtitles.getSubtitleSelectionState();
    }

    @Override
    public SubtitleContent getSubtitleContent(TrackSelectionOverride selection) {
        return session.libassSubtitleController().getSubtitleContent(selection, session.subtitleTranscriptSession());
    }

    @Override
    public SubtitleOffsets getSubtitleOffsets() {
        return session.libassPlaybackSession().getSubtitleOffsets();
    }

    @Override
    public void setSubtitleOffsets(SubtitleOffsets offsets) {
        session.libassPlaybackSession().setSubtitleOffsets(offsets);
    }

    @Override
    public boolean supportsSubtitleOffsets() {
        return true;
    }

    @Override
    public boolean supportsSubtitleTranscript() {
        return true;
    }

    @Override
    public void setSubtitleContentEnabled(boolean enabled) {
        session.subtitleTranscriptSession().setContentEnabled(enabled);
    }

    @Override
    public boolean canRetrySubtitleContent(Format format) {
        return session.subtitleTranscriptSession().canRetryContent(format);
    }

    @Override
    public void retrySubtitleContent(Format format) {
        session.subtitleTranscriptSession().retryContent(format);
    }

    @Override
    public PrimaryResult setPrimarySubtitleSelection(TrackSelectionOverride selection) {
        return subtitles.setPrimarySubtitleSelection(selection);
    }

    @Override
    public void setSecondarySubtitleSelection(@Nullable TrackSelectionOverride selection) {
        subtitles.setSecondarySubtitleSelection(selection);
    }

    @Override
    public void restoreSecondarySubtitleSelection(@Nullable TrackSelectionOverride selection) {
        subtitles.restoreSecondarySubtitleSelection(selection);
    }

    @Override
    public void stop() {
        sidecars.reset();
        cancelPendingSubtitleSelection();
        clearPreload();
        preload.stop();
        if (navigation.isStarted()) navigation.close();
        player.stop();
    }

    @Override
    public String getErrorMessage(PlaybackException e) {
        return provider.get(e);
    }

    @Override
    public ErrorAction handleError(PlaybackException e) {
        var verification = SabrSource.verificationError(e);
        if (verification != null) {
            if (eventLogger != null) Log.i("TV-Playback", "event=youtubeVerification status=" + (verification.isRequired() ? "required" : "pending") + " positionMs=" + player.getCurrentPosition());
            return ErrorAction.FATAL;
        }
        if (LiveWindowRecovery.maybeRecover(player, e)) return ErrorAction.RECOVERED;
        return e.errorCode == PlaybackException.ERROR_CODE_IO_BAD_HTTP_STATUS ? ErrorAction.REFRESH : ErrorAction.FATAL;
    }
}
