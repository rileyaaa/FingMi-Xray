// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.source;

import android.net.Uri;
import androidx.annotation.Nullable;
import androidx.media3.common.C;
import androidx.media3.common.FileTypes;
import androidx.media3.common.MediaItem;
import androidx.media3.common.Timeline;
import androidx.media3.common.util.UnstableApi;
import androidx.media3.common.util.Util;
import androidx.media3.datasource.DataSource;
import androidx.media3.datasource.DataSourceInputStream;
import androidx.media3.datasource.DataSpec;
import androidx.media3.datasource.TransferListener;
import androidx.media3.exoplayer.drm.DrmSessionManagerProvider;
import androidx.media3.exoplayer.upstream.Allocator;
import androidx.media3.exoplayer.upstream.CmcdConfiguration;
import androidx.media3.exoplayer.upstream.LoadErrorHandlingPolicy;
import androidx.media3.exoplayer.upstream.Loader;
import androidx.media3.exoplayer.util.ReleasableExecutor;
import androidx.media3.extractor.text.SubtitleParser;
import com.google.common.base.Supplier;
import java.io.IOException;
import java.util.Objects;

/** Resolves ambiguous HTTP media to a real delegate source without changing its public item identity. */
@UnstableApi
public final class ContentTypeResolvingMediaSource extends CompositeMediaSource<Void>
    implements Loader.Callback<ContentTypeResolvingMediaSource.Probe> {
  public static final class Factory implements MediaSource.Factory {
    private final MediaSource.Factory delegate;
    private final DataSource.Factory dataSourceFactory;

    public Factory(MediaSource.Factory delegate, DataSource.Factory dataSourceFactory) {
      this.delegate = Objects.requireNonNull(delegate);
      this.dataSourceFactory = Objects.requireNonNull(dataSourceFactory);
    }

    @Override public Factory setDrmSessionManagerProvider(DrmSessionManagerProvider provider) {
      delegate.setDrmSessionManagerProvider(provider); return this;
    }
    @Override public Factory setLoadErrorHandlingPolicy(LoadErrorHandlingPolicy policy) {
      delegate.setLoadErrorHandlingPolicy(policy); return this;
    }
    @Override public Factory setCmcdConfigurationFactory(CmcdConfiguration.Factory factory) {
      delegate.setCmcdConfigurationFactory(factory); return this;
    }
    @SuppressWarnings("deprecation")
    @Override public Factory experimentalParseSubtitlesDuringExtraction(boolean parse) {
      delegate.experimentalParseSubtitlesDuringExtraction(parse); return this;
    }
    @Override public Factory setSubtitleParserFactory(SubtitleParser.Factory factory) {
      delegate.setSubtitleParserFactory(factory); return this;
    }
    @Override public Factory experimentalSetCodecsToParseWithinGopSampleDependencies(int codecs) {
      delegate.experimentalSetCodecsToParseWithinGopSampleDependencies(codecs); return this;
    }
    @Override public Factory setDownloadExecutor(Supplier<ReleasableExecutor> executor) {
      delegate.setDownloadExecutor(executor); return this;
    }
    @Override public int[] getSupportedTypes() { return delegate.getSupportedTypes(); }

    @Override public MediaSource createMediaSource(MediaItem item) {
      MediaItem.LocalConfiguration config = Objects.requireNonNull(item.localConfiguration);
      // Normalize recognized explicit aliases for the real Media3 factory; do not probe them.
      String explicit = ContentTypeProbe.manifestMime(config.mimeType);
      if (explicit != null && !explicit.equals(config.mimeType)) {
        return new ContentTypeResolvingMediaSource(item, delegate, dataSourceFactory, explicit);
      }
      String scheme = config.uri.getScheme();
      if ((!"http".equalsIgnoreCase(scheme) && !"https".equalsIgnoreCase(scheme))
          || !ContentTypeProbe.ambiguousMime(config.mimeType)
          || Util.inferContentType(config.uri) != C.CONTENT_TYPE_OTHER
          || FileTypes.inferFileTypeFromUri(config.uri) != FileTypes.UNKNOWN) {
        return delegate.createMediaSource(item);
      }
      return new ContentTypeResolvingMediaSource(item, delegate, dataSourceFactory, null);
    }
  }

  private final MediaItem item;
  private final MediaSource.Factory delegate;
  private final DataSource.Factory factory;
  @Nullable private final String explicit;
  @Nullable private Loader loader;
  @Nullable private Probe pending;
  @Nullable private MediaSource child;

  ContentTypeResolvingMediaSource(MediaItem item, MediaSource.Factory delegate,
      DataSource.Factory factory, @Nullable String explicit) {
    this.item = item;
    this.delegate = delegate;
    this.factory = factory;
    this.explicit = explicit;
  }

  @Override public MediaItem getMediaItem() { return item; }
  // Child type and window count are not known yet. Prepare before creating periods.
  @Override public boolean isSingleWindow() { return false; }

  @Override protected void prepareSourceInternal(@Nullable TransferListener listener) {
    super.prepareSourceInternal(listener);
    if (explicit != null) { prepareResolved(explicit); return; }
    loader = new Loader("ContentTypeProbe");
    pending = new Probe(factory, Objects.requireNonNull(item.localConfiguration).uri);
    loader.startLoading(pending, this, 0);
  }

  private void prepareResolved(@Nullable String mime) {
    MediaItem resolved = mime == null ? item : item.buildUpon().setMimeType(mime).build();
    child = delegate.createMediaSource(resolved);
    prepareChildSource(null, child);
  }

  @Override protected void onChildSourceInfoRefreshed(Void id, MediaSource source, Timeline timeline) {
    if (source != child) return;
    // The inferred MIME is an internal routing hint, not a different playback
    // generation. Preserve the original item (request metadata, subtitle owner,
    // auth and URI) in all externally published windows; never change UIDs.
    MediaItem childItem = source.getMediaItem();
    refreshSourceInfo(new ItemIdentityTimeline(timeline, childItem));
  }

  // An explicit constructor keeps the generated class identical when Javac
  // sees ForwardingTimeline as source or as a previously compiled class.
  private final class ItemIdentityTimeline extends ForwardingTimeline {
    private final MediaItem childItem;

    ItemIdentityTimeline(Timeline timeline, MediaItem childItem) {
      super(timeline);
      this.childItem = childItem;
    }

    @Override public Window getWindow(int index, Window window, long projectionUs) {
      Window result = super.getWindow(index, window, projectionUs);
      if (timeline.getWindowCount() == 1 || childItem.equals(result.mediaItem)) result.mediaItem = item;
      return result;
    }
  }

  @Override public void maybeThrowSourceInfoRefreshError() throws IOException {
    if (loader != null) loader.maybeThrowError();
    super.maybeThrowSourceInfoRefreshError();
  }

  @Override public MediaPeriod createPeriod(MediaPeriodId id, Allocator allocator, long startPositionUs) {
    return Objects.requireNonNull(child).createPeriod(id, allocator, startPositionUs);
  }
  @Override public void releasePeriod(MediaPeriod period) {
    Objects.requireNonNull(child).releasePeriod(period);
  }

  @Override protected void releaseSourceInternal() {
    // Invalidate the identity before Loader.release synchronously dispatches cancellation.
    pending = null;
    if (loader != null) { loader.release(); loader = null; }
    child = null;
    super.releaseSourceInternal();
  }

  @Override public void onLoadCompleted(Probe probe, long elapsed, long duration) {
    if (pending != probe || probe.canceled) return;
    pending = null;
    prepareResolved(probe.mime);
    // The callback has finished using the completed Loader; no idle probe
    // worker should survive throughout playback or retained preload.
    if (loader != null) { loader.release(); loader = null; }
  }
  @Override public void onLoadCanceled(Probe probe, long elapsed, long duration, boolean released) {
    if (pending == probe) pending = null;
  }
  @Override public Loader.LoadErrorAction onLoadError(Probe probe, long elapsed, long duration,
      IOException error, int count) {
    if (pending != probe || probe.canceled) return Loader.DONT_RETRY;
    // Unexpected loader/runtime failure is not a successful classification.
    pending = null;
    return Loader.DONT_RETRY_FATAL;
  }

  static final class Probe implements Loader.Loadable {
    private final DataSource.Factory factory;
    private final Uri uri;
    volatile boolean canceled;
    @Nullable String mime;
    Probe(DataSource.Factory factory, Uri uri) { this.factory = factory; this.uri = uri; }
    @Override public void cancelLoad() { canceled = true; }
    @Override public void load() throws IOException {
      if (canceled) return;
      DataSource source = factory.createDataSource();
      DataSpec spec = new DataSpec.Builder().setUri(uri).setLength(ContentTypeProbe.MAX_BYTES).build();
      try (DataSourceInputStream input = new DataSourceInputStream(source, spec)) {
        input.open();
        mime = ContentTypeProbe.read(input, source.getResponseHeaders(), () -> canceled);
      } catch (IOException error) {
        if (canceled) return;
        // Optional probe (e.g. Range rejected). Normal playback through the
        // very same configured factory handles the real source error/policy.
        // Do not retry the probe or switch transports.
        mime = null;
      }
    }
  }
}
