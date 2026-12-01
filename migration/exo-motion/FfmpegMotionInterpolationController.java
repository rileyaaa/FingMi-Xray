// SPDX-License-Identifier: Apache-2.0
package androidx.media3.decoder.ffmpeg;

import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import androidx.annotation.Nullable;
import androidx.media3.common.C;
import androidx.media3.common.MediaItem;
import androidx.media3.common.Player;
import androidx.media3.common.util.UnstableApi;
import androidx.media3.exoplayer.ExoPlayer;
import androidx.media3.exoplayer.Renderer;
import com.google.common.util.concurrent.Futures;
import com.google.common.util.concurrent.ListenableFuture;
import com.google.common.util.concurrent.SettableFuture;
import java.util.ArrayList;
import java.util.LinkedHashSet;
import java.util.Set;
import java.util.concurrent.CancellationException;
import java.util.concurrent.TimeoutException;

/** Per-player application-looper control, with real playback-thread/native update receipts. */
@UnstableApi
public final class FfmpegMotionInterpolationController implements Player.Listener {
  public enum FormatSupport { UNKNOWN, SUPPORTED, UNSUPPORTED }
  public enum OutputState { INACTIVE, SWITCHING, READY, ACTIVE }
  private final ExoPlayer player;
  private final Handler handler;
  private final FfmpegMotionControl.Owner owner = new FfmpegMotionControl.Owner();
  @Nullable private final FfmpegVideoRenderer renderer;
  @Nullable private final FfmpegMotionControl control;
  private final Set<Runnable> listeners = new LinkedHashSet<>();
  private final Runnable tick = this::refresh;
  @Nullable private FfmpegMotionControl.Request pending;
  @Nullable private SettableFuture<Void> future;
  private boolean confirmSent, released, ticking;
  private long serial, deadline;
  private int target;
  private FormatSupport support = FormatSupport.UNKNOWN;
  private OutputState output = OutputState.INACTIVE;

  public FfmpegMotionInterpolationController(ExoPlayer player) {
    this.player = player;
    handler = new Handler(player.getApplicationLooper());
    checkThread();
    FfmpegVideoRenderer found = null;
    for (int i = 0; i < player.getRendererCount(); i++) {
      Renderer r = player.getRenderer(i);
      if (r instanceof FfmpegVideoRenderer && ((FfmpegVideoRenderer) r).motionControl() != null) {
        if (found != null) throw new IllegalStateException("Ambiguous Motion renderer owner");
        found = (FfmpegVideoRenderer) r;
      }
    }
    renderer = found;
    control = found == null ? null : found.motionControl();
    if (control != null) { control.claim(owner); target = control.initialTarget; }
    player.addListener(this);
    refresh();
  }

  public boolean isSupported() { checkThread(); return !released && control != null && FfmpegLibrary.isAvailable(); }
  public int getTargetFps() { checkThread(); return target; }
  public FormatSupport getFormatSupport() { checkThread(); return support; }
  public OutputState getOutputState() { checkThread(); return output; }
  public boolean isUpdatePending() { checkThread(); return pending != null; }
  public void addListener(Runnable listener) {
    checkThread();
    if (released) throw new IllegalStateException("Motion controller released");
    listeners.add(java.util.Objects.requireNonNull(listener));
    refresh();
  }
  public void removeListener(Runnable listener) {
    checkThread();
    listeners.remove(listener);
    if (listeners.isEmpty() && pending == null) { handler.removeCallbacks(tick); ticking = false; }
  }

  public ListenableFuture<Void> setTargetFps(int fps) {
    checkThread();
    if (!FfmpegMotionControl.validTarget(fps))
      return Futures.immediateFailedFuture(new IllegalArgumentException("Motion FPS"));
    if (released)
      return Futures.immediateFailedFuture(new IllegalStateException("Motion controller released"));
    MediaItem item = player.getCurrentMediaItem();
    if (renderer == null || control == null || !control.runtimeUpdates ||
        item == null || pending != null || serial == Long.MAX_VALUE ||
        (fps > 0 && support != FormatSupport.SUPPORTED))
      return Futures.immediateFailedFuture(new UnsupportedOperationException("Motion update unavailable"));
    FfmpegMotionControl.Request r = new FfmpegMotionControl.Request(owner, item, ++serial, fps);
    SettableFuture<Void> f = SettableFuture.create();
    pending = r; future = f; confirmSent = false;
    deadline = SystemClock.elapsedRealtime() + 10000;
    try {
      player.createMessage((type, payload) -> renderer.updateMotion(r)).send();
    } catch (RuntimeException e) {
      cancel(e);
    }
    refresh();
    return f;
  }

