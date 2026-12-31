package androidx.media3.exoplayer.audio;

import androidx.media3.common.C;
import androidx.media3.common.audio.AudioEffectParameters;
import androidx.media3.common.audio.AudioProcessor;
import androidx.media3.common.audio.PcmSoundStage;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.Objects;

/** Always keep the slot on supported PCM; preview toggles take effect at block boundaries. */
final class PcmEffectProcessor implements AudioProcessor {
    private volatile AudioEffectParameters requested = AudioEffectParameters.DEFAULT;
    private volatile boolean unsupported;
    private AudioEffectParameters active;
    private PcmSoundStage stage;
    private AudioFormat current, pending;
    private ByteBuffer output = EMPTY_BUFFER, storage = EMPTY_BUFFER;
    private boolean ended;

    boolean apply(AudioEffectParameters next) {
        requested = Objects.requireNonNull(next);
        return !unsupported || next == AudioEffectParameters.DEFAULT;
    }

    boolean hasApplyError() { return unsupported && requested != AudioEffectParameters.DEFAULT; }

    @Override public AudioFormat configure(AudioFormat input) {
        boolean supported = (input.encoding == C.ENCODING_PCM_FLOAT || input.encoding == C.ENCODING_PCM_16BIT) &&
                input.channelCount >= 1 && input.channelCount <= 8 && input.sampleRate >= 8000 && input.sampleRate <= 192000;
        pending = supported ? input : null;
        unsupported = !supported;
        return supported ? input : AudioFormat.NOT_SET;
    }

    @Override public boolean isActive() { return pending != null; }

    @Override public void queueInput(ByteBuffer input) {
        if (!input.hasRemaining() || output.hasRemaining()) return;
        if (current == null || ended) throw new IllegalStateException("Inactive effect processor");
        var next = requested;
        if (next != active) {
            stage = new PcmSoundStage(current.sampleRate, current.channelCount, current.encoding, next);
            active = next;
        }
        if (storage.capacity() < input.remaining())
            storage = ByteBuffer.allocateDirect(input.remaining()).order(ByteOrder.nativeOrder());
        storage.clear();
        stage.process(input, storage);
        storage.flip();
        output = storage;
    }

    @Override public ByteBuffer getOutput() {
        var data = output;
        output = EMPTY_BUFFER;
        return data;
    }

    @Override public void queueEndOfStream() { ended = true; }
    @Override public boolean isEnded() { return ended && !output.hasRemaining(); }
    @Override public void flush(StreamMetadata metadata) { flush(); }

    @Override public void flush() {
        output = EMPTY_BUFFER;
        ended = false;
        current = pending;
        stage = null;
        active = null;
    }

    @Override public void reset() {
        pending = null;
        storage = EMPTY_BUFFER;
        unsupported = false;
        flush();
    }
}
