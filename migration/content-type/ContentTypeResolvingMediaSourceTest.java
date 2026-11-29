// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.source;

import static org.junit.Assert.*;
import static org.robolectric.Shadows.shadowOf;

import android.net.Uri;
import android.os.Looper;
import androidx.media3.common.C;
import androidx.media3.common.MediaItem;
import androidx.media3.common.MimeTypes;
import androidx.media3.common.Timeline;
import androidx.media3.datasource.ByteArrayDataSource;
import androidx.media3.datasource.DataSource;
import androidx.media3.datasource.DataSpec;
import androidx.media3.datasource.TransferListener;
import androidx.media3.exoplayer.analytics.PlayerId;
import androidx.media3.exoplayer.drm.DrmSessionManagerProvider;
import androidx.media3.exoplayer.upstream.DefaultAllocator;
import androidx.media3.exoplayer.upstream.Allocator;
import androidx.media3.exoplayer.upstream.BandwidthMeter;
import androidx.media3.exoplayer.upstream.LoadErrorHandlingPolicy;
import java.lang.reflect.Proxy;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;
import java.util.function.BooleanSupplier;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;
import org.robolectric.annotation.LooperMode;

/** Actual Loader/CompositeMediaSource with synthetic child timeline and byte-array input. */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 28, manifest = Config.NONE)
@LooperMode(LooperMode.Mode.PAUSED)
public final class ContentTypeResolvingMediaSourceTest {
  private static final Uri URI = Uri.parse("https://example.invalid/opaque?fixture=1");
  private static final byte[] HLS = "#EXTM3U\n#EXT-X-TARGETDURATION:6\n".getBytes(StandardCharsets.UTF_8);
  private static final byte[] DASH = "<MPD/>".getBytes(StandardCharsets.UTF_8);

  private static MediaItem item(Uri uri, String mime) {
    return new MediaItem.Builder().setMediaId("fixture").setUri(uri).setMimeType(mime)
        .setTag(new Object()).setRequestMetadata(new MediaItem.RequestMetadata.Builder().build())
        .setSubtitleConfigurations(Collections.singletonList(new MediaItem.SubtitleConfiguration.Builder(
            Uri.parse("file:///fixture.srt")).setMimeType(MimeTypes.APPLICATION_SUBRIP).setId("external:fixture").build()))
        .build();
  }

  // Synthetic child only records the actual source/period interface. No
  // additional test-utils project or dependency is needed by this fixture.
  private static final class Child extends BaseMediaSource {
    final MediaItem item;
    final Timeline timeline;
    MediaPeriod last;
    MediaPeriodId lastId;
    int releases, sourceReleases;
    Child(MediaItem item) {
      this.item = item;
      timeline = new SinglePeriodTimeline(10000000L, true, false, false, null, item);
    }
    @Override public MediaItem getMediaItem() { return item; }
    @Override protected void prepareSourceInternal(TransferListener listener) { refreshSourceInfo(timeline); }
    @Override public void maybeThrowSourceInfoRefreshError() {}
    @Override public MediaPeriod createPeriod(MediaPeriodId id, Allocator allocator, long startPositionUs) {
      assertEquals(timeline.getUidOfPeriod(0), id.periodUid);
      lastId = id;
      last = (MediaPeriod) Proxy.newProxyInstance(MediaPeriod.class.getClassLoader(),
          new Class<?>[] {MediaPeriod.class}, (proxy, method, args) -> {
            throw new AssertionError("unexpected child period call " + method.getName());
          });
      return last;
    }
    @Override public void releasePeriod(MediaPeriod period) { assertSame(last, period); releases++; }
    @Override protected void releaseSourceInternal() { sourceReleases++; }
  }

  private static final class RecordingFactory implements MediaSource.Factory {
    final List<MediaItem> items = new ArrayList<>();
    final List<Child> children = new ArrayList<>();
    @Override public MediaSource.Factory setDrmSessionManagerProvider(DrmSessionManagerProvider provider) { return this; }
    @Override public MediaSource.Factory setLoadErrorHandlingPolicy(LoadErrorHandlingPolicy policy) { return this; }
    @Override public int[] getSupportedTypes() { return new int[] {C.CONTENT_TYPE_HLS, C.CONTENT_TYPE_DASH, C.CONTENT_TYPE_OTHER}; }
    @Override public MediaSource createMediaSource(MediaItem mediaItem) {
      items.add(mediaItem);
      Child source = new Child(mediaItem);
      children.add(source);
      return source;
    }
  }

