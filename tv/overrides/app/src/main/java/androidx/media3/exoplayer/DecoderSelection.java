package androidx.media3.exoplayer;

import java.util.Objects;

/**
 * One policy for the owner's renderer group. Never reserve clear-only output
 * for protected content. A missing requested codec keeps the ordinary path.
 */
public final class DecoderSelection {
    private volatile DecoderMode audio;
    private volatile DecoderMode video;
    private final Runnable invalidate;

    public DecoderSelection(DecoderMode audio, DecoderMode video, Runnable invalidate) {
        this.audio = Objects.requireNonNull(audio);
        this.video = Objects.requireNonNull(video);
        this.invalidate = Objects.requireNonNull(invalidate);
    }

    public DecoderMode audio() { return audio; }
    public DecoderMode video() { return video; }

    public synchronized void select(boolean picture, DecoderMode mode) {
        Objects.requireNonNull(mode);
        DecoderMode old = picture ? video : audio;
        if (mode == old) return;
        if (picture) video = mode;
        else audio = mode;
        try {
            invalidate.run();
        } catch (RuntimeException failure) {
            if (picture) video = old;
            else audio = old;
            throw failure;
        }
    }

    public DecoderMode choice(boolean picture, boolean protectedContent, boolean motion, boolean ffmpeg) {
        if (protectedContent) return DecoderMode.AUTO;
        DecoderMode wanted = picture ? video : audio;
        if (picture && motion && ffmpeg) return DecoderMode.FFMPEG;
        return wanted == DecoderMode.FFMPEG && !ffmpeg ? DecoderMode.AUTO : wanted;
    }

    public static boolean codec(DecoderMode lane, boolean hardware, boolean software) {
        return lane == DecoderMode.AUTO || lane == DecoderMode.HARDWARE && hardware
                || lane == DecoderMode.SOFTWARE && software;
    }
}
