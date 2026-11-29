// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.text;

import androidx.media3.common.Format;
import androidx.media3.common.util.UnstableApi;
import androidx.media3.extractor.text.SubtitleParser;
import java.util.Objects;

/** Preserves the same source's ordinary extraction parser when native ASS is absent. */
@UnstableApi
public final class SubtitleTranscriptParserFactory implements SubtitleParser.Factory {
  private final SubtitleTranscript source;
  public SubtitleTranscriptParserFactory(SubtitleTranscript source) { this.source = Objects.requireNonNull(source); }
  @Override public boolean supportsFormat(Format format) { return source.supportsFormat(format); }
  @Override public int getCueReplacementBehavior(Format format) { return source.getCueReplacementBehavior(format); }
  @Override public SubtitleParser create(Format format) { return source.create(format); }
}
