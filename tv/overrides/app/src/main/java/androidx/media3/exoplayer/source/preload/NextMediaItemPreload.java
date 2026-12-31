// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.source.preload;

import androidx.media3.common.C;
import androidx.media3.common.MediaItem;
import androidx.media3.common.Player;
import androidx.media3.exoplayer.ExoPlayer;
import androidx.media3.exoplayer.source.EndTrimMediaSource;
import androidx.media3.exoplayer.source.MediaSource;
import java.util.Objects;
import java.util.function.BooleanSupplier;
import java.util.function.Consumer;

/** One speculative request and one current trim wrapper, using public Media3.
 * Methods and listener callbacks run on the player's application thread. */
public final class NextMediaItemPreload implements PreloadManagerListener {
    private final ExoPlayer player;
    private final DefaultPreloadManager manager;
    private final PreloadedMediaItemQueue queue;
    private final Consumer<MediaItem> started;
    private final Runnable removed;
    private MediaItem registered;
    private BooleanSupplier admitted;
    private Consumer<PreloadException> failure;
    private long startMs = C.TIME_UNSET, trimMs;
    private EndTrimMediaSource current;
    private boolean released;

    public NextMediaItemPreload(ExoPlayer player, DefaultPreloadManager manager,
            Consumer<MediaItem> started, Runnable removed) {
        this.player = Objects.requireNonNull(player);
        this.manager = Objects.requireNonNull(manager);
        this.started = Objects.requireNonNull(started);
        this.removed = Objects.requireNonNull(removed);
        queue = new PreloadedMediaItemQueue(player);
        manager.addListener(this);
    }

    private static boolean same(MediaItem a, MediaItem b) {
        if (a == null || b == null || a.localConfiguration == null || b.localConfiguration == null) return false;
        return a.localConfiguration.tag != null && a.localConfiguration.tag == b.localConfiguration.tag
                && a.mediaId.equals(b.mediaId) && a.localConfiguration.uri.equals(b.localConfiguration.uri)
                && Objects.equals(a.localConfiguration.mimeType, b.localConfiguration.mimeType)
                && Objects.equals(a.requestMetadata.mediaUri, b.requestMetadata.mediaUri);
    }

    public void preload(MediaItem item, long positionMs, long endingMs,
            BooleanSupplier canStart, Consumer<PreloadException> onError) {
        if (released) throw new IllegalStateException("Released preload");
        clear();
        registered = Objects.requireNonNull(item);
        admitted = Objects.requireNonNull(canStart);
        failure = Objects.requireNonNull(onError);
        startMs = positionMs < 0 ? C.TIME_UNSET : positionMs;
        trimMs = Math.max(0, endingMs);
        queue.expect(item);
        try {
            started.accept(item);
            if (registered != item) return;
            manager.add(item, 1);
            manager.invalidate();
        } catch (RuntimeException error) {
            if (registered == item) clear();
            throw error;
        }
    }

    @Override public void onCompleted(MediaItem item) {
        MediaItem owner = registered;
        if (released || !same(owner, item) || !queue.isExpected(item)) return;
        if (admitted == null || !admitted.getAsBoolean()) {
            if (registered == owner) clear();
            return;
        }
        if (registered != owner) return;
        MediaSource source = manager.getMediaSource(owner);
        if (source != null && same(owner, source.getMediaItem()))
            queue.enqueue(owner, source, startMs, trimMs);
    }

    @Override public void onError(PreloadException error) {
        if (released || !same(registered, error.mediaItem)) return;
        Consumer<PreloadException> callback = failure;
        clear();
        if (callback != null) callback.accept(error);
    }

    public MediaItem getRegisteredMediaItem() { return registered; }
    public long getStartPositionMs() { return startMs; }

    public MediaSource getMediaSourceForPlayback(MediaItem item) {
        if (released || !same(registered, item)) return null;
        MediaSource source = manager.getMediaSource(registered);
        return source != null && same(registered, source.getMediaItem()) ? source : null;
    }

    public void setPlaybackSource(MediaSource source, long positionMs, long endingMs, boolean trimAllowed) {
        if (released) throw new IllegalStateException("Released preload");
        queue.clear();
        EndTrimMediaSource next = trimAllowed ? new EndTrimMediaSource(source, endingMs) : null;
        current = next;
        player.setMediaSource(next == null ? source : next, positionMs);
        unregister();
    }

    public boolean hasCurrentSource() { return current != null; }

    /** Source replacement retains an independently queued next episode. */
    public boolean replaceCurrentSource(MediaSource source) {
        if (released || current == null || player.getCurrentMediaItem() == null) return false;
        EndTrimMediaSource previous = current;
        EndTrimMediaSource next = new EndTrimMediaSource(source, previous.getEndTrimDurationMs());
        int index = player.getCurrentMediaItemIndex();
        long positionMs = player.getContentPosition();
        MediaItem oldItem = player.getCurrentMediaItem();
        MediaItem newItem = source.getMediaItem();
        player.addMediaSource(index + 1, next);
        if (player.getCurrentMediaItem() != oldItem || player.getCurrentMediaItemIndex() != index) {
            removeUnplayed(newItem);
            return false;
        }
        current = next;
        try {
            player.seekTo(index + 1, positionMs);
        } catch (RuntimeException error) {
            if (current == next) current = previous;
            removeUnplayed(newItem);
            throw error;
        }
        if (player.getCurrentMediaItem() != newItem || current != next) {
            if (current == next) current = previous;
            removeUnplayed(newItem);
            return false;
        }
        if (index < player.getMediaItemCount() && player.getMediaItemAt(index) == oldItem)
            player.removeMediaItem(index);
        return player.getCurrentMediaItem() == newItem && current == next;
    }

    private void removeUnplayed(MediaItem item) {
        for (int i = 0; i < player.getMediaItemCount(); i++)
            if (i != player.getCurrentMediaItemIndex() && player.getMediaItemAt(i) == item) {
                player.removeMediaItem(i);
                return;
            }
    }

    public boolean setDefaultPositionMs(long value) {
        if (!queue.setDefaultPositionMs(value)) return false;
        startMs = value;
        // Preserve the registered source and invalidate its new target range.
        manager.invalidate();
        return true;
    }

    public void setEndTrimDurationMs(long value) {
        trimMs = Math.max(0, value);
        queue.setEndTrimDurationMs(trimMs);
    }
    public void setCurrentEndTrimDurationMs(long value) {
        if (current != null) current.setEndTrimDurationMs(value);
    }
    public boolean isCurrentEndTrimActive() { return current != null && current.isEndTrimActive(); }
    public long getCurrentOriginalDurationMs() {
        return current == null ? C.TIME_UNSET : current.getOriginalDurationMs();
    }
    public boolean seekToNext() { return !released && queue.seekToNext(); }

    public PreloadedMediaItemQueue.Transition consume(Player.PositionInfo previous, Player.PositionInfo promoted) {
        if (released || !same(registered, promoted.mediaItem)) return null;
        var result = queue.consume(previous, promoted, getCurrentOriginalDurationMs());
        if (result != null) {
            current = result.source;
            unregister();
        }
        return result;
    }

    private void unregister() {
        MediaItem old = registered;
        registered = null;
        admitted = null;
        failure = null;
        startMs = C.TIME_UNSET;
        if (old != null) {
            manager.remove(old);
            removed.run();
        }
    }
    public void clear() { queue.clear(); unregister(); }
    public void release() {
        if (released) return;
        released = true;
        manager.removeListener(this);
        clear();
        current = null;
    }
}