  private static final class TrackingSource implements DataSource {
    final ByteArrayDataSource delegate;
    final AtomicInteger reads = new AtomicInteger();
    final CountDownLatch closed = new CountDownLatch(1);
    final Map<String, List<String>> headers;
    volatile DataSpec spec;
    TrackingSource(ByteArrayDataSource source, Map<String, List<String>> headers) {
      this.delegate = source; this.headers = headers;
    }
    @Override public void addTransferListener(TransferListener listener) { delegate.addTransferListener(listener); }
    @Override public long open(DataSpec request) throws IOException { spec = request; return delegate.open(request); }
    @Override public int read(byte[] buffer, int offset, int length) throws IOException {
      int count = delegate.read(buffer, offset, length);
      if (count > 0) reads.addAndGet(count);
      return count;
    }
    @Override public Uri getUri() { return delegate.getUri(); }
    @Override public Map<String, List<String>> getResponseHeaders() { return headers; }
    @Override public void close() { try { delegate.close(); } finally { closed.countDown(); } }
  }

  private static void prepare(MediaSource source, MediaSource.MediaSourceCaller caller) {
    source.prepareSource(caller, PlayerId.UNSET, BandwidthMeter.NO_OP);
  }
  private static void until(BooleanSupplier condition) throws InterruptedException {
    long end = System.nanoTime() + TimeUnit.SECONDS.toNanos(5);
    do {
      shadowOf(Looper.getMainLooper()).idle();
      if (condition.getAsBoolean()) return;
      Thread.sleep(1);
    } while (System.nanoTime() < end);
    throw new AssertionError("source preparation timed out");
  }

  @Test public void knownFormatsAndLocalSourcesDoNotProbe() {
    RecordingFactory delegate = new RecordingFactory();
    ContentTypeResolvingMediaSource.Factory factory = new ContentTypeResolvingMediaSource.Factory(delegate, () -> {
      throw new AssertionError("unexpected probe");
    });
    for (MediaItem input : new MediaItem[] {item(Uri.parse("https://example.invalid/a.m3u8"), null),
        item(Uri.parse("https://example.invalid/a.mp4"), null), item(URI, "video/mp4"),
        item(Uri.parse("file:///opaque"), null), item(Uri.parse("rtsp://example.invalid/opaque"), null),
        item(URI, MimeTypes.APPLICATION_MPD)}) {
      assertSame(input, factory.createMediaSource(input).getMediaItem());
    }
    assertEquals(6, delegate.children.size());
    assertArrayEquals(delegate.getSupportedTypes(), factory.getSupportedTypes());
  }

  @Test public void ambiguousSourceRoutesRealManifestAndPreservesIdentityAndPeriod() throws Exception {
    RecordingFactory delegate = new RecordingFactory();
    TrackingSource input = new TrackingSource(new ByteArrayDataSource(HLS), Collections.emptyMap());
    MediaItem original = item(URI, null);
    MediaSource source = new ContentTypeResolvingMediaSource.Factory(delegate, () -> input).createMediaSource(original);
    AtomicReference<Timeline> timeline = new AtomicReference<>();
    MediaSource.MediaSourceCaller caller = (unused, value) -> timeline.set(value);
    assertSame(original, source.getMediaItem());
    assertNull(source.getInitialTimeline());
    prepare(source, caller);
    try {
      until(() -> timeline.get() != null);
      assertEquals(1, delegate.items.size());
      MediaItem resolved = delegate.items.get(0);
      assertEquals(MimeTypes.APPLICATION_M3U8, resolved.localConfiguration.mimeType);
      assertEquals(URI, resolved.localConfiguration.uri);
      assertSame(original.requestMetadata, resolved.requestMetadata);
      assertSame(original.localConfiguration.tag, resolved.localConfiguration.tag);
      assertEquals(original.localConfiguration.subtitleConfigurations, resolved.localConfiguration.subtitleConfigurations);
      assertSame(original, timeline.get().getWindow(0, new Timeline.Window()).mediaItem);
      assertSame(original, source.getMediaItem());
      assertEquals(URI, input.spec.uri);
      assertEquals(4096L, input.spec.length);
      assertTrue(input.reads.get() > 0 && input.reads.get() <= 4096);
      assertEquals(0, input.closed.getCount());
      Child child = delegate.children.get(0);
      MediaSource.MediaPeriodId id = new MediaSource.MediaPeriodId(timeline.get().getUidOfPeriod(0));
      MediaPeriod period = source.createPeriod(id, new DefaultAllocator(true, 1024), 0);
      try {
        assertSame(child.last, period);
        assertEquals(id, child.lastId);
      } finally { source.releasePeriod(period); }
      assertEquals(1, child.releases);
    } finally { source.releaseSource(caller); }
    assertEquals(1, delegate.children.get(0).sourceReleases);
  }

