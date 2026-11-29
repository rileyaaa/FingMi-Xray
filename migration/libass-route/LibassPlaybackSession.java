/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.exoplayer.libass;

import androidx.annotation.Nullable;
import androidx.media3.common.MediaItem;
import androidx.media3.common.util.UnstableApi;
import androidx.media3.exoplayer.LibassPlaybackAccess;
import androidx.media3.exoplayer.source.BundledExtractorsAdapter;
import androidx.media3.extractor.ExtractorsFactory;
import androidx.media3.extractor.text.DefaultSubtitleParserFactory;
import androidx.media3.extractor.text.SubtitleParser;
import java.util.Objects;

/** Native playback is bound to the actual selected progressive period, including promoted preload. */
@UnstableApi
public final class LibassPlaybackSession implements AutoCloseable {
  private final LibassConfiguration configuration;
  private final LibassNativeOwner owner;
  private final boolean available;
  private final LibassNativeRender<BundledExtractorsAdapter> primary = new LibassNativeRender<>(), secondary = new LibassNativeRender<>();
  private float primaryPosition, secondaryPosition, fontScale = 1f;
  private boolean closed;

  public LibassPlaybackSession(LibassConfiguration configuration) { this(configuration, LibassLibrary.isAvailable()); }
  LibassPlaybackSession(LibassConfiguration configuration, boolean available) {
    this.configuration = Objects.requireNonNull(configuration);
    this.available = available; owner = new LibassNativeOwner(configuration);
  }
  public synchronized boolean isAvailable() { return available && !closed; }
  public synchronized MediaComponents createMediaComponents(MediaItem item, ExtractorsFactory factory) {
    return createMediaComponents(item, factory, new DefaultSubtitleParserFactory());
  }
  public synchronized MediaComponents createMediaComponents(MediaItem item, ExtractorsFactory factory, SubtitleParser.Factory parserFactory) {
    Objects.requireNonNull(item); Objects.requireNonNull(factory); Objects.requireNonNull(parserFactory);
    if (!isAvailable()) return new MediaComponents(factory, parserFactory);
    SubtitleParser.Factory parser = new LibassSessionParserFactory(item, owner, parserFactory);
    ExtractorsFactory extractor = new LibassExtractorsFactory(factory, owner);
    extractor.setSubtitleParserFactory(parser);
    return new MediaComponents(extractor, parser);
  }

  public synchronized void setBottomPositionFraction(float value) { checkPosition(value); primaryPosition = value; }
  public synchronized void setSecondaryBottomPositionFraction(float value) { checkPosition(value); secondaryPosition = value; }
  private static void checkPosition(float value) {
    if (!Float.isFinite(value) || value < -1f || value > 1f) throw new IllegalArgumentException("Invalid signed subtitle position");
  }
  public synchronized void setFontScale(float value, boolean includeRetainedSources) {
    if (!Float.isFinite(value) || value <= 0) throw new IllegalArgumentException("Invalid font scale");
    // Retained states receive the current scale when they actually become selected.
    fontScale = value;
  }

  synchronized void clearFrames() { primary.clear(); secondary.clear(); }

  /** Called synchronously by the actual player's application-thread view consumer. */
  synchronized RenderFrames render(@Nullable LibassPlaybackAccess.Snapshot snapshot, int width, int height, int storageWidth, int storageHeight) {
    if (!isAvailable() || snapshot == null || width <= 0 || height <= 0 || storageWidth <= 0 || storageHeight <= 0
        || (long) width * height > configuration.maximumRenderPixels) {
      clearFrames(); return new RenderFrames(null, null);
    }
    LibassRouteIndex.Route<BundledExtractorsAdapter> a = LibassTrackRegistry.route(snapshot.primary);
    LibassRouteIndex.Route<BundledExtractorsAdapter> b = LibassTrackRegistry.route(snapshot.secondary);
    if (a != null && a.sameTrack(b)) b = null;
    return new RenderFrames(renderOne(primary, 0, a, snapshot, width, height, storageWidth, storageHeight, primaryPosition, snapshot.primaryOffsetUs),
        renderOne(secondary, 1, b, snapshot, width, height, storageWidth, storageHeight, secondaryPosition, snapshot.secondaryOffsetUs));
  }
  @Nullable private LibassFrame renderOne(LibassNativeRender<BundledExtractorsAdapter> slot, int index,
      @Nullable LibassRouteIndex.Route<BundledExtractorsAdapter> route, LibassPlaybackAccess.Snapshot snapshot,
      int width, int height, int storageWidth, int storageHeight, float bottom, long textOffset) {
    return slot.render(route, snapshot.period, snapshot.positionUs, textOffset, index,
        width, height, storageWidth, storageHeight, fontScale, bottom, adapter -> {
          LibassNativeExtractor source = adapter.getNativeAssExtractor();
          return source != null && source.owner == owner && source.owns(route.embedded, route.rawId)
              ? source.state : null;
        }, owner::retire);
  }
  @Override public synchronized void close() {
    if (closed) return;
    closed = true; clearFrames(); owner.close();
  }
  public static final class RenderFrames {
    @Nullable public final LibassFrame primary, secondary;
    RenderFrames(@Nullable LibassFrame primary, @Nullable LibassFrame secondary) { this.primary = primary; this.secondary = secondary; }
  }
  public static final class MediaComponents {
    public final ExtractorsFactory extractorsFactory;
    public final SubtitleParser.Factory subtitleParserFactory;
    MediaComponents(ExtractorsFactory extractor, SubtitleParser.Factory parser) { extractorsFactory = extractor; subtitleParserFactory = parser; }
  }
}
