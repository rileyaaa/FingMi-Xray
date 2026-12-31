package androidx.media3.exoplayer.trackselection;

import android.content.Context;

import androidx.media3.common.MediaItem;
import androidx.media3.common.TrackSelectionOverride;
import androidx.media3.common.Tracks;

/** Invalidate Media3's mapping without mutating saved user overrides. */
public class DecodeTrackSelector extends DefaultTrackSelector {
    private final PreloadAudioTrackSelection preload;

    public DecodeTrackSelector(Context context) { this(context, null); }

    DecodeTrackSelector(Context context, PreloadAudioTrackSelection preload) {
        super(context);
        this.preload = preload;
    }

    public void refreshDecoderSelection() { invalidate(getParameters()); }

    TrackSelectionOverride preloadChoice(MediaItem owner, Tracks tracks) {
        return preload == null ? null : preload.resolve(owner, tracks);
    }

    @Override public void release() {
        if (preload != null) preload.unregister(this);
        super.release();
    }
}
