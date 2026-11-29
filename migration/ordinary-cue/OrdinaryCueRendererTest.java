package androidx.media3.exoplayer.text;

import static org.junit.Assert.*;

import android.os.Looper;
import androidx.media3.common.C;
import androidx.media3.common.Format;
import androidx.media3.common.MimeTypes;
import androidx.media3.common.text.Cue;
import androidx.media3.common.text.CueGroup;
import androidx.media3.decoder.DecoderInputBuffer;
import androidx.media3.exoplayer.FormatHolder;
import androidx.media3.exoplayer.RendererConfiguration;
import androidx.media3.exoplayer.source.MediaSource.MediaPeriodId;
import androidx.media3.exoplayer.source.SampleStream;
import androidx.media3.extractor.text.CueEncoder;
import com.google.common.collect.ImmutableList;
import java.util.ArrayList;
import java.util.List;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.Shadows;
import org.robolectric.annotation.Config;
import org.robolectric.annotation.LooperMode;

/** Uses the actual TextRenderer/CueEncoder/SecondaryTextOutput, not a replacement decoder.
 * A fixture supplies encoded samples and drives collect/ack explicitly; this is not a full
 * ExoPlayer source queue or device playback test.
 */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 28)
@LooperMode(LooperMode.Mode.PAUSED)
public final class OrdinaryCueRendererTest {
  private static final Format FORMAT = new Format.Builder()
      .setSampleMimeType(MimeTypes.APPLICATION_MEDIA3_CUES)
      .setCueReplacementBehavior(Format.CUE_REPLACEMENT_BEHAVIOR_REPLACE).build();

  private static final class OneSample implements SampleStream {
    private final byte[] payload;
    private boolean formatRead, consumed;
    OneSample(String value) {
      payload = new CueEncoder().encode(ImmutableList.of(new Cue.Builder().setText(value).build()),
          1000000L);
    }
    @Override public boolean isReady() { return !consumed; }
    @Override public void maybeThrowError() {}
    @Override public int skipData(long positionUs) { return 0; }
    @Override public int readData(FormatHolder holder, DecoderInputBuffer buffer, int flags) {
      if (!formatRead || (flags & FLAG_REQUIRE_FORMAT) != 0) {
        holder.format = FORMAT;
        formatRead = true;
        return C.RESULT_FORMAT_READ;
      }
      if (consumed) return C.RESULT_NOTHING_READ;
      buffer.clear();
      buffer.timeUs = 100000L;
      buffer.setFlags(C.BUFFER_FLAG_KEY_FRAME);
      if ((flags & FLAG_OMIT_SAMPLE_DATA) == 0) {
        buffer.ensureSpaceForWrite(payload.length);
        buffer.data.put(payload);
      }
      if ((flags & FLAG_PEEK) == 0) consumed = true;
      return C.RESULT_BUFFER_READ;
    }
  }

  private static final class Rig implements AutoCloseable {
    final SecondaryTextOutput primary = new SecondaryTextOutput();
    final SecondaryTextOutput secondary = new SecondaryTextOutput();
    final TextRenderer p = new TextRenderer(primary, Looper.getMainLooper());
    final TextRenderer s = new TextRenderer(secondary, Looper.getMainLooper());
    final List<String> log = new ArrayList<>();
    final OrdinaryCueDispatch<CueGroup> dispatch = new OrdinaryCueDispatch<>(2,
        OwnedTextOutput.BOUNDARY_CLEAR,
        (a, b) -> ((MediaPeriodId) a).equalsExceptNextAdGroupIndex((MediaPeriodId) b));
    final OrdinaryCueDispatch.Application<CueGroup> app;
    Rig() {
      p.bindOrdinaryCueOutput(dispatch, 0, Looper.getMainLooper());
      s.bindOrdinaryCueOutput(dispatch, 1, Looper.getMainLooper());
      app = dispatch.application();
      primary.addListener(c -> log.add("P:" + describe(c)));
      secondary.addListener(c -> log.add("S:" + describe(c)));
      log.clear();
    }
    void start(MediaPeriodId id, OneSample a, OneSample b) throws Exception {
      p.enable(RendererConfiguration.DEFAULT, new Format[]{FORMAT}, a, 0, false, true, 0, 0, id);
      s.enable(RendererConfiguration.DEFAULT, new Format[]{FORMAT}, b, 0, false, true, 0, 0, id);
      p.start();
      s.start();
    }
    void render(long us) {
      for (int i = 0; i < 3; i++) { p.render(us, 0); s.render(us, 0); }
    }
    OrdinaryCueDispatch.Batch<CueGroup> collect(MediaPeriodId id, OneSample a, OneSample b) {
      return dispatch.collect(id, new Object[]{a,b}, true);
    }
    void apply(OrdinaryCueDispatch.Batch<CueGroup> batch, boolean boundary) {
      long ticket = app.begin(batch, boundary);
      app.finish(batch, boundary, ticket, () -> true);
    }
    @Override public void close() {
      if (p.getState() == 2) p.stop();
      if (s.getState() == 2) s.stop();
      if (p.getState() == 1) p.disable();
      if (s.getState() == 1) s.disable();
      app.close();
    }
  }

