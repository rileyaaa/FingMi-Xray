// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer;

import androidx.annotation.Nullable;
import androidx.media3.common.Player;
import androidx.media3.common.TrackGroup;
import androidx.media3.common.util.UnstableApi;
import androidx.media3.exoplayer.source.MediaSource.MediaPeriodId;

/** Exact acknowledged playing-period selection and clock, not reading renderer position. */
@UnstableApi
public final class LibassPlaybackAccess {
  private LibassPlaybackAccess() {}
  @Nullable public static Snapshot current(Player player) {
    return player instanceof ExoPlayerImpl ? ((ExoPlayerImpl) player).libassPlaybackSnapshot() : null;
  }
  public static final class Snapshot {
    public final MediaPeriodId period;
    public final long positionUs, primaryOffsetUs, secondaryOffsetUs;
    @Nullable public final TrackGroup primary, secondary;
    Snapshot(MediaPeriodId period, long positionUs, @Nullable TrackGroup primary, @Nullable TrackGroup secondary,
        long primaryOffsetUs, long secondaryOffsetUs) {
      this.period = period; this.positionUs = positionUs; this.primary = primary; this.secondary = secondary;
      this.primaryOffsetUs = primaryOffsetUs; this.secondaryOffsetUs = secondaryOffsetUs;
    }
  }
}
