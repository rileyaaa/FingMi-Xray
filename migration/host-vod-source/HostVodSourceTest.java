/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.exoplayer.source;

import static org.junit.Assert.*;
import android.os.Looper;
import androidx.annotation.Nullable;
import androidx.media3.common.C;
import androidx.media3.common.MediaItem;
import androidx.media3.common.Timeline;
import androidx.media3.datasource.TransferListener;
import androidx.media3.exoplayer.analytics.PlayerId;
import androidx.media3.exoplayer.upstream.Allocator;
import androidx.media3.exoplayer.upstream.BandwidthMeter;
import androidx.media3.exoplayer.upstream.DefaultAllocator;
import java.lang.reflect.Proxy;
import java.util.ArrayList;
import java.util.List;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.Shadows;
import org.robolectric.annotation.Config;
import org.robolectric.annotation.LooperMode;

/** Real source/timeline/clipping classes; a bounded child fixture records period API calls, not media decode. */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 28, manifest = Config.NONE)
@LooperMode(LooperMode.Mode.PAUSED)
public final class HostVodSourceTest {
  private static final long SECOND = 1_000_000;
  private static final MediaItem ITEM = new MediaItem.Builder().setUri("https://example.invalid/vod")
      .setRequestMetadata(new MediaItem.RequestMetadata.Builder().build()).build();
  private static final Allocator ALLOCATOR = new DefaultAllocator(true, C.DEFAULT_BUFFER_SEGMENT_SIZE);

  private static Timeline timeline(long duration, long offset, long position, boolean seekable,
      boolean dynamic, boolean live) {
    return new SinglePeriodTimeline(duration == C.TIME_UNSET ? C.TIME_UNSET : duration + offset,
        duration, offset, position, seekable, dynamic, live, null, ITEM);
  }

  private static Timeline vod(long duration) {
    return timeline(duration, SECOND, 0, true, false, false);
  }

  private static Timeline.Window window(Timeline timeline) {
    return timeline.getWindow(0, new Timeline.Window());
  }

  private static void idle() {
    Shadows.shadowOf(Looper.getMainLooper()).idle();
  }

  private static final class Child extends BaseMediaSource {
    Timeline timeline;
    final List<Long> endRequests = new ArrayList<>();
    MediaPeriod last;
    MediaPeriodId lastId;
    long startUs;
    int releases, sourceReleases;

    Child(Timeline timeline) { this.timeline = timeline; }
    @Override public MediaItem getMediaItem() { return ITEM; }
    @Override protected void prepareSourceInternal(@Nullable TransferListener listener) {
      refreshSourceInfo(timeline);
    }
    void update(Timeline value) { timeline = value; refreshSourceInfo(value); }
    @Override public void maybeThrowSourceInfoRefreshError() {}
    @Override public MediaPeriod createPeriod(MediaPeriodId id, Allocator allocator, long position) {
      lastId = id;
      startUs = position;
      last = (MediaPeriod) Proxy.newProxyInstance(MediaPeriod.class.getClassLoader(),
          new Class<?>[]{MediaPeriod.class}, (proxy, method, args) -> {
            if (method.getName().equals("setEndPositionUs")) {
              long end = (Long) args[0];
              endRequests.add(end);
              return end;
            }
            throw new AssertionError("unexpected child period call " + method.getName());
          });
      return last;
    }
    @Override public void releasePeriod(MediaPeriod period) {
      assertSame(last, period);
      releases++;
    }
    @Override protected void releaseSourceInternal() { sourceReleases++; }
  }

  private static final class Prepared implements AutoCloseable {
    final MediaSource source;
    final List<Timeline> timelines = new ArrayList<>();
    final MediaSource.MediaSourceCaller caller = (source, timeline) -> timelines.add(timeline);
    Prepared(MediaSource source) {
      this.source = source;
      source.prepareSource(caller, PlayerId.UNSET, BandwidthMeter.NO_OP);
      idle();
      assertFalse(timelines.isEmpty());
    }
    Timeline current() { return timelines.get(timelines.size() - 1); }
    MediaPeriod create(long position) {
      return source.createPeriod(new MediaSource.MediaPeriodId(current().getUidOfPeriod(0)),
          ALLOCATOR, position);
    }
    @Override public void close() { source.releaseSource(caller); idle(); }
  }

