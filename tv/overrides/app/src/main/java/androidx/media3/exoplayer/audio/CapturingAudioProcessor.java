package androidx.media3.exoplayer.audio;

import androidx.media3.common.C;
import androidx.media3.common.Player;
import androidx.media3.common.Timeline;
import androidx.media3.common.audio.AudioProcessor;
import androidx.media3.common.audio.PlaybackPcmCapture;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.Objects;

/**
 * Record only consumed, pre-effect PCM frames under the current Media3 period.
 * This wraps the TV equalizer in the existing Exo AudioProcessor slot. It
 * neither redirects playback nor takes ownership of the equalizer's output.
 */
public final class CapturingAudioProcessor extends PlaybackPcmCapture implements AudioProcessor {
    private final AudioProcessor effect;
    private Player player;
    private volatile Object visiblePeriod;
    private Object period, epoch;
    private AudioFormat pending, input;
    private boolean pendingEffect, activeEffect, end;
    private long frames, baseUs;
    private ByteBuffer copy = EMPTY_BUFFER, ready = EMPTY_BUFFER;

    public CapturingAudioProcessor(AudioProcessor effect) { this.effect = Objects.requireNonNull(effect); }

    public void bindToPlayer(Player player) {
        if (this.player == player) return;
        if (this.player != null) throw new IllegalStateException("Processor already bound");
        this.player = Objects.requireNonNull(player);
        player.addListener(new Player.Listener() {
            @Override public void onTimelineChanged(Timeline timeline, int reason) { updatePeriod(); }
            @Override public void onPositionDiscontinuity(Player.PositionInfo oldInfo, Player.PositionInfo newInfo,
                                                          int reason) { updatePeriod(); }
        });
        updatePeriod();
    }

    private void updatePeriod() {
        Timeline timeline = player.getCurrentTimeline();
        int index = player.getCurrentPeriodIndex();
        visiblePeriod = index < 0 || index >= timeline.getPeriodCount() ? null : timeline.getUidOfPeriod(index);
    }

    @Override public AudioFormat configure(AudioFormat format) throws UnhandledAudioFormatException {
        AudioFormat processed = effect.configure(format);
        pendingEffect = effect.isActive();
        pending = format;
        return pendingEffect ? processed : format;
    }

    @Override public boolean isActive() { return pending != null; }

    @Override public void flush(StreamMetadata stream) {
        changeOutput(Status.PENDING);
        ready = EMPTY_BUFFER;
        frames = 0;
        end = false;
        activeEffect = pendingEffect;
        input = pending;
        if (activeEffect) effect.flush(stream);
        epoch = new Object();
        baseUs = stream.positionOffsetUs;
        period = stream.periodUid != null ? stream.periodUid : visiblePeriod;
        if (input == null) return;
        if (input.bytesPerFrame <= 0 || input.sampleRate <= 0) changeOutput(Status.UNSUPPORTED_OUTPUT);
        else if (baseUs != C.TIME_UNSET && period != null) changeOutput(Status.AVAILABLE);
    }

    @Override public void flush() { flush(StreamMetadata.DEFAULT); }

    @Override public void queueInput(ByteBuffer buffer) {
        if (!buffer.hasRemaining()) return;
        if (input == null || end) throw new IllegalStateException("Unconfigured or ended audio stream");
        var receipt = ticket();
        ByteBuffer original = receipt == null ? null : buffer.asReadOnlyBuffer();
        int start = buffer.position();
        if (activeEffect) {
            effect.queueInput(buffer);
        } else {
            if (ready.hasRemaining()) return;
            if (copy.capacity() < buffer.remaining())
                copy = ByteBuffer.allocateDirect(buffer.remaining()).order(ByteOrder.nativeOrder());
            copy.clear();
            copy.put(buffer);
            copy.flip();
            ready = copy;
        }
        int bytes = buffer.position() - start;
        if (bytes == 0) return;
        if (input.bytesPerFrame <= 0 || bytes % input.bytesPerFrame != 0) {
            changeOutput(Status.UNSUPPORTED_OUTPUT);
            return;
        }
        long first = frames;
        frames += bytes / input.bytesPerFrame;
        if (original == null || period == null || !period.equals(visiblePeriod)) return;
        original.limit(start + bytes);
        publish(receipt, period, epoch, input.sampleRate, input.channelCount, input.encoding,
                original, timestamp(first), timestamp(frames));
    }

    private long timestamp(long frame) {
        return baseUs + frame / input.sampleRate * 1_000_000L + frame % input.sampleRate * 1_000_000L / input.sampleRate;
    }

    @Override public ByteBuffer getOutput() {
        if (activeEffect) return effect.getOutput();
        var output = ready;
        ready = EMPTY_BUFFER;
        return output;
    }

    @Override public long getDurationAfterProcessorApplied(long durationUs) {
        return activeEffect ? effect.getDurationAfterProcessorApplied(durationUs) : durationUs;
    }

    @Override public void queueEndOfStream() {
        if (activeEffect) effect.queueEndOfStream();
        end = true;
    }

    @Override public boolean isEnded() { return end && (activeEffect ? effect.isEnded() : !ready.hasRemaining()); }

    @Override public void reset() {
        changeOutput(Status.PENDING);
        copy = ready = EMPTY_BUFFER;
        pending = input = null;
        epoch = period = null;
        activeEffect = pendingEffect = end = false;
        effect.reset();
    }
}
