// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.source.iso;

import android.net.Uri;
import androidx.media3.common.C;
import androidx.media3.common.MediaItem;
import androidx.media3.common.util.TimestampAdjuster;
import androidx.media3.common.util.UnstableApi;
import androidx.media3.exoplayer.source.MediaPeriod;
import androidx.media3.exoplayer.source.ProgressiveMediaSource;
import androidx.media3.exoplayer.source.WrappingMediaSource;
import androidx.media3.exoplayer.upstream.Allocator;
import androidx.media3.exoplayer.upstream.DefaultLoadErrorHandlingPolicy;
import androidx.media3.exoplayer.upstream.LoadErrorHandlingPolicy.LoadErrorInfo;
import androidx.media3.extractor.Extractor;
import androidx.media3.extractor.ExtractorsFactory;
import androidx.media3.extractor.text.DefaultSubtitleParserFactory;
import androidx.media3.extractor.ts.DefaultTsPayloadReaderFactory;
import androidx.media3.extractor.ts.TsExtractor;
import java.io.IOException;
import java.io.InterruptedIOException;
import java.util.concurrent.Executor;

/**
 * One real Exo ProgressiveMediaPeriod and one extractor generation of an HDMV VM.
 * The controller must retire the previous source/period before constructing the
 * next one, and start the replacement at normalized position zero. The VM is
 * owned by HdmvNavigationOwner, not by this MediaSource or its loader.
 * This source is explicitly not a generic ISO/DRM route or a full controller.
 */
@UnstableApi
public final class HdmvPeriodMediaSource extends WrappingMediaSource {
  private final HdmvNavigationOwner owner;
  private final HdmvNavigationDataSource transport;
  private final TimestampAdjuster timestamps;
  private MediaPeriod period;
  private boolean issued, released;

  public static HdmvPeriodMediaSource initial(HdmvNavigationOwner owner, MediaItem item,
      Executor eventExecutor, HdmvNavigationOwner.EventListener listener) throws IOException {
    validate(owner, item);
    return create(owner, item, owner.initialTransport(owner.eventSink(eventExecutor, listener)));
  }

  public static HdmvPeriodMediaSource rebuild(HdmvNavigationOwner owner,
      HdmvNavigationOwner.Transition token, MediaItem item,
      Executor eventExecutor, HdmvNavigationOwner.EventListener listener) throws IOException {
    validate(owner, item);
    return create(owner, item, owner.rebuildTransport(token, owner.eventSink(eventExecutor, listener)));
  }

  private static void validate(HdmvNavigationOwner owner, MediaItem item) throws IOException {
    MediaItem.LocalConfiguration c = item.localConfiguration;
    // Do not transform a protected/ad/external subtitle/clipped source into a
    // raw stream. The complete host routing must preserve those other paths.
    if (c == null || !Uri.fromFile(owner.getSource()).equals(c.uri)
        || c.drmConfiguration != null || c.adsConfiguration != null || !c.streamKeys.isEmpty()
        || !c.subtitleConfigurations.isEmpty() || c.customCacheKey != null
        || !MediaItem.ClippingConfiguration.UNSET.equals(item.clippingConfiguration))
      throw new IOException("DISC_PERIOD_LOCAL_UNADORNED_ITEM_REQUIRED");
  }

  private static HdmvPeriodMediaSource create(HdmvNavigationOwner owner, MediaItem item,
      HdmvNavigationDataSource transport) {
    try {
      TimestampAdjuster timestamps = new TimestampAdjuster(0);
      ExtractorsFactory extractors = () -> new Extractor[] {
        new TsExtractor(TsExtractor.MODE_SINGLE_PMT, 0,
            DefaultSubtitleParserFactory.createForExtraction(), timestamps,
            new DefaultTsPayloadReaderFactory(0), TsExtractor.DEFAULT_TIMESTAMP_SEARCH_BYTES)
      };
      ProgressiveMediaSource child = new ProgressiveMediaSource.Factory(() -> transport, extractors)
          .setLoadErrorHandlingPolicy(NoReplayPolicy.create()).createMediaSource(item);
      return new HdmvPeriodMediaSource(child, owner, transport, timestamps);
    } catch (RuntimeException | Error failure) {
      abort(owner, failure);
      throw failure;
    }
  }

