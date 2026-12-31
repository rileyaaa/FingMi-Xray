package androidx.media3.decoder.ffmpeg;

import android.os.Handler;
import android.os.Looper;

import androidx.media3.common.C;
import androidx.media3.common.Format;
import androidx.media3.common.Player;
import androidx.media3.exoplayer.ExoPlayer;
import androidx.media3.exoplayer.Renderer;
import androidx.media3.exoplayer.RendererCapabilities;

import com.google.common.util.concurrent.ListenableFuture;

import java.util.LinkedHashSet;
import java.util.Set;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.Executor;

/** UI state and selection belong to the same ExoPlayer, not a global decoder setting. */
public final class FfmpegMotionInterpolationController implements Player.Listener {
    public enum FormatSupport { UNKNOWN, SUPPORTED, UNSUPPORTED }
    public enum OutputState { SWITCHING, INACTIVE, ACTIVE }

    private static final class Update extends CompletableFuture<Void> implements ListenableFuture<Void> {
        @Override public void addListener(Runnable listener, Executor executor) {
            whenComplete((unused, error) -> executor.execute(listener));
        }
    }

    private final ExoPlayer player;
    private final Handler events;
    private final TvVideoRenderer renderer;
    private final Set<Runnable> listeners = new LinkedHashSet<>();
    private Update pending;
    private boolean released;

    public FfmpegMotionInterpolationController(ExoPlayer player) {
        this.player = player;
        events = new Handler(player.getApplicationLooper());
        TvVideoRenderer found = null;
        for (int i = 0; i < player.getRendererCount(); ++i) {
            Renderer next = player.getRenderer(i);
            if (next instanceof TvVideoRenderer tv) {
                found = tv;
                break;
            }
        }
        renderer = found;
        player.addListener(this);
    }

    public void addListener(Runnable listener) {
        if (!released) listeners.add(listener);
    }

    public void removeListener(Runnable listener) { listeners.remove(listener); }

    @Override public void onEvents(Player source, Player.Events changes) {
        if (source == player && changes.containsAny(Player.EVENT_TRACKS_CHANGED,
                Player.EVENT_VIDEO_SIZE_CHANGED, Player.EVENT_PLAYBACK_STATE_CHANGED,
                Player.EVENT_RENDERED_FIRST_FRAME, Player.EVENT_MEDIA_ITEM_TRANSITION)) dispatch();
    }

    private void dispatch() {
        for (Runnable listener : listeners.toArray(new Runnable[0])) {
            if (!released && listeners.contains(listener)) listener.run();
        }
    }

    public boolean isSupported() { return !released && renderer != null; }
    public boolean isUpdatePending() { return pending != null; }
    public int getTargetFps() { return isSupported() ? renderer.motion.targetFps() : 0; }

    public FormatSupport getFormatSupport() {
        if (!isSupported()) return FormatSupport.UNSUPPORTED;
        Format f = player.getVideoFormat();
        if (f == null) return FormatSupport.UNKNOWN;
        if ((f.width > 0 && f.width < 32) || (f.height > 0 && f.height < 32) || f.frameRate >= 120)
            return FormatSupport.UNSUPPORTED;
        return RendererCapabilities.getFormatSupport(renderer.supportsFormat(f)) == C.FORMAT_HANDLED
                ? FormatSupport.SUPPORTED : FormatSupport.UNSUPPORTED;
    }

    public OutputState getOutputState() {
        if (isUpdatePending()) return OutputState.SWITCHING;
        if (getFormatSupport() != FormatSupport.SUPPORTED) return OutputState.INACTIVE;
        if (getTargetFps() == 0) return OutputState.ACTIVE; // Off is a valid selected state.
        Format f = player.getVideoFormat();
        if (!renderer.isDecoding() || f == null || f.frameRate >= getTargetFps()) return OutputState.INACTIVE;
        return OutputState.ACTIVE;
    }

    public boolean canSetTargetFps(int fps) {
        return Looper.myLooper() == events.getLooper() && isSupported() && TvMotion.valid(fps)
                && !isUpdatePending() && (fps == 0 || getFormatSupport() == FormatSupport.SUPPORTED);
    }

    /** A successful command confirms policy change, not the arrival of the first displayed frame. */
    public ListenableFuture<Void> setTargetFps(int fps) {
        Update update = new Update();
        if (Looper.myLooper() != events.getLooper() || !isSupported() || !TvMotion.valid(fps)
                || isUpdatePending() || (fps != 0 && getFormatSupport() != FormatSupport.SUPPORTED)) {
            update.completeExceptionally(new IllegalStateException("Motion setting unavailable"));
            return update;
        }
        pending = update;
        Format owner = player.getVideoFormat();
        if (!events.post(() -> {
            if (pending != update) return;
            pending = null;
            if (released || update.isCancelled() || (fps != 0 && owner != player.getVideoFormat())) {
                update.cancel(false);
            } else {
                try {
                    renderer.motion.select(fps);
                    update.complete(null);
                } catch (RuntimeException error) {
                    update.completeExceptionally(error);
                }
            }
            dispatch();
        })) {
            pending = null;
            update.completeExceptionally(new IllegalStateException("Playback looper stopped"));
        }
        dispatch();
        return update;
    }

    public void release() {
        if (released) return;
        released = true;
        player.removeListener(this);
        listeners.clear();
        events.removeCallbacksAndMessages(null);
        Update update = pending;
        pending = null;
        if (update != null) update.cancel(false);
    }
}
