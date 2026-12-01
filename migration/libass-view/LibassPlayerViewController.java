/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.ui.libass;

import android.graphics.Rect;
import android.os.Handler;
import android.os.Looper;
import android.view.View;
import androidx.annotation.Nullable;
import androidx.media3.common.MediaItem;
import androidx.media3.common.Player;
import androidx.media3.common.TrackSelectionOverride;
import androidx.media3.common.Tracks;
import androidx.media3.common.VideoSize;
import androidx.media3.common.text.CueGroup;
import androidx.media3.common.text.SubtitleFontFile;
import androidx.media3.common.text.SubtitleSelectionState;
import androidx.media3.common.util.UnstableApi;
import androidx.media3.exoplayer.libass.LibassPlaybackSession;
import androidx.media3.exoplayer.libass.LibassSubtitleController;
import androidx.media3.exoplayer.text.SecondaryTextOutput;
import androidx.media3.exoplayer.text.OwnedTextOutput;
import androidx.media3.ui.CaptionStyleCompat;
import androidx.media3.ui.PlayerView;
import androidx.media3.ui.SubtitleView;
import java.util.Objects;
import java.util.function.Consumer;

/** Owns exactly one PlayerView attachment; only the actual Exo session supplies native frames. */
@UnstableApi
public final class LibassPlayerViewController implements Player.Listener, AutoCloseable,
    View.OnAttachStateChangeListener, View.OnLayoutChangeListener {
  interface Source {
    boolean available();
    SubtitleSelectionState selection();
    LibassPlaybackSession.RenderFrames render(int width, int height, int storageWidth, int storageHeight);
    void clear();
  }

  private static final class SessionSource implements Source {
    private final LibassPlaybackSession session;
    private final LibassSubtitleController controller;
    SessionSource(LibassPlaybackSession session, LibassSubtitleController controller) {
      this.session = Objects.requireNonNull(session);
      this.controller = Objects.requireNonNull(controller);
    }
    @Override public boolean available() { return session.isAvailable(); }
    @Override public SubtitleSelectionState selection() { return controller.getSubtitleSelectionState(); }
    @Override public LibassPlaybackSession.RenderFrames render(int w, int h, int sw, int sh) {
      return controller.renderFrames(w, h, sw, sh);
    }
    @Override public void clear() { controller.clearNativeFrames(); }
  }

  private final Player player;
  private final Source source;
  private final SecondaryTextOutput output;
  private final Handler main = new Handler(Looper.getMainLooper());
  private final SubtitleViewEpoch epoch = new SubtitleViewEpoch();
  private final Runnable releaseBinding = this::unbind;
  private final Rect viewport = new Rect();
  @Nullable private PlayerView view;
  @Nullable private LibassSubtitleLayer layer;
  @Nullable private Runnable queued;
  @Nullable private SecondaryTextOutput.Listener secondaryListener;
  private SubtitleAppearance<CaptionStyleCompat> appearance = SubtitleAppearance.original();
  @Nullable private Consumer<SubtitleView> primaryConfigurator, secondaryConfigurator;
  private boolean closed;
  private int lastWidth, lastHeight, lastStorageWidth, lastStorageHeight;
  private SubtitleSelectionState selection = SubtitleSelectionState.EMPTY;

  public LibassPlayerViewController(Player player, LibassPlaybackSession session,
      LibassSubtitleController controller) {
    this(player, new SessionSource(session, controller), controller.getSecondaryTextOutput());
  }

  LibassPlayerViewController(Player player, Source source, SecondaryTextOutput output) {
    this.player = Objects.requireNonNull(player);
    this.source = Objects.requireNonNull(source);
    this.output = Objects.requireNonNull(output);
    checkThread();
    if (player.getApplicationLooper() != Looper.getMainLooper())
      throw new IllegalArgumentException("PlayerView requires the main application looper");
  }

  public void bind(@Nullable PlayerView target) {
    checkThread();
    if (closed) return;
    if (target != null && target == view && target.getPlayer() == player) {
      applyStyles();
      requestFrame();
      return;
    }
    unbind();
    if (target == null || target.getPlayer() != player || target.getSubtitleView() == null) return;
    SubtitleView primary = target.getSubtitleView();
    // Replaces any prior controller synchronously before adding our own children.
    primary.setSubtitleBindingRelease(releaseBinding);
    view = target;
    epoch.bind(target);
    try {
      layer = new LibassSubtitleLayer(primary);
      selection = source.selection();
      source.clear();
      applyStyles();
      target.addOnAttachStateChangeListener(this);
      target.addOnLayoutChangeListener(this);
      player.addListener(this);
      secondaryListener = cues -> {
        if (view == target && epoch.active(target) && target.getPlayer() == player && layer != null) {
          // The actual renderer/acknowledgement lane owns cue provenance. No current-selection
          // guess or equality comparison against an old CueGroup at the View boundary.
          if (cues == OwnedTextOutput.BOUNDARY_CLEAR) {
            layer.secondary.clearCuesImmediately();
          } else if (player.getPlaybackState() != Player.STATE_IDLE
              && player.getPlaybackState() != Player.STATE_ENDED) {
            layer.secondary.setCues(cues.cues);
          }
        }
      };
      output.addListener(secondaryListener);
      if (target.isAttachedToWindow()) onViewAttachedToWindow(target);
    } catch (RuntimeException e) {
      unbind();
      throw e;
    }
  }

  private void unbind() {
    checkThread();
    PlayerView previous = view;
    if (previous == null) return;
    epoch.unbind(previous);
    cancelFrame();
    view = null;
    previous.removeOnAttachStateChangeListener(this);
    previous.removeOnLayoutChangeListener(this);
    player.removeListener(this);
    if (secondaryListener != null) output.removeListener(secondaryListener);
    secondaryListener = null;
    SubtitleView primary = previous.getSubtitleView();
    if (primary != null) primary.clearSubtitleBindingRelease(releaseBinding);
    if (layer != null) layer.remove();
    layer = null;
    source.clear();
    forgetGeometry();
    selection = SubtitleSelectionState.EMPTY;
  }

  @Override public void close() {
    checkThread();
    if (closed) return;
    unbind();
    closed = true;
    epoch.close();
    appearance = SubtitleAppearance.original();
    primaryConfigurator = secondaryConfigurator = null;
  }

  /**
   * Exact native forced style and selected TTC face are not implemented by the fixed JNI.
   * Route those settings to the real ordinary cue view rather than ignoring them in native output.
   */
  public void setStyleOverride(@Nullable CaptionStyleCompat style, @Nullable String family,
      @Nullable SubtitleFontFile font) {
    checkThread();
    if (closed) return;
    replaceAppearance(new SubtitleAppearance<>(style, style != null, family != null || font != null,
        family, font, 0, style != null && style.typeface != null));
  }

  /**
   * Fixed TV publishes the actual style, font request and both captured layout configurators together.
   * Unresolved persisted font selections must not silently re-enable the unmodified native renderer.
   * The selected file/index and host revision are identity metadata, not a native face selection.
   */
  public void setAppearance(CaptionStyleCompat ordinaryStyle, boolean forced, boolean fontRequested,
      @Nullable String family, @Nullable SubtitleFontFile font, long fontRevision,
      @Nullable Consumer<SubtitleView> primaryLayout, @Nullable Consumer<SubtitleView> secondaryLayout) {
    checkThread();
    if (closed) return;
    SubtitleAppearance<CaptionStyleCompat> next = new SubtitleAppearance<>(
        Objects.requireNonNull(ordinaryStyle), forced, fontRequested, family, font, fontRevision,
        ordinaryStyle.typeface != null);
    primaryConfigurator = primaryLayout;
    secondaryConfigurator = secondaryLayout;
    replaceAppearance(next);
  }

  private void replaceAppearance(SubtitleAppearance<CaptionStyleCompat> next) {
    appearance = next;
    if (view != null && layer != null) {
      epoch.reset(view);
      cancelFrame();
      layer.clearNative();
      source.clear();
      forgetGeometry();
    }
    applyStyles();
    requestFrame();
  }

  public void setPrimarySubtitleViewConfigurator(@Nullable Consumer<SubtitleView> configurator) {
    checkThread();
    if (closed) return;
    primaryConfigurator = configurator;
    applyStyles();
    requestFrame();
  }

  public void setSecondarySubtitleViewConfigurator(@Nullable Consumer<SubtitleView> configurator) {
    checkThread();
    if (closed) return;
    secondaryConfigurator = configurator;
    applyStyles();
    requestFrame();
  }

  private void applyStyles() {
    if (layer == null) return;
    if (primaryConfigurator != null) primaryConfigurator.accept(layer.primary);
    if (secondaryConfigurator != null) secondaryConfigurator.accept(layer.secondary);
    CaptionStyleCompat style = appearance.ordinaryStyle;
    if (style != null) {
      layer.primary.setStyle(style);
      layer.primary.setApplyEmbeddedStyles(!appearance.forcedStyle);
      layer.secondary.setStyle(style);
      layer.secondary.setApplyEmbeddedStyles(!appearance.forcedStyle);
    }
  }

  @Override public void onViewAttachedToWindow(View attached) {
    if (attached != view || view == null || view.getPlayer() != player || layer == null) return;
    epoch.attach(view, true);
    selection = source.selection();
    if (player.getPlaybackState() != Player.STATE_IDLE && player.getPlaybackState() != Player.STATE_ENDED) {
      if (player.isCommandAvailable(Player.COMMAND_GET_TEXT)) layer.primary.setCues(player.getCurrentCues().cues);
      // This cache was invalidated before the acknowledged media/track callbacks.
      layer.secondary.setCues(output.getCurrentCues().cues);
    }
    requestFrame();
  }

  @Override public void onViewDetachedFromWindow(View detached) {
    if (detached != view || view == null || layer == null) return;
    epoch.attach(view, false);
    cancelFrame();
    layer.clear(true, true);
    source.clear();
    forgetGeometry();
  }

  @Override public void onLayoutChange(View changed, int l, int t, int r, int b,
      int oldL, int oldT, int oldR, int oldB) {
    if (changed == view) requestFrame();
  }

  private static boolean sameSelection(@Nullable TrackSelectionOverride a,
      @Nullable TrackSelectionOverride b) {
    return a == b || (a != null && b != null && a.mediaTrackGroup == b.mediaTrackGroup
        && a.trackIndices.equals(b.trackIndices));
  }

  @Override public void onCues(CueGroup cues) {
    // Stock PlayerView receives the primary CueGroup first. Only the dedicated owner-boundary
    // clear bypasses its bitmap hold; an ordinary decoder clear keeps the original timing.
    if (cues == OwnedTextOutput.BOUNDARY_CLEAR && view != null && layer != null
        && epoch.owns(view) && view.getPlayer() == player) layer.primary.clearCuesImmediately();
  }

  @Override public void onMediaItemTransition(@Nullable MediaItem item, int reason) {
    reset(true, true);
  }

  @Override public void onPositionDiscontinuity(Player.PositionInfo oldPosition,
      Player.PositionInfo newPosition, int reason) {
    reset(true, true);
  }

  @Override public void onTracksChanged(Tracks tracks) {
    SubtitleSelectionState next = source.selection();
    boolean first = !sameSelection(selection.primarySelection, next.primarySelection);
    boolean second = !sameSelection(selection.activeSecondarySelection, next.activeSecondarySelection);
    selection = next;
    // Native route may need a refresh even when the ordinary SampleStream was retained.
    // Ordinary slot clearing is driven by the actual owned output boundary, not selector guesses.
    if (first || second) reset(false, false);
    else requestFrame();
  }

  @Override public void onPlaybackStateChanged(int state) {
    if (state == Player.STATE_IDLE || state == Player.STATE_ENDED) reset(true, true);
    else requestFrame();
  }

  @Override public void onVideoSizeChanged(VideoSize size) { requestFrame(); }

  private void reset(boolean first, boolean second) {
    if (view == null || layer == null || !epoch.owns(view)) return;
    epoch.reset(view);
    cancelFrame();
    layer.clear(first, second);
    source.clear();
    forgetGeometry();
    selection = source.selection();
    requestFrame();
  }

  private void forgetGeometry() {
    lastWidth = lastHeight = lastStorageWidth = lastStorageHeight = 0;
  }

  private void cancelFrame() {
    if (queued != null) main.removeCallbacks(queued);
    queued = null;
  }

  private void requestFrame() {
    cancelFrame();
    schedule(0);
  }

  private void schedule(long delayMs) {
    PlayerView target = view;
    if (target == null || !epoch.active(target) || queued != null) return;
    long ticket = epoch.ticket();
    SubtitleAppearance<CaptionStyleCompat> submitted = appearance;
    queued = () -> {
      if (!epoch.accepts(target, ticket) || !appearance.isCurrent(submitted)) return;
      queued = null;
      if (target.getPlayer() != player) { unbind(); return; }
      drawFrame();
      if (view == target && appearance.isCurrent(submitted) && appearance.nativeAllowed(source.available(), true))
        schedule(player.isPlaying() ? 33 : 100);
    };
    main.postDelayed(queued, delayMs);
  }

  private void drawFrame() {
    if (view == null || layer == null || !epoch.active(view)) return;
    layer.primary.getVideoViewport(viewport);
    if (viewport.isEmpty()) viewport.set(0, 0, layer.primary.getWidth(), layer.primary.getHeight());
    layer.setViewport(viewport);
    if (!view.isShown() || !appearance.nativeAllowed(source.available(),
        layer.primary.isCanvasSubtitleOutput())
        || viewport.isEmpty() || !player.isCommandAvailable(Player.COMMAND_GET_TEXT)) {
      layer.clearNative();
      source.clear();
      forgetGeometry();
      return;
    }
    VideoSize video = player.getVideoSize();
    if (video.width <= 0 || video.height <= 0) {
      layer.clearNative();
      source.clear();
      forgetGeometry();
      return;
    }
    int w = viewport.width(), h = viewport.height();
    double scale = Math.min(1d, Math.sqrt((double) LibassSubtitleLayer.MAX_PIXELS / ((long) w * h)));
    w = Math.max(1, (int) (w * scale));
    h = Math.max(1, (int) (h * scale));
    if ((long) w * h > LibassSubtitleLayer.MAX_PIXELS) {
      layer.clearNative();
      source.clear();
      forgetGeometry();
      return;
    }
    if (w != lastWidth || h != lastHeight || video.width != lastStorageWidth || video.height != lastStorageHeight) {
      layer.clearNative();
      // Binding/reset already cleared the source before forgetting geometry.
      // Do not discard a new-generation frame when establishing its first size.
      // A real resize of an established output still invalidates cached frames.
      if (lastWidth != 0) source.clear();
      lastWidth = w; lastHeight = h;
      lastStorageWidth = video.width; lastStorageHeight = video.height;
    }
    LibassPlaybackSession.RenderFrames frames = source.render(w, h, video.width, video.height);
    layer.present(frames.primary, frames.secondary, viewport, w, h);
  }

  private static void checkThread() {
    if (Looper.myLooper() != Looper.getMainLooper()) throw new IllegalStateException("PlayerView main thread");
  }
}
