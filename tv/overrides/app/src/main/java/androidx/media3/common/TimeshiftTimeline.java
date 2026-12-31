package androidx.media3.common;

import androidx.media3.common.util.Clock;
import java.util.List;
import java.util.Objects;

/** Sliding seekable TV window for the App controls and the MediaSession. */
public final class TimeshiftTimeline {
    private final Clock clock;
    private final CatchUpWindow window = new CatchUpWindow();
    private MediaItem channel;
    private Object uid;

    public TimeshiftTimeline(Clock clock) { this.clock = Objects.requireNonNull(clock); }

    public void start(MediaItem item) {
        clear();
        channel = Objects.requireNonNull(item);
        uid = new Object();
    }

    public void clear() {
        channel = null;
        uid = null;
        window.clear();
    }

    public void updateWindow(long startMs, long endMs) {
        if (channel != null) window.update(startMs, endMs);
    }

    public long getDurationMs() { return window.duration(); }
    public boolean isReplaying() { return window.replaying(); }
    public void onSourceRestart() { window.restart(); }

    public void onSourceResolved(long timeMs) {
        if (channel != null) window.resolved(timeMs);
    }

    public long getSeekTimeMs(long positionMs) {
        if (channel == null || window.duration() == 0) return clock.currentTimeMillis();
        return window.target(positionMs);
    }

    public long getPositionMs(Player player) {
        if (channel == null) return 0;
        long offset = player.isCommandAvailable(Player.COMMAND_GET_CURRENT_MEDIA_ITEM)
                ? player.getCurrentLiveOffset() : C.TIME_UNSET;
        return window.position(player.getContentPosition(), offset, player.getPlaybackState() == Player.STATE_READY);
    }

    public SimpleBasePlayer.State projectState(Player player, SimpleBasePlayer.State state) {
        long span = window.duration();
        if (channel == null || span == 0 || state.currentAdGroupIndex != C.INDEX_UNSET
                || !state.availableCommands.contains(Player.COMMAND_GET_TIMELINE)) return state;
        long position = getPositionMs(player);
        long buffered = window.buffered(position, player.getTotalBufferedDuration());
        long durationUs = Math.min(span, Long.MAX_VALUE / 1000) * 1000;
        var data = new SimpleBasePlayer.MediaItemData.Builder(uid)
                .setMediaItem(channel).setMediaMetadata(state.currentMetadata).setTracks(state.currentTracks)
                .setWindowStartTimeMs(window.start()).setLiveConfiguration(channel.liveConfiguration)
                .setDurationUs(durationUs).setDefaultPositionUs(durationUs)
                .setIsDynamic(true).setIsSeekable(true).build();
        var commands = state.availableCommands.buildUpon().add(Player.COMMAND_SEEK_IN_CURRENT_MEDIA_ITEM).build();
        return state.buildUpon().setPlaylist(List.of(data)).setCurrentMediaItemIndex(0)
                .setAvailableCommands(commands).setContentPositionMs(position)
                .setContentBufferedPositionMs(SimpleBasePlayer.PositionSupplier.getConstant(buffered))
                .setTotalBufferedDurationMs(SimpleBasePlayer.PositionSupplier.getConstant(buffered - position))
                .build();
    }
}
