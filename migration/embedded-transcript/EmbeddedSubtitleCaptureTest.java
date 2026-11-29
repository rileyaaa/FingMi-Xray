// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.text;

import static org.junit.Assert.*;

import androidx.media3.common.C;
import androidx.media3.common.Format;
import androidx.media3.common.MediaItem;
import androidx.media3.common.MimeTypes;
import androidx.media3.common.Timeline;
import androidx.media3.common.TrackGroup;
import androidx.media3.common.Tracks;
import androidx.media3.common.text.Cue;
import androidx.media3.common.text.CueGroup;
import androidx.media3.common.text.SubtitleContent;
import androidx.media3.common.util.Clock;
import androidx.media3.decoder.DecoderInputBuffer;
import androidx.media3.exoplayer.FormatHolder;
import androidx.media3.exoplayer.RendererConfiguration;
import androidx.media3.exoplayer.analytics.PlayerId;
import androidx.media3.exoplayer.source.MediaSource.MediaPeriodId;
import androidx.media3.exoplayer.source.SampleStream;
import androidx.media3.exoplayer.source.SinglePeriodTimeline;
import androidx.media3.extractor.text.CueEncoder;
import java.util.Arrays;
import java.util.Collections;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

@RunWith(RobolectricTestRunner.class)
@Config(sdk = 28, manifest = Config.NONE)
public final class EmbeddedSubtitleCaptureTest {
  private static final long OFFSET = 1000000000000L, START = 1000123L;
  private static final Format SELECTED = new Format.Builder().setId("0:7")
      .setContainerMimeType(MimeTypes.VIDEO_MATROSKA).setSampleMimeType(MimeTypes.APPLICATION_MEDIA3_CUES)
      .setCodecs(MimeTypes.APPLICATION_SUBRIP).setCueReplacementBehavior(Format.CUE_REPLACEMENT_BEHAVIOR_MERGE).build();

  private static final class FixtureStream implements SampleStream {
    final byte[] data = new CueEncoder().encode(Collections.singletonList(new Cue.Builder().setText("actual cue").build()), 600000);
    Runnable beforeConsume = () -> {};
    int consumed;
    @Override public boolean isReady() { return true; }
    @Override public void maybeThrowError() {}
    @Override public int skipData(long positionUs) { return 0; }
    @Override public int readData(FormatHolder holder, DecoderInputBuffer buffer, int flags) {
      if (consumed != 0) return C.RESULT_NOTHING_READ;
      buffer.clear(); buffer.timeUs = START; buffer.setFlags(C.BUFFER_FLAG_KEY_FRAME);
      if ((flags & FLAG_OMIT_SAMPLE_DATA) == 0) {
        buffer.ensureSpaceForWrite(data.length); buffer.data.put(data);
      }
      if ((flags & FLAG_PEEK) == 0) { beforeConsume.run(); consumed++; }
      return C.RESULT_BUFFER_READ;
    }
  }

  private static void actualRead(boolean cancel, boolean wrongSequence) throws Exception {
    MediaItem item = new MediaItem.Builder().setUri("https://example.invalid/a.mkv")
        .setRequestMetadata(new MediaItem.RequestMetadata.Builder().build()).build();
    SinglePeriodTimeline timeline = new SinglePeriodTimeline(4500123, 4000000, 500123, 0,
        true, false, false, null, item);
    MediaPeriodId playing = new MediaPeriodId(timeline.getUidOfPeriod(0), 3);
    MediaPeriodId rendererId = wrongSequence ? new MediaPeriodId(timeline.getUidOfPeriod(0), 4) : playing;
    Object token = new Object();
    EmbeddedTranscriptStore<MediaPeriodId, MediaItem, Format> store = new EmbeddedTranscriptStore<>(8, 128);
    long origin = timeline.getPeriod(0, new Timeline.Period()).positionInWindowUs;
    long duration = timeline.getWindow(0, new Timeline.Window()).durationUs;
    assertEquals(-500123, origin);
    store.attach(token); store.enable(true);
    store.update(playing, item, item.requestMetadata, origin, duration, Collections.singleton(SELECTED));
    FixtureStream stream = new FixtureStream();
    if (cancel) stream.beforeConsume = () -> {
      store.enable(false); store.enable(true);
      store.update(playing, item, item.requestMetadata, origin, duration, Collections.singleton(SELECTED));
    };
    AtomicReference<CueGroup> rendered = new AtomicReference<>();
    TextRenderer renderer = new TextRenderer(rendered::set, null);
    renderer.init(0, PlayerId.UNSET, Clock.DEFAULT);
    renderer.setTimeline(timeline);
    renderer.setEmbeddedSubtitleListener((t, id, f, offset) -> EmbeddedSubtitleCapture.begin(store, token, t, id, f, offset));
    renderer.enable(RendererConfiguration.DEFAULT, new Format[] {SELECTED}, stream, OFFSET,
        false, true, OFFSET, OFFSET, rendererId);
    renderer.start();
    try {
      renderer.render(OFFSET, 0);
      assertEquals(0, stream.consumed);
      assertTrue(store.content(SELECTED, 0).entries.isEmpty());
      renderer.render(OFFSET + START, 0);
      assertEquals(1, stream.consumed);
      assertEquals("actual cue", rendered.get().cues.get(0).text.toString());
      SubtitleContent result = store.content(SELECTED, 250);
      assertEquals(SubtitleContent.State.PARTIAL, result.state);
      if (cancel || wrongSequence) assertTrue(result.entries.isEmpty());
      else {
        assertEquals(1, result.entries.size());
        assertEquals("actual cue", result.entries.get(0).text);
        assertEquals(750000, result.entries.get(0).startTimeUs);
        assertEquals(1350000, result.entries.get(0).endTimeUs);
        assertSame(result, store.content(SELECTED, 250));
        assertSame(SubtitleContent.UNSUPPORTED, store.content(SELECTED.buildUpon().setId("7").build(), 0));
      }
    } finally { renderer.stop(); renderer.disable(); renderer.reset(); }
  }

  @Test public void actualRendererUsesSelectedFormatAndPeriodClock() throws Exception { actualRead(false, false); }
  @Test public void canceledDuringConsumingReadNeverPublishes() throws Exception { actualRead(true, false); }
  @Test public void sameUidDifferentWindowSequenceRejected() throws Exception { actualRead(false, true); }

  private static Tracks.Group group(String id, Format format, boolean selected) {
    return new Tracks.Group(new TrackGroup(id, format), false, new int[] {C.FORMAT_HANDLED}, new boolean[] {selected});
  }
  @Test public void exactSelectedFormatsRejectAmbiguity() {
    Format other = SELECTED.buildUpon().setId("0:9").build();
    Format external = SELECTED.buildUpon().setId("1:7").setContainerMimeType(null).build();
    Format replace = SELECTED.buildUpon().setCueReplacementBehavior(Format.CUE_REPLACEMENT_BEHAVIOR_REPLACE).build();
    assertEquals(Collections.singleton(SELECTED), EmbeddedSubtitleCapture.selectedFormats(new Tracks(Arrays.asList(
        group("a", SELECTED, true), group("b", other, false), group("c", external, true), group("d", replace, true)))));
    assertTrue(EmbeddedSubtitleCapture.selectedFormats(new Tracks(Arrays.asList(
        group("a", SELECTED, true), group("b", SELECTED, false)))).isEmpty());
  }
}
