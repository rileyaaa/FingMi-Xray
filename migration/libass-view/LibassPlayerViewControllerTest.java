/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.ui.libass;

import static org.junit.Assert.*;
import static androidx.media3.exoplayer.libass.LibassViewFrameFixture.*;

import android.app.Activity;
import android.graphics.Bitmap;
import android.graphics.Typeface;
import android.os.Looper;
import android.view.View;
import android.widget.FrameLayout;
import androidx.media3.common.Format;
import androidx.media3.common.ForwardingPlayer;
import androidx.media3.common.MediaItem;
import androidx.media3.common.MimeTypes;
import androidx.media3.common.Player;
import androidx.media3.common.TrackGroup;
import androidx.media3.common.TrackSelectionOverride;
import androidx.media3.common.Tracks;
import androidx.media3.common.VideoSize;
import androidx.media3.common.text.Cue;
import androidx.media3.common.text.CueGroup;
import androidx.media3.common.text.SubtitleFontFile;
import androidx.media3.common.text.SubtitleSelectionState;
import androidx.media3.exoplayer.ExoPlayer;
import androidx.media3.exoplayer.libass.LibassPlaybackSession;
import androidx.media3.exoplayer.text.SecondaryTextOutput;
import androidx.media3.ui.CaptionStyleCompat;
import androidx.media3.ui.PlayerView;
import androidx.media3.ui.SubtitleView;
import androidx.media3.ui.danmaku.DanmakuPlayerViewControllerTest;
import java.io.File;
import java.util.Collections;
import java.util.List;
import java.util.concurrent.TimeUnit;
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
import org.robolectric.util.ReflectionHelpers;

/** Real fixed PlayerView and SubtitleView; fake frame source and video size, no decode or JNI. */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 28, shadows = {DanmakuPlayerViewControllerTest.LaidOutSurfaceFrameShadow.class})
@LooperMode(LooperMode.Mode.PAUSED)
public final class LibassPlayerViewControllerTest {
  private ActivityController<Activity> activity;
  private ExoPlayer exo;
  private Player player;
  private PlayerView view;
  private LibassPlayerViewController controller;
  private final SecondaryTextOutput output = new SecondaryTextOutput();
  private final FixtureSource source = new FixtureSource();

  private static TrackSelectionOverride track(String id) {
    return new TrackSelectionOverride(new TrackGroup(id, new Format.Builder()
        .setId(id).setSampleMimeType(MimeTypes.TEXT_VTT).build()), 0);
  }
  private static SubtitleSelectionState selection(TrackSelectionOverride a, TrackSelectionOverride b) {
    return new SubtitleSelectionState(a, b, null, b == null ? Collections.emptyList()
        : Collections.singletonList(b), false);
  }
  private static MediaItem media() {
    return new MediaItem.Builder().setUri("https://example.invalid/same.mkv")
        .setRequestMetadata(new MediaItem.RequestMetadata.Builder().build()).build();
  }
  private static CueGroup cues(String text) {
    return new CueGroup(Collections.singletonList(new Cue.Builder().setText(text).build()), 0);
  }

  private static final class FixtureSource implements LibassPlayerViewController.Source {
    SubtitleSelectionState selected = LibassPlayerViewControllerTest.selection(track("a"), track("b"));
    LibassPlaybackSession.RenderFrames frames = pair(null, null);
    int renders, clears;
    boolean available = true;
    @Override public boolean available() { return available; }
    @Override public SubtitleSelectionState selection() { return selected; }
    @Override public LibassPlaybackSession.RenderFrames render(int w, int h, int sw, int sh) {
      assertTrue(w > 0 && h > 0 && (long) w * h <= LibassSubtitleLayer.MAX_PIXELS);
      assertEquals(1280, sw); assertEquals(720, sh);
      renders++;
      return frames;
    }
    @Override public void clear() { clears++; frames = pair(null, null); }
  }

