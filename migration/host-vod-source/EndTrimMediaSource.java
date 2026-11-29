/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.exoplayer.source;

import android.os.Handler;
import android.os.Looper;
import androidx.annotation.Nullable;
import androidx.media3.common.C;
import androidx.media3.common.Timeline;
import androidx.media3.common.util.UnstableApi;
import androidx.media3.exoplayer.upstream.Allocator;
import java.util.IdentityHashMap;
import java.util.Map;
import java.util.Objects;

/**
 * Dynamic VOD tail clipping using the real Media3 ClippingMediaPeriod.
 * Only advertise managed ending for a finite, seekable, non-live, non-ad
 * single period. TV already performs its manual ending skip when unmanaged.
 * No fake duration or forced clipping of unknown/multi-period/ISO media.
 */
@UnstableApi
public final class EndTrimMediaSource extends WrappingMediaSource {
  private final IdentityHashMap<MediaPeriod, OwnedPeriod> periods = new IdentityHashMap<>();
  private volatile long trimUs;
  @Nullable private volatile Handler playbackHandler;
  @Nullable private Timeline childTimeline;
  @Nullable private Object clipUid;
  private long clipEndUs = C.TIME_END_OF_SOURCE;
  private volatile Snapshot snapshot = new Snapshot(C.TIME_UNSET, false);

  public EndTrimMediaSource(MediaSource source, long endingMs) {
    super(source);
    trimUs = DefaultPositionMediaSource.toNonnegativeUs(endingMs);
  }

  public long getOriginalDurationMs() {
    return snapshot.durationMs;
  }

  public boolean isEndTrimActive() {
    return snapshot.active;
  }

  /** TV calls from the application thread; all source/period mutation stays on playback looper. */
  public synchronized void setEndTrimDurationMs(long endingMs) {
    long value = DefaultPositionMediaSource.toNonnegativeUs(endingMs);
    if (trimUs == value) return;
    trimUs = value;
    Handler handler = playbackHandler;
    if (handler != null) {
      handler.post(() -> {
        if (playbackHandler == handler && childTimeline != null) publish();
      });
    }
  }

  @Override protected void prepareSourceInternal() {
    synchronized (this) {
      playbackHandler = new Handler(Objects.requireNonNull(Looper.myLooper()));
    }
    super.prepareSourceInternal();
  }

  @Override @Nullable public Timeline getInitialTimeline() {
    Timeline timeline = super.getInitialTimeline();
    if (timeline == null) return null;
    Trim trim = inspect(timeline, trimUs);
    return trim.active ? new TailTimeline(timeline, trim.durationUs, trim.endUs) : timeline;
  }

  @Override protected void onChildSourceInfoRefreshed(Timeline timeline) {
    childTimeline = timeline;
    publish();
  }

  private void publish() {
    Timeline timeline = Objects.requireNonNull(childTimeline);
    Trim trim = inspect(timeline, trimUs);
    // A previously passed-through period cannot suddenly be replaced by a
    // clipping period. Keep the real TV manual skip until that period exits.
    boolean active = trim.active;
    for (OwnedPeriod owned : periods.values()) {
      if (Objects.equals(owned.uid, trim.uid) && !owned.clipping) active = false;
    }
    clipUid = active ? trim.uid : null;
    clipEndUs = active ? trim.endUs : C.TIME_END_OF_SOURCE;
    for (Map.Entry<MediaPeriod, OwnedPeriod> entry : periods.entrySet()) {
      if (entry.getValue().clipping) {
        long end = active && Objects.equals(entry.getValue().uid, clipUid)
            ? clipEndUs : C.TIME_END_OF_SOURCE;
        ((ClippingMediaPeriod) entry.getKey()).updateClipping(0, end);
      }
    }
    snapshot = new Snapshot(trim.originalMs, active);
    refreshSourceInfo(active ? new TailTimeline(timeline, trim.durationUs, trim.endUs) : timeline);
  }

  @Override public MediaPeriod createPeriod(MediaPeriodId id, Allocator allocator, long positionUs) {
    MediaPeriod child = mediaSource.createPeriod(id, allocator, positionUs);
    boolean wrap = false;
    if (childTimeline != null && !id.isAd()) {
      Trim trim = inspect(childTimeline, trimUs);
      wrap = trim.eligible && Objects.equals(trim.uid, id.periodUid);
    }
    MediaPeriod result = wrap
        ? new ClippingMediaPeriod(child, false, 0,
            Objects.equals(clipUid, id.periodUid) ? clipEndUs : C.TIME_END_OF_SOURCE, true)
        : child;
    periods.put(result, new OwnedPeriod(child, id.periodUid, wrap));
    return result;
  }

