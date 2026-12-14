package androidx.media3.mpvplayer;

import android.content.Context;

import androidx.media3.common.C;
import androidx.media3.common.DolbyVisionOutputPolicy;
import androidx.media3.common.MediaItem;
import androidx.media3.common.Player;
import androidx.media3.common.Tracks;

import com.fingmi593.tv.MpvTvSession;
import com.google.common.util.concurrent.Futures;
import com.google.common.util.concurrent.ListenableFuture;
import com.google.common.util.concurrent.MoreExecutors;
import com.google.common.util.concurrent.ListenableFutureTask;

import java.util.Objects;

/** TV-facing Player. An output change is complete only when the new worker is ready. */
public final class MpvPlayer extends MpvTvSession {
    public static final int VIDEO_EFFECTS_UNAVAILABLE = 0, VIDEO_EFFECTS_SUPPORTED = 1,
            VIDEO_EFFECTS_UNSUPPORTED_DIRECT_DOLBY_VISION_OUTPUT = 2;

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

        public Builder(Context context) { Objects.requireNonNull(context); }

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
            return new MpvPlayer(Objects.requireNonNull(config), decoder);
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
    private Update pending;
    private boolean closed;
    private Runnable audioOutputListener;

    private MpvPlayer(MpvPlayerConfig config, MpvDecoderMode decoder) {
        super(config.input, decoder, config.output);
        this.config = config;
        setSubtitleOptions(config.captions);
        addListener(new Listener() {
            @Override public void onEvents(Player player, Events events) {
                if (closed) return;
                if (pending != null) {
                    if (getPlaybackState() == STATE_READY) settle(null);
                    else if (getPlayerError() != null) settle(getPlayerError());
                    else if (getPlaybackState() == STATE_ENDED || getPlaybackState() == STATE_IDLE)
                        settle(new IllegalStateException("Playback stopped during output change"));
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
        var previous = pending;
        pending = null;
        audioOutputListener = null;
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
        return canSetVideoOutput() && config.motionFps == 0;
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
