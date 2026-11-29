// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.text;

import android.net.Uri;
import androidx.media3.common.C;
import androidx.media3.common.Format;
import androidx.media3.common.MediaItem;
import androidx.media3.common.MimeTypes;
import androidx.media3.common.text.Cue;
import androidx.media3.common.text.SubtitleContent;
import androidx.media3.common.text.SubtitleContentLoader;
import androidx.media3.common.util.Consumer;
import androidx.media3.common.util.UnstableApi;
import androidx.media3.datasource.DataSource;
import androidx.media3.datasource.DataSourceInputStream;
import androidx.media3.datasource.DataSpec;
import androidx.media3.extractor.DefaultExtractorInput;
import androidx.media3.extractor.DiscardingTrackOutput;
import androidx.media3.extractor.Extractor;
import androidx.media3.extractor.ExtractorOutput;
import androidx.media3.extractor.PositionHolder;
import androidx.media3.extractor.SeekMap;
import androidx.media3.extractor.TrackOutput;
import androidx.media3.extractor.text.CuesWithTiming;
import androidx.media3.extractor.text.DefaultSubtitleParserFactory;
import androidx.media3.extractor.text.SubtitleExtractor;
import androidx.media3.extractor.text.SubtitleParser;
import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.util.Locale;
import java.util.Objects;
import java.util.concurrent.CancellationException;

/** Whole-file subtitle transcript reader, using the same charset/parser path as playback. */
@UnstableApi
public final class DefaultSubtitleContentLoader implements SubtitleContentLoader {
  private static final int MAX_BYTES = 4 * 1024 * 1024;
  private static final int MAX_ENTRIES = 20000;
  private static final int MAX_CHARS = 1000000;
  private final DataSource.Factory factory;

  public DefaultSubtitleContentLoader(DataSource.Factory factory) {
    this.factory = Objects.requireNonNull(factory);
  }

  @Override public SubtitleContent load(MediaItem item, Uri uri, Format format) throws IOException {
    SubtitleFileBytes.checkInterrupted();
    Objects.requireNonNull(item);
    Objects.requireNonNull(uri);
    Objects.requireNonNull(format);
    String scheme = uri.getScheme();
    if (!"file".equals(scheme) && !"content".equals(scheme)
        && !"http".equals(scheme) && !"https".equals(scheme)) return SubtitleContent.UNSUPPORTED;
    String mime = resolveMime(item, uri, format);
    if (!isFileMime(mime)) return SubtitleContent.UNSUPPORTED;
    Format fileFormat = new Format.Builder().setSampleMimeType(mime).build();
    SubtitleParser.Factory parsers = new DefaultSubtitleParserFactory();
    if (!parsers.supportsFormat(fileFormat)) return SubtitleContent.UNSUPPORTED;
    byte[] data;
    try (DataSourceInputStream stream = new DataSourceInputStream(factory.createDataSource(),
        new DataSpec.Builder().setUri(uri).build())) {
      data = SubtitleFileBytes.read(stream, MAX_BYTES);
    }
    if (data == null) return SubtitleContent.TRUNCATED;
    SubtitleContent.Builder content = new SubtitleContent.Builder(MAX_ENTRIES, MAX_CHARS);
    if (data.length == 0) return content.build();
    SubtitleExtractor extractor = new SubtitleExtractor(
        new CaptureParser(parsers.create(fileFormat), content), fileFormat);
    try {
      extractor.init(new ExtractorOutput() {
        private final TrackOutput discard = new DiscardingTrackOutput();
        @Override public TrackOutput track(int id, int type) { return discard; }
        @Override public void endTracks() {}
        @Override public void seekMap(SeekMap map) {}
      });
      ByteArrayInputStream bytes = new ByteArrayInputStream(data);
      DefaultExtractorInput input = new DefaultExtractorInput(bytes::read, 0, data.length);
      PositionHolder position = new PositionHolder();
      int result;
      do {
        SubtitleFileBytes.checkInterrupted();
        long before = input.getPosition();
        result = extractor.read(input, position);
        if (result != Extractor.RESULT_END_OF_INPUT
            && (result != Extractor.RESULT_CONTINUE || input.getPosition() <= before)) {
          throw new IOException("Unexpected subtitle extractor result");
        }
      } while (result != Extractor.RESULT_END_OF_INPUT);
      SubtitleFileBytes.checkInterrupted();
      return content.build();
    } catch (IOException | RuntimeException error) {
      SubtitleFileBytes.checkInterrupted();
      if (error instanceof IOException) throw (IOException) error;
      throw new IOException("Subtitle parser failed", error);
    } finally {
      extractor.release();
    }
  }

  private static boolean isFileMime(String mime) {
    return MimeTypes.TEXT_SSA.equals(mime) || MimeTypes.TEXT_VTT.equals(mime)
        || MimeTypes.APPLICATION_SUBRIP.equals(mime) || MimeTypes.APPLICATION_TTML.equals(mime);
  }

  private static String resolveMime(MediaItem item, Uri uri, Format format) {
    String declared = null;
    if (item.localConfiguration != null) {
      for (MediaItem.SubtitleConfiguration sub : item.localConfiguration.subtitleConfigurations) {
        if (!uri.equals(sub.uri) || sub.mimeType == null) continue;
        if (declared != null && !declared.equals(sub.mimeType)) return "";
        declared = sub.mimeType;
      }
    }
    if (declared != null) return declared;
    String type = MimeTypes.APPLICATION_MEDIA3_CUES.equals(format.sampleMimeType)
        ? format.codecs : format.sampleMimeType;
    if (type != null && !type.isEmpty() && !"application/octet-stream".equals(type)) return type;
    String path = uri.getLastPathSegment();
    if (path == null) return "";
    path = path.toLowerCase(Locale.ROOT);
    if (path.endsWith(".srt")) return MimeTypes.APPLICATION_SUBRIP;
    if (path.endsWith(".ass") || path.endsWith(".ssa")) return MimeTypes.TEXT_SSA;
    if (path.endsWith(".vtt")) return MimeTypes.TEXT_VTT;
    if (path.endsWith(".ttml") || path.endsWith(".dfxp")) return MimeTypes.APPLICATION_TTML;
    return "";
  }

  /** Read-only parser sink: consume genuine cues without encoding a second playback stream. */
  private static final class CaptureParser implements SubtitleParser {
    private final SubtitleParser delegate;
    private final SubtitleContent.Builder content;
    CaptureParser(SubtitleParser delegate, SubtitleContent.Builder content) {
      this.delegate = delegate;
      this.content = content;
    }
    @Override public void parse(byte[] data, int offset, int length, OutputOptions options,
        Consumer<CuesWithTiming> unusedOutput) {
      delegate.parse(data, offset, length, options, timing -> {
        if (Thread.currentThread().isInterrupted()) throw new CancellationException();
        for (Cue cue : timing.cues) {
          if (Thread.currentThread().isInterrupted()) throw new CancellationException();
          content.add(timing.startTimeUs, timing.endTimeUs, cue.text, cue.bitmap != null);
        }
      });
    }
    @Override public int getCueReplacementBehavior() { return delegate.getCueReplacementBehavior(); }
    @Override public void reset() { delegate.reset(); }
  }
}
