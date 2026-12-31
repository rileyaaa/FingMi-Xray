package androidx.media3.exoplayer.hls;

import androidx.media3.common.MediaItem;
import androidx.media3.common.MimeTypes;
import androidx.media3.common.Player;
import androidx.media3.common.Timeline;
import androidx.media3.datasource.DataSource;
import androidx.media3.exoplayer.hls.playlist.DefaultHlsPlaylistParserFactory;
import androidx.media3.exoplayer.hls.playlist.HlsMediaPlaylist;
import androidx.media3.exoplayer.hls.playlist.HlsMediaPlaylist.Segment;
import androidx.media3.exoplayer.hls.playlist.HlsMultivariantPlaylist;
import androidx.media3.exoplayer.hls.playlist.HlsPlaylist;
import androidx.media3.exoplayer.hls.playlist.HlsPlaylistParserFactory;
import androidx.media3.exoplayer.source.MediaSource;
import androidx.media3.exoplayer.upstream.ParsingLoadable;
import java.io.IOException;
import java.util.Locale;
import java.util.Objects;
import java.util.function.Supplier;

/** Snapshot the active VOD timeline. Never let a later clip re-read a rolling live edge. */
public final class HlsPlaybackTimeline {
    public enum Update { STABLE, INVALIDATED, UNAVAILABLE }

    private final Player player;
    private final MediaItem item;
    private HlsClipWindow snapshot;
    private final boolean requiresManifest;

    public HlsPlaybackTimeline(Player player, MediaItem item) { this(player,item,false); }

    public HlsPlaybackTimeline(Player player, MediaItem item, boolean opaqueSource) {
        this.player = player;
        this.item = item;
        Object manifest = player.getCurrentManifest();
        requiresManifest = !opaqueSource && hlsItem(item) || manifest instanceof HlsManifest;
        if (manifest instanceof HlsManifest hls && eligible(hls.mediaPlaylist))
            snapshot = window(hls.mediaPlaylist);
    }

    public boolean hasRequiredManifest() { return !requiresManifest || snapshot != null; }

    private static boolean eligible(HlsMediaPlaylist playlist) {
        return playlist.hasEndTag && playlist.durationUs > 0 && !playlist.segments.isEmpty()
                && playlist.protectionSchemes == null;
    }

    private static boolean hlsItem(MediaItem item) {
        if (item.localConfiguration == null) return false;
        String path = item.localConfiguration.uri.getPath();
        return MimeTypes.APPLICATION_M3U8.equals(item.localConfiguration.mimeType)
                || (path != null && path.toLowerCase(Locale.ROOT).endsWith(".m3u8"));
    }

    public static boolean canRead(Player player, MediaItem item) {
        Object manifest = player.getCurrentManifest();
        return manifest instanceof HlsManifest hls ? eligible(hls.mediaPlaylist) : !hlsItem(item);
    }

    public Update update(Timeline timeline, long horizonUs) {
        int index = player.getCurrentMediaItemIndex();
        if (index < 0 || index >= timeline.getWindowCount()) return Update.UNAVAILABLE;
        Timeline.Window current = timeline.getWindow(index, new Timeline.Window());
        if (current.mediaItem.localConfiguration == null || item.localConfiguration == null ||
                !item.localConfiguration.uri.equals(current.mediaItem.localConfiguration.uri))
            return Update.UNAVAILABLE;
        if (!(current.manifest instanceof HlsManifest hls))
            return snapshot == null && !hlsItem(item) ? Update.STABLE : Update.UNAVAILABLE;
        if (!eligible(hls.mediaPlaylist)) return Update.UNAVAILABLE;
        HlsClipWindow next = window(hls.mediaPlaylist);
        boolean compatible = snapshot != null && snapshot.preserves(next, horizonUs);
        snapshot = next;
        return compatible ? Update.STABLE : Update.INVALIDATED;
    }

    public MediaSource.Factory createMediaSourceFactory(DataSource.Factory dataSource,
                                                         Supplier<MediaSource.Factory> fallback) {
        if (snapshot == null) {
            if (requiresManifest) throw new IllegalStateException("Missing playback HLS timeline");
            return fallback.get();
        }
        return new HlsMediaSource.Factory(dataSource).setPlaylistParserFactory(new Parsers(snapshot));
    }

    private static HlsClipWindow window(HlsMediaPlaylist list) {
        return new HlsClipWindow(list.baseUri, list.mediaSequence, list.discontinuitySequence, new Parts(list));
    }

    private static final class Parts implements HlsClipWindow.Segments {
        final HlsMediaPlaylist list;
        Parts(HlsMediaPlaylist list) { this.list = list; }
        @Override public int size() { return list.segments.size(); }
        @Override public long start(int i) { return list.segments.get(i).relativeStartTimeUs; }

        private static boolean same(Segment a, Segment b) {
            return a == b || (a != null && b != null && a.durationUs == b.durationUs
                    && a.relativeDiscontinuitySequence == b.relativeDiscontinuitySequence
                    && a.byteRangeOffset == b.byteRangeOffset && a.byteRangeLength == b.byteRangeLength
                    && a.hasGapTag == b.hasGapTag && a.url.equals(b.url));
        }
        @Override public boolean equalAt(int i, HlsClipWindow.Segments other) {
            Segment a = list.segments.get(i), b = ((Parts) other).list.segments.get(i);
            return same(a, b) && same(a.initializationSegment, b.initializationSegment);
        }
    }

    private static final class Parsers implements HlsPlaylistParserFactory {
        private final HlsPlaylistParserFactory source = new DefaultHlsPlaylistParserFactory();
        private final HlsClipWindow expected;
        Parsers(HlsClipWindow expected) { this.expected = expected; }
        private ParsingLoadable.Parser<HlsPlaylist> checked(ParsingLoadable.Parser<HlsPlaylist> parser) {
            return (uri, stream) -> {
                HlsPlaylist parsed = parser.parse(uri, stream);
                if (parsed instanceof HlsMediaPlaylist media) {
                    if (!eligible(media) || (Objects.equals(expected.origin, media.baseUri)
                            && !expected.preserves(window(media), Long.MAX_VALUE)))
                        throw new IOException("Audio clip playlist no longer matches playback");
                }
                return parsed;
            };
        }
        @Override public ParsingLoadable.Parser<HlsPlaylist> createPlaylistParser() {
            return checked(source.createPlaylistParser());
        }
        @Override public ParsingLoadable.Parser<HlsPlaylist> createPlaylistParser(
                HlsMultivariantPlaylist multivariant, HlsMediaPlaylist previous) {
            return checked(source.createPlaylistParser(multivariant, previous));
        }
    }
}
