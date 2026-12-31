package androidx.media3.common;

import androidx.media3.common.text.SubtitleOffsets;
import java.util.function.Consumer;

/** Captures controls only, not player-local TrackGroups, media clients or surfaces. */
public final class TvPlayerTransferState {
    private TvPlayerTransferState() {}

    /** Media-relative position and selected disc title are separate from the displayed catch-up clock. */
    public static final class PlaybackSnapshot {
        public final long sourcePositionMs;
        private final long positionMs;
        private final boolean live;
        private final MediaEdition edition;
        private final PlaybackSettings settings;
        private PlaybackSnapshot(Player player, long positionMs, SubtitleOffsets offsets, MediaEdition edition) {
            sourcePositionMs = player.isCommandAvailable(Player.COMMAND_GET_CURRENT_MEDIA_ITEM)
                    ? player.getContentPosition() : C.TIME_UNSET;
            this.positionMs = positionMs;
            live = player.isCurrentMediaItemLive();
            this.edition = edition;
            settings = PlaybackSettings.fromPlayer(player, offsets);
        }
        public static PlaybackSnapshot fromPlayer(Player player, long positionMs, SubtitleOffsets offsets, MediaEdition edition) {
            return new PlaybackSnapshot(player, positionMs, offsets, edition);
        }
        public long getResumePositionMs(boolean useLiveDefaultPosition) {
            return live && useLiveDefaultPosition || positionMs < 0 ? C.TIME_UNSET : positionMs;
        }
        public MediaEdition getEditionForRestart(boolean engineChanged) {
            // MPV and source UDF title ordinals are not silently assumed interchangeable.
            return engineChanged ? null : edition;
        }
        public void applySettingsTo(Player player, Consumer<SubtitleOffsets> restore) { settings.applyTo(player, restore); }
    }

    public static final class PlaybackSettings {
        private final PlaybackParameters speed;
        private final boolean shuffle, playing, muted;
        private final int repeat;
        private final float logicalVolume;
        private final SubtitleOffsets offsets;

        private PlaybackSettings(Player player, SubtitleOffsets offsets, float observedGain) {
            speed = player.getPlaybackParameters();
            playing = player.getPlayWhenReady();
            shuffle = player.getShuffleModeEnabled();
            repeat = player.getRepeatMode();
            float effective = player.isCommandAvailable(Player.COMMAND_GET_VOLUME) ? player.getVolume() : Float.NaN;
            muted = effective == 0f;
            logicalVolume = !muted ? effective : (observedGain > 0f && observedGain <= 1f ? observedGain : Float.NaN);
            this.offsets = offsets;
        }

        public static PlaybackSettings fromPlayer(Player player, SubtitleOffsets offsets) {
            return fromPlayer(player, offsets, Float.NaN);
        }

        /** The public Player has no getter for its pre-mute gain. Only use a same-item observation. */
        public static PlaybackSettings fromPlayer(Player player, SubtitleOffsets offsets, float observedGain) {
            return new PlaybackSettings(player, offsets, observedGain);
        }

        public float mutedGain() {
            return muted ? logicalVolume : Float.NaN;
        }

        /**
         * Only for a newly constructed, unpublished engine, before replaceEngine.
         * Both TV engines remember the last positive gain when set to zero. Configure
         * the empty engine from its nonzero factory default, then silence it before
         * any media, surface or session is attached. Never unmute either player.
         */
        public void prepareReplacement(Player fresh) {
            if (!muted || !fresh.isCommandAvailable(Player.COMMAND_SET_VOLUME)) return;
            if (fresh.isCommandAvailable(Player.COMMAND_GET_VOLUME)) {
                float initial = fresh.getVolume();
                if (initial == 0f) return;
                if (initial > 0f && logicalVolume > 0f && initial != logicalVolume
                        && fresh.getPlaybackState() == Player.STATE_IDLE
                        && fresh.isCommandAvailable(Player.COMMAND_GET_CURRENT_MEDIA_ITEM)
                        && fresh.getCurrentMediaItem() == null && !fresh.getPlayWhenReady()) {
                    fresh.setVolume(logicalVolume);
                }
            }
            fresh.setVolume(0f);
        }

        public void applyTo(Player player, Consumer<SubtitleOffsets> restore) {
            applyCancellable(player, restore);
        }

        /** Returns a cancellation handle only while commands are outstanding. */
        public Runnable applyCancellable(Player player, Consumer<SubtitleOffsets> restore) {
            if (offsets != null && restore != null) restore.accept(offsets);
            Deferred transfer = new Deferred(player);
            transfer.apply(player);
            return transfer.listening ? transfer::cancel : null;
        }

        // The item-based MPV owner exposes play/pause and speed only after it
        // knows its first clock. Do not set a control twice on the new owner.
        private final class Deferred implements Player.Listener {
            private final Player owner;
            private final MediaItem item;
            private final HandoffWindow pending;
            private boolean listening;

            Deferred(Player player) {
                owner = player;
                item = player.isCommandAvailable(Player.COMMAND_GET_CURRENT_MEDIA_ITEM)
                        ? player.getCurrentMediaItem() : null;
                boolean alreadySilent = muted && player.isCommandAvailable(Player.COMMAND_GET_VOLUME)
                        && player.getVolume() == 0f;
                pending = new HandoffWindow(!alreadySilent && (muted || !Float.isNaN(logicalVolume)));
            }

            void cancel() {
                detach(owner);
            }

            @Override public void onEvents(Player player, Player.Events events) {
                if (!listening || player != owner) return;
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
                if ((ready & HandoffWindow.VOLUME) != 0) player.setVolume(muted ? 0f : logicalVolume);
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
