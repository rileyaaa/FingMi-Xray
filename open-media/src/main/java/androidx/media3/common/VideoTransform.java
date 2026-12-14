package androidx.media3.common;

/** Extra TV command scaling. The aspect and resize mode remain owned by the content frame. */
public final class VideoTransform {
    public static final float MAX_SCALE = 10000f;
    public static final VideoTransform DEFAULT = new VideoTransform(1, 1, 0, 0);
    public final float scaleX, scaleY, panX, panY;

    public VideoTransform(float scaleX, float scaleY, float panX, float panY) {
        if (!(scaleX > 0 && scaleX <= MAX_SCALE && scaleY > 0 && scaleY <= MAX_SCALE)
                || !Float.isFinite(panX) || !Float.isFinite(panY)) throw new IllegalArgumentException("Invalid video transform");
        this.scaleX = scaleX;
        this.scaleY = scaleY;
        this.panX = panX;
        this.panY = panY;
    }
}
