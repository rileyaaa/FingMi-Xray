package com.fongmi.android.tv.probe;

import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.util.concurrent.atomic.AtomicLong;

/** Optional fixture reader with no player-pointer or borrowed PCM memory. */
public final class MpvPcmReader implements AutoCloseable {
    public static final int PCM_S16 = 1, PCM_F32 = 2;
    private static final int HEADER = 63, MAX_PAYLOAD = 65536;
    private final AtomicLong id;

    private MpvPcmReader(long id) { this.id = new AtomicLong(id); }
    static MpvPcmReader open(long id) { return id > 0 ? new MpvPcmReader(id) : null; }

    /** Nonblocking: null during contention, transitions or before data arrives. */
    public Packet poll() {
        final long owner = id.get();
        if (owner == 0) return null;
        final Packet packet = decode(owner, nRead(owner));
        return isCurrent(packet) ? packet : null;
    }

    /** Revalidate when a worker publishes a packet it previously pulled. */
    public boolean isCurrent(Packet packet) {
        if (packet == null) return false;
        final long owner = id.get();
        return owner > 0 && packet.owner == owner && nIsCurrent(owner) && id.get() == owner;
    }

    boolean isActive() {
        final long owner = id.get();
        return owner > 0 && nMayPoll(owner) && id.get() == owner;
    }

    Packet pollTail() {
        final long owner = id.get();
        if (owner == 0) return null;
        final Packet packet = decode(owner, nRead(owner));
        return packet != null && tailCurrent(packet) ? packet : null;
    }

    boolean beginDrain() {
        final long owner = id.get();
        return owner > 0 && nBeginDrain(owner) && id.get() == owner;
    }

    boolean drained() {
        final long owner = id.get();
        return owner > 0 && nDrained(owner) && id.get() == owner;
    }

    boolean tailCurrent(Packet packet) {
        final long owner = id.get();
        return owner > 0 && (packet == null || packet.owner == owner) &&
                nTailCurrent(owner) && id.get() == owner;
    }

    @Override public void close() {
        final long owner = id.getAndSet(0);
        if (owner != 0) nClose(owner);
    }

    static Packet decode(long owner, byte[] owned) {
        if (owner <= 0 || owned == null || owned.length < HEADER || owned.length > HEADER + MAX_PAYLOAD) return null;
        final ByteBuffer header = ByteBuffer.wrap(owned).order(ByteOrder.BIG_ENDIAN);
        if (header.get() != 1) return null;
        final long media = header.getLong(), entry = header.getLong(), seek = header.getLong();
        final int track = header.getInt();
        final long epoch = Integer.toUnsignedLong(header.getInt());
        final int format = Byte.toUnsignedInt(header.get()), channels = Byte.toUnsignedInt(header.get());
        final int rate = header.getInt(), frames = header.getInt();
        final long start = header.getLong(), end = header.getLong();
        final int size = header.getInt(), width = format == PCM_S16 ? 2 : format == PCM_F32 ? 4 : 0;
        if (media <= 0 || entry <= 0 || seek < 0 || track <= 0 || epoch == 0 || width == 0 ||
                channels < 1 || channels > 2 || rate < 8000 || rate > 192000 || frames <= 0 ||
                frames > MAX_PAYLOAD / (width * channels) || size != frames * width * channels ||
                size != header.remaining() || start < 0 || end <= start) return null;
        return new Packet(owner, media, entry, seek, track, epoch, format, channels, rate, frames,
                start, end, header.slice().asReadOnlyBuffer());
    }

    public static final class Packet {
        private final long owner;
        public final long media, playlistEntry, completedSeek, epoch, startUs, endUs;
        public final int audioTrack, format, channels, sampleRate, frames;
        private final ByteBuffer bytes;
        private Packet(long owner, long media, long entry, long seek, int track, long epoch,
                       int format, int channels, int rate, int frames, long start, long end, ByteBuffer bytes) {
            this.owner = owner;
            this.media = media;
            this.playlistEntry = entry;
            this.completedSeek = seek;
            this.audioTrack = track;
            this.epoch = epoch;
            this.format = format;
            this.channels = channels;
            this.sampleRate = rate;
            this.frames = frames;
            this.startUs = start;
            this.endUs = end;
            this.bytes = bytes;
        }
        public ByteBuffer samples() { return bytes.asReadOnlyBuffer().order(ByteOrder.nativeOrder()); }
    }

    private static native byte[] nRead(long id);
    private static native boolean nIsCurrent(long id);
    private static native boolean nMayPoll(long id);
    private static native boolean nBeginDrain(long id);
    private static native boolean nDrained(long id);
    private static native boolean nTailCurrent(long id);
    private static native void nClose(long id);
}
