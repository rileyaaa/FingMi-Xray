package androidx.media3.mpvplayer;

import android.content.Context;

import androidx.media3.common.C;
import androidx.media3.common.DolbyVisionOutputPolicy;
import androidx.media3.common.MediaItem;
import androidx.media3.common.Player;
import androidx.media3.common.Tracks;
import androidx.media3.exoplayer.audio.TvAudioOutput;

import com.fingmi593.tv.MpvTvSession;
import com.google.common.util.concurrent.Futures;
import com.google.common.util.concurrent.ListenableFuture;
import com.google.common.util.concurrent.MoreExecutors;
import com.google.common.util.concurrent.ListenableFutureTask;

import androidx.media3.common.audio.AudioEffectParameters;
import java.util.LinkedHashSet;
import java.util.function.Consumer;
import java.util.Objects;

/** TV-facing Player. An output change is complete only when the new worker is ready. */
public final class MpvPlayer extends MpvTvSession implements TvAudioOutput.Offset {
    public static final int VIDEO_EFFECTS_UNAVAILABLE = 0, VIDEO_EFFECTS_SUPPORTED = 1,
            VIDEO_EFFECTS_UNSUPPORTED_DIRECT_DOLBY_VISION_OUTPUT = 2;

    public static final int AUDIO_EFFECTS_UNAVAILABLE = 0, AUDIO_EFFECTS_SUPPORTED = 1,
            AUDIO_EFFECTS_UNSUPPORTED_PASSTHROUGH = 2;

    public enum VideoOutputOption { GPU_NEXT, VULKAN }

    public static final class AudioPassthroughChange {
        public final boolean enabled;
        public final ListenableFuture<Void> result;

        private AudioPassthroughChange(boolean enabled, ListenableFuture<Void> result) {
            this.enabled = enabled;
            this.result = result;
        }
    }

    public static final class Builder {
        private MpvDecoderMode decoder = MpvDecoderMode.AUTO;
        private MpvPlayerConfig config;
        private final Context context;

        public Builder(Context context) {
            this.context = Objects.requireNonNull(context);
        }

        public Builder setConfig(MpvPlayerConfig value) {
            config = Objects.requireNonNull(value);
            return this;
        }

        public Builder setVideoDecoderMode(MpvDecoderMode value) {
            decoder = Objects.requireNonNull(value);
            return this;
        }

        public MpvPlayer build() {
            MpvLibrary.requireBundled();
            return new MpvPlayer(context, Objects.requireNonNull(config), decoder);
        }
    }

    private static final class Update {
        final MpvAndroidOptions before, requested;
        final ListenableFutureTask<Void> receipt;
        Throwable failure;

        Update(MpvAndroidOptions before, MpvAndroidOptions requested) {
            this.before = before;
            this.requested = requested;
            receipt = ListenableFutureTask.create(() -> {
                if (failure != null) throw new IllegalStateException("Unable to reload MPV output", failure);
                return null;
            });
        }
    }

    private final MpvPlayerConfig config;
    private final TvButtons buttons = new TvButtons(this::dispatch);
    private boolean buttonLoadPending, verbose;

    public TvButtons tvButtons() { verifyApplicationThread(); return buttons; }

    public void setVerboseLoggingEnabled(boolean enabled) {
        verifyApplicationThread();
        verbose = enabled;
    }