  private static String describe(CueGroup group) {
    if (group == OwnedTextOutput.BOUNDARY_CLEAR) return "boundary";
    return group.cues.isEmpty() ? "clear" : String.valueOf(group.cues.get(0).text);
  }

  @Test public void sameUriPeriodReplacementRejectsQueuedRendererOutput() throws Exception {
    try (Rig r = new Rig()) {
      String uid = "same-uri";
      MediaPeriodId old = new MediaPeriodId(uid, 10L);
      MediaPeriodId next = new MediaPeriodId(uid, 11L);
      OneSample p0 = new OneSample("oldP"), s0 = new OneSample("oldS");
      r.start(old, p0, s0);
      r.render(100000L);
      OrdinaryCueDispatch.Batch<CueGroup> queued = r.collect(old, p0, s0);
      Shadows.shadowOf(Looper.getMainLooper()).idle();
      assertTrue("owned renderers must not post bare cues", r.log.isEmpty());
      r.apply(null, true);
      int boundary = r.log.size();
      long rejected = r.app.begin(queued, false);
      r.app.finish(queued, false, rejected, () -> false);
      assertEquals(boundary, r.log.size());

      OneSample p1 = new OneSample("newP"), s1 = new OneSample("newS");
      r.p.replaceStream(new Format[]{FORMAT}, p1, 0, 0, next);
      r.s.replaceStream(new Format[]{FORMAT}, s1, 0, 0, next);
      r.p.resetPosition(0, true);
      r.s.resetPosition(0, true);
      r.render(100000L);
      r.apply(r.collect(next, p1, s1), true);
      assertFalse(r.log.contains("P:oldP"));
      assertFalse(r.log.contains("S:oldS"));
      assertEquals("newP", describe(r.primary.getCurrentCues()));
      assertEquals("newS", describe(r.secondary.getCurrentCues()));
      assertTrue(r.log.indexOf("P:newP") < r.log.indexOf("S:newS"));
      r.render(1200000L);
      r.apply(r.collect(next, p1, s1), false);
      assertEquals("clear", describe(r.primary.getCurrentCues()));
      assertEquals("clear", describe(r.secondary.getCurrentCues()));
      assertTrue(r.log.indexOf("P:newP") < r.log.lastIndexOf("P:clear"));
      assertTrue(r.log.indexOf("S:newS") < r.log.lastIndexOf("S:clear"));
    }
  }

  @Test public void samePeriodTrackChangeRetainsOtherSlot() throws Exception {
    try (Rig r = new Rig()) {
      MediaPeriodId id = new MediaPeriodId("same-uri", 7L);
      OneSample a = new OneSample("primary"), b = new OneSample("secondary");
      r.start(id, a, b);
      r.render(100000L);
      r.apply(r.collect(id, a, b), false);
      assertEquals("primary", describe(r.primary.getCurrentCues()));
      assertEquals("secondary", describe(r.secondary.getCurrentCues()));
      r.log.clear();

      OneSample replacement = new OneSample("replacement");
      r.s.replaceStream(new Format[]{FORMAT}, replacement, 0, 0, id);
      r.s.resetPosition(0, true);
      r.s.render(100000L, 0);
      r.s.render(100000L, 0);
      r.apply(r.collect(id, a, replacement), false);
      assertEquals("primary", describe(r.primary.getCurrentCues()));
      assertEquals("replacement", describe(r.secondary.getCurrentCues()));
      assertFalse(r.log.contains("P:boundary"));
      assertFalse(r.log.contains("S:secondary"));
      assertTrue(r.log.indexOf("S:boundary") < r.log.indexOf("S:replacement"));
    }
  }
}
