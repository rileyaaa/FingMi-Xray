package androidx.media3.decoder.ffmpeg;

import android.os.Handler;
import android.view.Surface;

import androidx.media3.common.C;
import androidx.media3.common.Format;
import androidx.media3.common.MimeTypes;
import androidx.media3.decoder.CryptoConfig;
import androidx.media3.decoder.DecoderException;
import androidx.media3.decoder.VideoDecoderOutputBuffer;
import androidx.media3.exoplayer.RendererCapabilities;
import androidx.media3.exoplayer.video.DecoderVideoRenderer;
import androidx.media3.exoplayer.video.VideoRendererEventListener;

/** Exo software fallback for clear SDR only. Prefer platform codecs for HDR and secure output. */
public final class TvVideoRenderer extends DecoderVideoRenderer {
    private volatile TvVideoDecoder active;
    public final TvMotion motion;
    private int mode = C.VIDEO_OUTPUT_MODE_NONE;

    public TvVideoRenderer(long joinMs, Handler handler, VideoRendererEventListener listener, int threshold) {
        this(joinMs, handler, listener, threshold, new TvMotion(0, 480, null));
    }

    public TvVideoRenderer(long joinMs, Handler handler, VideoRendererEventListener listener, int threshold, TvMotion motion) {
        super(joinMs, handler, listener, threshold);
        this.motion = java.util.Objects.requireNonNull(motion);
    }

    public boolean isDecoding() { return active != null; }

    @Override public String getName() { return "FingMi-FFmpeg-video"; }

    @Override public int supportsFormat(Format format) {
        if (!MimeTypes.isVideo(format.sampleMimeType)) return RendererCapabilities.create(C.FORMAT_UNSUPPORTED_TYPE);
        if (format.cryptoType != C.CRYPTO_TYPE_NONE || format.drmInitData != null)
            return RendererCapabilities.create(C.FORMAT_UNSUPPORTED_DRM);
        if (format.colorInfo != null && (format.colorInfo.colorTransfer == C.COLOR_TRANSFER_ST2084
                || format.colorInfo.colorTransfer == C.COLOR_TRANSFER_HLG))
            return RendererCapabilities.create(C.FORMAT_UNSUPPORTED_SUBTYPE);
        if (format.width > 8192 || format.height > 8192 || (long) format.width * format.height > 4096 * 2304)
            return RendererCapabilities.create(C.FORMAT_UNSUPPORTED_SUBTYPE);
        return RendererCapabilities.create(TvVideoFrames.codec(format.sampleMimeType) != 0
                ? C.FORMAT_HANDLED : C.FORMAT_UNSUPPORTED_SUBTYPE);
    }

    @Override protected TvVideoDecoder createDecoder(Format format, CryptoConfig crypto) throws DecoderException {
        if (crypto != null || format.cryptoType != C.CRYPTO_TYPE_NONE || format.drmInitData != null)
            throw new DecoderException("Requires a secure MediaCodec path");
        active = new TvVideoDecoder(format, motion);
        active.outputMode(mode);
        return active;
    }

    @Override protected void renderOutputBufferToSurface(VideoDecoderOutputBuffer frame, Surface surface)
            throws DecoderException {
        try {
            if (!surface.isValid() || !TvVideoFrames.draw(surface, frame.data, frame.width, frame.height, frame.colorspace))
                throw new DecoderException("Video Surface unavailable");
        } finally {
            frame.release();
        }
    }

    @Override protected void setDecoderOutputMode(int output) {
        mode = output;
        if (active != null) active.outputMode(mode);
    }

    @Override protected void releaseDecoder() {
        try { super.releaseDecoder(); }
        finally { active = null; }
    }
}
