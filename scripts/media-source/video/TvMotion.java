package androidx.media3.decoder.ffmpeg;

/** One playback family (primary and its preloader), never process-global. */
public final class TvMotion {
    public final int heightLimit;
    private volatile int target;
    private final Runnable invalidate;

    public TvMotion(int targetFps, int heightLimit, Runnable invalidate) {
        if (!valid(targetFps) || heightLimit < 32 || heightLimit > 1080)
            throw new IllegalArgumentException("Invalid motion settings");
        this.heightLimit = heightLimit;
        this.target = targetFps;
        this.invalidate = invalidate;
    }

    public static boolean valid(int fps) { return fps == 0 || fps == 60 || fps == 120; }
    public int targetFps() { return target; }

    // The capture is only for a new playback selection. Avoid an unnecessary
    // player reload when switching between two active interpolation rates.
    public void select(int fps) {
        if (!valid(fps)) throw new IllegalArgumentException("Expected 0, 60, or 120");
        int previous = target;
        target = fps;
        if ((previous == 0) != (fps == 0) && invalidate != null) {
            try {
                invalidate.run();
            } catch (RuntimeException error) {
                target = previous;
                throw error;
            }
        }
    }

    public int effective(float sourceRate, int width, int height) {
        int next = target;
        if (sourceRate >= next || (width > 0 && width < 32) || (height > 0 && height < 32))
            return 0;
        return next;
    }
}
