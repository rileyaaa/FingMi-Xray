package androidx.media3.exoplayer;

import androidx.media3.common.PlaybackException;
import androidx.media3.common.Player;

/** Recover only the explicit behind-live-window error, never arbitrary IO/auth/codec failures. */
public final class LiveWindowRecovery {
    private LiveWindowRecovery() {}
    public static boolean maybeRecover(Player player, PlaybackException error) {
        if (error == null || error.errorCode != PlaybackException.ERROR_CODE_BEHIND_LIVE_WINDOW ||
                !player.isCommandAvailable(Player.COMMAND_GET_CURRENT_MEDIA_ITEM) || !player.isCurrentMediaItemLive() ||
                !player.isCommandAvailable(Player.COMMAND_SEEK_TO_DEFAULT_POSITION) ||
                !player.isCommandAvailable(Player.COMMAND_PREPARE)) return false;
        player.seekToDefaultPosition();
        player.prepare();
        return true;
    }
}
