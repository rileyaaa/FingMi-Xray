// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.libass;

import android.util.Log;
import androidx.annotation.Nullable;
import androidx.media3.common.Format;
import androidx.media3.common.util.UnstableApi;
import androidx.media3.extractor.Extractor;
import androidx.media3.extractor.ExtractorInput;
import androidx.media3.extractor.ExtractorOutput;
import androidx.media3.extractor.PositionHolder;
import androidx.media3.extractor.SniffFailure;
import androidx.media3.extractor.text.SubtitleExtractor;
import androidx.media3.extractor.text.SubtitleParser;
import java.io.IOException;
import java.util.List;
import java.util.function.Consumer;

/** Delegates actual extraction unchanged; one native state per initialized extractor. */
@UnstableApi
public final class LibassNativeExtractor implements Extractor {
  private final Extractor delegate;
  final LibassNativeOwner owner;
  final LibassMediaState state;
  @Nullable private final String externalId;
  private volatile boolean initialized;

  LibassNativeExtractor(Extractor delegate, LibassNativeOwner owner, LibassMediaState state,
      @Nullable String externalId) {
    this.delegate = delegate; this.owner = owner; this.state = state; this.externalId = externalId;
  }

  /** The real DefaultMediaSourceFactory creates the same SubtitleExtractor as before. */
  public static Extractor createSubtitleExtractor(SubtitleParser parser, @Nullable Format format,
      @Nullable String inputMimeType) {
    SubtitleExtractor extractor = new SubtitleExtractor(parser, format, inputMimeType);
    if (!(parser instanceof LibassSessionParserFactory.ExternalAssParser)) return extractor;
    LibassSessionParserFactory.ExternalAssParser ass = (LibassSessionParserFactory.ExternalAssParser) parser;
    return new LibassNativeExtractor(extractor, ass.owner, ass.state, ass.id);
  }

  @Override public boolean sniff(ExtractorInput input) throws IOException { return delegate.sniff(input); }
  @Override public List<SniffFailure> getSniffFailureDetails() { return delegate.getSniffFailureDetails(); }
  @Override public Extractor getUnderlyingImplementation() { return delegate.getUnderlyingImplementation(); }
  @Override public void init(ExtractorOutput output) {
    initialized = owner.open(state);
    try { delegate.init(output); }
    catch (RuntimeException | Error failure) { retire(); throw failure; }
  }
  @Override public int read(ExtractorInput input, PositionHolder seek) throws IOException {
    return delegate.read(input, seek);
  }
  @Override public void seek(long position, long timeUs) { delegate.seek(position, timeUs); }
  @Override public void release() {
    try { retire(); } finally { delegate.release(); }
  }

  void retire() { initialized = false; owner.retire(state); }
  boolean isOpen() { return initialized && state.isOpen(); }
  boolean owns(boolean embedded, String id) {
    return isOpen() && (embedded ? externalId == null : id.equals(externalId));
  }
  void capture(Consumer<LibassMediaState> action) {
    if (!isOpen()) return;
    try { action.accept(state); }
    catch (RuntimeException | LinkageError failure) {
      retire();
      Log.w("LibassNativeSource", "Native ASS capture failed: " + failure.getClass().getSimpleName());
    }
  }
}
