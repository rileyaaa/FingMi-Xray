// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.libass;

import androidx.annotation.Nullable;
import androidx.media3.common.Format;
import androidx.media3.common.MimeTypes;
import androidx.media3.common.TrackGroup;
import androidx.media3.common.util.UnstableApi;
import androidx.media3.exoplayer.source.BundledExtractorsAdapter;
import androidx.media3.exoplayer.source.ProgressiveMediaExtractor;
import androidx.media3.exoplayer.source.TrackGroupArray;

/** Called by the actual progressive period and MergingMediaPeriod while constructing TrackGroups. */
@UnstableApi
public final class LibassTrackRegistry {
  private static final LibassRouteIndex<TrackGroup, BundledExtractorsAdapter> INDEX = new LibassRouteIndex<>();
  private LibassTrackRegistry() {}

  @Nullable public static Period register(TrackGroupArray groups, ProgressiveMediaExtractor extractor) {
    if (!(extractor instanceof BundledExtractorsAdapter)) return null;
    Period result = null;
    for (int i = 0; i < groups.length; i++) {
      TrackGroup group = groups.get(i);
      if (group.length != 1) continue;
      Format format = group.getFormat(0);
      if (!isAss(format) || format.id == null || format.id.isEmpty()) continue;
      boolean embedded = MimeTypes.VIDEO_MATROSKA.equals(format.containerMimeType)
          || MimeTypes.VIDEO_WEBM.equals(format.containerMimeType);
      if (embedded ? !LibassRouteIndex.trackNumber(format.id) : format.containerMimeType != null) continue;
      if (result == null) result = new Period((BundledExtractorsAdapter) extractor);
      INDEX.register(group, result.lease, format.id, embedded);
    }
    return result;
  }
  public static void alias(TrackGroup merged, TrackGroup original, long childOffsetUs) {
    INDEX.alias(merged, original, childOffsetUs);
  }
  static boolean isAss(Format format) {
    return MimeTypes.TEXT_SSA.equals(format.sampleMimeType)
        || (MimeTypes.APPLICATION_MEDIA3_CUES.equals(format.sampleMimeType) && MimeTypes.TEXT_SSA.equals(format.codecs));
  }
  @Nullable static LibassRouteIndex.Route<BundledExtractorsAdapter> route(@Nullable TrackGroup group) {
    return group == null ? null : INDEX.lookup(group);
  }
  public static final class Period implements AutoCloseable {
    private final LibassRouteIndex.Period<BundledExtractorsAdapter> lease;
    Period(BundledExtractorsAdapter extractor) { lease = new LibassRouteIndex.Period<>(extractor); }
    @Override public void close() { INDEX.retire(lease); }
  }
}
