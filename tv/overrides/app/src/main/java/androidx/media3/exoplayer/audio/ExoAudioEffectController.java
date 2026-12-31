package androidx.media3.exoplayer.audio;

import android.content.Context;
import androidx.media3.common.audio.AudioEffectParameters;
import androidx.media3.common.audio.AudioProcessor;
import androidx.media3.exoplayer.ExoPlayer;
import java.util.Objects;

/** One controller per Exo engine. The effect is in its PCM chain, not a global audio session. */
public final class ExoAudioEffectController {
    private final PcmEffectProcessor processor = new PcmEffectProcessor();
    private ExoPlayer owner;

    public ExoAudioEffectController(Context context) { Objects.requireNonNull(context); }

    public boolean hasApplyError() { return processor.hasApplyError(); }

    public AudioProcessor getProcessor() { return processor; }

    public boolean apply(ExoPlayer player, AudioEffectParameters next) {
        if (owner != null && owner != player) return false;
        owner = Objects.requireNonNull(player);
        return processor.apply(next);
    }

    public void release() {
        // The TV also calls release for "effects off", then reuses the same processor.
        // The renderer thread alone owns/reset its pending audio and negotiated format.
        processor.apply(AudioEffectParameters.DEFAULT);
        owner = null;
    }
}