  @Test public void queuedPositionKeepsMediaAndPeriodIdentity() {
    Child child = new Child(vod(10 * SECOND));
    DefaultPositionMediaSource source = new DefaultPositionMediaSource(child, 3000);
    try (Prepared p = new Prepared(source)) {
      assertSame(ITEM, source.getMediaItem());
      assertSame(ITEM, window(p.current()).mediaItem);
      assertEquals(child.timeline.getUidOfPeriod(0), p.current().getUidOfPeriod(0));
      assertEquals(3 * SECOND, window(p.current()).defaultPositionUs);
      assertEquals(10 * SECOND, window(p.current()).durationUs);
      MediaPeriod period = p.create(4 * SECOND); // window start + period offset
      assertSame(child.last, period);
      assertEquals(4 * SECOND, child.startUs);
      assertEquals(p.current().getUidOfPeriod(0), child.lastId.periodUid);
      source.releasePeriod(period);
    }
    assertEquals(1, child.releases);
    assertEquals(1, child.sourceReleases);
  }

  @Test public void queuedPositionReclampsOnRefreshAndPreservesLive() {
    Child child = new Child(vod(10 * SECOND));
    try (Prepared p = new Prepared(new DefaultPositionMediaSource(child, Long.MAX_VALUE))) {
      assertEquals(10 * SECOND, window(p.current()).defaultPositionUs);
      child.update(vod(4 * SECOND));
      assertEquals(4 * SECOND, window(p.current()).defaultPositionUs);
      child.update(timeline(10 * SECOND, 0, 2 * SECOND, true, true, true));
      assertEquals(2 * SECOND, window(p.current()).defaultPositionUs);
      child.update(timeline(10 * SECOND, 0, 2 * SECOND, false, false, false));
      assertEquals(2 * SECOND, window(p.current()).defaultPositionUs);
      child.update(timeline(C.TIME_UNSET, 0, 0, true, false, false));
      assertEquals(0, window(p.current()).defaultPositionUs);
    }
  }

  @Test public void endTrimUpdatesRealClippingPeriodAndOriginalDuration() {
    Child child = new Child(vod(10 * SECOND));
    EndTrimMediaSource source = new EndTrimMediaSource(child, 2000);
    assertEquals(C.TIME_UNSET, source.getOriginalDurationMs());
    assertFalse(source.isEndTrimActive());
    try (Prepared p = new Prepared(source)) {
      assertTrue(source.isEndTrimActive());
      assertEquals(10000, source.getOriginalDurationMs());
      assertEquals(8 * SECOND, window(p.current()).durationUs);
      assertEquals(9 * SECOND, p.current().getPeriod(0, new Timeline.Period()).durationUs);
      MediaPeriod period = p.create(SECOND);
      assertTrue(period instanceof ClippingMediaPeriod);
      assertEquals(9 * SECOND, ((ClippingMediaPeriod) period).endUs);
      assertEquals(Long.valueOf(9 * SECOND), child.endRequests.get(child.endRequests.size() - 1));
      source.setEndTrimDurationMs(3500);
      idle();
      assertEquals(6500000, window(p.current()).durationUs);
      assertEquals(7500000, ((ClippingMediaPeriod) period).endUs);
      assertEquals(Long.valueOf(7500000), child.endRequests.get(child.endRequests.size() - 1));
      source.setEndTrimDurationMs(0);
      idle();
      assertFalse(source.isEndTrimActive());
      assertEquals(10 * SECOND, window(p.current()).durationUs);
      assertEquals(C.TIME_END_OF_SOURCE, ((ClippingMediaPeriod) period).endUs);
      assertEquals(Long.valueOf(C.TIME_END_OF_SOURCE), child.endRequests.get(child.endRequests.size() - 1));
      source.setEndTrimDurationMs(1000);
      idle();
      assertTrue(source.isEndTrimActive());
      assertEquals(9 * SECOND, window(p.current()).durationUs);
      source.releasePeriod(period);
    }
    assertEquals(C.TIME_UNSET, source.getOriginalDurationMs());
    assertFalse(source.isEndTrimActive());
    assertEquals(1, child.releases);
    assertEquals(1, child.sourceReleases);
  }

