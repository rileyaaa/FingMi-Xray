/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.ui.danmaku;

import static org.junit.Assert.*;

import android.app.Activity;
import android.view.SurfaceView;
import android.view.View;
import androidx.media3.common.MediaItem;
import androidx.media3.exoplayer.ExoPlayer;
import androidx.media3.ui.PlayerView;
import java.util.Arrays;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.android.controller.ActivityController;
import org.robolectric.annotation.Config;
import org.robolectric.annotation.LooperMode;

/** Independent stock-shadow negative control, not a passing product playback test. */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 28)
@LooperMode(LooperMode.Mode.PAUSED)
public final class SurfaceFrameFixtureContractTest {
  @Test public void stockShadowReproducesOriginalBindStack() {
    ActivityController<Activity> activity = Robolectric.buildActivity(Activity.class).setup();
    ExoPlayer player = new ExoPlayer.Builder(activity.get()).build();
    PlayerView view = new PlayerView(activity.get());
    try {
      activity.get().setContentView(view);
      view.measure(View.MeasureSpec.makeMeasureSpec(1280, View.MeasureSpec.EXACTLY),
          View.MeasureSpec.makeMeasureSpec(720, View.MeasureSpec.EXACTLY));
      view.layout(0, 0, 1280, 720);
      assertTrue(view.getVideoSurfaceView() instanceof SurfaceView);
      SurfaceView surface = (SurfaceView) view.getVideoSurfaceView();
      assertNull("Stock Robolectric 4.16 holder does not implement the Android Rect contract",
          surface.getHolder().getSurfaceFrame());
      player.setMediaItem(new MediaItem.Builder().setMediaId("same").setUri("https://example.invalid/same.mkv")
          .setRequestMetadata(new MediaItem.RequestMetadata.Builder().build()).build());
      try {
        view.setPlayer(player);
        fail("Expected original stock-shadow bind failure, not a product expectation");
      } catch (NullPointerException e) {
        e.printStackTrace(System.out);
        assertTrue(Arrays.stream(e.getStackTrace()).anyMatch(frame ->
            frame.getClassName().equals("androidx.media3.exoplayer.ExoPlayerImpl")
                && frame.getMethodName().equals("getCurrentSurfaceBufferSize")));
        assertTrue(Arrays.stream(e.getStackTrace()).anyMatch(frame ->
            frame.getClassName().equals("androidx.media3.ui.PlayerView")
                && frame.getMethodName().equals("setPlayer")));
        System.out.println("PASS_STOCK_ROBOLECTRIC_SURFACE_FRAME_NEGATIVE_CONTROL_NOT_PRODUCT");
      }
    } finally {
      try { view.setPlayer(null); }
      finally {
        try { player.release(); }
        finally { activity.pause().stop().destroy(); }
      }
    }
  }
}
