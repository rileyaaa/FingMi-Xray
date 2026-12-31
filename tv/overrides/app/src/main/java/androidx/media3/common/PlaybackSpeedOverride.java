package androidx.media3.common;

import java.util.Objects;

/** Temporary speed belongs to one item and never overwrites a later explicit user choice. */
public final class PlaybackSpeedOverride {
    private Player owner;
    private MediaItem item;
    private int index;
    private PlaybackParameters previous, applied;
    public boolean start(Player player, float speed) {
        if (player == null || !Float.isFinite(speed) || speed <= 0 ||
                !player.isCommandAvailable(Player.COMMAND_SET_SPEED_AND_PITCH) ||
                !player.isCommandAvailable(Player.COMMAND_GET_CURRENT_MEDIA_ITEM)) return false;
        MediaItem current = player.getCurrentMediaItem();
        if (current == null || player.isPlayingAd()) return false;
        PlaybackParameters now = player.getPlaybackParameters();
        boolean same = owner == player && index == player.getCurrentMediaItemIndex() &&
                Objects.equals(item, current) && now.equals(applied);
        if (!same) { clear(); previous = now; }
        owner = player; item = current; index = player.getCurrentMediaItemIndex();
        applied = now.withSpeed(speed);
        player.setPlaybackParameters(applied);
        return owner == player && Objects.equals(item, player.getCurrentMediaItem()) &&
                applied.equals(player.getPlaybackParameters());
    }
    public void restore(Player player) {
        Player expected = owner;
        MediaItem expectedItem = item;
        int expectedIndex = index;
        PlaybackParameters restore = previous, temporary = applied;
        clear();
        if (player != null && player == expected && restore != null &&
                player.isCommandAvailable(Player.COMMAND_SET_SPEED_AND_PITCH) &&
                player.isCommandAvailable(Player.COMMAND_GET_CURRENT_MEDIA_ITEM) &&
                expectedIndex == player.getCurrentMediaItemIndex() &&
                Objects.equals(expectedItem, player.getCurrentMediaItem()) &&
                temporary.equals(player.getPlaybackParameters())) player.setPlaybackParameters(restore);
    }
    public void clear() { owner = null; item = null; previous = null; applied = null; }
}
