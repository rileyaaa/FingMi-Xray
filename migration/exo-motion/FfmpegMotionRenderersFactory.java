// SPDX-License-Identifier: Apache-2.0
package androidx.media3.decoder.ffmpeg;

import android.content.Context;
import android.os.Handler;
import androidx.media3.common.util.UnstableApi;
import androidx.media3.exoplayer.DefaultRenderersFactory;
import androidx.media3.exoplayer.Renderer;
import androidx.media3.exoplayer.mediacodec.MediaCodecSelector;
import androidx.media3.exoplayer.video.VideoRendererEventListener;
import java.util.ArrayList;

/** Configures each actual FFmpeg video renderer; leaves codec selection and other renderers alone. */
@UnstableApi
public class FfmpegMotionRenderersFactory extends DefaultRenderersFactory {
  private final int initialTargetFps;
  private final int maxDimension;
  private boolean runtimeUpdates;

  public FfmpegMotionRenderersFactory(Context context, int fps, int maxDimension, boolean enabled) {
    super(context);
    if (!FfmpegMotionControl.validTarget(fps) || fps == 0 || maxDimension < 8 || maxDimension > 4096)
      throw new IllegalArgumentException("Invalid Motion configuration");
    initialTargetFps = enabled ? fps : 0;
    this.maxDimension = maxDimension;
  }

  public final FfmpegMotionRenderersFactory setEnableRuntimeUpdates(boolean enabled) {
    runtimeUpdates = enabled;
    return this;
  }

  @Override
  protected void buildVideoRenderers(Context context, @ExtensionRendererMode int extensionRendererMode,
      MediaCodecSelector selector, boolean fallback, Handler handler,
      VideoRendererEventListener listener, long joiningMs, ArrayList<Renderer> out) {
    int first = out.size();
    super.buildVideoRenderers(context, extensionRendererMode, selector, fallback, handler,
        listener, joiningMs, out);
    for (int i = first; i < out.size(); i++) {
      if (out.get(i) instanceof FfmpegVideoRenderer)
        ((FfmpegVideoRenderer) out.get(i)).configureMotion(initialTargetFps, maxDimension, runtimeUpdates);
    }
  }
}
