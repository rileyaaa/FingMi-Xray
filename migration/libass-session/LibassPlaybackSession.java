/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.exoplayer.libass;

import androidx.annotation.Nullable;
import androidx.media3.common.Format;
import androidx.media3.common.MediaItem;
import androidx.media3.common.MimeTypes;
import androidx.media3.common.TrackSelectionOverride;
import androidx.media3.common.text.SubtitleSelectionState;
import androidx.media3.common.util.UnstableApi;
import androidx.media3.exoplayer.Renderer;
import androidx.media3.extractor.ExtractorsFactory;
import androidx.media3.extractor.text.DefaultSubtitleParserFactory;
import androidx.media3.extractor.text.SubtitleParser;
import java.util.ArrayList;
import java.util.Iterator;
import java.util.Objects;

/**
 * Owns actual libass source states, one for each retained playback/preload generation.
 * Source factories never share a state solely because their URI or MediaItem equals.
 */
@UnstableApi
public final class LibassPlaybackSession implements AutoCloseable {
  private final LibassConfiguration configuration;
  private final boolean available;
  private final ArrayList<OwnedState> states = new ArrayList<>();
  @Nullable private MediaItem current, previous, preload, pending;
  private SubtitleSelectionState selection = SubtitleSelectionState.EMPTY;
  private float primaryPosition, secondaryPosition, fontScale = 1f;
  private long primaryOffsetUs, secondaryOffsetUs, positionUs;
  private boolean closed;

  public LibassPlaybackSession(LibassConfiguration configuration) {
    this(configuration, LibassLibrary.isAvailable());
  }

  // The second constructor permits source-ownership tests without loading JNI;
  // the public production entry above alone determines native availability.
  LibassPlaybackSession(LibassConfiguration configuration, boolean available) {
    this.configuration = Objects.requireNonNull(configuration);
    this.available = available;
  }

  public synchronized boolean isAvailable() { return available && !closed; }

  public synchronized Renderer createClockRenderer() {
    if (!isAvailable()) throw new IllegalStateException("libass unavailable");
    return new LibassClockRenderer(this::onPositionUs);
  }

  private synchronized void onPositionUs(long value) {
    if (!closed) positionUs = Math.max(0, value);
  }

  public synchronized MediaComponents createMediaComponents(MediaItem item, ExtractorsFactory factory) {
    return createMediaComponents(item, factory, new DefaultSubtitleParserFactory());
  }

  /** Wrap a genuine parser factory; preserve its ordinary cue output and fallback. */
  public synchronized MediaComponents createMediaComponents(MediaItem item, ExtractorsFactory factory,
      SubtitleParser.Factory parserFactory) {
    Objects.requireNonNull(item);
    Objects.requireNonNull(factory);
    Objects.requireNonNull(parserFactory);
    if (!isAvailable()) return new MediaComponents(factory, parserFactory, null);
    LibassMediaState state = new LibassMediaState(configuration);
    try {
      applySettings(state);
      if (sameMedia(current, item)) applySelection(state, item);
      SubtitleParser.Factory parser = new LibassSessionParserFactory(item, state, parserFactory);
      ExtractorsFactory extractor = new LibassExtractorsFactory(factory, state);
      extractor.setSubtitleParserFactory(parser);
      OwnedState old = find(item);
      if (old != null) {
        old.state.close();
        states.remove(old);
      }
      states.add(new OwnedState(item, state));
      if (!sameMedia(item, current) && !sameMedia(item, preload)) pending = item;
      prune();
      return new MediaComponents(extractor, parser, state);
    } catch (RuntimeException | Error e) {
      state.close();
      throw e;
    }
  }

  /** Called before the real preloader starts and when its retained item is removed. */
  public synchronized void setPreloadMediaItem(@Nullable MediaItem item) {
    if (closed) return;
    preload = item;
    prune();
  }

  synchronized void activate(@Nullable MediaItem item, SubtitleSelectionState value, long positionUs) {
    if (closed) return;
    if (!sameMedia(current, item)) {
      previous = item == null ? null : current;
      current = item;
      if (sameMedia(pending, item) || item == null) pending = null;
      this.positionUs = Math.max(0, positionUs);
    }
    selection = Objects.requireNonNull(value);
    OwnedState owned = find(current);
    if (owned != null) applySelection(owned.state, owned.item);
    prune();
  }

  private static boolean sameMedia(@Nullable MediaItem a, @Nullable MediaItem b) {
    return a != null && b != null && a.requestMetadata == b.requestMetadata && a.equals(b);
  }

  @Nullable private OwnedState find(@Nullable MediaItem item) {
    for (OwnedState entry : states) if (sameMedia(entry.item, item)) return entry;
    return null;
  }

