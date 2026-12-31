package androidx.media3.exoplayer.source;

import android.os.Bundle;
import androidx.media3.common.C;
import androidx.media3.common.MediaItem;
import androidx.media3.common.MediaMetadata;
import androidx.media3.common.util.Util;
import androidx.media3.datasource.DataSource;
import androidx.media3.exoplayer.hls.HlsMediaSource;
import androidx.media3.exoplayer.hls.playlist.DefaultHlsPlaylistParserFactory;
import androidx.media3.exoplayer.hls.playlist.HlsMediaPlaylist;
import androidx.media3.exoplayer.hls.playlist.HlsMultivariantPlaylist;
import androidx.media3.exoplayer.hls.playlist.HlsPlaylist;
import androidx.media3.exoplayer.hls.playlist.HlsPlaylistParserFactory;
import androidx.media3.exoplayer.upstream.ParsingLoadable;
import androidx.media3.extractor.text.SubtitleParser;

/** Snapshot the TV option on each item, apart from HTTP headers, request URI and auth/tag. */
public final class TvCueParser implements HlsPlaylistParserFactory {
    private static final String FLAG = "com.fingmi593.tv.HLS_CUE_BREAKS";
    private final HlsPlaylistParserFactory stock = new DefaultHlsPlaylistParserFactory();

    public static MediaMetadata snapshot(MediaMetadata metadata, boolean enabled) {
        if (metadata == null) metadata = MediaMetadata.EMPTY;
        Bundle base = metadata.extras;
        if (!enabled && (base == null || !base.containsKey(FLAG))) return metadata;
        Bundle copy = base == null ? new Bundle() : new Bundle(base);
        copy.putBoolean(FLAG, enabled);
        return metadata.buildUpon().setExtras(copy).build();
    }

    static boolean admit(MediaItem target) {
        var local = target.localConfiguration;
        Bundle extras = target.mediaMetadata.extras;
        return extras != null && extras.getBoolean(FLAG, false) && local != null &&
                local.drmConfiguration == null && local.adsConfiguration == null &&
                local.subtitleConfigurations.isEmpty() && local.streamKeys.isEmpty() &&
                MediaItem.ClippingConfiguration.UNSET.equals(target.clippingConfiguration) &&
                Util.inferContentTypeForUriAndMimeType(local.uri, local.mimeType) == C.CONTENT_TYPE_HLS;
    }

    static MediaSource.Factory factory(DataSource.Factory owner, SubtitleParser.Factory subtitles) {
        return new HlsMediaSource.Factory(owner)
                .setSubtitleParserFactory(subtitles)
                .setPlaylistParserFactory(new TvCueParser());
    }

    @Override public ParsingLoadable.Parser<HlsPlaylist> createPlaylistParser() {
        return wrap(stock.createPlaylistParser());
    }

    @Override public ParsingLoadable.Parser<HlsPlaylist> createPlaylistParser(
            HlsMultivariantPlaylist master, HlsMediaPlaylist previous) {
        return wrap(stock.createPlaylistParser(master, previous));
    }

    private static ParsingLoadable.Parser<HlsPlaylist> wrap(ParsingLoadable.Parser<HlsPlaylist> parser) {
        return (uri, stream) -> parser.parse(uri, TvCueBreaks.filter(stream));
    }
}