    private boolean dispatch(TvButtonPlan.Step step) {
        verifyApplicationThread();
        if (closed) return false;
        if (verbose) android.util.Log.d("TV/MPV", "Playback action: " + step.mode());
        switch (step.mode()) {
            case "play", "pause", "toggle" -> {
                if (!isCommandAvailable(COMMAND_PLAY_PAUSE)) return false;
                setPlayWhenReady(step.mode().equals("toggle") ? !getPlayWhenReady() : step.mode().equals("play"));
            }
            case "speed", "changeSpeed" -> {
                if (!isCommandAvailable(COMMAND_SET_SPEED_AND_PITCH)) return false;
                float speed = (float) step.amount();
                if (step.mode().equals("changeSpeed")) speed += getPlaybackParameters().speed;
                if (!(speed >= 0.1f && speed <= 5f)) return false;
                setPlaybackSpeed(speed);
            }
            case "delta", "position" -> {
                if (!isCommandAvailable(COMMAND_SEEK_IN_CURRENT_MEDIA_ITEM)) return false;
                long position = (long) step.amount();
                if (step.mode().equals("delta")) position = Math.addExact(getCurrentPosition(), position);
                seekTo(Math.max(0L, position));
            }
            default -> { return false; }
        }
        return true;
    }
    private Update pending;
    private boolean closed;
    private Runnable audioOutputListener;
    private Consumer<Boolean> audioFilterListener;
    private final LinkedHashSet<Runnable> motionListeners = new LinkedHashSet<>();
    private ListenableFuture<Void> motionUpdate, audioUpdate;
    private int desiredFps, appliedFps;

    private MpvPlayer(Context context, MpvPlayerConfig config, MpvDecoderMode decoder) {
        super(context, config.input, decoder, config.output);
        this.config = config;
        desiredFps = config.motionFps;
        configureSubtitleExclusion(config.excludeSecondary);
        setSubtitleOptions(config.captions);
        addListener(new Listener() {
            @Override public void onEvents(Player player, Events events) {
                if (closed) return;
                if (events.contains(EVENT_MEDIA_ITEM_TRANSITION)) buttonLoadPending = getCurrentMediaItem() != null;
                if (buttonLoadPending && getPlaybackState() == STATE_READY) {
                    buttonLoadPending = false;
                    buttons.fileLoaded();
                }
                if (pending != null) {
                    if (getPlaybackState() == STATE_READY) settle(null);
                    else if (getPlayerError() != null) settle(getPlayerError());
                    else if (getPlaybackState() == STATE_ENDED || getPlaybackState() == STATE_IDLE)
                        settle(new IllegalStateException("Playback stopped during output change"));
                }
                if (events.containsAny(EVENT_PLAYBACK_STATE_CHANGED, EVENT_VIDEO_SIZE_CHANGED, EVENT_TRACKS_CHANGED)) {
                    if (getPlaybackState() != STATE_READY) appliedFps = 0;
                    else if (desiredFps != appliedFps && canSetMotionInterpolationFps())
                        setMotionInterpolationFps(desiredFps);
                    publishMotion();
                }
                if (audioOutputListener != null && events.containsAny(EVENT_TRACKS_CHANGED,
                        EVENT_AUDIO_SESSION_ID, EVENT_PLAYBACK_STATE_CHANGED))
                    audioOutputListener.run();
            }
        });
    }

    // The App routes protected material to its existing Exo DRM implementation.
    public static boolean supportsDrm(MediaItem media) {
        return media.localConfiguration != null && media.localConfiguration.drmConfiguration == null;
    }

    @Override protected ListenableFuture<?> handleRelease() {
        closed = true;
        buttons.close();
        var previous = pending;
        pending = null;
        audioOutputListener = null;
        audioFilterListener = null;
        motionListeners.clear();
        motionUpdate = audioUpdate = null;
        var drained = super.handleRelease();
        if (previous != null) previous.receipt.cancel(false);
        return drained;
    }

    public void setAudioOutputListener(Runnable listener) {
        verifyApplicationThread();
        audioOutputListener = listener;
    }

    public int getAudioChannelCount() {
        for (Tracks.Group group : getCurrentTracks().getGroups()) {
            if (group.getType() != C.TRACK_TYPE_AUDIO) continue;
            for (int i = 0; i < group.length; i++)
                if (group.isTrackSelected(i)) return Math.max(0, group.getTrackFormat(i).channelCount);
        }
        return 0;
    }

    public void setAudioFilterListener(Consumer<Boolean> listener) {
        verifyApplicationThread();
        audioFilterListener = listener;
    }

