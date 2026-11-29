/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.exoplayer.libass;

import android.util.Log;
import androidx.media3.common.Format;
import androidx.media3.common.MediaItem;
import androidx.media3.common.MimeTypes;
import androidx.media3.common.util.Consumer;
import androidx.media3.extractor.text.CuesWithTiming;
import androidx.media3.extractor.text.SubtitleParser;

/** Capture the genuine complete external ASS file; no other parser is changed. */
final class LibassSessionParserFactory implements SubtitleParser.Factory {
  private final MediaItem item;
  private final LibassNativeOwner owner;
  private final SubtitleParser.Factory delegate;
  LibassSessionParserFactory(MediaItem item, LibassNativeOwner owner, SubtitleParser.Factory delegate) {
    this.item = item; this.owner = owner; this.delegate = delegate;
  }
  static boolean isExternal(MediaItem item, Format format) {
    if (format.id == null || format.id.isEmpty() || format.containerMimeType != null || item.localConfiguration == null) return false;
    int matches = 0;
    for (MediaItem.SubtitleConfiguration config : item.localConfiguration.subtitleConfigurations)
      if (format.id.equals(config.id) && MimeTypes.TEXT_SSA.equals(config.mimeType)) matches++;
    return matches == 1;
  }
  @Override public boolean supportsFormat(Format format) { return delegate.supportsFormat(format); }
  @Override public int getCueReplacementBehavior(Format format) { return delegate.getCueReplacementBehavior(format); }
  @Override public SubtitleParser create(Format format) {
    SubtitleParser parser = delegate.create(format);
    if (!MimeTypes.TEXT_SSA.equals(format.sampleMimeType) || !isExternal(item, format)) return parser;
    return new ExternalAssParser(parser, owner, owner.newState(), format.id);
  }
  static final class ExternalAssParser implements SubtitleParser {
    private final SubtitleParser delegate;
    final LibassNativeOwner owner;
    final LibassMediaState state;
    final String id;
    ExternalAssParser(SubtitleParser delegate, LibassNativeOwner owner, LibassMediaState state, String id) {
      this.delegate = delegate; this.owner = owner; this.state = state; this.id = id;
    }
    @Override public void parse(byte[] data, int offset, int length, OutputOptions options, Consumer<CuesWithTiming> output) {
      delegate.parse(data, offset, length, options, output);
      if (length == 0 || !owner.contains(state)) return;
      try { state.addExternalTrack(id, data, offset, length); }
      catch (RuntimeException | LinkageError failure) {
        owner.retire(state);
        Log.w("LibassNativeSource", "External ASS capture failed: " + failure.getClass().getSimpleName());
      }
    }
    @Override public void reset() { delegate.reset(); }
    @Override public int getCueReplacementBehavior() { return delegate.getCueReplacementBehavior(); }
  }
}
