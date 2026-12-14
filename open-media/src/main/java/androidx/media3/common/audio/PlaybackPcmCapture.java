package androidx.media3.common.audio;

import java.nio.ByteBuffer;
import java.util.Objects;

/**
 * Serialized publication from the decoder into one specific capture. The caller
 * samples ticket() before taking or transforming the playback packet. A seek,
 * stop, output change, or user request issued in between revokes that ticket.
 */
public class PlaybackPcmCapture {
    public enum Status { AVAILABLE, PENDING, PASSTHROUGH, TUNNELING, NATIVE_CAPTURE_UNAVAILABLE, UNSUPPORTED_OUTPUT }

    private volatile Status status = Status.PENDING;
    private BufferedPlaybackPcmCapture client;
    private Object owner, ticket;
    private AudioPcmSource.Stream stream;
    private boolean draining;

    public final Status getStatus() { return status; }

    public final synchronized void changeOutput(Status next) {
        status = Objects.requireNonNull(next);
        stream = null;
        ticket = owner != null && !draining && next == Status.AVAILABLE ? new Object() : null;
    }

    final synchronized boolean capture(BufferedPlaybackPcmCapture caller, Object next) {
        if (client != null && caller != client) return false;
        if (next != null && status != Status.AVAILABLE && status != Status.PENDING) return false;
        if (next == owner) return true;
        client = next == null ? null : caller;
        owner = next;
        draining = false;
        stream = null;
        ticket = next != null && status == Status.AVAILABLE ? new Object() : null;
        return true;
    }

    final synchronized AudioPcmSource.Stream stream(BufferedPlaybackPcmCapture caller) {
        return caller == client ? stream : null;
    }

    final synchronized boolean seal(BufferedPlaybackPcmCapture caller) {
        if (caller != client || draining) return false;
        ticket = null;
        draining = true;
        return true;
    }

    public final synchronized Object ticket() { return ticket; }

    public final synchronized boolean publish(Object receipt, Object period, Object epoch,
                                              int rate, int channels, int encoding, ByteBuffer samples,
                                              long startUs, long endUs) {
        if (receipt == null || receipt != ticket || period == null || epoch == null ||
                !samples.hasRemaining() || endUs <= startUs) return false;
        if (!Pcm16MonoConverter.supports(rate, channels, encoding, samples.remaining())) {
            changeOutput(Status.UNSUPPORTED_OUTPUT);
            return false;
        }
        if (stream == null || !stream.matches(period, epoch, rate, channels, encoding)) {
            stream = new AudioPcmSource.Stream(owner, period, epoch, rate, channels, encoding);
        }
        return stream.queue().offerTimed(samples, startUs, endUs);
    }
}