    public int getAudioEffectsSupport() {
        if (closed || getPlaybackState() != STATE_READY || getAudioChannelCount() == 0)
            return AUDIO_EFFECTS_UNAVAILABLE;
        return outputOptions().audioPassthroughEnabled
                ? AUDIO_EFFECTS_UNSUPPORTED_PASSTHROUGH : AUDIO_EFFECTS_SUPPORTED;
    }

    private int currentSampleRate() {
        for (Tracks.Group group : getCurrentTracks().getGroups()) {
            if (group.getType() == C.TRACK_TYPE_AUDIO)
                for (int i = 0; i < group.length; i++)
                    if (group.isTrackSelected(i)) return Math.max(0, group.getTrackFormat(i).sampleRate);
        }
        return 0;
    }

    private static boolean succeeded(ListenableFuture<Void> result) {
        if (!result.isDone() || result.isCancelled()) return false;
        try {
            result.get();
            return true;
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            return false;
        } catch (java.util.concurrent.ExecutionException | java.util.concurrent.CancellationException e) {
            return false;
        }
    }

    public boolean setAudioEffectParameters(AudioEffectParameters value) {
        verifyApplicationThread();
        Objects.requireNonNull(value);
        if (closed) return false;
        if (getAudioEffectsSupport() != AUDIO_EFFECTS_SUPPORTED)
            return value == AudioEffectParameters.DEFAULT;
        int[] controls = new int[8 + value.bandCount() * 2];
        controls[0] = getAudioChannelCount();
        controls[1] = currentSampleRate();
        controls[2] = value.channelMode;
        controls[3] = value.preampMillibels + value.boostMillibels;
        controls[4] = value.centerGainMillibels;
        controls[5] = Math.round(value.balance * 100);
        controls[6] = Math.round(value.stability * 100);
        controls[7] = value.loudnessEnabled ? 1 : 0;
        for (int i = 0; i < value.bandCount(); i++) {
            controls[8 + 2 * i] = value.frequency(i);
            controls[9 + 2 * i] = value.level(i);
        }
        var accepted = applyFilter(false, controls);
        audioUpdate = accepted;
        accepted.addListener(() -> {
            if (closed || audioUpdate != accepted) return;
            audioUpdate = null;
            if (audioFilterListener != null && !accepted.isCancelled())
                audioFilterListener.accept(succeeded(accepted));
        }, MoreExecutors.directExecutor());
        return !accepted.isCancelled();
    }

    public void addMotionInterpolationListener(Runnable listener) {
        verifyApplicationThread();
        if (!closed) motionListeners.add(Objects.requireNonNull(listener));
    }

    public void removeMotionInterpolationListener(Runnable listener) {
        verifyApplicationThread();
        motionListeners.remove(listener);
    }

    private void publishMotion() {
        for (Runnable item : new LinkedHashSet<>(motionListeners))
            if (!closed && motionListeners.contains(item)) item.run();
    }

    public boolean isMotionInterpolationSupported() {
        return !closed && config.allowOutputChange &&
                outputOptions().dolbyVisionOutputPolicy != DolbyVisionOutputPolicy.ASSUME_SUPPORTED &&
                getVideoDecoderMode() != MpvDecoderMode.HARDWARE;
    }

    public boolean isMotionInterpolationUpdatePending() { return motionUpdate != null; }
    public int getMotionInterpolationFps() { return appliedFps; }
    public float getMotionInterpolationEffectiveTargetFps() { return appliedFps; }

    public boolean canSetMotionInterpolationFps() {
        return canSetVideoOutput() && motionUpdate == null && isMotionInterpolationSupported()
                && getVideoSize().width > 0 && getVideoSize().height > 0;
    }

