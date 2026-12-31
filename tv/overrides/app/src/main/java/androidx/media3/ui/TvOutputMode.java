package androidx.media3.ui;

/** Backend capability, not a mutation of the user's EXO output preference. */
public final class TvOutputMode {
    private TvOutputMode() {}

    /** The rebuildable MPV backend confirms first frames only via TextureView updates. */
    public static boolean useTexture(boolean requestedTexture, boolean mpvOwner) {
        return mpvOwner || requestedTexture;
    }
}
