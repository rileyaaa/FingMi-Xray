// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer;

import androidx.annotation.Nullable;
import androidx.media3.common.Player;
import androidx.media3.common.util.UnstableApi;
import androidx.media3.exoplayer.source.MediaSource.MediaPeriodId;

/** Application-thread access to the real playing period of the fixed TV ExoPlayer. */
@UnstableApi
public final class TranscriptPlaybackAccess {
  private TranscriptPlaybackAccess() {}
  public static boolean supports(@Nullable Player player) { return player instanceof ExoPlayerImpl; }
  @Nullable public static MediaPeriodId currentPeriod(@Nullable Player player) {
    return player instanceof ExoPlayerImpl
        ? ((ExoPlayerImpl) player).transcriptPlayingPeriodId() : null;
  }
}
