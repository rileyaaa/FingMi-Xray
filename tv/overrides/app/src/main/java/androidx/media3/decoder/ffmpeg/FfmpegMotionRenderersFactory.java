package androidx.media3.decoder.ffmpeg;

import android.content.Context;
import android.os.Handler;

import androidx.media3.common.C;
import androidx.media3.common.DolbyVisionOutputPolicy;
import androidx.media3.common.Format;
import androidx.media3.common.MimeTypes;
import androidx.media3.exoplayer.DecoderManager;
import androidx.media3.exoplayer.DecoderMode;
import androidx.media3.exoplayer.DecoderSelection;
import androidx.media3.exoplayer.DefaultRenderersFactory;
import androidx.media3.exoplayer.ExoPlaybackException;
import androidx.media3.exoplayer.ForwardingRenderer;
import androidx.media3.exoplayer.Renderer;
import androidx.media3.exoplayer.RendererCapabilities;
import androidx.media3.exoplayer.audio.AudioOffloadSupport;
import androidx.media3.exoplayer.audio.AudioRendererEventListener;
import androidx.media3.exoplayer.audio.AudioSink;
import androidx.media3.exoplayer.audio.ForwardingAudioSink;
import androidx.media3.exoplayer.audio.MediaCodecAudioRenderer;
import androidx.media3.exoplayer.mediacodec.MediaCodecInfo;
import androidx.media3.exoplayer.mediacodec.MediaCodecSelector;
import androidx.media3.exoplayer.mediacodec.MediaCodecUtil;
import androidx.media3.exoplayer.video.MediaCodecVideoRenderer;
import androidx.media3.exoplayer.video.VideoRendererEventListener;

import java.util.ArrayList;
import java.util.List;
import java.util.Objects;

/**
 * Explicit codec lanes force an actual renderer transition on a mode change.
 * The unfiltered platform lane and open FFmpeg remain available as fallbacks.
 * Media3's first handled renderer wins; never advertise a codec that cannot
 * decode the stream or ask software to process protected input.
 */
public class FfmpegMotionRenderersFactory extends DefaultRenderersFactory {
    private DecoderManager manager = new DecoderManager(DecoderMode.AUTO, DecoderMode.AUTO);
    private final TvMotion motion;
    private volatile boolean passthrough, runtime, retainCodec;
    private volatile int dolbyVision = DolbyVisionOutputPolicy.AUTO;

    public FfmpegMotionRenderersFactory(Context context, int target, int height, boolean enabled) {
        super(context);
        motion = new TvMotion(enabled ? target : 0, height, this::refresh);
    }

    private void refresh() {
        if (runtime) manager.refresh();
    }

    public void setDecoderManager(DecoderManager manager) { this.manager = Objects.requireNonNull(manager); }

    public FfmpegMotionRenderersFactory setEnableRuntimeUpdates(boolean enabled) {
        runtime = enabled;
        return this;
    }

    public void setAudioPassthroughEnabled(boolean enabled) {
        if (enabled != passthrough) {
            passthrough = enabled;
            refresh();
        }
    }

    public void setDolbyVisionOutputPolicy(@DolbyVisionOutputPolicy.Mode int policy) {
        if (dolbyVision != policy) {
            dolbyVision = DolbyVisionOutputPolicy.require(policy);
            refresh();
        }
    }

    /**
     * Honor the request through public Media3's eligible detached/placeholder
     * output. This keeps codec continuity, not a proprietary SurfaceControl
     * buffer copy. Never duplicate a protected picture in a Java buffer.
     */
    public void setEnableSurfaceControlFrameRetention(boolean enabled) { retainCodec = enabled; }

    private final class PlatformVideo extends MediaCodecVideoRenderer {
        private final Context context;

        PlatformVideo(Context context, MediaCodecVideoRenderer.Builder builder) {
            super(builder);
            this.context = context;
        }

        @Override protected boolean shouldUseDetachedSurface(MediaCodecInfo codec) {
            return retainCodec && super.shouldUseDetachedSurface(codec);
        }

