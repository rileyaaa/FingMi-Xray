// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.text;

import androidx.annotation.Nullable;
import androidx.media3.common.Format;
import androidx.media3.common.Timeline;
import androidx.media3.exoplayer.source.MediaSource.MediaPeriodId;
import androidx.media3.extractor.text.CuesWithTiming;
import java.util.function.Consumer;

/** Playback-thread tap: acquire a publication ticket before consuming a decoded cue sample. */
interface EmbeddedSubtitleListener {
  @Nullable Consumer<CuesWithTiming> begin(Timeline timeline, MediaPeriodId period,
      Format format, long streamOffsetUs);
}
