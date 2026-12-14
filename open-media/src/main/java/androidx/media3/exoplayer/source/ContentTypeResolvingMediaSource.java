package androidx.media3.exoplayer.source;

import android.net.Uri;
import androidx.media3.common.C;
import androidx.media3.common.MediaItem;
import androidx.media3.common.MediaMetadata;
import androidx.media3.common.Timeline;
import androidx.media3.common.util.Util;
import androidx.media3.datasource.DataSource;
import androidx.media3.datasource.DataSpec;
import androidx.media3.datasource.TransferListener;
import androidx.media3.exoplayer.drm.DrmSessionManagerProvider;
import androidx.media3.exoplayer.upstream.Allocator;
import androidx.media3.exoplayer.upstream.LoadErrorHandlingPolicy;
import androidx.media3.exoplayer.upstream.Loader;
import java.io.IOException;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Objects;
import java.util.function.Function;
import java.util.function.BiFunction;
import androidx.media3.extractor.text.SubtitleParser;

/**
 * Resolve untyped network manifests on Media3's loader, not on the TV thread.
 * Every probe, retry, child, segment and sidecar uses the item's existing
 * DataSource owner. The first identical read takes the live response, including
 * the peeked prefix. Do not turn a protected route into a second default client.
 */
public final class ContentTypeResolvingMediaSource extends CompositeMediaSource<Integer>
        implements Loader.Callback<ContentTypeResolvingMediaSource.Probe> {
    public static final class Factory implements MediaSource.Factory {
        private final Function<DataSource.Factory, MediaSource.Factory> creator;
        private final DataSource.Factory inputs;
        private LoadErrorHandlingPolicy errors;
        private DrmSessionManagerProvider drm;
        private SubtitleParser.Factory hlsCaptions;

        public Factory setTvCueBreakCaptions(SubtitleParser.Factory captions) {
            hlsCaptions = Objects.requireNonNull(captions);
            return this;
        }

        public Factory(Function<DataSource.Factory, MediaSource.Factory> creator, DataSource.Factory inputs) {
            this.creator = Objects.requireNonNull(creator);
            this.inputs = Objects.requireNonNull(inputs);
        }

        @Override public Factory setDrmSessionManagerProvider(DrmSessionManagerProvider value) {
            drm = Objects.requireNonNull(value);
            return this;
        }

        @Override public Factory setLoadErrorHandlingPolicy(LoadErrorHandlingPolicy value) {
            errors = Objects.requireNonNull(value);
            return this;
        }

        @Override public int[] getSupportedTypes() { return creator.apply(inputs).getSupportedTypes(); }

        @Override public MediaSource createMediaSource(MediaItem item) {
            var local = Objects.requireNonNull(item.localConfiguration);
            boolean live = Integer.valueOf(MediaMetadata.MEDIA_TYPE_TV_CHANNEL).equals(item.mediaMetadata.mediaType);
            String scheme = local.uri.getScheme();
            boolean network = "http".equalsIgnoreCase(scheme) || "https".equalsIgnoreCase(scheme);
            boolean progressive = Util.inferContentTypeForUriAndMimeType(local.uri, local.mimeType) == C.CONTENT_TYPE_OTHER;
            String path = local.uri.getLastPathSegment();
            boolean probe = network && progressive && (local.mimeType == null || local.mimeType.isEmpty())
                    && !knownFile(path);
            var policy = errors;
            var protection = drm;
            var captions = hlsCaptions;
            BiFunction<MediaItem, DataSource.Factory, MediaSource.Factory> delegate = (target, data) -> {
                MediaSource.Factory result = !live && captions != null && TvCueParser.admit(target)
                        ? TvCueParser.factory(data, captions) : creator.apply(data);
                if (policy != null) result = result.setLoadErrorHandlingPolicy(policy);
                if (protection != null) result = result.setDrmSessionManagerProvider(protection);
                return result;
            };
            if (!probe && !(live && progressive)) return delegate.apply(item, inputs).createMediaSource(item);
            return new ContentTypeResolvingMediaSource(item, inputs, delegate, probe, live);
        }

        private static boolean knownFile(String path) {
            if (path == null) return false;
            return switch (path.substring(path.lastIndexOf('.') + 1).toLowerCase(Locale.ROOT)) {
                case "mp4", "m4v", "mkv", "webm", "flac", "aac", "m4a", "mp3", "mov", "avi", "wav",
                     "flv", "ogg", "opus", "iso", "m2ts" -> path.lastIndexOf('.') >= 0;
                default -> false;
            };
        }
    }

    private final MediaItem item;
    private final DataSource.Factory inputs;
    private final BiFunction<MediaItem, DataSource.Factory, MediaSource.Factory> delegate;
    private final boolean inspect, live;
    private MediaSource child;
    private IOException error;
    private Probe active;
    private Loader loader;

    private ContentTypeResolvingMediaSource(MediaItem item, DataSource.Factory inputs,
            BiFunction<MediaItem, DataSource.Factory, MediaSource.Factory> delegate, boolean inspect, boolean live) {
        this.item = item;
        this.inputs = inputs;
        this.delegate = delegate;
        this.inspect = inspect;
        this.live = live;
    }

    @Override public MediaItem getMediaItem() { return item; }

    @Override protected void prepareSourceInternal(TransferListener listener) {
        super.prepareSourceInternal(listener);
        if (!inspect) {
            attach(item, inputs);
            return;
        }
        loader = new Loader("TvManifest");
        active = new Probe(inputs, Objects.requireNonNull(item.localConfiguration), listener);
        loader.startLoading(active, this, 0);
    }

    private void attach(MediaItem target, DataSource.Factory owner) {
        try {
            child = delegate.apply(target, owner).createMediaSource(target);
            prepareChildSource(0, child);
        } catch (RuntimeException failure) {
            if (active != null) active.cancelLoad();
            error = new IOException("Unable to prepare TV media source", failure);
        }
    }

    @Override public void onLoadCompleted(Probe job, long elapsed, long duration) {
        if (job != active) {
            job.cancelLoad();
            return;
        }
        MediaItem target = job.mime == null ? item : item.buildUpon().setMimeType(job.mime).build();
        attach(target, job);
    }

    @Override public void onLoadCanceled(Probe job, long elapsed, long duration, boolean released) {
        job.cancelLoad();
    }

    @Override public Loader.LoadErrorAction onLoadError(Probe job, long elapsed, long duration, IOException cause, int count) {
        // Let the normal child exercise its own retry policy when sniffing failed.
        job.cancelLoad();
        if (active == job) attach(item, inputs);
        return Loader.DONT_RETRY;
    }

    @Override public void maybeThrowSourceInfoRefreshError() throws IOException {
        if (error != null) throw error;
        if (loader != null) loader.maybeThrowError();
        super.maybeThrowSourceInfoRefreshError();
    }

    @Override protected void onChildSourceInfoRefreshed(Integer id, MediaSource source, Timeline timeline) {
        if (child == source) refreshSourceInfo(new OriginalTimeline(timeline, item, live));
    }

    @Override public MediaPeriod createPeriod(MediaPeriodId id, Allocator allocator, long positionUs) {
        return Objects.requireNonNull(child).createPeriod(id, allocator, positionUs);
    }

    @Override public void releasePeriod(MediaPeriod period) {
        Objects.requireNonNull(child).releasePeriod(period);
    }

    @Override protected void releaseSourceInternal() {
        var job = active;
        active = null;
        if (loader != null) loader.release();
        if (job != null) job.cancelLoad();
        loader = null;
        child = null;
        error = null;
        super.releaseSourceInternal();
    }

    private static final class OriginalTimeline extends ForwardingTimeline {
        private final MediaItem item;
        private final boolean live;

        OriginalTimeline(Timeline timeline, MediaItem item, boolean live) {
            super(timeline);
            this.item = item;
            this.live = live;
        }

        @Override public Window getWindow(int index, Window window, long defaultProjectionUs) {
            window = super.getWindow(index, window, defaultProjectionUs);
            window.mediaItem = item;
            if (live && window.durationUs == C.TIME_UNSET && !window.isLive()) {
                window.liveConfiguration = item.liveConfiguration;
                window.isDynamic = true;
            }
            return window;
        }
    }

    static final class Probe implements Loader.Loadable, DataSource.Factory {
        private final DataSource.Factory inputs;
        private final DataSpec request;
        private final TransferListener listener;
        private final ManifestPrefix prefix = new ManifestPrefix();
        private boolean cancelled;
        private DataSource pending;
        private volatile String mime;
        private long length;

        Probe(DataSource.Factory inputs, MediaItem.LocalConfiguration local, TransferListener listener) {
            this.inputs = inputs;
            this.request = new DataSpec.Builder().setUri(local.uri).setKey(local.customCacheKey).build();
            this.listener = listener;
        }

        @Override public void load() throws IOException {
            DataSource source = inputs.createDataSource();
            try {
                if (listener != null) source.addTransferListener(listener);
                length = source.open(request);
                mime = prefix.readType(source.getResponseHeaders(), source);
                synchronized (this) {
                    if (!cancelled) {
                        pending = source;
                        source = null;
                    }
                }
            } finally {
                discard(source);
            }
        }

        @Override public void cancelLoad() {
            DataSource unused;
            synchronized (this) {
                cancelled = true;
                unused = pending;
                pending = null;
            }
            discard(unused);
        }

        private static void discard(DataSource source) {
            if (source != null) try { source.close(); } catch (IOException ignored) { }
        }

        @Override public DataSource createDataSource() { return new Replay(this); }

        synchronized DataSource take(DataSpec spec) throws IOException {
            if (cancelled) throw new IOException("Released TV source");
            if (pending == null || !spec.uri.equals(request.uri)) return null;
            DataSource opened = pending;
            pending = null;
            if (spec.httpMethod == DataSpec.HTTP_METHOD_GET && spec.httpBody == null && spec.customData == null
                    && spec.httpRequestHeaders.isEmpty() && spec.position == 0 && spec.uriPositionOffset == 0
                    && spec.length == C.LENGTH_UNSET && Objects.equals(spec.key, request.key)
                    && (spec.flags & ~DataSpec.FLAG_ALLOW_GZIP) == 0) return opened;
            discard(opened);
            return null;
        }
    }

    private static final class Replay implements DataSource {
        private final Probe job;
        private final List<TransferListener> listeners = new ArrayList<>();
        private DataSource source;
        private boolean replay;

        Replay(Probe job) { this.job = job; }

        @Override public void addTransferListener(TransferListener listener) {
            if (!listeners.contains(listener)) listeners.add(listener);
            if (source != null && !replay) source.addTransferListener(listener);
        }

        @Override public long open(DataSpec spec) throws IOException {
            if (source != null) throw new IOException("TV source already open");
            source = job.take(spec);
            replay = source != null;
            if (replay) return job.length;
            source = job.inputs.createDataSource();
            for (TransferListener listener : listeners) source.addTransferListener(listener);
            return source.open(spec);
        }

        @Override public int read(byte[] data, int offset, int length) throws IOException {
            if (source == null) throw new IOException("TV source not open");
            return replay ? job.prefix.read(source, data, offset, length) : source.read(data, offset, length);
        }

        @Override public Uri getUri() { return source == null ? null : source.getUri(); }

        @Override public Map<String, List<String>> getResponseHeaders() {
            return source == null ? Map.of() : source.getResponseHeaders();
        }

        @Override public void close() throws IOException {
            var owned = source;
            source = null;
            if (owned != null) owned.close();
        }
    }
}
