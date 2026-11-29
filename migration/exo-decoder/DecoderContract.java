// SPDX-License-Identifier: Apache-2.0
package androidx.media3.exoplayer.trackselection;

import android.content.Context;
import android.os.Looper;
import androidx.media3.common.C;
import androidx.media3.common.Format;
import androidx.media3.common.Player;
import androidx.media3.common.TrackGroup;
import androidx.media3.common.TrackSelectionParameters;
import androidx.media3.exoplayer.DecoderManager;
import androidx.media3.exoplayer.DecoderMode;
import androidx.media3.exoplayer.ExoPlayer;
import androidx.media3.exoplayer.Renderer;
import androidx.media3.exoplayer.RendererCapabilities;
import androidx.media3.exoplayer.mediacodec.MediaCodecInfo;
import androidx.media3.exoplayer.upstream.BandwidthMeter;
import java.lang.reflect.Proxy;
import java.util.Arrays;
import java.util.List;

/** Runs against the actual candidate policy and selector, not an independent model. */
public final class DecoderContract {
  private int checks;
  private void check(boolean condition, String label) {
    if (!condition) throw new AssertionError(label);
    checks++;
  }
  private void rejects(Runnable action, Class<? extends RuntimeException> type, String label) {
    try { action.run(); } catch (RuntimeException e) {
      check(type.isInstance(e), label); return;
    }
    throw new AssertionError(label);
  }
  private static RendererCapabilities cap(String name, int type) {
    return (RendererCapabilities) Proxy.newProxyInstance(RendererCapabilities.class.getClassLoader(),
        new Class<?>[] {RendererCapabilities.class}, (p, m, a) -> {
          if (m.getName().equals("getName")) return name;
          if (m.getName().equals("getTrackType")) return type;
          throw new AssertionError(m.getName());
        });
  }
  private static TrackGroup group(String mime) {
    return new TrackGroup(mime, new Format.Builder().setSampleMimeType(mime).build());
  }
  private static MediaCodecInfo info(String name, boolean hw, boolean sw) {
    return MediaCodecInfo.newInstance(name, "video/avc", "video/avc", null,
        hw, sw, hw, false, false);
  }
  private static final class Selector extends DecodeTrackSelector {
    Selector(Context context) { super(context); }
    boolean allowed(RendererCapabilities cap, TrackGroup group) {
      return isRendererAllowed(cap, group);
    }
    boolean preferred(RendererCapabilities cap, TrackGroup group, int support) {
      return isPreferredRenderer(cap, group, support);
    }
  }
  private static final class Listener implements TrackSelector.InvalidationListener {
    int invalidations;
    Renderer refreshed;
    @Override public void onTrackSelectionsInvalidated(TrackSelectionParameters parameters) {
      invalidations++;
    }
    @Override public void onRendererCapabilitiesChanged(Renderer renderer) { refreshed = renderer; }
  }
  public static int run(Context context) throws Exception {
    return new DecoderContract().exercise(context);
  }
  private int exercise(Context context) throws Exception {
    for (DecoderMode mode : DecoderMode.values()) {
      check(DecoderMode.fromCommonDecoderMode(mode.toCommonDecoderMode()) == mode, "enum roundtrip");
    }
    DecoderManager manager = new DecoderManager(DecoderMode.HARDWARE, DecoderMode.SOFTWARE);
    MediaCodecInfo hw = info("hw", true, false), sw = info("sw", false, true);
    MediaCodecInfo unknown = info("unknown", false, false), conflict = info("conflict", true, true);
    List<MediaCodecInfo> available = Arrays.asList(sw, unknown, hw, conflict);
    int[] queries = {0};
    DecoderManager.ManagedCodecSelector audio = manager.createMediaCodecSelector((mime, secure, tunnel) -> {
      check(mime.equals("audio/aac") && secure && tunnel, "query flags unchanged");
      queries[0]++;
      return available;
    }, C.TRACK_TYPE_AUDIO);
    DecoderManager.ManagedCodecSelector video = manager.createMediaCodecSelector((mime, secure, tunnel) -> available,
        C.TRACK_TYPE_VIDEO);
    List<MediaCodecInfo> filtered = audio.getDecoderInfos("audio/aac", true, true);
    check(filtered.equals(Arrays.asList(hw)), "hardware only");
    rejects(() -> filtered.add(sw), UnsupportedOperationException.class, "immutable result");
    check(video.getDecoderInfos("video/avc", false, false).equals(Arrays.asList(sw)), "software only");
    check(available.size() == 4 && queries[0] == 1, "original order and list preserved");
    check(!video.mustRelease(DecoderMode.SOFTWARE, sw), "same compatible mode retains codec");
    check(video.mustRelease(DecoderMode.SOFTWARE, hw), "stale incompatible codec rejected");
    check(video.mustRelease(DecoderMode.AUTO, sw), "changed allocation policy releases");

    Selector play = new Selector(context), preload = new Selector(context), legacy = new Selector(context);
    Listener playListener = new Listener(), preloadListener = new Listener();
    manager.registerTrackSelector(play);
    manager.registerTrackSelector(preload);
    play.init(playListener, BandwidthMeter.NO_OP);
    preload.init(preloadListener, BandwidthMeter.NO_OP);
    RendererCapabilities platform = cap("MediaCodecVideoRenderer", C.TRACK_TYPE_VIDEO);
    RendererCapabilities ffmpeg = cap("FfmpegVideoRenderer", C.TRACK_TYPE_VIDEO);
    RendererCapabilities wrongType = cap("FfmpegVideoRenderer", C.TRACK_TYPE_AUDIO);
    RendererCapabilities platformAudio = cap("MediaCodecAudioRenderer", C.TRACK_TYPE_AUDIO);
    RendererCapabilities ffmpegAudio = cap("FfmpegAudioRenderer", C.TRACK_TYPE_AUDIO);
    TrackGroup vg = group("video/avc"), ag = group("audio/aac"), tg = group("text/vtt");
    try {
      check(play.allowed(platform, vg) && !play.allowed(ffmpeg, vg), "software MediaCodec not FFmpeg");
      check(play.allowed(platformAudio, ag) && !play.allowed(ffmpegAudio, ag), "hardware audio only");
      check(play.allowed(cap("TextRenderer", C.TRACK_TYPE_TEXT), tg), "text unaffected");
      check(legacy.allowed(ffmpeg, vg) && legacy.preferred(platform, vg, C.FORMAT_HANDLED), "legacy fallback preserved");
      legacy.setRendererDecodePreferences(C.DECODE_SOFTWARE, C.DECODE_SOFTWARE);
      check(!legacy.allowed(platform, vg) && legacy.allowed(ffmpeg, vg), "legacy software remains FFmpeg");
      rejects(() -> new DecoderManager(DecoderMode.AUTO, DecoderMode.AUTO).registerTrackSelector(play),
          IllegalStateException.class, "foreign manager rejected");
      Renderer renderer = (Renderer) Proxy.newProxyInstance(Renderer.class.getClassLoader(),
          new Class<?>[] {Renderer.class}, (p, m, a) -> { throw new AssertionError(m.getName()); });
      ExoPlayer player = (ExoPlayer) Proxy.newProxyInstance(ExoPlayer.class.getClassLoader(),
          new Class<?>[] {ExoPlayer.class}, (p, m, a) -> {
            switch (m.getName()) {
              case "getApplicationLooper": return Looper.myLooper();
              case "getPlaybackState": return Player.STATE_READY;
              case "getRendererCount": return 1;
              case "getRendererType": return C.TRACK_TYPE_VIDEO;
              case "getRenderer": return renderer;
              default: throw new AssertionError(m.getName());
            }
          });
      manager.attach(player);
      manager.selectVideoDecoder(DecoderMode.FFMPEG);
      check(manager.getAudioMode() == DecoderMode.HARDWARE, "audio policy isolated");
      check(!play.allowed(platform, vg) && play.allowed(ffmpeg, vg), "strict FFmpeg renderer");
      check(!play.allowed(wrongType, vg), "renderer type checked");
      check(preload.allowed(ffmpeg, vg) && !preload.allowed(platform, vg), "preload same owner");
      check(video.getDecoderInfos("video/avc", false, false).isEmpty(), "FFmpeg never selects platform codec");
      check(play.preferred(ffmpeg, vg, C.FORMAT_HANDLED)
          && !play.preferred(ffmpeg, vg, C.FORMAT_UNSUPPORTED_DRM), "support not fabricated");
      check(playListener.invalidations == 1 && preloadListener.invalidations == 1, "both invalidated");
      check(playListener.refreshed == renderer, "actual renderer refresh requested");
      manager.selectVideoDecoder(DecoderMode.FFMPEG);
      check(playListener.invalidations == 1, "same mode no-op");
      manager.selectVideoDecoder(DecoderMode.AUTO);
      check(video.getDecoderInfos("video/avc", false, false) == available, "AUTO exact original list");
      check(play.allowed(platform, vg) && play.allowed(ffmpeg, vg)
          && play.preferred(platform, vg, C.FORMAT_HANDLED), "AUTO original preference and fallback");
      manager.selectVideoDecoder(DecoderMode.HARDWARE);
      check(video.getDecoderInfos("video/avc", false, false).equals(Arrays.asList(hw)), "switch back to hardware");
      DecoderManager.ManagedCodecSelector absent = manager.createMediaCodecSelector((m, s, t) -> Arrays.asList(sw), C.TRACK_TYPE_VIDEO);
      check(absent.getDecoderInfos("video/avc", true, true).isEmpty(), "no opposite-mode fallback");
      manager.detach();
      rejects(() -> manager.selectVideoDecoder(DecoderMode.AUTO), IllegalStateException.class, "detached rejects updates");
    } finally {
      play.release(); preload.release(); legacy.release();
    }
    return checks;
  }
}