  @Before public void setup() {
    activity = Robolectric.buildActivity(Activity.class).setup();
    exo = new ExoPlayer.Builder(activity.get()).build();
    player = new ForwardingPlayer(exo) {
      @Override public VideoSize getVideoSize() { return new VideoSize(1280, 720); }
      @Override public int getPlaybackState() { return Player.STATE_READY; }
      @Override public CueGroup getCurrentCues() { return cues("current primary"); }
    };
    view = new PlayerView(activity.get());
    activity.get().setContentView(view);
    layout();
    exo.setMediaItem(media()); // no prepare/network.
    view.setPlayer(player);
    controller = new LibassPlayerViewController(player, source, output);
    controller.bind(view);
    layout();
    Shadows.shadowOf(Looper.getMainLooper()).idle();
    assertTrue(view.isAttachedToWindow());
    assertEquals(2, view.getSubtitleView().getChildCount());
  }

  private void layout() {
    view.measure(View.MeasureSpec.makeMeasureSpec(1280, View.MeasureSpec.EXACTLY),
        View.MeasureSpec.makeMeasureSpec(720, View.MeasureSpec.EXACTLY));
    view.layout(0, 0, 1280, 720);
  }

  private void tick() { Shadows.shadowOf(Looper.getMainLooper()).idleFor(100, TimeUnit.MILLISECONDS); }
  private LibassSubtitleLayer layer() { return (LibassSubtitleLayer) view.getSubtitleView().getChildAt(1); }
  private static boolean normalVisible(SubtitleView slot) { return slot.getChildAt(0).getVisibility() == View.VISIBLE; }
  private static Bitmap bitmap(LibassSubtitleLayer layer, int slot) {
    return ReflectionHelpers.getField(layer.getChildAt(slot + 1), "bitmap");
  }
  private static List<Cue> current(SubtitleView view) { return ReflectionHelpers.getField(view, "cues"); }

  @After public void teardown() {
    if (controller != null) controller.close();
    if (view != null) view.setPlayer(null);
    if (exo != null) exo.release();
    if (activity != null) activity.pause().stop().destroy();
  }

  @Test public void nativeEmptyHoldAndOrdinaryFallback() {
    LibassSubtitleLayer layer = layer();
    layer.primary.setCues(cues("ordinary A").cues);
    output.onCues(cues("ordinary B"));
    source.frames = pair(visible(), null); tick();
    Bitmap first = bitmap(layer, 0);
    assertNotNull(first); assertFalse(normalVisible(layer.primary));
    assertTrue(normalVisible(layer.secondary));
    source.frames = pair(unchanged(), empty()); tick();
    assertSame(first, bitmap(layer, 0)); assertNull(bitmap(layer, 1));
    assertFalse(normalVisible(layer.primary)); assertFalse(normalVisible(layer.secondary));
    assertEquals("ordinary B", current(layer.secondary).get(0).text.toString());
    source.frames = pair(empty(), unchanged()); tick();
    assertNull(bitmap(layer, 0)); assertFalse(normalVisible(layer.primary));
    source.frames = pair(null, null); tick();
    assertTrue(normalVisible(layer.primary)); assertTrue(normalVisible(layer.secondary));
    assertEquals("ordinary A", current(layer.primary).get(0).text.toString());
    assertEquals("ordinary B", current(layer.secondary).get(0).text.toString());
  }

  @Test public void sameUriTransitionAndActualTrackCallbackClearNative() {
    LibassSubtitleLayer layer = layer();
    source.frames = pair(visible(), visible()); tick();
    assertNotNull(bitmap(layer, 0)); assertNotNull(bitmap(layer, 1));
    layer.primary.setCues(Collections.singletonList(new Cue.Builder()
        .setBitmap(Bitmap.createBitmap(2, 2, Bitmap.Config.ARGB_8888)).build()));
    layer.primary.setCues(Collections.emptyList()); // stock delayed bitmap clear.
    assertFalse(current(layer.primary).isEmpty());
    MediaItem old = exo.getCurrentMediaItem();
    MediaItem next = media();
    assertEquals(old, next); assertNotSame(old.requestMetadata, next.requestMetadata);
    exo.setMediaItem(next);
    assertNull(bitmap(layer, 0)); assertNull(bitmap(layer, 1));
    assertTrue(current(layer.primary).isEmpty());
    assertTrue(normalVisible(layer.primary));
    source.frames = pair(visible(), visible()); tick();
    assertNotNull(bitmap(layer, 0));
    source.selected = selection(source.selected.primarySelection, track("new-second"));
    controller.onTracksChanged(Tracks.EMPTY); // fixture selected-track callback; no actual decode.
    assertNull(bitmap(layer, 1));
    output.onCues(cues("new ordinary"));
    assertEquals("new ordinary", current(layer.secondary).get(0).text.toString());
  }

