// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.text;

import androidx.media3.common.Format;
import androidx.media3.common.MediaItem;
import androidx.media3.common.MimeTypes;
import androidx.media3.common.util.UnstableApi;
import androidx.media3.extractor.text.DefaultSubtitleParserFactory;
import androidx.media3.extractor.text.SubtitleParser;
import java.util.ArrayList;
import java.util.List;
import java.util.Objects;

/** One source generation. External file reads use only its own configured track identity. */
@UnstableApi
public final class SubtitleTranscript implements SubtitleParser.Factory {
  final MediaItem item;
  private final SubtitleParser.Factory parser = DefaultSubtitleParserFactory.createForExtraction();

  SubtitleTranscript(MediaItem item) { this.item = Objects.requireNonNull(item); }

  static boolean sameMedia(MediaItem a, MediaItem b) {
    return a == b || (a != null && b != null
        && a.requestMetadata != MediaItem.RequestMetadata.EMPTY
        && a.requestMetadata == b.requestMetadata && a.equals(b));
  }

  MediaItem.SubtitleConfiguration external(Format format) {
    if (item.localConfiguration == null || format.containerMimeType != null) return null;
    String mime = MimeTypes.APPLICATION_MEDIA3_CUES.equals(format.sampleMimeType)
        ? format.codecs : format.sampleMimeType;
    if (!MimeTypes.TEXT_SSA.equals(mime) && !MimeTypes.TEXT_VTT.equals(mime)
        && !MimeTypes.APPLICATION_SUBRIP.equals(mime) && !MimeTypes.APPLICATION_TTML.equals(mime)) return null;
    List<MediaItem.SubtitleConfiguration> configs = item.localConfiguration.subtitleConfigurations;
    List<String> ids = new ArrayList<>(configs.size());
    for (MediaItem.SubtitleConfiguration config : configs) ids.add(config.id);
    int index = ExternalSubtitleId.indexOf(format.id, ids);
    if (index < 0) return null;
    MediaItem.SubtitleConfiguration match = configs.get(index);
    return Objects.equals(mime, match.mimeType) ? match : null;
  }

  // The fixed parser API lacks an absolute sample/period timestamp. Do not
  // publish embedded text from it. Keep the genuine rendering parser, including
  // encoded bitmap fallback. The session reads proven external files separately.
  @Override public boolean supportsFormat(Format format) { return parser.supportsFormat(format); }
  @Override public int getCueReplacementBehavior(Format format) { return parser.getCueReplacementBehavior(format); }
  @Override public SubtitleParser create(Format format) { return parser.create(format); }
}