  @Test public void unknownLiveAndOversizedEndingStayUnmanaged() {
    Child child = new Child(timeline(C.TIME_UNSET, 0, 0, true, false, false));
    EndTrimMediaSource source = new EndTrimMediaSource(child, 2000);
    try (Prepared p = new Prepared(source)) {
      assertFalse(source.isEndTrimActive());
      assertEquals(C.TIME_UNSET, source.getOriginalDurationMs());
      MediaPeriod raw = p.create(0);
      assertSame(child.last, raw);
      child.update(vod(10 * SECOND));
      assertFalse(source.isEndTrimActive()); // cannot replace an existing raw period
      source.releasePeriod(raw);
      assertTrue(source.isEndTrimActive());
      source.setEndTrimDurationMs(10000);
      idle();
      assertFalse(source.isEndTrimActive());
      assertEquals(10 * SECOND, window(p.current()).durationUs);
      source.setEndTrimDurationMs(2000);
      idle();
      child.update(timeline(10 * SECOND, 0, 2 * SECOND, true, true, true));
      assertFalse(source.isEndTrimActive());
      assertEquals(10 * SECOND, window(p.current()).durationUs);
      assertEquals(C.TIME_UNSET, source.getOriginalDurationMs());
    }
  }

  @Test public void concatenatedMultiPeriodKeepsHostFallback() {
    Child first = new Child(timeline(4 * SECOND, 0, 0, true, false, false));
    Child second = new Child(timeline(6 * SECOND, 0, 0, true, false, false));
    MediaSource concatenated = new ConcatenatingMediaSource2.Builder().setMediaItem(ITEM)
        .add(first, 4000).add(second, 6000).build();
    EndTrimMediaSource source = new EndTrimMediaSource(concatenated, 2000);
    try (Prepared p = new Prepared(source)) {
      assertEquals(2, p.current().getPeriodCount());
      assertEquals(10 * SECOND, window(p.current()).durationUs);
      assertEquals(10000, source.getOriginalDurationMs());
      assertFalse(source.isEndTrimActive());
    }
    assertEquals(1, first.sourceReleases);
    assertEquals(1, second.sourceReleases);
  }

  @Test public void nestedPreloadPositionTracksTrimAndReleaseCancelsQueuedUpdate() {
    Child child = new Child(vod(10 * SECOND));
    EndTrimMediaSource trim = new EndTrimMediaSource(child, 2000);
    DefaultPositionMediaSource source = new DefaultPositionMediaSource(trim, 9000);
    Prepared p = new Prepared(source);
    try {
      assertEquals(8 * SECOND, window(p.current()).defaultPositionUs);
      trim.setEndTrimDurationMs(1000);
      idle();
      assertEquals(9 * SECOND, window(p.current()).defaultPositionUs);
      assertEquals(9 * SECOND, window(p.current()).durationUs);
      assertSame(ITEM, window(p.current()).mediaItem);
      trim.setEndTrimDurationMs(3000); // queued, then release before the looper runs
      int count = p.timelines.size();
      source.releaseSource(p.caller);
      idle();
      assertEquals(count, p.timelines.size());
      assertFalse(trim.isEndTrimActive());
      assertEquals(C.TIME_UNSET, trim.getOriginalDurationMs());
    } finally {
      if (child.sourceReleases == 0) p.close();
    }
    try (Prepared again = new Prepared(source)) {
      assertEquals(7 * SECOND, window(again.current()).defaultPositionUs);
      assertTrue(trim.isEndTrimActive());
    }
    assertEquals(2, child.sourceReleases);
  }
}
