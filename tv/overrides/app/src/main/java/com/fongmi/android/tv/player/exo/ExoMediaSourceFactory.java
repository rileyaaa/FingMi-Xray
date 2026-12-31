package com.fongmi.android.tv.player.exo;

import android.net.Uri;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.media3.common.C;
import androidx.media3.common.MediaItem;
import androidx.media3.common.util.PlaybackRequestHeaders;
import androidx.media3.database.StandaloneDatabaseProvider;
import androidx.media3.datasource.DataSource;
import androidx.media3.datasource.DataSpec;
import androidx.media3.datasource.DefaultDataSource;
import androidx.media3.datasource.HttpDataSource;
import androidx.media3.datasource.ProgressiveIsoCache;
import androidx.media3.datasource.ResolvingDataSource;
import androidx.media3.datasource.cache.Cache;
import androidx.media3.datasource.cache.TvCacheEvictor;
import androidx.media3.datasource.cache.SimpleCache;
import androidx.media3.datasource.okhttp.OkHttpDataSource;
import androidx.media3.exoplayer.drm.DrmSessionManagerProvider;
import androidx.media3.exoplayer.libass.LibassPlaybackSession;
import androidx.media3.exoplayer.source.ConcatenatingMediaSource2;
import androidx.media3.exoplayer.source.ContentTypeResolvingMediaSource;
import androidx.media3.exoplayer.source.DefaultMediaSourceFactory;
import androidx.media3.exoplayer.source.MediaSource;
import androidx.media3.exoplayer.source.preload.MediaSourceFactorySupplier;
import androidx.media3.exoplayer.text.SubtitleTranscriptSession;
import androidx.media3.exoplayer.upstream.DefaultLoadErrorHandlingPolicy;
import androidx.media3.exoplayer.upstream.LoadErrorHandlingPolicy;
import androidx.media3.extractor.DefaultExtractorsFactory;
import androidx.media3.extractor.mkv.MatroskaExtractor;

import com.fongmi.android.tv.App;
import com.fongmi.android.tv.player.extractor.SabrSource;
import com.fongmi.android.tv.player.media.MediaItemFactory;
import com.fongmi.android.tv.player.media.PlaybackCacheKey;
import com.fongmi.android.tv.player.sabr.SabrLoader;
import com.fongmi.android.tv.setting.PreloadSetting;
import com.fongmi.android.tv.utils.UrlUtil;
import com.github.catvod.net.OkHttp;
import com.github.catvod.utils.Auth;
import com.github.catvod.utils.Path;

import java.io.File;
import java.util.Map;
import java.util.function.UnaryOperator;

import okhttp3.Call;

public class ExoMediaSourceFactory implements MediaSource.Factory {

    private static final int CACHE_SPACE_PERCENT = 80;

    static final DefaultLoadErrorHandlingPolicy SABR_LOAD_POLICY = new DefaultLoadErrorHandlingPolicy() {
        @Override
        public long getRetryDelayMsFor(@NonNull LoadErrorInfo info) {
            if (SabrSource.verificationError(info.exception) != null) return C.TIME_UNSET;
            return super.getRetryDelayMsFor(info);
        }
    };

    private static StandaloneDatabaseProvider databaseProvider;
    private static Cache cache;
    private static TvCacheEvictor evictor;
    private static long cacheLimit;

    private final DefaultMediaSourceFactory defaultMediaSourceFactory;
    private final LibassPlaybackSession libassPlaybackSession;
    private final SubtitleTranscriptSession subtitleTranscriptSession;
    @Nullable private final Cache sourceCache;
    @Nullable private final DataSource.Factory upstreamFactory;
    @Nullable private DrmSessionManagerProvider drmProvider;
    private LoadErrorHandlingPolicy loadErrorHandlingPolicy;

    private ExoMediaSourceFactory(LibassPlaybackSession libassPlaybackSession, SubtitleTranscriptSession subtitleTranscriptSession, LoadErrorHandlingPolicy loadErrorHandlingPolicy, @Nullable Cache sourceCache, @Nullable DataSource.Factory upstreamFactory) {
        this.sourceCache = sourceCache;
        this.upstreamFactory = upstreamFactory;
        this.libassPlaybackSession = libassPlaybackSession;
        this.subtitleTranscriptSession = subtitleTranscriptSession;
        this.loadErrorHandlingPolicy = loadErrorHandlingPolicy;
        this.defaultMediaSourceFactory = new DefaultMediaSourceFactory(App.get(), createDefaultExtractorsFactory());
    }