  @Test public void playerReplacementDetachAndOldCloseCannotAffectNewOwner() {
    LibassSubtitleLayer old = layer();
    source.frames = pair(visible(), visible()); tick();
    view.setPlayer(null); // actual PlayerView synchronous release path
    assertEquals(1, view.getSubtitleView().getChildCount());
    assertNull(old.getParent()); assertNull(bitmap(old, 0)); assertNull(bitmap(old, 1));
    int count = source.renders;
    output.onCues(cues("late")); tick(); assertEquals(count, source.renders);
    view.setPlayer(player);
    controller.bind(view);
    LibassPlayerViewController next = new LibassPlayerViewController(player, source, output);
    try {
      next.bind(view);
      LibassSubtitleLayer replacement = layer();
      controller.close();
      assertSame(replacement, layer());
      assertEquals(2, view.getSubtitleView().getChildCount());
      activity.get().setContentView(new FrameLayout(activity.get()));
      assertNull(bitmap(replacement, 0)); assertNull(bitmap(replacement, 1));
      int detached = source.renders;
      tick(); assertEquals(detached, source.renders);
      activity.get().setContentView(view); layout(); tick();
      assertSame(replacement, layer());
    } finally { next.close(); }
  }

  @Test public void forcedStyleAndExplicitFaceUseRealOrdinaryOutput() {
    LibassSubtitleLayer layer = layer();
    controller.setPrimarySubtitleViewConfigurator(slot -> {
      slot.setStyle(CaptionStyleCompat.DEFAULT); slot.setApplyEmbeddedStyles(true);
      slot.setTextSizeScale(2f, .046f); slot.setBitmapSubtitleBrightness(1.5f);
    });
    controller.setSecondarySubtitleViewConfigurator(slot -> {
      slot.setStyle(CaptionStyleCompat.DEFAULT); slot.setApplyEmbeddedStyles(true);
    });
    CaptionStyleCompat forced = new CaptionStyleCompat(0xff00ff00, 0, 0, 1, 0xff000000,
        Typeface.MONOSPACE, 2f, 1f);
    source.frames = pair(visible(), visible()); tick();
    assertFalse(normalVisible(layer.primary));
    controller.setStyleOverride(forced, null, null);
    tick();
    assertTrue(normalVisible(layer.primary)); assertTrue(normalVisible(layer.secondary));
    assertSame(forced, ReflectionHelpers.getField(layer.primary, "style"));
    assertSame(forced, ReflectionHelpers.getField(layer.secondary, "style"));
    assertEquals(.092f, (Float) ReflectionHelpers.getField(layer.primary, "defaultTextSize"), .00001f);
    Object actualOutput = ReflectionHelpers.getField(layer.primary, "output");
    assertEquals(1.5f, (Float) ReflectionHelpers.getField(actualOutput, "bitmapSubtitleBrightness"), 0f);
    int count = source.renders;
    controller.setStyleOverride(null, "chosen", new SubtitleFontFile(new File("/fixture.ttc"), 1));
    tick(); assertEquals(count, source.renders);
    assertTrue(normalVisible(layer.primary));
    controller.setStyleOverride(null, null, null);
    tick();
    source.frames = pair(visible(), null); tick();
    assertFalse(normalVisible(layer.primary));
  }
}
