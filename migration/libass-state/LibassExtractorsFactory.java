/*
 * SPDX-License-Identifier: Apache-2.0
 */
package androidx.media3.exoplayer.libass;

import android.net.Uri;
import androidx.media3.extractor.Extractor;
import androidx.media3.extractor.ExtractorsFactory;
import androidx.media3.extractor.mkv.MatroskaExtractor;
import androidx.media3.extractor.text.SubtitleParser;
import java.util.List;
import java.util.Map;

/**
 * Adds the same-author ASS callbacks to existing configured Matroska extractors.
 * Unlike the historical factory, this does not replace instances or reset their
 * flags, subtitle parser, HTTP seeking behavior, or other extractor settings.
 */
final class LibassExtractorsFactory implements ExtractorsFactory {
  private ExtractorsFactory delegate;
  private final LibassMediaState mediaState;

  LibassExtractorsFactory(ExtractorsFactory delegate, LibassMediaState mediaState) {
    this.delegate = java.util.Objects.requireNonNull(delegate);
    this.mediaState = java.util.Objects.requireNonNull(mediaState);
  }

  @Override
  public ExtractorsFactory setSubtitleParserFactory(SubtitleParser.Factory factory) {
    delegate = delegate.setSubtitleParserFactory(factory);
    return this;
  }

  @Override
  @SuppressWarnings("deprecation")
  public ExtractorsFactory experimentalSetTextTrackTranscodingEnabled(boolean enabled) {
    delegate = delegate.experimentalSetTextTrackTranscodingEnabled(enabled);
    return this;
  }

  @Override
  public ExtractorsFactory experimentalSetCodecsToParseWithinGopSampleDependencies(int codecs) {
    delegate = delegate.experimentalSetCodecsToParseWithinGopSampleDependencies(codecs);
    return this;
  }

  @Override
  public Extractor[] createExtractors() {
    return bind(delegate.createExtractors());
  }

  @Override
  public Extractor[] createExtractors(Uri uri, Map<String, List<String>> headers) {
    return bind(delegate.createExtractors(uri, headers));
  }

  private Extractor[] bind(Extractor[] extractors) {
    if (mediaState.isOpen()) {
      for (Extractor extractor : extractors) {
        if (extractor instanceof MatroskaExtractor)
          ((MatroskaExtractor) extractor).setAssListener(new Bridge(mediaState));
      }
    }
    return extractors;
  }

  private static final class Bridge implements MatroskaExtractor.AssListener {
    private final LibassMediaState state;

    Bridge(LibassMediaState state) {
      this.state = state;
    }

    @Override public boolean shouldReadAttachment(String name, String mime, int size) {
      return state.shouldReadAttachment(name, mime, size);
    }

    @Override public void onAttachment(String name, String mime, byte[] data) {
      state.addAttachment(name, mime, data);
    }

    @Override public void onAssTrackInitialized(int number, String name, String language, byte[] header) {
      state.addTrack(number, header);
    }

    @Override public void onAssSubtitleSample(int number, long timeUs, long durationUs,
        byte[] data, int offset, int length) {
      state.processSample(number, timeUs, durationUs, data, offset, length);
    }

    @Override public void onSeek() {
      state.flushEmbeddedEvents();
    }
  }
}
