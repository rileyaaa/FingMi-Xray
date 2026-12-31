package androidx.media3.common;

import java.util.Objects;

/** One end notification per playback occurrence; unrelated events never replay completion. */
public final class PlaybackCompletion {
    private Player owner;
    private MediaItem item;
    private int index = C.INDEX_UNSET;
    private boolean ended;
    public void reset() { owner = null; item = null; index = C.INDEX_UNSET; ended = false; }
    public boolean update(Player player, Player.Events events) {
        if (player == null || !player.isCommandAvailable(Player.COMMAND_GET_CURRENT_MEDIA_ITEM)) { reset(); return false; }
        MediaItem current = player.getCurrentMediaItem();
        int at = player.getCurrentMediaItemIndex();
        if (owner != player || index != at || !Objects.equals(item, current) ||
                events.contains(Player.EVENT_MEDIA_ITEM_TRANSITION)) {
            owner = player; item = current; index = at; ended = false;
        }
        if (current == null || player.getPlayerError() != null || player.isPlayingAd()) return false;
        int state = player.getPlaybackState();
        if (state != Player.STATE_ENDED) { ended = false; return false; }
        if (ended) return false;
        ended = true;
        return true;
    }
}
