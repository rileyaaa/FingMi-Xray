package com.fongmi.android.tv.player.audio;

import android.os.Handler;
import android.os.SystemClock;
import android.os.Looper;
import android.util.Log;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.media3.common.C;
import androidx.media3.common.MediaItem;
import androidx.media3.common.PlaybackException;
import androidx.media3.common.Player;
import androidx.media3.common.TrackSelectionOverride;
import androidx.media3.common.Tracks;
import androidx.media3.common.Timeline;
import androidx.media3.common.audio.AudioPcmSource;
import androidx.media3.common.audio.PlaybackPcmCapture;
import androidx.media3.common.audio.TimedPcmBuffer;
import androidx.media3.common.util.TrackSelectionUtil;

import com.fongmi.android.tv.R;
import com.fongmi.android.tv.player.TranslationFailureStreak;

import java.util.Objects;
import java.util.function.Consumer;
import java.util.function.IntSupplier;

import okhttp3.WebSocket;

public final class AudioSubtitleTranslation implements Player.Listener {

    public static final int OUTPUT_PENDING = -1;

    private static final String TAG = "SubtitleTranslation";
    private static final int UPDATE_INTERVAL_MS = 40;
    private final Player player;
    private final AudioPcmSource tap;
    @Nullable private Object blockedGeneration;
    @Nullable private Object lastGeneration;
    private final IntSupplier outputError;
    private final WebSocket.Factory factory;
    private final Handler handler;
    private final Runnable update = this::update;
    private final TranslationFailureStreak failures = new TranslationFailureStreak();
    @Nullable private AudioTranslationService.Selection selection;
    @Nullable private Consumer<String> subtitle;
    @Nullable private FailureListener failure;
    private final AudioSubtitleCaptureScope capture;
    @Nullable private final NativeDrain nativeDrain;
    @Nullable private TrackSelectionOverride selectedAudio;
    @Nullable private Object selectedAudioPeriod;
    @Nullable private MediaItem sourceItem;
    @Nullable private RealtimeAudioTranslation session;
    @Nullable private AudioPcmSource.Stream sessionStream;
    private long subtitleOffsetMs;
    private long retryAtMs;
    private boolean sessionSucceeded;
    private long finishingPositionUs = -1;
    private String displayed = "";

    public interface FailureListener {

        void onFailure(int message, boolean tryNext);
    }

    /**
     * Native backends must return a verified same-scope end or null on abort,
     * after offering the last samples. This never infers end time from Player state.
     */
    public interface NativeDrain {
        void drain(AudioSubtitleCaptureScope.Drain request, Consumer<AudioSubtitlePcmInput.Terminal> completion);
    }

    public AudioSubtitleTranslation(Player player, AudioPcmSource tap, WebSocket.Factory factory, IntSupplier outputError) {
        this(player, tap, factory, outputError, new AudioSubtitleCaptureScope(), null);
    }

    public AudioSubtitleTranslation(Player player, AudioPcmSource tap, WebSocket.Factory factory, IntSupplier outputError,
                                    AudioSubtitleCaptureScope capture, @Nullable NativeDrain nativeDrain) {
        this.capture = Objects.requireNonNull(capture);
        this.nativeDrain = nativeDrain;
        this.player = player;
        this.tap = Objects.requireNonNull(tap);
        this.factory = factory;
        this.outputError = outputError;
        this.handler = new Handler(player.getApplicationLooper());
    }

    public void start(AudioTranslationService.Selection selection, Consumer<String> subtitle, FailureListener failure) {
        stop();
        this.selection = selection;
        this.subtitle = subtitle;
        this.failure = failure;
        this.selectedAudio = TrackSelectionUtil.getFirstSelectedTrack(player.getCurrentTracks(), C.TRACK_TYPE_AUDIO);
        this.selectedAudioPeriod = getCurrentPeriodUid();
        this.sourceItem = player.getCurrentMediaItem();
        player.addListener(this);
        update();
    }

    public boolean isEnabled() {
        return selection != null;
    }

    public void setSubtitleOffsetMs(long offsetMs) {
        subtitleOffsetMs = offsetMs;
        if (session != null) session.setSubtitleOffsetMs(offsetMs);
    }

