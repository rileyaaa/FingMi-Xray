/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.exoplayer.libass;

import android.util.Log;
import androidx.media3.common.Format;
import androidx.media3.common.MediaItem;
import androidx.media3.common.MimeTypes;
import androidx.media3.common.util.Consumer;
import androidx.media3.extractor.text.CuesWithTiming;
import androidx.media3.extractor.text.SubtitleParser;

/** Capture complete external ASS input in the same source state as Matroska callbacks. */
final class LibassSessionParserFactory implements SubtitleParser.Factory {
  private final MediaItem item;
  private final LibassMediaState state;
  private final SubtitleParser.Factory delegate;

  LibassSessionParserFactory(MediaItem item, LibassMediaState state, SubtitleParser.Factory delegate) {
    this.item = item;
    this.state = state;
    this.delegate = delegate;
  }

  static boolean isExternal(MediaItem item, Format format) {
    if (format.id == null || item.localConfiguration == null) return false;
    for (MediaItem.SubtitleConfiguration config : item.localConfiguration.subtitleConfigurations)
      if (format.id.equals(config.id)) return true;
    return false;
  }

  @Override public boolean supportsFormat(Format format) { return delegate.supportsFormat(format); }

  @Override public int getCueReplacementBehavior(Format format) {
    return delegate.getCueReplacementBehavior(format);
  }

  @Override public SubtitleParser create(Format format) {
    SubtitleParser parser = delegate.create(format);
    // Never replace the existing parser's normal output. Only the actual
    // external SubtitleExtractor passes a complete external file here.
    if (!MimeTypes.TEXT_SSA.equals(format.sampleMimeType) || !isExternal(item, format)) return parser;
    return new ExternalAssParser(parser, state, format.id);
  }

  private static final class ExternalAssParser implements SubtitleParser {
    private final SubtitleParser delegate;
    private final LibassMediaState state;
    private final String id;

    ExternalAssParser(SubtitleParser delegate, LibassMediaState state, String id) {
      this.delegate = delegate;
      this.state = state;
      this.id = id;
    }

    @Override public void parse(byte[] data, int offset, int length, OutputOptions options,
        Consumer<CuesWithTiming> output) {
      delegate.parse(data, offset, length, options, output);
      if (!state.isOpen() || length == 0) return;
      try {
        state.addExternalTrack(id, data, offset, length);
      } catch (RuntimeException e) {
        // Retain already-produced ordinary cues. Do not log source text/URI.
        Log.w("LibassSession", "External ASS capture failed: " + e.getClass().getSimpleName());
      }
    }

    @Override public void reset() { delegate.reset(); }

    @Override public int getCueReplacementBehavior() { return delegate.getCueReplacementBehavior(); }
  }
}
