package com.fongmi.android.tv.probe;

import java.util.function.BooleanSupplier;

/** Scoped fixture audio in source media time, not the speaker or wall clock. */
public final class MpvFixturePcmSample {
    public final MpvPcmReader.Packet packet;
    public final boolean discontinuity;
    private final BooleanSupplier current;

    MpvFixturePcmSample(MpvPcmReader.Packet packet, boolean discontinuity, BooleanSupplier current) {
        this.packet = packet;
        this.discontinuity = discontinuity;
        this.current = current;
    }

    /** Call again before using this sample in work deferred by the callback. */
    public boolean isCurrent() { return current.getAsBoolean(); }

    /** Natural EOF only: native tail and its pending delivery have both drained. */
    public static final class End {
        public final long media, playlistEntry, completedSeek, epoch, lastPublishedEndUs;
        public final int audioTrack;
        private final BooleanSupplier current;
        End(long media, long entry, long seek, int track, long epoch, long endUs, BooleanSupplier current) {
            this.media = media;
            playlistEntry = entry;
            completedSeek = seek;
            this.epoch = epoch;
            audioTrack = track;
            lastPublishedEndUs = endUs;
            this.current = current;
        }
        public boolean isCurrent() { return current.getAsBoolean(); }
    }
}