    public void stop() {
        if (!isEnabled()) return;
        player.removeListener(this);
        handler.removeCallbacks(update);
        stopCapture("stop");
        selection = null;
        subtitle = null;
        failure = null;
        blockedGeneration = null;
        lastGeneration = null;
        selectedAudio = null;
        selectedAudioPeriod = null;
        sourceItem = null;
        retryAtMs = 0;
        failures.reset();
    }

    private void stopCapture(String reason) {
        disableCapture();
        resetSession(reason);
    }

    private void disableCapture() {
        if (capture.revoke(capture.current())) tap.capture(null);
    }

    private void disableCapture(AudioSubtitleCaptureScope.Capture owner) {
        if (capture.revoke(owner)) tap.capture(null);
    }

    private void finishPlayback() {
        AudioSubtitleCaptureScope.Capture owner = capture.current();
        if (owner == null || capture.hasDrain()) return;
        Object period = getCurrentPeriodUid();
        AudioSubtitleCaptureScope.Mode mode = outputMode();
        capture.observe(owner, period, mode);
        AudioSubtitleCaptureScope.Drain drain = capture.requestDrain(owner, period, mode);
        if (drain == null) {
            stopCapture("eof_without_current_pcm");
            return;
        }
        if (nativeDrain != null) {
            nativeDrain.drain(drain, end -> onApplicationThread(() -> finishNativePlayback(drain, end)));
            return;
        }
        long positionUs = player.getCurrentPosition() * 1_000;
        tap.drain(() -> onApplicationThread(() -> finishPlayback(drain, positionUs)));
    }

    private void onApplicationThread(Runnable callback) {
        if (Looper.myLooper() == handler.getLooper()) callback.run();
        else handler.post(callback);
    }

    private boolean currentNativeEnd(AudioSubtitlePcmInput.Terminal end) {
        return end != null && player.getPlaybackState() == Player.STATE_ENDED && end.isCurrent() &&
                outputMode() == AudioSubtitleCaptureScope.Mode.PCM &&
                capture.stillCompleted(end.drain, getCurrentPeriodUid());
    }

    private void finishNativePlayback(AudioSubtitleCaptureScope.Drain drain, @Nullable AudioSubtitlePcmInput.Terminal end) {
        if (end == null || end.drain != drain || !currentNativeEnd(end) ||
                !prepareSession(end) || !currentNativeEnd(end)) {
            if (capture.current() == drain.capture) stopCapture("stale_native_eof");
            return;
        }
        finishSession(end.lastSourceEndUs);
        disableCapture(drain.capture);
    }

    private void finishPlayback(AudioSubtitleCaptureScope.Drain drain, long positionUs) {
        Object period = getCurrentPeriodUid();
        if (player.getPlaybackState() != Player.STATE_ENDED || !capture.canFinish(drain, period, outputMode())) {
            if (capture.draining() && capture.current() == drain.capture) stopCapture("stale_eof");
            return;
        }
        if (!prepareSession()) {
            disableCapture(drain.capture);
            return;
        }
        if (!capture.complete(drain, getCurrentPeriodUid(), outputMode())) return;
        finishSession(positionUs); // Legacy backend; native adapter supplies its exact source end.
        disableCapture(drain.capture);
    }

    private void finishSession(long positionUs) {
        finishingPositionUs = positionUs;
        session.finish(positionUs);
    }

    private void resetSession(String reason) {
        if (capture.hasDrain()) disableCapture();
        if (session != null) {
            recordSessionSuccess(session);
            session.close(reason);
        }
        session = null;
        sessionStream = null;
        sessionSucceeded = false;
        finishingPositionUs = -1;
        show("");
    }

    private AudioSubtitleCaptureScope.Mode outputMode() { return outputMode(outputError.getAsInt()); }

