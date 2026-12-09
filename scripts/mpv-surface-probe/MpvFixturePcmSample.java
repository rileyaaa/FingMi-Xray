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
}
