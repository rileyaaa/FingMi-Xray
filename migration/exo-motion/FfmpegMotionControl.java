// SPDX-License-Identifier: Apache-2.0
package androidx.media3.decoder.ffmpeg;

import android.view.Surface;
import androidx.annotation.Nullable;
import androidx.media3.common.C;
import androidx.media3.common.Format;
import androidx.media3.common.MediaItem;
import androidx.media3.decoder.VideoDecoderOutputBuffer;
import java.util.Objects;
import java.util.concurrent.CancellationException;

/** Playback-thread control for a single actual renderer. Only snapshots and receipts cross threads. */
final class FfmpegMotionControl {
  static final int INACTIVE = 0, SWITCHING = 1, READY = 2, ACTIVE = 3;
  static final class Owner { volatile boolean closed; }
  static final class Request {
    final Owner owner;
    final MediaItem item;
    final long token;
    final int fps;
    volatile boolean cancelled;
    // Guarded by this Request. The fixed host dispatches Future listeners
    // through App::post, never by waiting for the playback looper.
    boolean acknowledged;
    volatile int state; // 0 waiting, 1 native ready, 2 committed, -1 failed
    @Nullable volatile Exception error;
    Request(Owner owner, MediaItem item, long token, int fps) {
      this.owner = owner; this.item = item; this.token = token; this.fps = fps;
    }
  }
  static final class Snapshot {
    @Nullable final MediaItem item;
    final int target, phase;
    final boolean eligible, hasFrame;
    Snapshot(@Nullable MediaItem item, int target, int phase, boolean eligible, boolean hasFrame) {
      this.item = item; this.target = target; this.phase = phase;
      this.eligible = eligible; this.hasFrame = hasFrame;
    }
  }

  final boolean runtimeUpdates;
  final int initialTarget, maxDimension;
  private volatile Owner owner;
  volatile Snapshot snapshot;
  @Nullable private Request pending, lastCommitted;
  @Nullable private MediaItem item;
  @Nullable private Format format;
  private long epoch = 1;
  private int committed, target, previousCommitted;
  private boolean started, hasSurface, hasFrame, ready, active, rejected;

  FfmpegMotionControl(int fps, int dimension, boolean runtime) {
    initialTarget = committed = target = fps;
    maxDimension = dimension; runtimeUpdates = runtime;
    publish();
  }

  static boolean validTarget(int fps) { return fps == 0 || fps == 60 || fps == 120; }

  synchronized void claim(Owner candidate) {
    if (owner != null) throw new IllegalStateException("Motion renderer already has an owner");
    owner = candidate;
  }

  void update(Request r, @Nullable FfmpegVideoDecoder decoder) {
    if (r.owner != owner || r.owner.closed || r.cancelled || !runtimeUpdates || pending != null ||
        !validTarget(r.fps) ||
        (r.fps > 0 && (!started || !hasSurface || !hasFrame || !eligible(format) ||
            rejected || r.item != item || decoder == null))) {
      fail(r, new UnsupportedOperationException("No eligible current FFmpeg Motion output"));
      return;
    }
    if (lastCommitted != null) {
      synchronized (lastCommitted) {
        if (!lastCommitted.acknowledged) {
          fail(r, new IllegalStateException("Previous Motion receipt not yet acknowledged"));
          return;
        }
      }
    }
    pending = r;
    lastCommitted = null;
    target = r.fps;
    advance();
    // The real Surface queue flush waits for any already executing draw. It is
    // used only for Motion transitions, not ordinary off-state rendering.
    if (decoder != null) decoder.flushMotionSurface();
    if (r.fps == 0) r.state = 1;
    publish();
  }

  void confirm(Request r, @Nullable FfmpegVideoDecoder decoder) {
    synchronized (r) {
      if (pending == r && r.state == 1 && !r.cancelled && r.owner == owner &&
          !r.owner.closed && (r.fps == 0 || r.item == item)) {
        previousCommitted = committed;
        committed = target;
        pending = null;
        lastCommitted = r;
        publish(); // Publish the matching committed configuration before receipt.
        r.state = 2;
        return;
      }
    }
    cancel(r, decoder);
  }

  void cancel(Request r, @Nullable FfmpegVideoDecoder decoder) {
    boolean reset = false;
    synchronized (r) {
      if (r.acknowledged) return;
      r.cancelled = true;
      if (pending == r || lastCommitted == r) {
        if (lastCommitted == r) committed = previousCommitted;
        pending = null;
        lastCommitted = null;
        target = committed;
        advance();
        reset = true;
        publish();
      }
      fail(r, new CancellationException("Motion update invalidated"));
    }
    if (reset && decoder != null) decoder.flushMotionSurface();
  }