    private AudioSubtitleCaptureScope.Mode outputMode(int error) {
        if (error == 0) return AudioSubtitleCaptureScope.Mode.PCM;
        if (error == OUTPUT_PENDING) return AudioSubtitleCaptureScope.Mode.PENDING;
        if (error == R.string.audio_translation_passthrough) return AudioSubtitleCaptureScope.Mode.PASSTHROUGH;
        if (error == R.string.audio_translation_tunneling) return AudioSubtitleCaptureScope.Mode.TUNNELING;
        if (error == R.string.audio_translation_mpv_runtime) return AudioSubtitleCaptureScope.Mode.NATIVE_UNAVAILABLE;
        if (error == R.string.audio_translation_pcm) return AudioSubtitleCaptureScope.Mode.UNSUPPORTED;
        return AudioSubtitleCaptureScope.Mode.ERROR;
    }

    private void show(String text) {
        if (text.equals(displayed)) return;
        displayed = text;
        if (subtitle != null) subtitle.accept(text);
    }

    public static int getOutputError(PlaybackPcmCapture.Status status) {
        return switch (status) {
            case AVAILABLE -> 0;
            case PENDING -> OUTPUT_PENDING;
            case PASSTHROUGH -> R.string.audio_translation_passthrough;
            case TUNNELING -> R.string.audio_translation_tunneling;
            case NATIVE_CAPTURE_UNAVAILABLE -> R.string.audio_translation_mpv_runtime;
            case UNSUPPORTED_OUTPUT -> R.string.audio_translation_pcm;
        };
    }

    public void onOutputChanged() {
        if (Looper.myLooper() != handler.getLooper()) {
            handler.post(this::onOutputChanged);
            return;
        }
        if (!isEnabled()) return;
        int error = outputError.getAsInt();
        capture.observe(capture.current(), getCurrentPeriodUid(), outputMode(error));
        if (error != 0 && error != OUTPUT_PENDING) failPlayback(error, "output");
    }

    public void resetForEpisode() {
        if (!isEnabled()) return;
        blockedGeneration = lastGeneration;
        stopCapture("episode");
    }

    @Override
    public void onPlaybackSuppressionReasonChanged(int reason) {
        if (reason != Player.PLAYBACK_SUPPRESSION_REASON_NONE && player.getPlaybackState() != Player.STATE_ENDED) stopCapture("playback_suppressed");
    }

    @Override
    public void onPlayWhenReadyChanged(boolean playWhenReady, int reason) {
        if (!playWhenReady && reason != Player.PLAY_WHEN_READY_CHANGE_REASON_END_OF_MEDIA_ITEM) stopCapture("pause");
    }

    @Override
    public void onPlaybackStateChanged(int state) {
        if (state == Player.STATE_ENDED) finishPlayback();
        else if (state == Player.STATE_IDLE) stopCapture("idle");
    }

    @Override
    public void onPlayerError(@NonNull PlaybackException error) {
        stopCapture("playback_error");
    }

    @Override
    public void onPositionDiscontinuity(@NonNull Player.PositionInfo oldPosition, @NonNull Player.PositionInfo newPosition, int reason) {
        boolean periodChanged = !Objects.equals(oldPosition.periodUid, newPosition.periodUid);
        if (periodChanged || reason == Player.DISCONTINUITY_REASON_AUTO_TRANSITION || reason == Player.DISCONTINUITY_REASON_SKIP || reason == Player.DISCONTINUITY_REASON_SEEK && oldPosition.positionMs != newPosition.positionMs) awaitNewStream("discontinuity");
        else if (reason == Player.DISCONTINUITY_REASON_SEEK) stopCapture("seek");
    }

    @Override
    public void onMediaItemTransition(@Nullable MediaItem mediaItem, int reason) {
        if (requiresSourceLanguage() && mediaItem != null && !isSameSource(mediaItem)) failPlayback(R.string.audio_translation_language_missing, "language");
        else stopCapture("media_item");
    }

    @Override
    public void onTracksChanged(@NonNull Tracks tracks) {
        if (tracks.isEmpty()) return;
        TrackSelectionOverride next = TrackSelectionUtil.getFirstSelectedTrack(tracks, C.TRACK_TYPE_AUDIO);
        Object periodUid = getCurrentPeriodUid();
        if (selectedAudio != null && !selectedAudio.equals(next) && player.getPlaybackState() != Player.STATE_ENDED) {
            if (next != null && requiresSourceLanguage()) {
                failPlayback(R.string.audio_translation_language_missing, "language");
                return;
            }
            if (Objects.equals(selectedAudioPeriod, periodUid)) {
                blockedGeneration = lastGeneration;
                resetSession("audio_track");
            }
        }
        if (next != null) {
            selectedAudio = next;
            selectedAudioPeriod = periodUid;
        }
    }

