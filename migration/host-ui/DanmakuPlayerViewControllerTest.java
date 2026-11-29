/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.ui.danmaku;

import static org.junit.Assert.*;

import android.app.Activity;
import android.graphics.Rect;
import android.os.Looper;
import android.view.SurfaceHolder;
import android.view.SurfaceView;
import android.view.View;
import androidx.media3.common.MediaItem;
import androidx.media3.exoplayer.ExoPlayer;
import androidx.media3.ui.PlayerView;
import java.util.Collections;
import java.util.List;
import org.junit.After;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.Shadows;
import org.robolectric.android.controller.ActivityController;
import org.robolectric.annotation.Config;
import org.robolectric.annotation.LooperMode;
import org.robolectric.annotation.Implementation;
import org.robolectric.annotation.Implements;
import org.robolectric.annotation.RealObject;
import org.robolectric.shadows.ShadowSurfaceView;

/** Real fixed PlayerView, owner, render view and playback player; no native decode. */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 28, shadows = {DanmakuPlayerViewControllerTest.LaidOutSurfaceFrameShadow.class})
@LooperMode(LooperMode.Mode.PAUSED)
public final class DanmakuPlayerViewControllerTest {
  /** Only repair the stock 4.16 shadow's null SurfaceHolder frame. The actual
   * PlayerView, SurfaceView, ExoPlayer, callback set and danmaku owner are retained.
   * No fake video Surface, renderer or decoded frame is provided. */
  @Implements(SurfaceView.class)
  public static class LaidOutSurfaceFrameShadow extends ShadowSurfaceView {
    @RealObject private SurfaceView realView;
    private final FakeSurfaceHolder holder = new FakeSurfaceHolder() {
      @Override public Rect getSurfaceFrame() {
        return new Rect(0, 0, realView.getWidth(), realView.getHeight());
      }
    };
    @Implementation @Override protected SurfaceHolder getHolder() { return holder; }
    @Override public FakeSurfaceHolder getFakeSurfaceHolder() { return holder; }
  }

  private ActivityController<Activity> activity;
  private ExoPlayer player;
  private PlayerView view;
  private DanmakuPlayerViewController controller;

  private static MediaItem media() {
    return new MediaItem.Builder().setMediaId("same").setUri("https://example.invalid/same.mkv")
        .setRequestMetadata(new MediaItem.RequestMetadata.Builder().build()).build();
  }

  @Before public void setup() {
    activity = Robolectric.buildActivity(Activity.class).setup();
    player = new ExoPlayer.Builder(activity.get()).build();
    view = new PlayerView(activity.get());
    activity.get().setContentView(view);
    view.measure(View.MeasureSpec.makeMeasureSpec(1280, View.MeasureSpec.EXACTLY),
        View.MeasureSpec.makeMeasureSpec(720, View.MeasureSpec.EXACTLY));
    view.layout(0, 0, 1280, 720);
    player.setMediaItem(media()); // no prepare or network.
    assertTrue("Retain the original SurfaceView path", view.getVideoSurfaceView() instanceof SurfaceView);
    SurfaceView surface = (SurfaceView) view.getVideoSurfaceView();
    Rect frame = surface.getHolder().getSurfaceFrame();
    assertNotNull("Actual framework Rect contract", frame);
    assertEquals(surface.getWidth(), frame.width());
    assertEquals(surface.getHeight(), frame.height());
    assertTrue(frame.width() > 0 && frame.height() > 0);
    view.setPlayer(player);
    controller = new DanmakuPlayerViewController();
    controller.bind(view);
    assertTrue(view.isAttachedToWindow());
    assertNotNull(view.getDanmakuView());
    Shadows.shadowOf(Looper.getMainLooper()).idle();
  }

  @After public void teardown() {
    if (controller != null) controller.close();
    if (view != null) view.setPlayer(null);
    if (player != null) player.release();
    if (activity != null) activity.pause().stop().destroy();
  }

  @Test public void actualOwnerSnapshotAndDetach() {
    DanmakuController owner = view.getDanmakuController();
    owner.setItems(Collections.singletonList(new Danmaku("actual", 123)));
    List<Danmaku> snapshot = owner.getItems();
    assertEquals(1, snapshot.size());
    assertSame(snapshot, controller.getItems());
    controller.bind(view);
    assertSame(snapshot, controller.getItems());
    controller.bind(null);
    assertTrue(controller.getItems().isEmpty());
    assertTrue(owner.getItems().isEmpty());
    assertEquals("actual", snapshot.get(0).text);
  }

  @Test public void sameUriNewGenerationClearsOldTimeline() {
    MediaItem original = player.getCurrentMediaItem();
    MediaItem next = media();
    assertEquals(original, next);
    assertNotSame(original.requestMetadata, next.requestMetadata);
    view.getDanmakuController().setItems(Collections.singletonList(new Danmaku("old", 321)));
    assertEquals(1, controller.getItems().size());
    player.setMediaItem(next);
    controller.setDataSource(null);
    assertTrue(controller.getItems().isEmpty());
    assertTrue(view.getDanmakuController().getItems().isEmpty());
  }

  private void postFromWorker(Danmaku item) throws Exception {
    Thread worker = new Thread(() -> controller.post(item));
    worker.start();
    worker.join(2000);
    assertFalse(worker.isAlive());
  }

  @Test public void liveDispatchAndQueuedOldGeneration() throws Exception {
    DanmakuView render = view.getDanmakuView();
    render.start(0);
    postFromWorker(new Danmaku("now", 0));
    assertEquals(0, render.getActiveItemCount());
    Shadows.shadowOf(Looper.getMainLooper()).idle();
    assertEquals(1, render.getActiveItemCount());
    assertTrue(controller.getItems().isEmpty()); // Immediate live, not timed VOD history.
    render.clear();
    postFromWorker(new Danmaku("late", 0));
    player.setMediaItem(media());
    controller.setDataSource(null);
    render.start(0);
    Shadows.shadowOf(Looper.getMainLooper()).idle();
    assertEquals(0, render.getActiveItemCount());
  }

  @Test public void disabledAndClosedDoNotDispatch() throws Exception {
    DanmakuView render = view.getDanmakuView();
    render.start(0);
    postFromWorker(new Danmaku("disable", 0));
    controller.setEnabled(false);
    assertFalse(render.isDrawEnabled());
    Shadows.shadowOf(Looper.getMainLooper()).idle();
    assertEquals(0, render.getActiveItemCount());
    controller.setEnabled(true);
    render.start(0);
    postFromWorker(new Danmaku("close", 0));
    controller.close();
    Shadows.shadowOf(Looper.getMainLooper()).idle();
    assertEquals(0, render.getActiveItemCount());
    assertTrue(controller.getItems().isEmpty());
  }
}
