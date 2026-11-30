/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.exoplayer;

import static org.junit.Assert.*;

import androidx.media3.common.text.SubtitleOffsets;
import androidx.media3.exoplayer.text.SecondaryTextOutput;
import androidx.media3.exoplayer.text.TextRenderer;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.RuntimeEnvironment;
import org.robolectric.annotation.Config;

/** Real Exo message delivery and real logical/physical text renderer boundary; no media decode. */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 28, manifest = Config.NONE)
public final class SubtitleOffsetDispatchTest {
  private static void awaitPlayback(ExoPlayer player) throws Exception {
    CountDownLatch barrier = new CountDownLatch(1);
    player.createMessage((type, payload) -> barrier.countDown()).send();
    assertTrue("actual playback message delivery", barrier.await(5, TimeUnit.SECONDS));
  }

  @Test public void actualExoMessageAndLegacyBroadcast() throws Exception {
    TextRenderer primary = new TextRenderer(new SecondaryTextOutput(), null);
    TextRenderer secondary = new TextRenderer(new SecondaryTextOutput(), null);
    RenderersFactory factory = (handler, video, audio, text, metadata) ->
        new Renderer[] {primary, secondary};
    ExoPlayer player = new ExoPlayer.Builder(RuntimeEnvironment.getApplication(), factory).build();
    try {
      assertEquals(SubtitleOffsets.ZERO, player.getSubtitleOffsets());
      SubtitleOffsets offsets = new SubtitleOffsets(125, -640);
      player.setSubtitleOffsets(offsets);
      awaitPlayback(player);
      assertEquals(offsets, player.getSubtitleOffsets());
      assertEquals(125, player.getTextOffsetMs());
      assertEquals(125000, primary.getTextOffsetUs());
      assertEquals(-640000, secondary.getTextOffsetUs());
      // Same primary value must still reset a previously different secondary value.
      player.setTextOffsetMs(125);
      awaitPlayback(player);
      assertEquals(new SubtitleOffsets(125, 125), player.getSubtitleOffsets());
      assertEquals(125000, secondary.getTextOffsetUs());
      try {
        player.setSubtitleOffsets(new SubtitleOffsets(0, Long.MAX_VALUE));
        fail("accepted overflow");
      } catch (ArithmeticException expected) {
        assertEquals(new SubtitleOffsets(125, 125), player.getSubtitleOffsets());
      }
      awaitPlayback(player);
      assertEquals(125000, primary.getTextOffsetUs());
      assertEquals(125000, secondary.getTextOffsetUs());
      player.setSubtitleOffsets(SubtitleOffsets.ZERO);
      awaitPlayback(player);
      assertEquals(0, primary.getTextOffsetUs());
      assertEquals(0, secondary.getTextOffsetUs());
    } finally {
      player.release();
    }
  }


  @Test @SuppressWarnings("deprecation")
  public void legacyWrapperDelegatesBothOffsets() throws Exception {
    TextRenderer primary = new TextRenderer(new SecondaryTextOutput(), null);
    TextRenderer secondary = new TextRenderer(new SecondaryTextOutput(), null);
    RenderersFactory factory = (handler, video, audio, text, metadata) ->
        new Renderer[] {primary, secondary};
    SimpleExoPlayer player = new SimpleExoPlayer.Builder(
        RuntimeEnvironment.getApplication(), factory).build();
    try {
      assertEquals(SubtitleOffsets.ZERO, player.getSubtitleOffsets());
      SubtitleOffsets offsets = new SubtitleOffsets(-37, 81);
      player.setSubtitleOffsets(offsets);
      awaitPlayback(player);
      assertEquals(offsets, player.getSubtitleOffsets());
      assertEquals(-37000, primary.getTextOffsetUs());
      assertEquals(81000, secondary.getTextOffsetUs());
      player.setTextOffsetMs(-37);
      awaitPlayback(player);
      assertEquals(new SubtitleOffsets(-37, -37), player.getSubtitleOffsets());
      assertEquals(-37000, secondary.getTextOffsetUs());
    } finally {
      player.release();
    }
  }

  @Test public void physicalPrewarmingRendererKeepsLogicalOffset() throws Exception {
    TextRenderer first = new TextRenderer(new SecondaryTextOutput(), null);
    TextRenderer warm = new TextRenderer(new SecondaryTextOutput(), null);
    TextRenderer second = new TextRenderer(new SecondaryTextOutput(), null);
    RendererHolder[] holders = {new RendererHolder(first, warm, 0),
        new RendererHolder(second, null, 1)};
    SubtitleOffsetDispatch.apply(holders, new SubtitleOffsets(-17, 39),
        holder -> holder.getTrackType() == androidx.media3.common.C.TRACK_TYPE_TEXT,
        RendererHolder::setTextOffsetMs);
    assertEquals(-17000, first.getTextOffsetUs());
    assertEquals(-17000, warm.getTextOffsetUs());
    assertEquals(39000, second.getTextOffsetUs());
  }
}
