package androidx.media3.decoder.ffmpeg;

import android.content.Context;
import android.os.Handler;
import android.os.Looper;

import androidx.media3.common.audio.AudioProcessor;
import androidx.media3.exoplayer.DecoderManager;
import androidx.media3.exoplayer.Renderer;
import androidx.media3.exoplayer.audio.AudioRendererEventListener;
import androidx.media3.exoplayer.audio.AudioSink;
import androidx.media3.exoplayer.audio.DefaultAudioSink;
import androidx.media3.exoplayer.audio.TvAudioOutput;
import androidx.media3.exoplayer.libass.LibassPlaybackSession;
import androidx.media3.exoplayer.mediacodec.MediaCodecSelector;
import androidx.media3.exoplayer.text.TextOutput;
import androidx.media3.exoplayer.text.TextRenderer;
import java.util.ArrayList;

/** One renderer factory shared by the public Media3 preload manager and its player.
 * The separate disk preloader requests capability discovery without a view or tap. */
public final class OpenTvRenderers extends FfmpegMotionRenderersFactory {
    private final TvAudioOutput audioOutput = new TvAudioOutput();
    private final AudioProcessor tap;
    private final LibassPlaybackSession captions;
    private final TextOutput secondary;

    public OpenTvRenderers(Context context, AudioProcessor tap, TextOutput secondary,
                            LibassPlaybackSession captions, DecoderManager decoder,
                            int motionFps, boolean prewarm, boolean passthrough, int dolbyPolicy) {
        super(context, motionFps == 0 ? 60 : motionFps, 480, motionFps != 0);
        this.tap = tap;
        this.captions = captions;
        this.secondary = secondary;
        if (decoder != null) setDecoderManager(decoder);
        setEnableDecoderFallback(decoder != null);
        setEnableSurfaceControlFrameRetention(true);
        setExtensionRendererMode(EXTENSION_RENDERER_MODE_ON);
        setAudioPassthroughEnabled(passthrough);
        setDolbyVisionOutputPolicy(dolbyPolicy);
        setEnableRuntimeUpdates(decoder != null);
        experimentalSetEnableMediaCodecVideoRendererPrewarming(prewarm);
    }

    public TvAudioOutput audioOutput() { return audioOutput; }

    @Override protected AudioSink buildAudioSink(Context context, boolean floating, boolean trackParams) {
        DefaultAudioSink.Builder builder = new DefaultAudioSink.Builder(context)
                .setEnableFloatOutput(floating).setEnableAudioOutputPlaybackParameters(trackParams);
        if (tap != null) builder.setAudioProcessors(new AudioProcessor[]{tap});
        AudioSink sink = builder.build();
        return tap == null ? sink : audioOutput.attach(sink);
    }

    @Override protected void buildAudioRenderers(Context context, int extension, MediaCodecSelector selector,
            boolean fallback, AudioSink sink, Handler handler, AudioRendererEventListener listener,
            ArrayList<Renderer> out) {
        super.buildAudioRenderers(context, extension, selector, false, sink, handler, listener, out);
    }

    @Override protected void buildMiscellaneousRenderers(Context context, Handler handler,
            int extension, ArrayList<Renderer> out) {
        super.buildMiscellaneousRenderers(context, handler, extension, out);
        if (captions != null && captions.isAvailable()) out.add(captions.createClockRenderer());
    }

    @Override protected void buildTextRenderers(Context context, TextOutput primary, Looper looper,
            int extension, ArrayList<Renderer> out) {
        int first = out.size();
        super.buildTextRenderers(context, primary, looper, extension, out);
        if (captions != null)
            for (int i = first; i < out.size(); i++) out.set(i, captions.timedText(out.get(i), false));
        if (secondary != null) {
            var other = new TextRenderer(secondary, looper);
            out.add(captions == null ? other : captions.timedText(other, true));
        }
    }
}
