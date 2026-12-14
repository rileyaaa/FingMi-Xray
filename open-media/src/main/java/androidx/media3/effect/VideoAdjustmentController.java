package androidx.media3.effect;

import android.content.Context;
import android.opengl.GLES20;
import androidx.media3.common.Effect;
import androidx.media3.common.VideoFrameProcessingException;
import androidx.media3.common.util.GlProgram;
import androidx.media3.common.util.GlUtil;
import androidx.media3.common.util.Size;
import androidx.media3.exoplayer.ExoPlayer;
import java.util.List;
import java.util.Objects;
import java.util.function.Consumer;

/** Public ExoPlayer video pipeline. Never queue a shader on protected or tunneled output. */
public final class VideoAdjustmentController {
    public static final int SUPPORTED = 0, DRM = 1, TUNNEL = 2;
    private final Consumer<List<Effect>> apply;
    private VideoAdjustment active;

    public VideoAdjustmentController(Consumer<List<Effect>> apply) {
        this.apply = Objects.requireNonNull(apply);
    }

    public static int support(ExoPlayer player) {
        var item = player.getCurrentMediaItem();
        var video = player.getVideoFormat();
        if ((item != null && item.localConfiguration != null && item.localConfiguration.drmConfiguration != null)
                || (video != null && video.drmInitData != null)) return DRM;
        if (player.isTunnelingEnabled()) return TUNNEL;
        return SUPPORTED;
    }

    public void setAdjustment(VideoAdjustment value, boolean playing) {
        if (value.neutral()) {
            clear();
            return;
        }
        if (playing && value.equals(active)) return;
        apply.accept(List.of(new Filter(value)));
        active = value;
    }

    public void clear() {
        if (active != null) apply.accept(List.of());
        active = null;
    }

    private static final class Filter implements GlEffect {
        private final VideoAdjustment value;
        Filter(VideoAdjustment value) { this.value = value; }

        @Override public GlShaderProgram toGlShaderProgram(Context context, boolean useHdr)
                throws VideoFrameProcessingException {
            return new Program(value, useHdr);
        }
    }

    private static final class Program extends BaseGlShaderProgram {
        private final GlProgram program;
        Program(VideoAdjustment value, boolean useHdr) throws VideoFrameProcessingException {
            super(useHdr, 1);
            try {
                program = new GlProgram(VideoAdjustment.VERTEX, VideoAdjustment.FRAGMENT);
                program.setBufferAttribute("aPosition", GlUtil.getNormalizedCoordinateBounds(), 4);
                program.setFloatsUniform("uTone", value.tone());
                program.setFloatsUniform("uTint", value.tint());
                program.setFloatsUniform("uEdge", value.edge());
            } catch (GlUtil.GlException failure) {
                throw new VideoFrameProcessingException(failure);
            }
        }

        @Override public Size configure(int width, int height) {
            if (width <= 0 || height <= 0) throw new IllegalArgumentException("Invalid frame");
            program.setFloatsUniform("uPixel", new float[]{1f / width, 1f / height});
            return new Size(width, height);
        }

        @Override public void drawFrame(int textureId, long timeUs) throws VideoFrameProcessingException {
            try {
                program.use();
                program.setSamplerTexIdUniform("uSource", textureId, 0);
                program.bindAttributesAndUniforms();
                GLES20.glDrawArrays(GLES20.GL_TRIANGLE_STRIP, 0, 4);
                GlUtil.checkGlError();
            } catch (GlUtil.GlException failure) {
                throw new VideoFrameProcessingException(failure, timeUs);
            }
        }

        @Override public void release() throws VideoFrameProcessingException {
            try {
                super.release();
            } finally {
                try {
                    program.delete();
                } catch (GlUtil.GlException failure) {
                    throw new VideoFrameProcessingException(failure);
                }
            }
        }
    }
}
