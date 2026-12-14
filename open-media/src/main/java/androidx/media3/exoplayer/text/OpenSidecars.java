package androidx.media3.exoplayer.text;

import android.os.Handler;
import androidx.media3.common.C;
import androidx.media3.common.MediaItem;
import androidx.media3.common.MediaItem.SubtitleConfiguration;
import androidx.media3.common.Player;
import androidx.media3.common.TrackSelectionOverride;
import androidx.media3.exoplayer.ExoPlayer;
import java.util.Objects;
import java.util.function.Consumer;
import java.util.function.Predicate;

/** Public Media3 rebuilds a source for a changed list of external tracks.
 * Retain position and playWhenReady; it can rebuffer, unlike an in-place addition. */
public final class OpenSidecars implements Player.Listener, AutoCloseable {
    private final ExoPlayer player;
    private final Predicate<MediaItem> replace;
    private final Handler queue;
    private final PublicationQueue<SubtitleConfiguration, TrackSelectionOverride> requests = new PublicationQueue<>();
    private final Runnable pump = this::advance;
    private final Runnable expired = () -> finish(null);
    private PublicationQueue.Request<SubtitleConfiguration, TrackSelectionOverride> active;
    private MediaItem owner;
    private boolean closed;

    public OpenSidecars(ExoPlayer player, Predicate<MediaItem> replace) {
        this.player = Objects.requireNonNull(player);
        this.replace = Objects.requireNonNull(replace);
        queue = new Handler(player.getApplicationLooper());
        player.addListener(this);
    }

    public boolean supported() {
        var item = player.getCurrentMediaItem();
        int state = player.getPlaybackState();
        return !closed && item != null && item.localConfiguration != null &&
                (state == Player.STATE_READY || state == Player.STATE_BUFFERING) &&
                player.isCurrentMediaItemSeekable() && !player.isCurrentMediaItemLive() && !player.isPlayingAd();
    }

    public boolean submit(SubtitleConfiguration input, boolean select, Consumer<TrackSelectionOverride> completed) {
        if (!supported() || input.id == null || input.id.isBlank()) return false;
        if (owner != null && owner != player.getCurrentMediaItem()) return false;
        if (!requests.add(input, select, completed)) return false;
        owner = player.getCurrentMediaItem();
        // Publication must never finish inside submit: the TV records the
        // pending file lease only after this method has returned.
        requestPump();
        return true;
    }

    private void requestPump() {
        queue.removeCallbacks(pump);
        if (!closed && requests.current() != null) queue.post(pump);
    }

    private void advance() {
        var task = requests.current();
        if (closed || task == null) return;
        if (owner == null || owner != player.getCurrentMediaItem() || player.getPlayerError() != null ||
                player.getPlaybackState() == Player.STATE_ENDED || player.getPlaybackState() == Player.STATE_IDLE) {
            reset();
            return;
        }
        if (active != task) {
            active = task;
            queue.postDelayed(expired, 30_000);
            var config = owner.localConfiguration;
            if (config == null) { finish(null); return; }
            var list = PublicationQueue.merge(config.subtitleConfigurations, task.input(), task.select(),
                    entry -> entry.id, entry -> entry.uri);
            if (list == null) { finish(null); return; }
            if (!list.equals(config.subtitleConfigurations)) {
                var target = owner.buildUpon().setSubtitleConfigurations(list).build();
                boolean accepted;
                try {
                    accepted = replace.test(target);
                } catch (RuntimeException rejected) {
                    accepted = false;
                }
                if (active != task) return;
                if (!accepted) { finish(null); return; }
                owner = target;
                requestPump();
                return;
            }
        }
        if (player.getPlaybackState() != Player.STATE_READY) return;
        TrackSelectionOverride match = null;
        for (var group : player.getCurrentTracks().getGroups()) {
            if (group.getType() != C.TRACK_TYPE_TEXT) continue;
            for (int i = 0; i < group.length; i++) {
                if (!task.input().id.equals(group.getTrackFormat(i).id)) continue;
                if (match != null || !group.isTrackSupported(i)) { finish(null); return; }
                match = new TrackSelectionOverride(group.getMediaTrackGroup(), i);
            }
        }
        if (match != null && task.select()) {
            player.setTrackSelectionParameters(player.getTrackSelectionParameters().buildUpon()
                    .setOverrideForType(match).setTrackTypeDisabled(C.TRACK_TYPE_TEXT, false).build());
        }
        if (active == task) finish(match);
    }

    private void finish(TrackSelectionOverride result) {
        var task = active;
        active = null;
        queue.removeCallbacks(expired);
        if (requests.complete(task, result)) {
            if (requests.current() == null) owner = null;
            requestPump();
        }
    }

    public void cancelSelection() {
        if (active != null && active.select()) {
            active = null;
            queue.removeCallbacks(expired);
        }
        requests.cancel(true);
        if (requests.current() == null) owner = null;
        requestPump();
    }

    public void reset() {
        active = null;
        owner = null;
        queue.removeCallbacks(expired);
        queue.removeCallbacks(pump);
        requests.cancel(false);
    }

    @Override public void onEvents(Player who, Player.Events events) {
        if (who == player) requestPump();
    }

    @Override public void close() {
        if (closed) return;
        closed = true;
        player.removeListener(this);
        reset();
    }
}