  private void prune() {
    Iterator<OwnedState> it = states.iterator();
    while (it.hasNext()) {
      OwnedState entry = it.next();
      if (!sameMedia(entry.item, current) && !sameMedia(entry.item, previous)
          && !sameMedia(entry.item, preload) && !sameMedia(entry.item, pending)) {
        entry.state.close();
        it.remove();
      }
    }
  }

  private void applySelection(LibassMediaState state, MediaItem item) {
    String primary = trackKey(item, selection.primarySelection);
    String secondary = trackKey(item, selection.activeSecondarySelection);
    state.setActiveTracks(primary, Objects.equals(primary, secondary) ? null : secondary);
  }

  @Nullable static String trackKey(MediaItem item, @Nullable TrackSelectionOverride override) {
    if (override == null || override.trackIndices.size() != 1) return null;
    Format format = override.mediaTrackGroup.getFormat(override.trackIndices.get(0));
    if (!MimeTypes.TEXT_SSA.equals(format.sampleMimeType)
        && !(MimeTypes.APPLICATION_MEDIA3_CUES.equals(format.sampleMimeType)
            && MimeTypes.TEXT_SSA.equals(format.codecs))) return null;
    if (format.id == null) return null;
    if (LibassSessionParserFactory.isExternal(item, format))
      return LibassMediaState.externalKey(format.id);
    if (!MimeTypes.VIDEO_MATROSKA.equals(format.containerMimeType)
        && !MimeTypes.VIDEO_WEBM.equals(format.containerMimeType)) return null;
    try {
      int number = Integer.parseInt(format.id);
      return number > 0 && Integer.toString(number).equals(format.id)
          ? LibassMediaState.embeddedKey(number) : null;
    } catch (NumberFormatException e) { return null; }
  }

  public synchronized void setBottomPositionFraction(float value) {
    checkPosition(value);
    primaryPosition = value;
    for (OwnedState entry : states) entry.state.setBottomPositionFraction(0, value);
  }

  public synchronized void setSecondaryBottomPositionFraction(float value) {
    checkPosition(value);
    secondaryPosition = value;
    for (OwnedState entry : states) entry.state.setBottomPositionFraction(1, value);
  }

  private static void checkPosition(float value) {
    if (!Float.isFinite(value) || value < -1f || value > 1f)
      throw new IllegalArgumentException("Invalid signed subtitle position");
  }

  public synchronized void setFontScale(float value, boolean includeRetainedSources) {
    if (!Float.isFinite(value) || value <= 0) throw new IllegalArgumentException("Invalid font scale");
    fontScale = value;
    for (OwnedState entry : states)
      if (includeRetainedSources || sameMedia(entry.item, current)) entry.state.setFontScale(value);
  }

  public synchronized void setTextOffsetsUs(long primaryUs, long secondaryUs) {
    primaryOffsetUs = primaryUs;
    secondaryOffsetUs = secondaryUs;
    for (OwnedState entry : states) {
      entry.state.setTextOffsetUs(0, primaryUs);
      entry.state.setTextOffsetUs(1, secondaryUs);
    }
  }

  private void applySettings(LibassMediaState state) {
    state.setBottomPositionFraction(0, primaryPosition);
    state.setBottomPositionFraction(1, secondaryPosition);
    state.setTextOffsetUs(0, primaryOffsetUs);
    state.setTextOffsetUs(1, secondaryOffsetUs);
    state.setFontScale(fontScale);
  }

  // The UI consumer must use the same capped dimensions for drawing and
  // acknowledge frame clearing. Not a claim of a connected PlayerView.
  synchronized void setFrameSize(int width, int height, int storageWidth, int storageHeight) {
    OwnedState owned = find(current);
    if (owned != null) owned.state.setFrameSize(width, height, storageWidth, storageHeight);
  }

  synchronized LibassFrame renderFrame(int slot) {
    if (slot < 0 || slot > 1) throw new IllegalArgumentException("Invalid slot");
    OwnedState owned = find(current);
    return owned == null ? new LibassFrame(1, null) : owned.state.renderFrame(slot, positionUs);
  }

  @Override public synchronized void close() {
    if (closed) return;
    closed = true;
    for (OwnedState entry : states) entry.state.close();
    states.clear();
    current = previous = preload = pending = null;
    selection = SubtitleSelectionState.EMPTY;
  }

  private static final class OwnedState {
    final MediaItem item;
    final LibassMediaState state;
    OwnedState(MediaItem item, LibassMediaState state) { this.item = item; this.state = state; }
  }

  public static final class MediaComponents {
    public final ExtractorsFactory extractorsFactory;
    public final SubtitleParser.Factory subtitleParserFactory;
    @Nullable final LibassMediaState state;
    MediaComponents(ExtractorsFactory extractor, SubtitleParser.Factory parser,
        @Nullable LibassMediaState state) {
      extractorsFactory = extractor;
      subtitleParserFactory = parser;
      this.state = state;
    }
  }
}
