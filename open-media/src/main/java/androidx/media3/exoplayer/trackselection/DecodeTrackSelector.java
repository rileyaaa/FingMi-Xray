package androidx.media3.exoplayer.trackselection;

import android.content.Context;

/** Support invalidation of the real Media3 mapping, keeping the user's track overrides intact. */
public class DecodeTrackSelector extends DefaultTrackSelector {
    public DecodeTrackSelector(Context context) { super(context); }

    public void refreshDecoderSelection() {
        invalidate(getParameters());
    }
}
