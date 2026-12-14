package androidx.media3.exoplayer;

import androidx.media3.common.Label;
import androidx.media3.common.MediaChapter;
import androidx.media3.common.MediaItem;
import androidx.media3.common.Metadata;
import androidx.media3.common.Player;
import androidx.media3.common.Tracks;
import androidx.media3.extractor.metadata.Chapter;
import java.util.Collections;
import java.util.List;
import java.util.Objects;

/** PlayerManager bridge: native chapter ownership or public ID3/Matroska track metadata. */
public final class TvChapters {
    private Player owner;
    private Tracks tracks;
    private MediaItem media;
    private int index;
    private ChapterCatalog catalog;

    public void clear() {
        owner = null;
        tracks = null;
        media = null;
        catalog = null;
    }

    private ChapterCatalog current(Player player) {
        if (player == null || !player.isCommandAvailable(Player.COMMAND_GET_TRACKS)
                || !player.isCommandAvailable(Player.COMMAND_GET_CURRENT_MEDIA_ITEM)) {
            clear();
            return null;
        }
        MediaItem item = player.getCurrentMediaItem();
        if (item == null || player.isPlayingAd()) {
            clear();
            return null;
        }
        Tracks active = player.getCurrentTracks();
        int at = player.getCurrentMediaItemIndex();
        if (owner == player && at == index && Objects.equals(media, item) && Objects.equals(active, tracks)) return catalog;
        var clip = item.clippingConfiguration;
        ChapterCatalog next = new ChapterCatalog(clip.startPositionUs, clip.endPositionUs);
        for (Tracks.Group group : active.getGroups()) {
            if (!group.isSelected()) continue;
            for (int i = 0; i < group.length; i++) {
                if (!group.isTrackSelected(i)) continue;
                Metadata metadata = group.getTrackFormat(i).metadata;
                if (metadata == null) continue;
                for (int j = 0; j < metadata.length(); j++) {
                    if (metadata.get(j) instanceof Chapter chapter) {
                        Label title = chapter.getTitle();
                        next.add(chapter.getStartTimeMs(), chapter.getEndTimeMs(), chapter.isHidden(),
                                title == null ? null : title.value);
                    }
                }
            }
        }
        owner = player;
        media = item;
        index = at;
        tracks = active;
        catalog = next;
        return next;
    }

    public List<MediaChapter> get(Player player) {
        if (player instanceof MediaChapter.Provider nativePlayer) return nativePlayer.getCurrentMediaChapters();
        ChapterCatalog current = current(player);
        return current == null ? Collections.emptyList() : current.at(player.getCurrentPosition());
    }

    public boolean select(Player player, MediaChapter row) {
        if (player instanceof MediaChapter.Provider nativePlayer) return nativePlayer.selectChapter(row);
        ChapterCatalog current = current(player);
        if (current == null || !player.isCommandAvailable(Player.COMMAND_SEEK_IN_CURRENT_MEDIA_ITEM)
                || !player.isCurrentMediaItemSeekable()) return false;
        long ms = current.seekMs(row);
        if (ms < 0) return false;
        player.seekTo(ms);
        return true;
    }
}
