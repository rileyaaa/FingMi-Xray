package androidx.media3.transformer;

import androidx.media3.common.C;
import androidx.media3.common.audio.BaseAudioProcessor;
import androidx.media3.common.audio.Pcm16MonoConverter;
import java.nio.ByteBuffer;

/** One continuous resampler per clip. Flush discards the tail; only EOS emits it. */
final class ClipMonoProcessor extends BaseAudioProcessor {
    private final int targetHz;
    private Pcm16MonoConverter converter;

    ClipMonoProcessor(int targetHz) {
        this.targetHz = targetHz;
    }

    @Override protected AudioFormat onConfigure(AudioFormat format) throws UnhandledAudioFormatException {
        try {
            new Pcm16MonoConverter(format, targetHz);
        } catch (IllegalArgumentException e) {
            throw new UnhandledAudioFormatException(format);
        }
        return new AudioFormat(targetHz, 1, C.ENCODING_PCM_16BIT);
    }

    @Override protected void onFlush(StreamMetadata metadata) {
        converter = inputAudioFormat == AudioFormat.NOT_SET ? null : new Pcm16MonoConverter(inputAudioFormat, targetHz);
    }

    @Override public void queueInput(ByteBuffer input) {
        if (!input.hasRemaining()) return;
        byte[] bytes = new byte[input.remaining()];
        input.get(bytes);
        emit(converter.encode(bytes));
    }

    private void emit(byte[] chunk) {
        if (chunk.length > 0) replaceOutputBuffer(chunk.length).put(chunk).flip();
    }

    @Override protected void onQueueEndOfStream() {
        if (converter != null) emit(converter.finish());
    }

    @Override protected void onReset() {
        converter = null;
    }
}