  @Override public void onEvents(Player source, Player.Events events) {
    if (released || source != player) return;
    if (pending != null && (events.contains(Player.EVENT_POSITION_DISCONTINUITY) ||
        events.contains(Player.EVENT_MEDIA_ITEM_TRANSITION) ||
        player.getPlaybackState() == Player.STATE_IDLE ||
        player.getPlaybackState() == Player.STATE_ENDED))
      cancel(new CancellationException("Motion media/position changed"));
    refresh();
  }

  private void refresh() {
    checkThread();
    handler.removeCallbacks(tick); ticking = false;
    if (released) return;
    int oldTarget = target;
    FormatSupport oldSupport = support;
    OutputState oldOutput = output;
    FfmpegMotionControl.Request r = pending;
    boolean wasPending = r != null;
    MediaItem current = player.getCurrentMediaItem();
    if (r != null) {
      if (r.item != current || (future != null && future.isCancelled()))
        cancel(new CancellationException("Motion update cancelled or stale"));
      else if (r.state < 0)
        finish(r.error != null ? r.error : new IllegalStateException("Motion rejected"));
      else if (r.state == 2) finishSuccess(r);
      else if (SystemClock.elapsedRealtime() >= deadline)
        cancel(new TimeoutException("Motion native receipt timed out"));
      else if (r.state == 1 && !confirmSent) {
        confirmSent = true;
        try { player.createMessage((type, payload) -> renderer.confirmMotion(r)).send(); }
        catch (RuntimeException e) { cancel(e); }
      }
    }
    FfmpegMotionControl.Snapshot s = control == null ? null : control.snapshot;
    if (s != null) target = s.target;
    support = FormatSupport.UNKNOWN;
    output = OutputState.INACTIVE;
    if (player.getPlaybackState() != Player.STATE_IDLE && current != null) {
      if (s != null && s.item == current && s.hasFrame &&
          player.getCurrentTracks().isTypeSelected(C.TRACK_TYPE_VIDEO)) {
        support = s.eligible ? FormatSupport.SUPPORTED : FormatSupport.UNSUPPORTED;
        if (s.eligible) {
          switch (s.phase) {
            case FfmpegMotionControl.SWITCHING: output = OutputState.SWITCHING; break;
            case FfmpegMotionControl.READY: output = OutputState.READY; break;
            case FfmpegMotionControl.ACTIVE: output = OutputState.ACTIVE; break;
            default: break;
          }
        }
      } else if (player.getCurrentTracks().isTypeSelected(C.TRACK_TYPE_VIDEO) &&
          player.getPlaybackState() == Player.STATE_READY)
        support = FormatSupport.UNSUPPORTED;
    }
    if (pending != null) output = OutputState.SWITCHING;
    if (oldTarget != target || oldSupport != support || oldOutput != output || wasPending != (pending != null))
      for (Runnable listener : new ArrayList<>(listeners)) listener.run();
    if (!released && (!listeners.isEmpty() || pending != null) && !ticking) {
      ticking = true; handler.postDelayed(tick, 100);
    }
  }

  private void cancel(Exception e) {
    FfmpegMotionControl.Request r = pending;
    if (r == null) return;
    synchronized (r) { r.cancelled = true; }
    sendCancel(r);
    finish(e);
  }

  private void sendCancel(FfmpegMotionControl.Request r) {
    if (renderer != null) {
      try { player.createMessage((type, payload) -> renderer.cancelMotion(r)).send(); }
      catch (RuntimeException ignored) { /* released playback cannot accept commands */ }
    }
  }

  private void finishSuccess(FfmpegMotionControl.Request r) {
    boolean rollback = false;
    synchronized (r) {
      if (pending != r || r.state != 2 || r.cancelled) return;
      SettableFuture<Void> f = future;
      future = null; pending = null; confirmSent = false;
      target = r.fps;
      // Serialize receipt delivery with playback-generation invalidation.
      // No waiting on a renderer operation occurs in this critical section.
      r.acknowledged = f != null && f.set(null);
      if (!r.acknowledged) { r.cancelled = true; rollback = true; }
    }
    if (rollback) sendCancel(r);
  }

  private void finish(@Nullable Exception e) {
    SettableFuture<Void> f = future;
    future = null; pending = null; confirmSent = false;
    if (f == null) return;
    if (e == null) f.set(null); else f.setException(e);
  }

  public void release() {
    checkThread();
    if (released) return;
    released = true;
    owner.closed = true;
    cancel(new CancellationException("Motion controller released"));
    handler.removeCallbacks(tick);
    player.removeListener(this);
    listeners.clear();
    if (renderer != null) {
      try { player.createMessage((type, payload) -> renderer.closeMotion(owner)).send(); }
      catch (RuntimeException ignored) { /* released playback owns final decoder disposal */ }
    }
  }

  private void checkThread() {
    if (Looper.myLooper() != handler.getLooper()) throw new IllegalStateException("Motion application looper required");
  }
}