    private boolean requiresSourceLanguage() {
        return selection != null && !selection.service().sourceLanguages().isEmpty();
    }

    private boolean isSameSource(MediaItem item) {
        if (sourceItem == null || !sourceItem.mediaId.equals(item.mediaId)) return false;
        return sourceItem.localConfiguration != null && item.localConfiguration != null && sourceItem.localConfiguration.uri.equals(item.localConfiguration.uri);
    }

    private void awaitNewStream(String reason) {
        blockedGeneration = lastGeneration;
        stopCapture(reason);
    }

    private void update() {
        if (!isEnabled()) return;
        int state = player.getPlaybackState();
        if (session != null && session.isFinishing()) {
            updateFinishingSession();
        } else if (canUpdatePcmCapture(state)) {
            Object period = getCurrentPeriodUid();
            if (capture.current() != null && !capture.sameOwner(capture.current(), period)) stopCapture("period");
            if (capture.current() == null && period != null) {
                int output = outputError.getAsInt();
                if (output != 0 && output != OUTPUT_PENDING) {
                    failPlayback(output, "capture_output");
                    return;
                }
                AudioSubtitleCaptureScope.Capture owner = capture.open(period, outputMode(output));
                if (owner == null || !tap.capture(owner)) {
                    failPlayback(R.string.audio_translation_pcm, "capture");
                    return;
                }
            }
            boolean playing = player.isPlaying();
            if (capture.current() != null && (playing || state == Player.STATE_BUFFERING)) updateSession(playing);
        }
        if (isEnabled()) handler.postDelayed(update, UPDATE_INTERVAL_MS);
    }

    private boolean canUpdatePcmCapture(int state) {
        return SystemClock.elapsedRealtime() >= retryAtMs && player.getPlayWhenReady() && player.getPlaybackSuppressionReason() == Player.PLAYBACK_SUPPRESSION_REASON_NONE && (state == Player.STATE_BUFFERING || state == Player.STATE_READY);
    }

    private void updateFinishingSession() {
        if (reopenDiscontinuousSession()) return;
        if (handleSessionFailure()) return;
        boolean finished = session.isFinished();
        String text = session.getSubtitle();
        if (finished && text.isEmpty() && !session.hasPendingSubtitles()) resetSession("finish");
        else show(text);
    }

    private void updateSession(boolean playing) {
        int output = outputError.getAsInt();
        capture.observe(capture.current(), getCurrentPeriodUid(), outputMode(output));
        if (playing || session == null) {
            if (output != 0 && output != OUTPUT_PENDING) failPlayback(output, "output");
            if (output != 0 || !prepareSession()) return;
        }
        if (reopenDiscontinuousSession()) return;
        if (handleSessionFailure()) return;
        if (playing) {
            session.setPlaybackPositionUs(player.getCurrentPosition() * 1_000);
            show(session.getSubtitle());
        }
    }

    private boolean handleSessionFailure() {
        RealtimeAudioTranslation current = Objects.requireNonNull(session);
        int error = current.getError();
        recordSessionSuccess(current);
        if (error == 0) return false;
        if (current.hasPcmOverflow()) {
            failPlayback(error, "pcm_overflow");
        } else if (isConfigurationFailure(error) || !current.wasBlockedByRetryAfter() && failures.recordFailure()) {
            fail(error, true);
        } else {
            long delay = current.retryAfterMs();
            if (delay > 0) {
                retryAtMs = SystemClock.elapsedRealtime() + delay;
                disableCapture();
            }
            resetSession("retry_provider");
        }
        return true;
    }

    private static boolean isConfigurationFailure(int error) {
        return error == R.string.audio_translation_access || error == R.string.translation_custom_endpoint_unavailable || error == R.string.translation_custom_language_unsupported;
    }

    private void recordSessionSuccess(RealtimeAudioTranslation current) {
        if (sessionSucceeded || !current.hasReceivedTranslation()) return;
        sessionSucceeded = true;
        failures.reset();
    }