  private HdmvPeriodMediaSource(ProgressiveMediaSource child, HdmvNavigationOwner owner,
      HdmvNavigationDataSource transport, TimestampAdjuster timestamps) {
    super(child);
    this.owner = owner;
    this.transport = transport;
    this.timestamps = timestamps;
  }

  public HdmvNavigationDataSource getTransport() { return transport; }

  public HdmvNavigationOwner.Transition requestSeek(long playlistTimeUs) throws IOException {
    return owner.requestSeek(transport, playlistTimeUs);
  }

  /**
   * Caller must bind the actual renderer stream generation to this source and
   * supply the stream-relative metadata timestamp, not currentPosition.
   * No physical-presentation or PlayerView acknowledgement is implied.
   */
  public long sourcePtsForRendererTime(long rendererUs) throws IOException {
    if (!owner.isCurrentTransport(transport)) throw new InterruptedIOException("DISC_SOURCE_RETIRED");
    long offset = timestamps.getTimestampOffsetUs();
    if (offset == C.TIME_UNSET || rendererUs == C.TIME_UNSET)
      throw new IOException("DISC_SOURCE_CLOCK_NOT_ESTABLISHED");
    long pts = HdmvSourceClock.rendererUsToPts90k(rendererUs, offset);
    if (!owner.isCurrentTransport(transport)) throw new InterruptedIOException("DISC_SOURCE_RETIRED");
    return pts;
  }

  @Override public MediaPeriod createPeriod(MediaPeriodId id, Allocator allocator, long startPositionUs) {
    if (issued || released || startPositionUs != 0 || !owner.isCurrentTransport(transport))
      throw new IllegalStateException("DISC_PERIOD_REQUIRES_FRESH_ZERO_POSITION");
    issued = true;
    try {
      period = super.createPeriod(id, allocator, startPositionUs);
      return period;
    } catch (RuntimeException | Error failure) {
      released = true;
      abort(owner, failure);
      throw failure;
    }
  }

  @Override public void releasePeriod(MediaPeriod mediaPeriod) {
    if (released || mediaPeriod != period) throw new IllegalStateException("DISC_PERIOD_OWNER_MISMATCH");
    transport.cancel();
    try {
      super.releasePeriod(mediaPeriod);
    } catch (RuntimeException | Error failure) {
      abort(owner, failure);
      throw failure;
    }
    released = true;
    period = null;
    transport.periodReleased();
  }

  @Override protected void releaseSourceInternal() {
    try { super.releaseSourceInternal(); }
    catch (RuntimeException | Error failure) {
      // In particular, do not acknowledge an unopened period when the
      // child source's release failed and a seek token is pending.
      abort(owner, failure);
      throw failure;
    }
    if (!issued) { released = true; transport.periodReleased(); }
    else if (!released) owner.close();
  }

  private static void abort(HdmvNavigationOwner owner, Throwable failure) {
    try { owner.close(); }
    catch (RuntimeException | Error cleanup) {
      if (cleanup != failure) failure.addSuppressed(cleanup);
    }
  }

  @Override public boolean canUpdateMediaItem(MediaItem item) { return getMediaItem().equals(item); }
  @Override public void updateMediaItem(MediaItem item) {
    if (!canUpdateMediaItem(item)) throw new IllegalArgumentException("DISC_PERIOD_ITEM_IMMUTABLE");
  }

  private static final class NoReplayPolicy extends DefaultLoadErrorHandlingPolicy {
    static NoReplayPolicy create() { return new NoReplayPolicy(); }
    // A retry of ProgressiveMediaPeriod would reopen the same one-shot loader
    // at a TS byte offset. Only the owner may authorize a new generation.
    @Override public long getRetryDelayMsFor(LoadErrorInfo info) { return C.TIME_UNSET; }
  }
}
