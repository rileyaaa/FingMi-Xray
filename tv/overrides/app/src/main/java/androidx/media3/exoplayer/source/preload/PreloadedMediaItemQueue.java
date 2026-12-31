package androidx.media3.exoplayer.source.preload;

import androidx.media3.common.MediaItem;
import androidx.media3.common.Player;
import androidx.media3.common.Timeline;
import androidx.media3.exoplayer.ExoPlayer;
import androidx.media3.exoplayer.source.EndTrimMediaSource;
import androidx.media3.exoplayer.source.MediaSource;
import java.util.Objects;

/** One reserved next item; ownership is the App's request marker, never a URL.
 * All calls run on ExoPlayer's application thread. */
public final class PreloadedMediaItemQueue {
    private final ExoPlayer player;
    private final PreloadSlot<MediaItem, EndTrimMediaSource> slot =
            new PreloadSlot<>(PreloadedMediaItemQueue::same);

    public PreloadedMediaItemQueue(ExoPlayer player) {
        this.player = Objects.requireNonNull(player);
    }

    private static boolean same(MediaItem first, MediaItem second) {
        var left = first.localConfiguration;
        var right = second.localConfiguration;
        return left != null && right != null && left.tag != null && left.tag == right.tag &&
                first.mediaId.equals(second.mediaId) && left.uri.equals(right.uri);
    }

    public void expect(MediaItem item) {
        clear();
        slot.expect(item);
    }

    public boolean isExpected(MediaItem item) { return slot.expected(item) && slot.source() == null; }

    public void enqueue(MediaItem item, MediaSource child, long positionMs, long endingMs) {
        if (!isExpected(item) || !slot.expected(child.getMediaItem()) || player.getCurrentMediaItem() == null) return;
        EndTrimMediaSource next = new EndTrimMediaSource(child, endingMs);
        if (!slot.queue(item, next, positionMs)) return;
        next.setDefaultPositionMs(slot.start());
        try {
            player.addMediaSource(player.getCurrentMediaItemIndex() + 1, next);
        } catch (RuntimeException failure) {
            if (slot.source() == next) slot.reset();
            throw failure;
        }
    }

    public boolean setDefaultPositionMs(long value) {
        if (!slot.setStart(value)) return false;
        if (slot.source() != null) slot.source().setDefaultPositionMs(value);
        return true;
    }

    public void setEndTrimDurationMs(long value) {
        if (slot.source() != null) slot.source().setEndTrimDurationMs(value);
    }

    public boolean seekToNext() {
        int index = player.getNextMediaItemIndex();
        if (slot.source() == null || index < 0 || index == player.getCurrentMediaItemIndex()
                || !slot.expected(player.getMediaItemAt(index))) return false;
        player.seekToDefaultPosition(index);
        return true;
    }

    public EndTrimMediaSource consume(MediaItem item) {
        if (!slot.expected(player.getCurrentMediaItem())) return null;
        return slot.consume(item);
    }

    /** Exact playlist occurrence, not a URL or an item index which can move. */
    public static final class Transition {
        public final EndTrimMediaSource source;
        public final long previousPositionMs;
        public final long previousDurationMs;
        private final ExoPlayer player;
        private final Object previousUid, promotedUid;
        private final MediaItem previousItem, promotedItem;
        private boolean removed;

        Transition(ExoPlayer player, EndTrimMediaSource source, Player.PositionInfo previous,
                Player.PositionInfo promoted, long previousDurationMs) {
            this.player = player;
            this.source = source;
            this.previousPositionMs = previous.contentPositionMs;
            this.previousDurationMs = previousDurationMs;
            previousUid = previous.windowUid;
            promotedUid = promoted.windowUid;
            previousItem = previous.mediaItem;
            promotedItem = promoted.mediaItem;
        }

        public void removePreviousMediaItem() {
            if (removed) return;
            removed = true;
            Timeline timeline = player.getCurrentTimeline();
            int current = player.getCurrentMediaItemIndex();
            if (previousUid == null || promotedUid == null || current < 0
                    || current >= timeline.getWindowCount()
                    || player.getCurrentMediaItem() != promotedItem
                    || !promotedUid.equals(timeline.getWindow(current, new Timeline.Window()).uid)) return;
            for (int i = 0; i < timeline.getWindowCount(); i++) {
                if (i != current && previousUid.equals(timeline.getWindow(i, new Timeline.Window()).uid)
                        && player.getMediaItemAt(i) == previousItem) {
                    player.removeMediaItem(i);
                    return;
                }
            }
        }
    }

    public Transition consume(Player.PositionInfo previous, Player.PositionInfo promoted, long previousDurationMs) {
        if (previous.windowUid == null || Objects.equals(previous.windowUid, promoted.windowUid)
                || promoted.mediaItem != player.getCurrentMediaItem()) return null;
        EndTrimMediaSource source = consume(promoted.mediaItem);
        return source == null ? null : new Transition(player, source, previous, promoted, previousDurationMs);
    }

    public void clear() {
        int removal = -1;
        if (slot.source() != null) {
            int playing = player.getCurrentMediaItemIndex();
            for (int i = 0; i < player.getMediaItemCount(); i++) {
                if (i != playing && slot.expected(player.getMediaItemAt(i))) {
                    removal = i;
                    break;
                }
            }
        }
        slot.reset();
        if (removal >= 0) player.removeMediaItem(removal);
    }
}