    static MediaSourceFactorySupplier supplier(LibassPlaybackSession libassPlaybackSession, SubtitleTranscriptSession subtitleTranscriptSession, LoadErrorHandlingPolicy loadErrorHandlingPolicy) {
        return new MediaSourceFactorySupplier() {
            @Nullable private Cache cache;
            @Nullable private DataSource.Factory upstream;

            @NonNull
            @Override
            public MediaSourceFactorySupplier setCache(@Nullable Cache cache) {
                this.cache = cache;
                return this;
            }

            @NonNull
            @Override
            public MediaSourceFactorySupplier setDataSourceFactory(@Nullable DataSource.Factory dataSourceFactory) {
                this.upstream = dataSourceFactory;
                return this;
            }

            @Override
            public MediaSource.Factory get() {
                return new ExoMediaSourceFactory(libassPlaybackSession, subtitleTranscriptSession, loadErrorHandlingPolicy, cache, upstream);
            }
        };
    }

    public static DataSource.Factory createUpstreamDataSourceFactory(Map<String, String> headers, Auth.Context auth) {
        DataSource.Factory upstream = createUpstreamDataSourceFactory(headers, OkHttp.player(auth));
        if (auth == null || !auth.isSmb()) return upstream;
        Map<String, String> requestHeaders = headers == null ? Map.of() : headers;
        return new ResolvingDataSource.Factory(upstream, new ResolvingDataSource.Resolver() {
            @Override
            public DataSpec resolveDataSpec(DataSpec dataSpec) {
                String url = dataSpec.uri.toString();
                String resolved = auth.getUrl(url, requestHeaders);
                return url.equals(resolved) ? dataSpec : dataSpec.withUri(Uri.parse(resolved));
            }

            @Override
            public Uri resolveReportedUri(Uri uri) {
                return Auth.stripSmbUserInfo(uri);
            }
        });
    }

    private static DataSource.Factory createUpstreamDataSourceFactory(Map<String, String> headers, Call.Factory calls) {
        HttpDataSource.Factory factory = new OkHttpDataSource.Factory(calls);
        factory.setDefaultRequestProperties(headers == null ? Map.of() : headers);
        return new ResolvingDataSource.Factory(new DefaultDataSource.Factory(App.get(), factory), ExoMediaSourceFactory::resolveProxy);
    }

    private static DataSpec resolveProxy(DataSpec dataSpec) {
        Uri uri = UrlUtil.resolveProxy(dataSpec.uri);
        return uri == dataSpec.uri ? dataSpec : dataSpec.withUri(uri);
    }

    public static DataSource.Factory createDataSourceFactory(Map<String, String> headers) {
        return createDataSourceFactory(headers, null);
    }

    public static DataSource.Factory createDataSourceFactory(Map<String, String> headers, Auth.Context auth) {
        return ProgressiveIsoCache.withReadOnlyCache(createUpstreamDataSourceFactory(headers, auth), getCache(), PlaybackCacheKey.create(headers, auth));
    }

    public static DataSource.Factory createDataSourceFactoryForMediaItem(MediaItem item) {
        var owner = ExoPreloadAdmission.scopedRoute(item);
        if (owner != null) {
            // A direct preload/cache must never supply content for a scoped media identity.
            return createUpstreamDataSourceFactory(PlaybackRequestHeaders.from(item), OkHttp.withPlaybackAuth(owner.calls(), owner.auth()));
        }
        return createDataSourceFactory(PlaybackRequestHeaders.from(item), ExoUtil.extractAuth(item));
    }

    public static DataSource.Factory createDataSourceFactoryForMediaItem(MediaItem item, UnaryOperator<Call> track) {
        var owner = ExoPreloadAdmission.scopedRoute(item);
        if (owner != null) {
            Call.Factory secured = OkHttp.withPlaybackAuth(owner.calls(), owner.auth());
            return createUpstreamDataSourceFactory(PlaybackRequestHeaders.from(item), request -> track.apply(secured.newCall(request)));
        }
        Map<String, String> headers = PlaybackRequestHeaders.from(item);
        Auth.Context auth = ExoUtil.extractAuth(item);
        Call.Factory client = OkHttp.player(auth);
        Call.Factory calls = request -> track.apply(client.newCall(request));
        return ProgressiveIsoCache.withReadOnlyCache(createUpstreamDataSourceFactory(headers, calls), getCache(), PlaybackCacheKey.create(headers, auth));
    }

    public static synchronized Cache getCache() {
        if (cache != null) return cache;
        File dir = Path.exoCache();
        cacheLimit = PreloadSetting.getSizeBytes();
        evictor = new TvCacheEvictor(getMaxCacheSize(dir, cacheLimit));
        return cache = new SimpleCache(dir, evictor, getDatabaseProvider());
    }

    static synchronized void updateCacheLimit() {
        long limit = PreloadSetting.getSizeBytes();
        if (cache == null || limit == cacheLimit) return;
        evictor.setMaxBytes(getMaxCacheSize(Path.exoCache(), limit));
        cacheLimit = limit;
    }

    private static StandaloneDatabaseProvider getDatabaseProvider() {
        if (databaseProvider == null) databaseProvider = new StandaloneDatabaseProvider(App.get());
        return databaseProvider;
    }