  @Override public void releasePeriod(MediaPeriod period) {
    OwnedPeriod owned = Objects.requireNonNull(periods.remove(period), "Foreign media period");
    mediaSource.releasePeriod(owned.child);
    if (!owned.clipping && childTimeline != null && inspect(childTimeline, trimUs).active) publish();
  }

  @Override protected void releaseSourceInternal() {
    synchronized (this) {
      Handler handler = playbackHandler;
      playbackHandler = null;
      if (handler != null) handler.removeCallbacksAndMessages(null);
    }
    childTimeline = null;
    clipUid = null;
    clipEndUs = C.TIME_END_OF_SOURCE;
    snapshot = new Snapshot(C.TIME_UNSET, false);
    periods.clear();
    super.releaseSourceInternal();
  }

  private static Trim inspect(Timeline timeline, long trimUs) {
    if (timeline.getWindowCount() != 1) return Trim.NONE;
    Timeline.Window window = timeline.getWindow(0, new Timeline.Window());
    long originalMs = !window.isPlaceholder && window.durationUs >= 0
        && !window.isLive() && !window.isDynamic ? window.durationUs / 1000 : C.TIME_UNSET;
    if (originalMs == C.TIME_UNSET || !window.isSeekable || timeline.getPeriodCount() != 1)
      return new Trim(originalMs, false, false, null, 0, C.TIME_END_OF_SOURCE);
    Timeline.Period period = timeline.getPeriod(0, new Timeline.Period(), true);
    long offset = window.positionInFirstPeriodUs;
    if (period.isPlaceholder || period.getAdGroupCount() != 0 || offset < 0
        || window.durationUs > Long.MAX_VALUE - offset
        || period.getPositionInWindowUs() != -offset
        || (period.durationUs != C.TIME_UNSET && period.durationUs < offset + window.durationUs))
      return new Trim(originalMs, false, false, null, 0, C.TIME_END_OF_SOURCE);
    boolean active = trimUs > 0 && trimUs < window.durationUs;
    long durationUs = active ? window.durationUs - trimUs : window.durationUs;
    return new Trim(originalMs, true, active, timeline.getUidOfPeriod(0), durationUs,
        active ? offset + durationUs : C.TIME_END_OF_SOURCE);
  }

  private static final class TailTimeline extends ForwardingTimeline {
    private final long durationUs, periodEndUs;
    TailTimeline(Timeline timeline, long durationUs, long periodEndUs) {
      super(timeline);
      this.durationUs = durationUs;
      this.periodEndUs = periodEndUs;
    }
    @Override public Window getWindow(int index, Window window, long projectionUs) {
      timeline.getWindow(index, window, projectionUs);
      window.durationUs = durationUs;
      if (window.defaultPositionUs != C.TIME_UNSET)
        window.defaultPositionUs = Math.min(window.defaultPositionUs, durationUs);
      return window;
    }
    @Override public Period getPeriod(int index, Period period, boolean setIds) {
      timeline.getPeriod(index, period, setIds);
      period.durationUs = periodEndUs;
      return period;
    }
  }

  private static final class OwnedPeriod {
    final MediaPeriod child;
    final Object uid;
    final boolean clipping;
    OwnedPeriod(MediaPeriod child, Object uid, boolean clipping) {
      this.child = child;
      this.uid = uid;
      this.clipping = clipping;
    }
  }

  private static final class Snapshot {
    final long durationMs;
    final boolean active;
    Snapshot(long durationMs, boolean active) {
      this.durationMs = durationMs;
      this.active = active;
    }
  }

  private static final class Trim {
    static final Trim NONE = new Trim(C.TIME_UNSET, false, false, null, 0, C.TIME_END_OF_SOURCE);
    final long originalMs, durationUs, endUs;
    final boolean eligible, active;
    @Nullable final Object uid;
    Trim(long originalMs, boolean eligible, boolean active, @Nullable Object uid,
        long durationUs, long endUs) {
      this.originalMs = originalMs;
      this.eligible = eligible;
      this.active = active;
      this.uid = uid;
      this.durationUs = durationUs;
      this.endUs = endUs;
    }
  }
}
