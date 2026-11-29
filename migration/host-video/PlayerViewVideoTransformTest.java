/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.ui.danmaku;

import static org.junit.Assert.*;

import android.app.Activity;
import android.graphics.RectF;
import android.view.SurfaceView;
import android.view.TextureView;
import android.view.View;
import android.view.ViewGroup;
import androidx.media3.common.VideoTransform;
import androidx.media3.exoplayer.ExoPlayer;
import androidx.media3.ui.AspectRatioFrameLayout;
import androidx.media3.ui.PlayerView;
import org.junit.After;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.android.controller.ActivityController;
import org.robolectric.annotation.Config;
import org.robolectric.annotation.LooperMode;

/** Actual fixed PlayerView, SurfaceView, TextureView and layout; no decoded pixels or device claim. */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 28, shadows = {DanmakuPlayerViewControllerTest.LaidOutSurfaceFrameShadow.class})
@LooperMode(LooperMode.Mode.PAUSED)
public final class PlayerViewVideoTransformTest {
  private ActivityController<Activity> activity;
  private PlayerView view;
  private ExoPlayer player;
  private static final float EPS = 0.01f;

  @Before public void setup() {
    activity = Robolectric.buildActivity(Activity.class).setup();
    view = new PlayerView(activity.get());
    activity.get().setContentView(view);
    layout(1280, 720);
    player = new ExoPlayer.Builder(activity.get()).build();
    view.setPlayer(player);
    assertTrue(view.getVideoSurfaceView() instanceof SurfaceView);
  }

  private void layout(int width, int height) {
    view.measure(View.MeasureSpec.makeMeasureSpec(width, View.MeasureSpec.EXACTLY),
        View.MeasureSpec.makeMeasureSpec(height, View.MeasureSpec.EXACTLY));
    view.layout(0, 0, width, height);
  }

  @After public void teardown() {
    if (view != null) view.setPlayer(null);
    if (player != null) player.release();
    if (activity != null) activity.pause().stop().destroy();
  }

  @Test public void videoOnlyScalePanAndUntransformedBounds() {
    RectF before = view.getVideoBounds();
    assertTrue(before.width() > 0 && before.height() > 0);
    View surface = view.getVideoSurfaceView();
    ViewGroup frame = (ViewGroup) surface.getParent();
    boolean originalRootClip = view.getClipChildren();
    boolean originalFrameClip = frame.getClipChildren();
    VideoTransform transform = new VideoTransform(1.5f, 2f, .1f, -.2f);
    view.setVideoTransform(transform);
    assertFalse(view.getClipChildren());
    assertFalse(frame.getClipChildren());
    assertEquals(transform, view.getVideoTransform());
    assertEquals(before, view.getVideoBounds());
    assertEquals(1.5f, surface.getScaleX(), EPS);
    assertEquals(2f, surface.getScaleY(), EPS);
    assertEquals(.1f * surface.getWidth() * 1.5f, surface.getTranslationX(), EPS);
    assertEquals(-.2f * surface.getHeight() * 2f, surface.getTranslationY(), EPS);
    assertEquals(surface.getWidth() / 2f, surface.getPivotX(), EPS);
    assertEquals(surface.getHeight() / 2f, surface.getPivotY(), EPS);
    for (View overlay : new View[]{view.getSubtitleView(), view.getDanmakuView(), view.getOverlayFrameLayout()}) {
      assertNotNull(overlay);
      assertEquals(1f, overlay.getScaleX(), EPS);
      assertEquals(1f, overlay.getScaleY(), EPS);
      assertEquals(0f, overlay.getTranslationX(), EPS);
      assertEquals(0f, overlay.getTranslationY(), EPS);
    }
    view.setVideoTransform(VideoTransform.DEFAULT);
    assertEquals(originalRootClip, view.getClipChildren());
    assertEquals(originalFrameClip, frame.getClipChildren());
  }

  @Test public void aspectOverrideFitFillAndResetKeepTransform() {
    VideoTransform transform = new VideoTransform(1.3f, .9f, .1f, .2f);
    view.setVideoTransform(transform);
    view.setResizeMode(AspectRatioFrameLayout.RESIZE_MODE_FIT);
    view.setVideoAspectRatioOverride(4f / 3);
    layout(1280, 720);
    RectF fit = view.getVideoBounds();
    assertEquals(4f / 3, fit.width() / fit.height(), EPS);
    assertEquals(transform, view.getVideoTransform());
    view.setResizeMode(AspectRatioFrameLayout.RESIZE_MODE_FILL);
    layout(1280, 720);
    RectF fill = view.getVideoBounds();
    assertEquals(1280f, fill.width(), EPS);
    assertEquals(720f, fill.height(), EPS);
    assertEquals(4f / 3, view.getVideoAspectRatioOverride(), EPS);
    view.setResizeMode(AspectRatioFrameLayout.RESIZE_MODE_FIT);
    view.setVideoAspectRatioOverride(0f);
    layout(1280, 720);
    assertEquals(0f, view.getVideoAspectRatioOverride(), EPS);
    assertEquals(transform, view.getVideoTransform());
    assertEquals(1280f, view.getVideoBounds().width(), EPS);
  }

  @Test public void renderReplacementAndLayoutKeepNormalizedPan() {
    VideoTransform transform = new VideoTransform(1.4f, 2f, .15f, -.25f);
    view.setVideoTransform(transform);
    view.setRender(1);
    layout(640, 360);
    View texture = view.getVideoSurfaceView();
    assertTrue(texture instanceof TextureView);
    assertEquals(transform, view.getVideoTransform());
    assertEquals(.15f * texture.getWidth() * 1.4f, texture.getTranslationX(), EPS);
    assertEquals(-.25f * texture.getHeight() * 2f, texture.getTranslationY(), EPS);
    view.setRender(0);
    layout(800, 600);
    View surface = view.getVideoSurfaceView();
    assertTrue(surface instanceof SurfaceView);
    assertEquals(transform, view.getVideoTransform());
    assertEquals(.15f * surface.getWidth() * 1.4f, surface.getTranslationX(), EPS);
  }

  @Test public void animationFinishCancellationAndValueBoundaries() {
    VideoTransform a = new VideoTransform(2f, 3f, .1f, .2f);
    view.animateVideoTransform(a, 250);
    view.finishVideoTransformAnimation();
    assertEquals(a, view.getVideoTransform());
    view.animateVideoTransform(VideoTransform.DEFAULT, 250);
    view.setVideoTransform(a);
    view.finishVideoTransformAnimation();
    assertEquals(a, view.getVideoTransform());
    view.animateVideoTransform(VideoTransform.DEFAULT, 0);
    assertEquals(VideoTransform.DEFAULT, view.getVideoTransform());
    assertEquals(new VideoTransform(1f, 1f, -0f, 0f), VideoTransform.DEFAULT);
    assertEquals(VideoTransform.DEFAULT.hashCode(), new VideoTransform(1f, 1f, -0f, 0f).hashCode());
    assertEquals(10000f, new VideoTransform(VideoTransform.MAX_SCALE, 1f, 0f, 0f).scaleX, 0f);
    for (float bad : new float[]{0f, -1f, Float.NaN, Float.POSITIVE_INFINITY, 10001f}) {
      try { new VideoTransform(bad, 1f, 0f, 0f); fail(); } catch (IllegalArgumentException expected) {}
    }
    for (float bad : new float[]{-1f, Float.NaN, Float.POSITIVE_INFINITY}) {
      try { view.setVideoAspectRatioOverride(bad); fail(); } catch (IllegalArgumentException expected) {}
    }
  }
}