    public ListenableFuture<Void> setMotionInterpolationFps(int fps) {
        verifyApplicationThread();
        if (fps != 0 && fps != 60 && fps != 120)
            return Futures.immediateFailedFuture(new IllegalArgumentException("Invalid TV motion target"));
        if (!canSetMotionInterpolationFps()) return Futures.immediateCancelledFuture();
        var accepted = applyFilter(true, new int[]{fps});
        motionUpdate = accepted;
        accepted.addListener(() -> {
            if (closed || motionUpdate != accepted) return;
            motionUpdate = null;
            if (succeeded(accepted)) desiredFps = appliedFps = fps;
            else if (!accepted.isCancelled()) desiredFps = appliedFps;
            publishMotion();
        }, MoreExecutors.directExecutor());
        return accepted;
    }

    public int getVideoEffectsSupport() {
        return getVideoSize().width > 0 && getVideoSize().height > 0
                ? VIDEO_EFFECTS_SUPPORTED : VIDEO_EFFECTS_UNAVAILABLE;
    }

    public boolean isVideoSharpnessSupported() {
        return getVideoEffectsSupport() == VIDEO_EFFECTS_SUPPORTED && outputOptions().useGpuNext();
    }

    public boolean canSetVideoOutput() {
        return !closed && pending == null && getPlaybackState() == STATE_READY;
    }

    public boolean canSetVideoOutputOption() {
        return canSetVideoOutput() && appliedFps == 0 && motionUpdate == null;
    }

    public Boolean getPendingVideoOutput(VideoOutputOption option) {
        var update = pending;
        if (update == null) return null;
        boolean oldValue = enabled(update.before, option);
        boolean newValue = enabled(update.requested, option);
        return oldValue == newValue ? null : Boolean.valueOf(newValue);
    }

    private static boolean enabled(MpvAndroidOptions state, VideoOutputOption option) {
        return Objects.requireNonNull(option) == VideoOutputOption.GPU_NEXT
                ? state.gpuNextEnabled : state.vulkanEnabled;
    }

    public Integer getPendingDolbyVisionOutputPolicy() {
        return pending == null || pending.before.dolbyVisionOutputPolicy == pending.requested.dolbyVisionOutputPolicy
                ? null : Integer.valueOf(pending.requested.dolbyVisionOutputPolicy);
    }

    public AudioPassthroughChange getPendingAudioPassthroughChange() {
        return pending == null || pending.before.audioPassthroughEnabled == pending.requested.audioPassthroughEnabled
                ? null : new AudioPassthroughChange(pending.requested.audioPassthroughEnabled, pending.receipt);
    }

    public ListenableFuture<Void> setAudioPassthroughEnabled(boolean enabled) {
        return request(outputOptions().buildUpon().setAudioPassthroughEnabled(enabled).build());
    }

    public ListenableFuture<Void> setVideoOutput(VideoOutputOption option, boolean enabled) {
        var change = outputOptions().buildUpon();
        if (Objects.requireNonNull(option) == VideoOutputOption.GPU_NEXT) change.setGpuNextEnabled(enabled);
        else change.setVulkanEnabled(enabled);
        var next = change.build();
        if (option == VideoOutputOption.VULKAN && next.needsVulkanFallback())
            return Futures.immediateFailedFuture(new IllegalStateException("This MPV build uses Android EGL"));
        return request(next);
    }

    public ListenableFuture<Boolean> setDolbyVisionOutputPolicy(@DolbyVisionOutputPolicy.Mode int value) {
        return Futures.transform(request(outputOptions().buildUpon().setDolbyVisionOutputPolicy(value).build()),
                ignored -> true, MoreExecutors.directExecutor());
    }

    private ListenableFuture<Void> request(MpvAndroidOptions next) {
        verifyApplicationThread();
        if (!canSetVideoOutput()) return Futures.immediateCancelledFuture();
        pending = new Update(outputOptions(), next);
        var receipt = pending.receipt;
        try {
            if (!replaceOutputOptions(next))
                settle(new IllegalStateException("No active output"));
        } catch (RuntimeException e) { settle(e); }
        return receipt;
    }

    private void settle(Throwable failure) {
        Update update = pending;
        pending = null;
        if (update == null) return;
        update.failure = failure;
        try {
            if (failure != null) replaceOutputOptions(update.before);
        } finally { update.receipt.run(); }
    }
}
