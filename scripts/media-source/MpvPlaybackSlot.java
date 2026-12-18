package com.fingmi593.tv;

import androidx.media3.common.C;
import androidx.media3.common.audio.PlaybackPcmCapture;
import androidx.media3.mpvplayer.MpvAndroidOptions;
import androidx.media3.mpvplayer.MpvDecoderMode;

import java.io.IOException;
import java.util.Objects;
import java.util.function.BooleanSupplier;

/**
 * Serial UI owner of one native output. The worker, including its cancellation and
 * PCM callbacks, must finish before another occurrence may claim the same sink.
 * Pending tunes are descriptions, never opened inputs. poll() never waits on join.
 */
final class MpvPlaybackSlot implements AutoCloseable {
    interface Input {
        MpvProgressiveInput bind(String uri, BooleanSupplier owner) throws IOException;

        default MpvProgressiveInput resume(String uri, MpvProgressiveInput initial, BooleanSupplier owner)
                throws IOException { return initial; }

        default void cancelProbe() { }
    }

    private record Request(Object output, String uri, Input input, long startMs, boolean play,
                           MpvDecoderMode decoder, MpvAndroidOptions options) { }

    private final PlaybackPcmCapture capture = new PlaybackPcmCapture();
    private volatile Request wanted;
    private Request bound;
    private MpvPlaybackWorker worker;
    private boolean closed;

    PlaybackPcmCapture capture() { return capture; }

    void tune(Object output, String uri, Input input, long startMs, boolean play,
              MpvDecoderMode decoder, MpvAndroidOptions options) {
        if (closed) throw new IllegalStateException("Player released");
        if (uri == null || uri.isBlank() || (startMs != C.TIME_UNSET &&
                (startMs < 0 || startMs >= 1L << 42)))
            throw new IllegalArgumentException("Invalid playback selection");
        var next = new Request(Objects.requireNonNull(output), uri, Objects.requireNonNull(input),
                startMs, play, Objects.requireNonNull(decoder), Objects.requireNonNull(options));
        retire();
        wanted = next;
    }

    void retire() {
        var old = wanted;
        wanted = null;
        if (old != null) old.input.cancelProbe();
        if (worker != null) worker.close();
        capture.changeOutput(PlaybackPcmCapture.Status.PENDING);
    }

    boolean draining() { return bound != wanted && worker != null && !worker.released(); }

    boolean retaining(Object output) {
        return bound != null && bound.output == output && !worker.released();
    }

    // Do not re-open an ended or failed item. A new tune is always explicit.
    MpvPlaybackWorker poll() throws IOException {
        if (bound == wanted) return worker;
        if (draining()) return null;
        bound = null;
        worker = null;
        var request = wanted;
        if (request == null) return null;
        capture.changeOutput(PlaybackPcmCapture.Status.PENDING);
        BooleanSupplier current = () -> request == wanted;
        try {
            worker = MpvPlaybackWorker.open(request.output, request.uri,
                    uri -> request.input.bind(uri, current),
                    initial -> request.input.resume(request.uri, initial, current),
                    current, request.startMs, request.play, request.decoder, request.options, capture);
            bound = request;
            return worker;
        } catch (IOException | RuntimeException | LinkageError unavailable) {
            if (wanted == request) wanted = null;
            throw unavailable;
        }
    }

    @Override public void close() {
        if (!closed) {
            closed = true;
            retire();
        }
    }
}