  void close(Owner candidate, @Nullable FfmpegVideoDecoder decoder) {
    if (owner != candidate) return;
    if (pending != null) fail(pending, new CancellationException("Motion controller released"));
    pending = lastCommitted = null;
    boolean wasEnabled = target > 0;
    committed = target = 0;
    advance();
    if (wasEnabled && decoder != null) decoder.flushMotionSurface();
    synchronized (this) { if (owner == candidate) owner = null; }
    publish();
  }

  private void fail(Request r, Exception e) { r.error = e; r.state = -1; }

  private void invalidate() {
    if (pending != null) {
      fail(pending, new CancellationException("Motion playback generation changed"));
      pending = null;
      target = committed;
    }
    if (lastCommitted != null) {
      synchronized (lastCommitted) {
        if (!lastCommitted.acknowledged) {
          committed = previousCommitted;
          target = committed;
          lastCommitted.cancelled = true;
          fail(lastCommitted, new CancellationException("Motion receipt generation changed"));
        }
      }
      lastCommitted = null;
    }
    hasFrame = false;
    item = null;
    format = null;
    advance();
    publish();
  }

  void reset(@Nullable FfmpegVideoDecoder decoder, boolean flush) {
    boolean wasEnabled = target > 0;
    invalidate();
    if (flush && wasEnabled && decoder != null) decoder.flushMotionSurface();
  }
  void surface(@Nullable Surface surface, @Nullable FfmpegVideoDecoder decoder) {
    hasSurface = surface != null;
    // FfmpegVideoRenderer has already retired the previous actual Surface
    // via detachOutputSurface before changing the control identity.
    reset(decoder, false);
  }
  void start() { started = true; reset(null, false); }
  void stop(@Nullable FfmpegVideoDecoder decoder) {
    started = false;
    reset(decoder, true);
  }

  boolean render(FfmpegVideoDecoder decoder, VideoDecoderOutputBuffer buffer, Surface surface,
      @Nullable MediaItem media, long sourceUs, long releaseNs, Format outputFormat)
      throws FfmpegDecoderException {
    if (media != item || !Objects.equals(format, outputFormat)) {
      boolean wasEnabled = target > 0;
      invalidate();
      if (wasEnabled) decoder.flushMotionSurface();
      item = media;
      format = outputFormat;
    }
    Owner bound = owner;
    boolean enabled = target > 0 && started && hasSurface && media != null &&
        eligible(outputFormat) && !rejected && (bound == null || !bound.closed);
    boolean accepted = enabled
        ? decoder.renderMotionToSurface(buffer, surface, sourceUs, releaseNs,
            outputFormat.rotationDegrees, epoch, pending == null ? 0 : pending.token, target, maxDimension)
        : decoder.renderToSurface(buffer, surface, releaseNs, outputFormat.rotationDegrees);
    if (accepted) { hasFrame = true; publish(); }
    return accepted;
  }

  void poll(@Nullable FfmpegVideoDecoder decoder) {
    if (decoder == null || target == 0 || !started || rejected) return;
    long[] state = decoder.motionState();
    if (state == null || state.length != 5 || state[0] != epoch ||
        state[1] != (pending == null ? 0 : pending.token) || state[2] != target) return;
    if (state[3] == 1 || state[3] == 2) {
      ready = true;
      active = state[3] == 2 && state[4] > 0;
      if (pending != null && pending.item == item && !pending.cancelled) pending.state = 1;
    } else if (state[3] == 3 || state[3] == 4) {
      if (pending != null) {
        fail(pending, new UnsupportedOperationException("Motion GPU/format or rendering rejected"));
        pending = null;
        target = committed;
        advance();
        decoder.flushMotionSurface();
      }
      ready = active = false;
      rejected = true;
    }
    publish();
  }

  private void advance() {
    if (epoch == Long.MAX_VALUE) throw new IllegalStateException("Motion generation exhausted");
    ++epoch;
    ready = active = rejected = false;
  }

  private void publish() {
    boolean eligible = started && hasSurface && hasFrame && item != null && eligible(format) && !rejected;
    int phase = !eligible || target == 0 ? INACTIVE : !ready ? SWITCHING : active ? ACTIVE : READY;
    Snapshot old = snapshot;
    if (old == null || old.item != item || old.target != committed || old.phase != phase ||
        old.eligible != eligible || old.hasFrame != hasFrame)
      snapshot = new Snapshot(item, committed, phase, eligible, hasFrame);
  }

  private static boolean eligible(@Nullable Format f) {
    return f != null && f.rotationDegrees == 0 && f.width >= 8 && f.height >= 8 &&
        f.width <= 4096 && f.height <= 4096 &&
        (f.colorInfo == null || f.colorInfo.colorTransfer == Format.NO_VALUE ||
         f.colorInfo.colorTransfer == C.COLOR_TRANSFER_SDR);
  }
}
