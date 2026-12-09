import android.app.Application;
import android.net.Uri;
import androidx.media3.common.DiscMenuController;
import androidx.media3.common.MediaItem;
import androidx.media3.common.Player;
import androidx.media3.common.audio.AudioPcmSource;
import androidx.media3.common.audio.BufferedPlaybackPcmCapture;
import androidx.media3.common.audio.PlaybackPcmCapture;
import androidx.media3.common.audio.TimedPcmBuffer;
import androidx.media3.datasource.DataSource;
import androidx.media3.datasource.ProgressiveIsoCache;
import androidx.media3.datasource.cache.Cache;
import androidx.media3.datasource.cache.CacheDataSource;
import androidx.media3.mpvplayer.MpvAndroidOptions;
import androidx.media3.mpvplayer.MpvDecoderMode;
import androidx.media3.mpvplayer.MpvEdl;
import androidx.media3.mpvplayer.MpvPlayer;
import androidx.media3.mpvplayer.MpvPlayerConfig;
import androidx.media3.mpvplayer.MpvSubtitleOptions;

import java.io.File;

/**
 * Compile only: a consumer of the actual MPV/Media3 APIs used by the production
 * TV player. Never loaded by an app and never used as an alternate player.
 */
final class MpvHostSurface {
    static boolean available() { return MpvPlayer.isAvailable(); }
    static boolean supportsDrm(MediaItem item) { return MpvPlayer.supportsDrm(item); }
    static Player player(MpvPlayer mpv) { return mpv; }
    static DiscMenuController menu(MpvPlayer mpv) { return mpv; }

    static MpvPlayer build(Application app, MpvDecoderMode mode, MpvPlayerConfig config,
                           Player.Listener listener) {
        MpvPlayer mpv = new MpvPlayer.Builder(app).setVideoDecoderMode(mode).setConfig(config).build();
        mpv.addListener(listener);
        return mpv;
    }

    static MpvPlayerConfig config(Application app, CacheDataSource.Factory source, Cache cache, File fontRoot,
                                  File work, File ca, String proxy, MpvAndroidOptions options,
                                  MpvSubtitleOptions subtitles) {
        MpvPlayerConfig.Builder b = new MpvPlayerConfig.Builder()
                .setDataSourceFactory(ProgressiveIsoCache.withDiskCache(source, cache))
                .setDefaultFontDirectories(fontRoot, fontRoot).addConfigDirectory(work);
        b.addAndroidDefaults(options);
        b.setProxyUrl(proxy);
        return b.addTlsCaFileFromAsset(app, "cacert.pem", ca).addAndroidSubtitleOptions(app, subtitles).build();
    }

    static MediaItem edl(MediaItem item, Uri part, long durationMs) {
        MpvEdl.Builder builder = new MpvEdl.Builder();
        builder.addSegment(part, durationMs);
        return item.buildUpon().setUri(builder.build()).build();
    }

    static void media(MpvPlayer mpv, DataSource.Factory disc, MediaItem item, long positionMs) {
        mpv.setDiscDataSourceFactory(disc);
        mpv.setMediaItem(item, positionMs);
    }

    static PlaybackPcmCapture.Status output(MpvPlayer mpv) {
        return mpv.getPlaybackPcmCapture().getStatus();
    }

    static AudioPcmSource capture(MpvPlayer mpv) {
        return new BufferedPlaybackPcmCapture(mpv.getPlaybackPcmCapture());
    }

    static boolean start(AudioPcmSource source, Object captureToken) {
        return source.capture(captureToken);
    }

    static TimedPcmBuffer queue(AudioPcmSource.Stream stream) { return stream.queue(); }
    static AudioPcmSource.Stream stream(AudioPcmSource source) { return source.stream(); }
    static Object token(TimedPcmBuffer input) { return input.token; }
    static void drain(AudioPcmSource source, Runnable owner) { source.drain(() -> owner.run()); }

    static void listenToOutput(MpvPlayer mpv, Runnable output) { mpv.setAudioOutputListener(output::run); }
    static Boolean pendingVideoOutput(MpvPlayer mpv, MpvPlayer.VideoOutputOption option) {
        return mpv.getPendingVideoOutput(option);
    }

    static void release(MpvPlayer mpv) {
        mpv.setAudioOutputListener(null);
        mpv.release();
    }
}
