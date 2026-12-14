package androidx.media3.exoplayer.text;

import androidx.media3.common.text.CueGroup;

/** Render a second independent stream without replacing the Player's main cues. */
public final class SecondaryTextOutput implements TextOutput {
    private TextOutput listener;
    private CueGroup current = CueGroup.EMPTY_TIME_ZERO;

    public void bind(TextOutput listener) {
        if (this.listener == listener) return;
        if (this.listener != null) this.listener.onCues(CueGroup.EMPTY_TIME_ZERO);
        this.listener = listener;
        if (listener != null) listener.onCues(current);
    }

    public void clear() { onCues(CueGroup.EMPTY_TIME_ZERO); }

    @Override public void onCues(CueGroup cues) {
        current = cues;
        if (listener != null) listener.onCues(cues);
    }
}