        @Override protected boolean shouldUsePlaceholderSurface(MediaCodecInfo codec) {
            return retainCodec && super.shouldUsePlaceholderSurface(codec);
        }

        @Override protected List<MediaCodecInfo> getDecoderInfos(MediaCodecSelector selector, Format format,
                boolean secure) throws MediaCodecUtil.DecoderQueryException {
            int policy = dolbyVision;
            if (policy == DolbyVisionOutputPolicy.AUTO || !MimeTypes.VIDEO_DOLBY_VISION.equals(format.sampleMimeType))
                return super.getDecoderInfos(selector, format, secure);
            boolean tunneled = getState() != Renderer.STATE_DISABLED && getConfiguration().tunneling;
            List<MediaCodecInfo> infos = policy == DolbyVisionOutputPolicy.ASSUME_UNSUPPORTED
                    ? MediaCodecUtil.getAlternativeDecoderInfos(selector, format, secure, tunneled)
                    : MediaCodecUtil.getDecoderInfosSoftMatch(selector, format, secure, tunneled);
            if (infos.isEmpty()) return super.getDecoderInfos(selector, format, secure);
            return MediaCodecUtil.getDecoderInfosSortedByFormatSupport(context, infos, format);
        }
    }

    private MediaCodecSelector select(MediaCodecSelector selector, DecoderMode lane, boolean video) {
        return (mime, secure, tunneling) -> {
            List<MediaCodecInfo> result = new ArrayList<>();
            for (MediaCodecInfo info : selector.getDecoderInfos(mime, secure, tunneling))
                if (DecoderSelection.codec(lane, info.hardwareAccelerated, info.softwareOnly)) result.add(info);
            // A named preference only reorders the decoder candidates already admitted
            // by MIME, secure/tunnel support and hardware/software lane.
            String preferred=manager.preferredDecoderName(video?C.TRACK_TYPE_VIDEO:C.TRACK_TYPE_AUDIO);
            if(!preferred.isEmpty())result.sort(java.util.Comparator.comparingInt(info->preferred.equals(info.name)?0:1));
            return result;
        };
    }

    private final class Sink extends ForwardingAudioSink {
        Sink(AudioSink output) { super(output); }

        private boolean allowed(Format format) {
            return MimeTypes.AUDIO_RAW.equals(format.sampleMimeType)
                    || (passthrough && manager.getAudioMode() == DecoderMode.AUTO);
        }

        @Override public boolean supportsFormat(Format format) {
            return allowed(format) && super.supportsFormat(format);
        }
        @Override public int getFormatSupport(Format format) {
            return allowed(format) ? super.getFormatSupport(format) : AudioSink.SINK_FORMAT_UNSUPPORTED;
        }
        @Override public AudioOffloadSupport getFormatOffloadSupport(Format format) {
            return allowed(format) ? super.getFormatOffloadSupport(format) : AudioOffloadSupport.DEFAULT_UNSUPPORTED;
        }
    }

    private final class Lane extends ForwardingRenderer implements RendererCapabilities {
        private final Renderer platform;
        private final RendererCapabilities actual, extension;
        private final DecoderMode mode;
        private final boolean video, prefer;

        Lane(Renderer platform, Renderer extension, DecoderMode mode, boolean prefer) {
            super(platform);
            this.platform = platform;
            actual = platform.getCapabilities();
            this.extension = extension == null ? null : extension.getCapabilities();
            this.mode = mode;
            this.prefer = prefer;
            video = platform.getTrackType() == C.TRACK_TYPE_VIDEO;
        }

