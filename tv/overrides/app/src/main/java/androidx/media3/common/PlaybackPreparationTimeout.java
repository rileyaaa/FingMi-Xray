package androidx.media3.common;

import androidx.media3.common.util.Clock;
import androidx.media3.common.util.HandlerWrapper;
import java.util.Objects;

/** Bounded preparation watcher on the player's application looper, owned by a single start. */
public final class PlaybackPreparationTimeout implements Player.Listener {
    private final Clock clock;
    private Player owner;
    private MediaItem item;
    private int index;
    private HandlerWrapper handler;
    private Runnable check;
    private long generation;
    public PlaybackPreparationTimeout(Clock clock) { this.clock = Objects.requireNonNull(clock); }
    public void cancel() {
        generation++;
        Player old = owner;
        owner = null; item = null;
        if (handler != null && check != null) handler.removeCallbacks(check);
        handler = null; check = null;
        if (old != null) old.removeListener(this);
    }
    public void start(Player player, long timeoutMs, Runnable expired) {
        cancel();
        Objects.requireNonNull(player); Objects.requireNonNull(expired);
        if (timeoutMs <= 0 || !player.isCommandAvailable(Player.COMMAND_GET_CURRENT_MEDIA_ITEM) ||
                player.getCurrentMediaItem() == null || player.getPlaybackState() == Player.STATE_READY ||
                player.getPlaybackState() == Player.STATE_ENDED || player.getPlayerError() != null) return;
        owner = player; item = player.getCurrentMediaItem(); index = player.getCurrentMediaItemIndex();
        long ticket = generation;
        long now = clock.elapsedRealtime();
        long deadline = timeoutMs > Long.MAX_VALUE - now ? Long.MAX_VALUE : now + timeoutMs;
        handler = clock.createHandler(player.getApplicationLooper(), null);
        check = () -> {
            if (ticket != generation || owner != player) return;
            if (!current(player)) { cancel(); return; }
            long remaining = deadline - clock.elapsedRealtime();
            if (remaining > 0) { handler.postDelayed(check, remaining); return; }
            cancel();
            expired.run();
        };
        player.addListener(this);
        handler.postDelayed(check, timeoutMs);
    }
    private boolean current(Player player) {
        return player.isCommandAvailable(Player.COMMAND_GET_CURRENT_MEDIA_ITEM) &&
                index == player.getCurrentMediaItemIndex() && Objects.equals(item, player.getCurrentMediaItem()) &&
                player.getPlayerError() == null && player.getPlaybackState() != Player.STATE_READY &&
                player.getPlaybackState() != Player.STATE_ENDED;
    }
    @Override public void onEvents(Player player, Player.Events events) {
        if (player == owner && !current(player)) cancel();
    }
}
