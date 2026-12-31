package androidx.media3.ui.danmaku;

/** TV comments use media-relative milliseconds; RGB input is made opaque at ingestion. */
public final class Danmaku {
    public static final int TYPE_SCROLL = 1, TYPE_BOTTOM = 4, TYPE_TOP = 5, TYPE_REVERSE = 6,
            TYPE_POSITIONED = 7, TYPE_SPECIAL = 8, TYPE_SUBTITLE = 9;
    public final String text;
    public final long timeMs;
    public final float size;
    public final int type;
    public final int color;
    private final int[] colors;
    final float x, y;

    public Danmaku(String text, long timeMs, int type, int color, float size, int[] colors) {
        this(text, timeMs, type, color, size, colors, Float.NaN, Float.NaN);
    }

    private Danmaku(String text, long timeMs, int type, int color, float size, int[] colors, float x, float y) {
        this.x = x;
        this.y = y;
        if (text == null || text.isBlank() || text.length() > 4096 || timeMs < 0 || timeMs > Long.MAX_VALUE / 1000
                || type < 1 || type > 9 || !Float.isFinite(size) || size < 0 || size > 96
                || colors != null && (colors.length < 2 || colors.length > 8)) throw new IllegalArgumentException("Invalid TV comment");
        this.text = text;
        this.timeMs = timeMs;
        this.type = type <= 3 ? TYPE_SCROLL : type;
        this.color = color | 0xff000000;
        this.size = size;
        this.colors = colors == null ? null : colors.clone();
    }

    public Danmaku positioned(String caption, double left, double top) {
        if (!Double.isFinite(left) || !Double.isFinite(top)) throw new IllegalArgumentException("Coordinates");
        return new Danmaku(caption, timeMs, type, color, size, colors,
                (float) Math.max(0d, Math.min(1d, left > 1 ? left / 682d : left)),
                (float) Math.max(0d, Math.min(1d, top > 1 ? top / 438d : top)));
    }

    int[] gradient() { return colors == null ? null : colors.clone(); }
    Danmaku at(long ms) { return new Danmaku(text, ms, type, color, size, colors, x, y); }
}