        @Override public RendererCapabilities getCapabilities() { return this; }
        @Override public int supportsFormat(Format format) throws ExoPlaybackException {
            if (!(video ? MimeTypes.isVideo(format.sampleMimeType) : MimeTypes.isAudio(format.sampleMimeType)))
                return RendererCapabilities.create(C.FORMAT_UNSUPPORTED_TYPE);
            boolean secure = format.cryptoType != C.CRYPTO_TYPE_NONE || format.drmInitData != null;
            boolean ff = !secure && extension != null &&
                    RendererCapabilities.getFormatSupport(extension.supportsFormat(format)) == C.FORMAT_HANDLED;
            boolean compensate = video && motion.effective(format.frameRate, format.width, format.height) > 0;
            DecoderMode target = manager.selection().choice(video, secure, compensate, ff);
            if (target == DecoderMode.FFMPEG || target == DecoderMode.AUTO && prefer && ff ||
                    mode != DecoderMode.AUTO && mode != target)
                return RendererCapabilities.create(C.FORMAT_UNSUPPORTED_SUBTYPE);
            return actual.supportsFormat(format);
        }

        @Override public int supportsMixedMimeTypeAdaptation() throws ExoPlaybackException {
            return actual.supportsMixedMimeTypeAdaptation();
        }
        @Override public void setListener(RendererCapabilities.Listener listener) {
            actual.setListener(unused -> listener.onRendererCapabilitiesChanged(this));
        }
        @Override public void clearListener() { actual.clearListener(); }
    }

    @Override protected void buildVideoRenderers(Context context, int extensionMode, MediaCodecSelector codecs,
            boolean fallback, Handler handler, VideoRendererEventListener events, long join, ArrayList<Renderer> out) {
        TvVideoRenderer software = extensionMode == EXTENSION_RENDERER_MODE_OFF ? null :
                new TvVideoRenderer(join, handler, events, MAX_DROPPED_VIDEO_FRAME_COUNT_TO_NOTIFY, motion);
        for (DecoderMode mode : new DecoderMode[]{DecoderMode.HARDWARE, DecoderMode.SOFTWARE, DecoderMode.AUTO}) {
            MediaCodecVideoRenderer renderer = new PlatformVideo(context, new MediaCodecVideoRenderer.Builder(context)
                    .setMediaCodecSelector(select(codecs, mode, true)).setCodecAdapterFactory(getCodecAdapterFactory())
                    .setAllowedJoiningTimeMs(join).setEnableDecoderFallback(fallback)
                    .setEventHandler(handler).setEventListener(events)
                    .setMaxDroppedFramesToNotify(MAX_DROPPED_VIDEO_FRAME_COUNT_TO_NOTIFY));
            out.add(new Lane(renderer, software, mode, extensionMode == EXTENSION_RENDERER_MODE_PREFER));
        }
        if (software != null) out.add(software);
    }

    @Override protected Renderer buildSecondaryVideoRenderer(Renderer primary, Context context, int extensionMode,
            MediaCodecSelector codecs, boolean fallback, Handler handler, VideoRendererEventListener events, long join) {
        if (!(primary instanceof Lane lane) || !lane.video) return null;
        return super.buildSecondaryVideoRenderer(lane.platform, context, extensionMode, select(codecs, lane.mode, true),
                fallback, handler, events, join);
    }

    @Override protected void buildAudioRenderers(Context context, int extensionMode, MediaCodecSelector codecs,
            boolean fallback, AudioSink output, Handler handler, AudioRendererEventListener events, ArrayList<Renderer> out) {
        AudioSink sink = new Sink(output);
        Renderer software = extensionMode == EXTENSION_RENDERER_MODE_OFF ? null :
                new FfmpegAudioRenderer(handler, events, sink);
        for (DecoderMode mode : new DecoderMode[]{DecoderMode.HARDWARE, DecoderMode.SOFTWARE, DecoderMode.AUTO}) {
            MediaCodecAudioRenderer renderer = new MediaCodecAudioRenderer(context, getCodecAdapterFactory(),
                    select(codecs, mode, false), fallback, handler, events, sink);
            out.add(new Lane(renderer, software, mode, extensionMode == EXTENSION_RENDERER_MODE_PREFER));
        }
        if (software != null) out.add(software);
    }
}