    private boolean reopenDiscontinuousSession() {
        if (!session.hasInputDiscontinuity()) return false;
        AudioPcmSource.Stream stream = sessionStream;
        boolean finishing = session.isFinishing();
        long retainedEnd = finishingPositionUs;
        resetSession("pcm_discontinuity");
        boolean sameFinishingStream = finishing && retainedEnd >= 0 && stream != null && isCurrentStream(stream) &&
                !isBlockedStream(stream) && outputMode() == AudioSubtitleCaptureScope.Mode.PCM;
        if ((sameFinishingStream || !finishing && admitsStream(stream)) && openSession(stream, stream.queue())) {
            if (finishing) finishSession(retainedEnd);
            else if (player.isPlaying()) session.setPlaybackPositionUs(player.getCurrentPosition() * 1_000);
        }
        return true;
    }

    private boolean prepareSession() { return prepareSession(null); }

    private boolean prepareSession(@Nullable AudioSubtitlePcmInput.Terminal end) {
        AudioPcmSource.Stream stream = tap.stream();
        if (!admitsStream(stream, end)) {
            if (admitsStream(sessionStream, end)) return true;
            resetSession("stream_unavailable");
            return false;
        }
        lastGeneration = stream.generation();
        blockedGeneration = null;
        TimedPcmBuffer queue = stream.queue();
        // Natural drain can receive a last fresh queue; don't let normal
        // session replacement revoke the drain ticket before consuming it.
        if (session != null && sessionStream != stream) {
            session.close("pcm_stream");
            session = null;
            sessionStream = null;
            show("");
            if (!isEnabled() || !admitsStream(stream, end)) return false;
        }
        return session != null || openSession(stream, queue);
    }

    private boolean admitsStream(@Nullable AudioPcmSource.Stream stream) { return admitsStream(stream, null); }

    private boolean admitsStream(@Nullable AudioPcmSource.Stream stream, @Nullable AudioSubtitlePcmInput.Terminal end) {
        if (stream == null || isBlockedStream(stream)) return false;
        if (end != null) return stream.queue().token == end.drain.capture && currentNativeEnd(end) && isCurrentStream(stream);
        return capture.admits(stream.queue().token, stream.periodUid(), getCurrentPeriodUid(), outputMode());
    }

    private boolean openSession(AudioPcmSource.Stream stream, TimedPcmBuffer queue) {
        AudioTranslationService.Selection current = Objects.requireNonNull(selection);
        if (requiresSourceLanguage() && !current.service().sourceLanguages().contains(current.sourceLanguage())) {
            failPlayback(R.string.audio_translation_language_missing, "language");
            return false;
        }
        if (current.service().isCustom()) {
            String language = current.service().trackLanguage(AudioTranslationService.selectedAudioLanguage(player.getCurrentTracks()));
            current = current.withSourceLanguage(language);
        }
        session = new RealtimeAudioTranslation(factory, current, queue, stream.format());
        session.setSubtitleOffsetMs(subtitleOffsetMs);
        sessionStream = stream;
        return true;
    }

    private boolean isBlockedStream(AudioPcmSource.Stream stream) {
        return blockedGeneration != null && blockedGeneration.equals(stream.generation());
    }

    private boolean isCurrentStream(AudioPcmSource.Stream stream) {
        Object periodUid = getCurrentPeriodUid();
        return periodUid != null && periodUid.equals(stream.periodUid());
    }

    @Nullable
    private Object getCurrentPeriodUid() {
        Timeline timeline = player.getCurrentTimeline();
        int index = player.getCurrentPeriodIndex();
        return index < 0 || index >= timeline.getPeriodCount() ? null : timeline.getUidOfPeriod(index);
    }

    private void failPlayback(int message, String stage) {
        AudioTranslationService.Selection current = selection;
        if (current != null) Log.w(TAG, "mode=audio provider=" + current.service().name() + " stage=" + stage + " failure=playback resource=" + message);
        fail(message, false);
    }

    private void fail(int message, boolean tryNext) {
        FailureListener callback = failure;
        stop();
        if (callback != null) callback.onFailure(message, tryNext);
    }
}
