package androidx.media3.ui;

import androidx.media3.common.VideoTransform;
import java.util.Objects;

/** Surface identity, not owner equality, determines which output may be cleared. */
final class TvSurfaceBinding<P, S> {
    interface Link<P, S> {
        void attach(P player, S surface);
        void clear(P player, S surface);
    }

    private final Link<P, S> link;
    private P owner;
    private S output;
    private long bindingRevision;
    private float override;
    private VideoTransform transform = VideoTransform.DEFAULT;

    TvSurfaceBinding(Link<P, S> link) {
        this.link = Objects.requireNonNull(link);
    }

    void bind(P next, S nextSurface, boolean canAttach) {
        S target = next != null && canAttach ? nextSurface : null;
        if (next == owner && target == output) return;
        long request = ++bindingRevision;
        if (next != owner) {
            unbind();
            if (request != bindingRevision) return;
            owner = next;
            transform = VideoTransform.DEFAULT;
            override = 0;
        }
        if (target == null) {
            unbind();
            return;
        }
        unbind();
        if (request != bindingRevision) return;
        // Media3 may deliver state changes before attach returns. A nested
        // normal stop must see the current pair, not leave a stale surface.
        output = target;
        try {
            link.attach(next, target);
        } catch (RuntimeException | Error failure) {
            if (request == bindingRevision) output = null;
            throw failure;
        }
    }

    private void unbind() {
        if (output == null) return;
        S previous = output;
        output = null;
        link.clear(owner, previous);
    }

    VideoTransform transform() { return transform; }
    void transform(VideoTransform value) { transform = Objects.requireNonNull(value); }
    float override() { return override; }
    void override(float value) {
        if (!(value >= 0 && Float.isFinite(value))) throw new IllegalArgumentException("Invalid video aspect");
        override = value;
    }

    float ratio(int width, int height, float pixels) {
        if (override > 0) return override;
        float result = height > 0 && width > 0 ? width * pixels / height : 0;
        return result > 0 && Float.isFinite(result) ? result : 0;
    }
}
