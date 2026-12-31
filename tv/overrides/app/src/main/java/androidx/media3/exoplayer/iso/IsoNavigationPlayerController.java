// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.iso;

import android.content.Context;
import android.net.Uri;
import android.os.Handler;
import androidx.media3.common.DiscMenuController;
import androidx.media3.common.MediaItem;
import androidx.media3.common.Player;
import androidx.media3.datasource.DataSource;
import androidx.media3.datasource.IsoUri;
import androidx.media3.datasource.ProgressiveIsoCache;
import androidx.media3.exoplayer.ExoPlayer;
import androidx.media3.exoplayer.source.DefaultMediaSourceFactory;
import androidx.media3.exoplayer.source.MediaSource;

import java.util.Objects;

/** UI-thread owner of an unscoped, clear UDF title. No native disc script runtime. */
public final class IsoNavigationPlayerController extends DiscMenuController implements AutoCloseable {
    private final Player player;
    private final Handler ui;

    public IsoNavigationPlayerController(Player player) {
        this.player = Objects.requireNonNull(player);
        ui = new Handler(player.getApplicationLooper());
    }

    public Player getPlayer() { return player; }

    public boolean canPreload(MediaItem item) {
        return !isStarted() && item != null && !IsoDiscPreparation.isIso(item);
    }

    public static boolean canPreloadNext(Player player) {
        return player != null && player.getCurrentMediaItem() != null
                && !IsoDiscPreparation.isIso(player.getCurrentMediaItem());
    }

    public MediaSource prepareMediaSource(Context context, MediaSource source, DataSource.Factory data) {
        MediaItem item = source.getMediaItem();
        if (!IsoDiscPreparation.isIso(item)) {
            retire();
            return source;
        }
        if (!(player instanceof ExoPlayer) || item.localConfiguration.drmConfiguration != null) {
            retire();
            return null;
        }
        return exo(item, data);
    }

    private MediaSource exo(MediaItem item, DataSource.Factory data) {
        DataSource.Factory titles = prepareInput(item, data);
        return new DefaultMediaSourceFactory(titles).createMediaSource(item);
    }

    public DataSource.Factory prepareInput(MediaItem item, DataSource.Factory data) {
        if (!IsoDiscPreparation.isIso(item)) {
            retire();
            return data;
        }
        if (item.localConfiguration.drmConfiguration != null) throw new IllegalArgumentException("Protected disc");
        Uri view = item.localConfiguration.uri;
        Uri original = item.requestMetadata.mediaUri == null ? view : item.requestMetadata.mediaUri;
        int selected = IsoUri.editionIndex(view, original);
        Object owner = begin(index -> {
            MediaItem current = player.getCurrentMediaItem();
            if (current == null || current.localConfiguration == null || !current.localConfiguration.uri.equals(view)) return;
            MediaItem updated = current.buildUpon().setUri(IsoUri.withEditionIndex(original, index)).build();
            if (player instanceof ExoPlayer engine) engine.setMediaSource(exo(updated, data));
            else player.setMediaItem(updated);
            player.prepare();
        });
        return ProgressiveIsoCache.titles(data, view, original, selected, () -> current(owner),
                editions -> ui.post(() -> publish(owner, editions)));
    }

    @Override public void close() { retire(); }
}