    private static long getMaxCacheSize(File dir, long maxCacheBytes) {
        long availableBytes = Math.max(0, Path.available(dir));
        if (availableBytes >= maxCacheBytes * 100 / CACHE_SPACE_PERCENT) return maxCacheBytes;
        long usedBytes = Path.size(dir);
        long storageBudget = (usedBytes + availableBytes) * CACHE_SPACE_PERCENT / 100;
        return Math.min(maxCacheBytes, storageBudget);
    }

    @NonNull
    @Override
    public MediaSource.Factory setDrmSessionManagerProvider(@NonNull DrmSessionManagerProvider drmSessionManagerProvider) {
        this.drmProvider = drmSessionManagerProvider;
        return this;
    }

    @NonNull
    @Override
    public MediaSource.Factory setLoadErrorHandlingPolicy(@NonNull LoadErrorHandlingPolicy loadErrorHandlingPolicy) {
        this.loadErrorHandlingPolicy = loadErrorHandlingPolicy;
        return this;
    }

    @NonNull
    @Override
    public @C.ContentType int[] getSupportedTypes() {
        return defaultMediaSourceFactory.getSupportedTypes();
    }

    @NonNull
    @Override
    public MediaSource createMediaSource(@NonNull MediaItem mediaItem) {
        var route = ExoPreloadAdmission.scopedRoute(mediaItem);
        if (route != null) {
            MediaSource ownedRtsp = com.fingmi593.tv.TvPlaybackProxy.rtsp(mediaItem, route.calls());
            if (ownedRtsp != null) return ownedRtsp;
        }
        DataSource.Factory upstream = createPlaybackDataSource(mediaItem);
        return libassPlaybackSession.createMediaSource(mediaItem, createDefaultExtractorsFactory(), subtitleTranscriptSession, factories ->
                androidx.media3.exoplayer.source.MediaSegmentSources.createFromMediaItem(mediaItem, item -> createConfiguredSource(factories, upstream, item == mediaItem ? item : MediaItemFactory.withCmgConfiguration(item))));
    }

    private DataSource.Factory createPlaybackDataSource(MediaItem mediaItem) {
        Map<String, String> headers = PlaybackRequestHeaders.from(mediaItem);
        Auth.Context auth = ExoUtil.extractAuth(mediaItem);
        var route = ExoPreloadAdmission.scopedRoute(mediaItem);
        Object sourceTag = ExoPreloadAdmission.routeTag(mediaItem);
        if (sourceTag instanceof com.fongmi.android.tv.player.media.PlaybackNetworkScope scope) sourceTag = scope.sourceTag();
        if (route != null) {
            Call.Factory secured = OkHttp.withPlaybackAuth(route.calls(), route.auth());
            DataSource.Factory owned = createUpstreamDataSourceFactory(headers, secured);
            return sourceTag instanceof SabrSource sabr ? new SabrLoader(sabr, secured).wrap(owned) : owned;
        }
        DataSource.Factory plainRtmp = TvPlainRtmpSource.forItem(mediaItem);
        if (plainRtmp != null) return plainRtmp;
        DataSource.Factory upstream = upstreamFactory == null ? createUpstreamDataSourceFactory(headers, auth) : upstreamFactory;
        if (sourceTag instanceof SabrSource sabr) return new SabrLoader(sabr, OkHttp.player(auth)).wrap(upstream);
        return ProgressiveIsoCache.withReadOnlyCache(upstream, sourceCache == null ? getCache() : sourceCache, PlaybackCacheKey.create(headers, auth));
    }

    private MediaSource createConfiguredSource(LibassPlaybackSession.SourceFactory factories, DataSource.Factory upstream, MediaItem mediaItem) {
        Object sourceTag = ExoPreloadAdmission.routeTag(mediaItem);
        if (sourceTag instanceof com.fongmi.android.tv.player.media.PlaybackNetworkScope scope) sourceTag = scope.sourceTag();
        boolean sabr = sourceTag instanceof SabrSource;
        DataSource.Factory dataSourceFactory = upstream; // The owned resolving source retains its probe bytes.
        LoadErrorHandlingPolicy policy = sabr ? SABR_LOAD_POLICY : loadErrorHandlingPolicy;
        var factory = new ContentTypeResolvingMediaSource.Factory(owner -> factories.create(owner),dataSourceFactory)
                .setTvCueBreakCaptions(factories.subtitleParserFactory()).setMediaUriResolver(UrlUtil::resolveProxy);
        if (policy != null) factory.setLoadErrorHandlingPolicy(policy);
        if (drmProvider != null) factory.setDrmSessionManagerProvider(drmProvider);
        return factory.createMediaSource(mediaItem);
    }

    private static DefaultExtractorsFactory createDefaultExtractorsFactory() {
        return new DefaultExtractorsFactory();
    }
}