  @Test public void explicitAliasAndHeaderOnlyRouting() throws Exception {
    RecordingFactory aliasDelegate = new RecordingFactory();
    MediaItem explicit = item(URI, "application/vnd.apple.mpegurl");
    MediaSource alias = new ContentTypeResolvingMediaSource.Factory(aliasDelegate, () -> {
      throw new AssertionError("explicit alias must not probe");
    }).createMediaSource(explicit);
    AtomicReference<Timeline> timeline = new AtomicReference<>();
    MediaSource.MediaSourceCaller caller = (unused, value) -> timeline.set(value);
    prepare(alias, caller);
    try {
      until(() -> timeline.get() != null);
      assertEquals(MimeTypes.APPLICATION_M3U8, aliasDelegate.items.get(0).localConfiguration.mimeType);
      assertSame(explicit, timeline.get().getWindow(0, new Timeline.Window()).mediaItem);
    } finally { alias.releaseSource(caller); }
    RecordingFactory headerDelegate = new RecordingFactory();
    TrackingSource input = new TrackingSource(new ByteArrayDataSource(DASH), Collections.singletonMap(
        "Content-Type", Collections.singletonList("APPLICATION/DASH+XML; charset=utf-8")));
    MediaItem original = item(URI, "application/octet-stream");
    MediaSource source = new ContentTypeResolvingMediaSource.Factory(headerDelegate, () -> input).createMediaSource(original);
    timeline.set(null); prepare(source, caller);
    try {
      until(() -> timeline.get() != null);
      assertEquals(MimeTypes.APPLICATION_MPD, headerDelegate.items.get(0).localConfiguration.mimeType);
      assertEquals(0, input.reads.get());
      assertEquals(0, input.closed.getCount());
      assertSame(original, timeline.get().getWindow(0, new Timeline.Window()).mediaItem);
    } finally { source.releaseSource(caller); }
  }

  @Test public void unknownOrFailedProbeKeepsOriginalSourceAndCloses() throws Exception {
    for (ByteArrayDataSource bytes : new ByteArrayDataSource[] {
        new ByteArrayDataSource(new byte[] {0, 0, 0, 1}),
        new ByteArrayDataSource(uri -> { throw new IOException("fixture range rejection"); })}) {
      RecordingFactory delegate = new RecordingFactory();
      TrackingSource input = new TrackingSource(bytes, Collections.emptyMap());
      MediaItem original = item(URI, null);
      MediaSource source = new ContentTypeResolvingMediaSource.Factory(delegate, () -> input).createMediaSource(original);
      AtomicReference<Timeline> timeline = new AtomicReference<>();
      MediaSource.MediaSourceCaller caller = (unused, value) -> timeline.set(value);
      prepare(source, caller);
      try {
        until(() -> timeline.get() != null);
        assertEquals(1, delegate.items.size());
        assertSame(original, delegate.items.get(0));
        assertEquals(0, input.closed.getCount());
      } finally { source.releaseSource(caller); }
    }
  }

  @Test public void canceledProbeCannotAttachChildAfterReprepare() throws Exception {
    RecordingFactory delegate = new RecordingFactory();
    CountDownLatch entered = new CountDownLatch(1), release = new CountDownLatch(1);
    CountDownLatch interrupted = new CountDownLatch(1);
    TrackingSource old = new TrackingSource(new ByteArrayDataSource(uri -> {
      entered.countDown();
      long end = System.nanoTime() + TimeUnit.SECONDS.toNanos(5);
      for (;;) {
        try {
          if (!release.await(Math.max(1L, end - System.nanoTime()), TimeUnit.NANOSECONDS)) throw new IOException("fixture timeout");
          return HLS;
        } catch (InterruptedException ignored) { interrupted.countDown(); }
      }
    }), Collections.emptyMap());
    TrackingSource fresh = new TrackingSource(new ByteArrayDataSource(DASH), Collections.emptyMap());
    AtomicInteger probes = new AtomicInteger();
    MediaSource source = new ContentTypeResolvingMediaSource.Factory(delegate,
        () -> probes.getAndIncrement() == 0 ? old : fresh).createMediaSource(item(URI, null));
    AtomicReference<Timeline> timeline = new AtomicReference<>();
    MediaSource.MediaSourceCaller caller = (unused, value) -> timeline.set(value);
    boolean prepared = false;
    try {
      prepare(source, caller); prepared = true;
      assertTrue(entered.await(5, TimeUnit.SECONDS));
      source.releaseSource(caller); prepared = false;
      assertTrue(interrupted.await(5, TimeUnit.SECONDS));
      prepare(source, caller); prepared = true;
      until(() -> timeline.get() != null);
      assertEquals(MimeTypes.APPLICATION_MPD, delegate.items.get(0).localConfiguration.mimeType);
      release.countDown();
      assertTrue(old.closed.await(5, TimeUnit.SECONDS));
      shadowOf(Looper.getMainLooper()).idle();
      assertEquals(1, delegate.items.size());
      assertEquals(2, probes.get());
    } finally {
      release.countDown();
      if (prepared) source.releaseSource(caller);
    }
  }
}
