package androidx.media3.common;

import androidx.media3.common.text.SubtitleOffsets;
import java.util.function.Consumer;

/** Captures controls only, not player-local TrackGroups, media clients or surfaces. */
public final class TvPlayerTransferState {
    private TvPlayerTransferState() {}

    public static final class PlaybackSettings {
        private final PlaybackParameters speed;
        private final boolean shuffle, playing;
        private final int repeat;
        private final float volume;
        private final SubtitleOffsets offsets;

        private PlaybackSettings(Player player, SubtitleOffsets offsets) {
            speed = player.getPlaybackParameters();
            playing = player.getPlayWhenReady();
            shuffle = player.getShuffleModeEnabled();
            repeat = player.getRepeatMode();
            volume = player.isCommandAvailable(Player.COMMAND_GET_VOLUME) ? player.getVolume() : Float.NaN;
            this.offsets = offsets;
        }

        public static PlaybackSettings fromPlayer(Player player, SubtitleOffsets offsets) {
            return new PlaybackSettings(player, offsets);
        }

        public void applyTo(Player player, Consumer<SubtitleOffsets> restore) {
            if (offsets != null && restore != null) restore.accept(offsets);
            new Deferred(player).apply(player);
        }

        // The item-based MPV owner exposes play/pause and speed only after it
        // knows its first clock. Do not set a control twice on the new owner.
        private final class Deferred implements Player.Listener {
            private final MediaItem item;
            private final HandoffWindow pending;
            private boolean listening;

            Deferred(Player player) {
                item = player.isCommandAvailable(Player.COMMAND_GET_CURRENT_MEDIA_ITEM)
                        ? player.getCurrentMediaItem() : null;
                pending = new HandoffWindow(!Float.isNaN(volume));
            }

            @Override public void onEvents(Player player, Player.Events events) {
                if (!listening) return;
                if ((item == null && events.contains(Player.EVENT_MEDIA_ITEM_TRANSITION))
                        || (item != null && (!player.isCommandAvailable(Player.COMMAND_GET_CURRENT_MEDIA_ITEM)
                                || player.getCurrentMediaItem() != item))
                        || player.getPlayerError() != null
                        || player.getPlaybackState() == Player.STATE_IDLE
                        || player.getPlaybackState() == Player.STATE_ENDED) {
                    detach(player);
                    return;
                }
                apply(player);
            }

            void apply(Player player) {
                int ready = pending.take(player.isCommandAvailable(Player.COMMAND_SET_SPEED_AND_PITCH),
                        player.isCommandAvailable(Player.COMMAND_SET_REPEAT_MODE),
                        player.isCommandAvailable(Player.COMMAND_SET_SHUFFLE_MODE),
                        player.isCommandAvailable(Player.COMMAND_SET_VOLUME),
                        player.isCommandAvailable(Player.COMMAND_PLAY_PAUSE));
                if (pending.done() || player.getPlaybackState() == Player.STATE_READY
                        || player.getPlaybackState() == Player.STATE_ENDED || player.getPlayerError() != null) {
                    detach(player);
                } else if (!listening) {
                    listening = true;
                    player.addListener(this);
                }
                if ((ready & HandoffWindow.SPEED) != 0) player.setPlaybackParameters(speed);
                if ((ready & HandoffWindow.REPEAT) != 0) player.setRepeatMode(repeat);
                if ((ready & HandoffWindow.SHUFFLE) != 0) player.setShuffleModeEnabled(shuffle);
                if ((ready & HandoffWindow.VOLUME) != 0) player.setVolume(volume);
                if ((ready & HandoffWindow.PLAY) != 0) player.setPlayWhenReady(playing);
            }

            private void detach(Player player) {
                if (!listening) return;
                listening = false;
                player.removeListener(this);
            }
        }
    }
}
