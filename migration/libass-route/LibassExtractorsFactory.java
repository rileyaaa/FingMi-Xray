/* SPDX-License-Identifier: Apache-2.0 */
package androidx.media3.exoplayer.libass;

import android.net.Uri;
import androidx.media3.extractor.Extractor;
import androidx.media3.extractor.ExtractorsFactory;
import androidx.media3.extractor.mkv.MatroskaExtractor;
import androidx.media3.extractor.text.SubtitleParser;
import java.util.List;
import java.util.Map;

/** Preserve configured extractors and bind each actual Matroska instance separately. */
final class LibassExtractorsFactory implements ExtractorsFactory {
  private ExtractorsFactory delegate;
  private final LibassNativeOwner owner;
  LibassExtractorsFactory(ExtractorsFactory delegate, LibassNativeOwner owner) {
    this.delegate = java.util.Objects.requireNonNull(delegate);
    this.owner = java.util.Objects.requireNonNull(owner);
  }
  @Override public ExtractorsFactory setSubtitleParserFactory(SubtitleParser.Factory factory) {
    delegate = delegate.setSubtitleParserFactory(factory); return this;
  }
  @Override @SuppressWarnings("deprecation") public ExtractorsFactory experimentalSetTextTrackTranscodingEnabled(boolean enabled) {
    delegate = delegate.experimentalSetTextTrackTranscodingEnabled(enabled); return this;
  }
  @Override public ExtractorsFactory experimentalSetCodecsToParseWithinGopSampleDependencies(int codecs) {
    delegate = delegate.experimentalSetCodecsToParseWithinGopSampleDependencies(codecs); return this;
  }
  @Override public Extractor[] createExtractors() { return bind(delegate.createExtractors()); }
  @Override public Extractor[] createExtractors(Uri uri, Map<String, List<String>> headers) {
    return bind(delegate.createExtractors(uri, headers));
  }
  private Extractor[] bind(Extractor[] extractors) {
    Extractor[] result = extractors.clone();
    for (int i = 0; i < result.length; i++) {
      if (!(result[i] instanceof MatroskaExtractor)) continue;
      MatroskaExtractor matroska = (MatroskaExtractor) result[i];
      LibassNativeExtractor nativeSource = new LibassNativeExtractor(matroska, owner, owner.newState(), null);
      matroska.setAssListener(new Bridge(nativeSource));
      result[i] = nativeSource;
    }
    return result;
  }
  private static final class Bridge implements MatroskaExtractor.AssListener {
    private final LibassNativeExtractor source;
    Bridge(LibassNativeExtractor source) { this.source = source; }
    @Override public boolean shouldReadAttachment(String name, String mime, int size) {
      return source.isOpen() && source.state.shouldReadAttachment(name, mime, size);
    }
    @Override public void onAttachment(String name, String mime, byte[] data) {
      source.capture(state -> state.addAttachment(name, mime, data));
    }
    @Override public void onAssTrackInitialized(int number, String name, String language, byte[] header) {
      source.capture(state -> state.addTrack(number, header));
    }
    @Override public void onAssSubtitleSample(int number, long timeUs, long durationUs, byte[] data, int offset, int length) {
      source.capture(state -> state.processSample(number, timeUs, durationUs, data, offset, length));
    }
    @Override public void onSeek() { source.capture(LibassMediaState::flushEmbeddedEvents); }
  }
}
