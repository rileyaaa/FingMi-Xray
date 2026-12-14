package androidx.media3.exoplayer.source.preload;

import android.os.Handler;
import android.os.SystemClock;
import androidx.media3.common.C;
import androidx.media3.common.MediaItem;
import androidx.media3.common.Player;
import androidx.media3.common.PriorityTaskManager;
import androidx.media3.datasource.DataSource;
import androidx.media3.datasource.PriorityDataSource;
import androidx.media3.datasource.cache.Cache;
import androidx.media3.exoplayer.ExoPlayer;
import androidx.media3.exoplayer.RenderersFactory;
import java.io.IOException;
import java.util.Objects;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** A low priority look-ahead for one on-demand source, using the same direct
 * data-source factory and shared cache that ExoDiskPreload admitted. */
public final class DiskPreloadManager {
    private final Cache cache;
    private final DataSource.Factory data;
    private final RenderersFactory renderers;
    private final PriorityTaskManager priority;
    private Job running;
    private boolean released;

    public static final class Builder {
        private final Cache cache;
        private final DataSource.Factory data;
        private final RenderersFactory renderers;
        private PriorityTaskManager priority;
        public Builder(Cache cache, DataSource.Factory data, RenderersFactory renderers) {
            this.cache = Objects.requireNonNull(cache);
            this.data = Objects.requireNonNull(data);
            this.renderers = Objects.requireNonNull(renderers);
        }
        public Builder setPriorityTaskManager(PriorityTaskManager value) {
            priority = value;
            return this;
        }
        public DiskPreloadManager build() { return new DiskPreloadManager(this); }
    }

    public record Options(long durationMs, int maxThreads) {
        public Options {
            if (maxThreads < 1 || maxThreads > 10 || durationMs < 1 || durationMs > 120_000)
                throw new IllegalArgumentException("Outside TV preload limits");
        }
        public static OptionsBuilder builder() { return new OptionsBuilder(); }
    }

    public static final class OptionsBuilder {
        private long durationMs = 120_000;
        private int maxThreads = 1;
        public OptionsBuilder setDurationMs(long value) { durationMs = value; return this; }
        public OptionsBuilder setMaxThreads(int value) { maxThreads = value; return this; }
        public Options build() { return new Options(durationMs, maxThreads); }
    }

    private DiskPreloadManager(Builder builder) {
        cache = builder.cache;
        priority = Objects.requireNonNull(builder.priority);
        data = new PriorityDataSource.Factory(builder.data, priority, C.PRIORITY_DOWNLOAD);
        renderers = builder.renderers;
    }

    public void start(ExoPlayer player, MediaItem item, Options options) {
        if (released) throw new IllegalStateException("Preloader already released");
        stop();
        if (item.localConfiguration == null || player.getCurrentMediaItem() != item) return;
        running = new Job(player, item, options);
        priority.add(C.PRIORITY_DOWNLOAD);
        player.addListener(running);
        running.schedule();
    }

    public void stop() {
        Job previous = running;
        running = null;
        if (previous == null) return;
        previous.player.removeListener(previous);
        previous.handler.removeCallbacks(previous);
        previous.retireRequest();
        priority.remove(C.PRIORITY_DOWNLOAD);
        // release(false) posts cancellation to this same looper first.
        previous.handler.post(previous.pool::shutdown);
    }

    public void release() {
        released = true;
        stop();
    }

    private final class Job implements Runnable, Player.Listener {
        private final Handler handler;
        private final ExoPlayer player;
        private final MediaItem item;
        private final DiskPreloadWindow window;
        private final ExecutorService pool;
        private Download current;

        Job(ExoPlayer player, MediaItem item, Options options) {
            this.player = player;
            this.item = item;
            handler = new Handler(player.getApplicationLooper());
            window = new DiskPreloadWindow(options.durationMs());
            pool = Executors.newFixedThreadPool(options.maxThreads());
        }

        void retireRequest() {
            if (current == null) return;
            current.helper.release(false);
            current = null;
        }

        void schedule() {
            if (running != this) return;
            handler.removeCallbacks(this);
            handler.post(this);
        }

        @Override public void onPlaybackStateChanged(int state) { schedule(); }
        @Override public void onMediaItemTransition(MediaItem mediaItem, int reason) { schedule(); }

        @Override public void run() {
            if (running != this) return;
            int state = player.getPlaybackState();
            if (player.getCurrentMediaItem() != item || state == Player.STATE_ENDED ||
                    player.getPlayerError() != null) {
                stop();
                return;
            }
            // Browse mode can set the MediaItem well before prepare().
            if (state == Player.STATE_IDLE) { retireRequest(); window.reset(); return; }
            if (state == Player.STATE_READY) {
                if (player.isCurrentMediaItemLive() || player.isCurrentMediaItemDynamic() ||
                        !player.isCurrentMediaItemSeekable()) {
                    stop();
                    return;
                }
                long position = player.getContentPosition();
                long length = window.reserve(SystemClock.elapsedRealtime(), position, player.getContentDuration(),
                        !player.isPlayingAd(), priority.proceedNonBlocking(C.PRIORITY_DOWNLOAD));
                if (length > 0) {
                    retireRequest();
                    current = new Download();
                    current.helper.preCache(position, length);
                }
            }
            if (running == this) handler.postDelayed(this, 2000);
        }

        private final class Download implements PreCacheHelper.Listener {
            final PreCacheHelper helper = new PreCacheHelper.Factory(cache, data, renderers, handler.getLooper())
                    .setTrackSelectionParameters(player.getTrackSelectionParameters())
                    .setDownloadExecutor(pool).setListener(this).create(item);

            private void finish(MediaItem who, boolean success) {
                if (running != Job.this || current != this || who != item) return;
                retireRequest();
                if (success) window.complete();
                else window.fail(SystemClock.elapsedRealtime());
            }
            @Override public void onPreCacheCompleted(MediaItem who) { finish(who, true); }
            @Override public void onPrepareError(MediaItem who, IOException error) { finish(who, false); }
            @Override public void onDownloadError(MediaItem who, IOException error) { finish(who, false); }
        }
    }
}
