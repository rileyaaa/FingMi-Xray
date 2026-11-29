// SPDX-License-Identifier: Apache-2.0
package androidx.media3.exoplayer;

import android.os.Looper;
import androidx.annotation.Nullable;
import androidx.media3.common.C;
import androidx.media3.common.Player;
import androidx.media3.common.util.UnstableApi;
import androidx.media3.exoplayer.mediacodec.MediaCodecInfo;
import androidx.media3.exoplayer.mediacodec.MediaCodecSelector;
import androidx.media3.exoplayer.mediacodec.MediaCodecUtil.DecoderQueryException;
import androidx.media3.exoplayer.trackselection.DecodeTrackSelector;
import java.util.ArrayList;
import java.util.Collections;
import java.util.IdentityHashMap;
import java.util.List;
import java.util.Objects;
import java.util.Set;

/** One policy owner for an ExoPlayer and its preload selectors. */
@UnstableApi
public final class DecoderManager {
  private volatile DecoderMode audioMode;
  private volatile DecoderMode videoMode;
  private final Set<DecodeTrackSelector> selectors =
      Collections.newSetFromMap(new IdentityHashMap<>());
  @Nullable private ExoPlayer player;
  private boolean detached;

  public DecoderManager(DecoderMode audioMode, DecoderMode videoMode) {
    this.audioMode = Objects.requireNonNull(audioMode);
    this.videoMode = Objects.requireNonNull(videoMode);
  }

  public DecoderMode getAudioMode() { return audioMode; }
  public DecoderMode getVideoMode() { return videoMode; }

  public DecoderMode getMode(@C.TrackType int type) {
    if (type == C.TRACK_TYPE_AUDIO) return audioMode;
    if (type == C.TRACK_TYPE_VIDEO) return videoMode;
    throw new IllegalArgumentException("Not a decoder track type: " + type);
  }

  public synchronized void registerTrackSelector(DecodeTrackSelector selector) {
    checkOpen();
    Objects.requireNonNull(selector).setDecoderManager(this);
    selectors.add(selector);
  }

  public synchronized void attach(ExoPlayer player) {
    checkOpen();
    Objects.requireNonNull(player);
    if (Looper.myLooper() != player.getApplicationLooper()) {
      throw new IllegalStateException("Wrong application looper");
    }
    if (this.player != null && this.player != player) {
      throw new IllegalStateException("Already attached");
    }
    this.player = player;
  }

  public synchronized void detach() {
    checkThread();
    detached = true;
    player = null;
    selectors.clear();
  }

  public void selectAudioDecoder(DecoderMode mode) { select(C.TRACK_TYPE_AUDIO, mode); }
  public void selectVideoDecoder(DecoderMode mode) { select(C.TRACK_TYPE_VIDEO, mode); }

  private synchronized void select(int type, DecoderMode mode) {
    checkOpen();
    Objects.requireNonNull(mode);
    if (getMode(type) == mode) return;
    @Nullable Renderer refreshRenderer = null;
    if (player != null && player.getPlaybackState() != Player.STATE_IDLE
        && player.getPlaybackState() != Player.STATE_ENDED) {
      for (int i = 0; i < player.getRendererCount(); i++) {
        if (player.getRendererType(i) == type) {
          refreshRenderer = player.getRenderer(i);
          break;
        }
      }
    }
    if (type == C.TRACK_TYPE_AUDIO) audioMode = mode;
    else videoMode = mode;
    // Normal invalidation also covers preload. The existing capabilities-change
    // route forces a reselect/seek when the selected renderer itself is unchanged.
    for (DecodeTrackSelector selector : new ArrayList<>(selectors)) {
      selector.invalidateDecoderMode(refreshRenderer);
    }
  }

  private void checkOpen() {
    checkThread();
    if (detached) throw new IllegalStateException("Decoder manager detached");
  }

  private void checkThread() {
    if (player != null && Looper.myLooper() != player.getApplicationLooper()) {
      throw new IllegalStateException("Wrong application looper");
    }
  }

  public ManagedCodecSelector createMediaCodecSelector(MediaCodecSelector delegate,
      @C.TrackType int type) {
    getMode(type);
    return new ManagedCodecSelector(this, Objects.requireNonNull(delegate), type);
  }

  /** Keeps the upstream decoder order and forwards security/tunneling requirements unchanged. */
  public static final class ManagedCodecSelector implements MediaCodecSelector {
    private final DecoderManager owner;
    private final MediaCodecSelector delegate;
    private final int type;

    ManagedCodecSelector(DecoderManager owner, MediaCodecSelector delegate, int type) {
      this.owner = owner;
      this.delegate = delegate;
      this.type = type;
    }

    public DecoderMode getMode() { return owner.getMode(type); }

    public boolean mustRelease(@Nullable DecoderMode allocated, @Nullable MediaCodecInfo info) {
      DecoderMode mode = getMode();
      return allocated != mode || (info != null
          && !mode.allowsCodec(info.hardwareAccelerated, info.softwareOnly));
    }

    @Override
    public List<MediaCodecInfo> getDecoderInfos(String mimeType, boolean requiresSecureDecoder,
        boolean requiresTunnelingDecoder) throws DecoderQueryException {
      DecoderMode mode = getMode();
      List<MediaCodecInfo> original = delegate.getDecoderInfos(
          mimeType, requiresSecureDecoder, requiresTunnelingDecoder);
      if (mode == DecoderMode.AUTO) return original;
      List<MediaCodecInfo> filtered = new ArrayList<>();
      for (MediaCodecInfo info : original) {
        if (mode.allowsCodec(info.hardwareAccelerated, info.softwareOnly)) filtered.add(info);
      }
      return Collections.unmodifiableList(filtered);
    }
  }
}
