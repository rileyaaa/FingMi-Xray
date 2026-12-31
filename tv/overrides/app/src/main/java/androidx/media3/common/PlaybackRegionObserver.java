package androidx.media3.common;

import androidx.media3.common.util.Clock;
import androidx.media3.common.util.HandlerWrapper;
import java.util.List;
import java.util.Objects;
import java.util.function.Predicate;

/** Observe enabled skip windows on one playback item; late callbacks cannot target a new item. */
public final class PlaybackRegionObserver<T> implements Player.Listener, AutoCloseable {
    public record Region<T>(long startMs, long endMs, T value) {
        public Region {
            if (startMs < 0 || endMs != C.TIME_UNSET && endMs <= startMs)
                throw new IllegalArgumentException("Invalid playback region");
            Objects.requireNonNull(value);
        }
    }
    private Player owner;
    private final MediaItem item;
    private final int index;
    private final List<Region<T>> regions;
    private final Predicate<T> enter;
    private final HandlerWrapper handler;
    private final Runnable tick = this::update;
    private Region<T> handled;
    public PlaybackRegionObserver(Player player, Clock clock, List<Region<T>> regions, Predicate<T> enter) {
        owner = Objects.requireNonNull(player);
        this.regions = List.copyOf(regions);
        this.enter = Objects.requireNonNull(enter);
        item = player.getCurrentMediaItem(); index = player.getCurrentMediaItemIndex();
        handler = Objects.requireNonNull(clock).createHandler(player.getApplicationLooper(), null);
        player.addListener(this);
        handler.post(tick);
    }
    public boolean isObserving(Player player) { return player != null && player == owner && current(player); }
    private boolean current(Player player) {
        return item != null && player.isCommandAvailable(Player.COMMAND_GET_CURRENT_MEDIA_ITEM) &&
                index == player.getCurrentMediaItemIndex() && Objects.equals(item, player.getCurrentMediaItem());
    }
    @Override public void close() {
        Player old = owner; owner = null; handled = null;
        handler.removeCallbacks(tick);
        if (old != null) old.removeListener(this);
    }
    @Override public void onEvents(Player player, Player.Events events) {
        if (player != owner) return;
        if (!current(player)) { close(); return; }
        if (events.contains(Player.EVENT_POSITION_DISCONTINUITY)) handled = null;
        handler.removeCallbacks(tick);
        handler.post(tick);
    }
    private void update() {
        Player player = owner;
        if (player == null) return;
        handler.removeCallbacks(tick);
        if (!current(player)) { close(); return; }
        if (!player.isPlaying() || player.isPlayingAd() || player.getPlayerError() != null) return;
        long position = player.getCurrentPosition();
        Region<T> match = null;
        for (Region<T> region : regions) {
            if (position >= region.startMs() && (region.endMs() == C.TIME_UNSET || position < region.endMs())) {
                match = region; break;
            }
        }
        if (match != handled) {
            handled = null;
            if (match != null) {
                // Mark before a callback that can synchronously seek or replace the player.
                handled = match;
                if (!enter.test(match.value()) && owner == player) handled = null;
            }
        }
        if (owner == player && current(player) && player.isPlaying())
            handler.postDelayed(tick, Math.max(25, (long) (100 / player.getPlaybackParameters().speed)));
    }
}
