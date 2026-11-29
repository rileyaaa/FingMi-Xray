/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.exoplayer.source;

import androidx.annotation.Nullable;
import androidx.media3.common.Timeline;
import androidx.media3.common.util.UnstableApi;

/** Sets the queued VOD entry point without replacing the child media item or period identity. */
@UnstableApi
public final class DefaultPositionMediaSource extends WrappingMediaSource {
  private final long positionUs;

  public DefaultPositionMediaSource(MediaSource source, long positionMs) {
    super(source);
    positionUs = toNonnegativeUs(positionMs);
  }

  static long toNonnegativeUs(long milliseconds) {
    return Math.min(Math.max(0, milliseconds), Long.MAX_VALUE / 1000) * 1000;
  }

  @Override @Nullable public Timeline getInitialTimeline() {
    Timeline timeline = super.getInitialTimeline();
    return timeline == null ? null : withPosition(timeline);
  }

  @Override protected void onChildSourceInfoRefreshed(Timeline timeline) {
    refreshSourceInfo(withPosition(timeline));
  }

  private Timeline withPosition(Timeline timeline) {
    if (timeline.getWindowCount() != 1) return timeline;
    return new PositionTimeline(timeline, positionUs);
  }

  private static final class PositionTimeline extends ForwardingTimeline {
    private final long positionUs;

    PositionTimeline(Timeline timeline, long positionUs) {
      super(timeline);
      this.positionUs = positionUs;
    }

    @Override public Window getWindow(int index, Window window, long projectionUs) {
      timeline.getWindow(index, window, projectionUs);
      if (!window.isPlaceholder && !window.isDynamic && !window.isLive()
          && window.isSeekable && window.durationUs >= 0) {
        window.defaultPositionUs = Math.min(positionUs, window.durationUs);
      }
      return window;
    }
  }
}
