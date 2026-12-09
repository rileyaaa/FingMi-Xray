package com.fongmi.android.tv.probe;

import java.util.ArrayDeque;
import java.util.Objects;
import java.util.concurrent.atomic.AtomicReference;
import java.util.function.Consumer;
import java.util.function.Supplier;

/** The one bounded PCM publication queue of an explicitly subscribed fixture Player. */
final class MpvMedia3PcmFeed implements AutoCloseable {
    static final int MAX_PACKETS = 4;
    private static final int READS_PER_TICK = 2, POLL_MS = 20;
    private static final long ROUNDING_US = 2_000;
    interface Scheduler { boolean post(Runnable task, long delayMs); } // Deferred, never inline.
    interface Reader extends AutoCloseable {
        boolean active();
        MpvPcmReader.Packet poll();
        boolean current(MpvPcmReader.Packet packet);
        @Override void close();
    }

    static Reader nativeReader(MpvPcmReader reader) {
        if (reader == null) return null;
        return new Reader() {
            @Override public boolean active() { return reader.isActive(); }
            @Override public MpvPcmReader.Packet poll() { return reader.poll(); }
            @Override public boolean current(MpvPcmReader.Packet packet) { return reader.isCurrent(packet); }
            @Override public void close() { reader.close(); }
        };
    }

    static final class Scope {
        final long media, seek;
        final int track;
        Scope(long media, long seek, int track) { this.media = media; this.seek = seek; this.track = track; }
        boolean same(Scope other) { return other != null && media == other.media && seek == other.seek && track == other.track; }
        boolean matches(MpvPcmReader.Packet p) {
            return p != null && p.media == media && p.completedSeek == seek && p.audioTrack == track;
        }
    }

    private final Scheduler capture, output;
    private final Supplier<Reader> source;
    private final Consumer<MpvFixturePcmSample> listener;
    private final ArrayDeque<MpvPcmReader.Packet> queue = new ArrayDeque<>(MAX_PACKETS);
    private Scope scope;
    private Reader reader;
    private Admission admission;

    // Watchers may retain copied samples but this gate never retains a
    // player, callback, scheduler or scope; retirement clears its lease too.
    private static final class Admission {
        private final AtomicReference<Reader> lease;
        Admission(Reader owner) { lease = new AtomicReference<>(owner); }
        void revoke() { lease.set(null); }
        boolean current(MpvPcmReader.Packet packet) {
            final Reader owner = lease.get();
            return owner != null && owner.current(packet) && lease.get() == owner;
        }
    }
    private boolean capturePosted, outputPosted, stopped;
    private long lastStart = -1, lastEpoch, deliveredEnd = -1, deliveredEpoch;
    private int deliveredFormat, deliveredRate, deliveredChannels;

    MpvMedia3PcmFeed(Scheduler capture, Scheduler output, Supplier<Reader> source,
                    Consumer<MpvFixturePcmSample> listener) {
        this.capture = capture;
        this.output = output;
        this.source = source;
        this.listener = Objects.requireNonNull(listener);
    }

    void update(Scope next) {
        final Reader old;
        synchronized (this) {
            if (stopped || (scope == null ? next == null : scope.same(next))) return;
            old = resetLocked();
            scope = next;
            scheduleCaptureLocked(0);
        }
        if (old != null) old.close();
    }

    @Override public void close() {
        final Reader old;
        synchronized (this) {
            stopped = true;
            scope = null;
            old = resetLocked();
        }
        if (old != null) old.close();
    }

    private Reader resetLocked() {
        final Reader old = reader;
        reader = null;
        if (admission != null) admission.revoke();
        admission = null;
        queue.clear();
        lastStart = deliveredEnd = -1;
        lastEpoch = deliveredEpoch = 0;
        return old;
    }

    private void scheduleCaptureLocked(long delayMs) {
        if (!stopped && scope != null && !capturePosted)
            capturePosted = capture.post(this::sample, delayMs);
    }

    private void sample() {
        final Scope target;
        Reader candidate;
        synchronized (this) {
            target = scope;
            candidate = reader;
        }
        try {
            if (target == null) return;
            if (candidate != null && !candidate.active()) {
                synchronized (this) {
                    if (scope != target || reader != candidate) return;
                    resetLocked();
                }
                candidate.close();
                candidate = null;
            }
            if (candidate == null) {
                candidate = source.get(); // Short JNI acquisition, never on the Player looper.
                if (candidate == null) return;
                final boolean accepted;
                synchronized (this) {
                    accepted = scope == target && !stopped;
                    if (accepted) {
                        reader = candidate;
                        admission = new Admission(candidate);
                    }
                }
                if (!accepted) { candidate.close(); return; }
            }
            for (int i = 0; i < READS_PER_TICK; i++) {
                final MpvPcmReader.Packet packet = candidate.poll();
                if (packet == null) break;
                final boolean posted;
                synchronized (this) {
                    if (stopped || scope != target || reader != candidate) break;
                    if (!target.matches(packet) || (lastEpoch == packet.epoch && packet.startUs <= lastStart)) continue;
                    lastEpoch = packet.epoch;
                    lastStart = packet.startUs;
                    if (queue.size() == MAX_PACKETS) queue.removeFirst();
                    queue.addLast(packet);
                    posted = scheduleOutputLocked();
                }
                if (!posted) { close(); break; }
            }
        } finally {
            synchronized (this) {
                capturePosted = false;
                scheduleCaptureLocked(POLL_MS);
            }
        }
    }

    private boolean scheduleOutputLocked() {
        if (!stopped && !queue.isEmpty() && !outputPosted) {
            outputPosted = output.post(this::publish, 0);
            if (!outputPosted) return false;
        }
        return true;
    }

    private void publish() {
        final Reader owner;
        final Scope target;
        final Admission gate;
        final MpvPcmReader.Packet packet;
        synchronized (this) {
            target = scope;
            owner = reader;
            gate = admission;
            packet = queue.pollFirst();
        }
        try {
            if (gate == null || target == null || !target.matches(packet) || !gate.current(packet)) return;
            final boolean discontinuity;
            synchronized (this) {
                if (stopped || scope != target || owner != reader || admission != gate) return;
                discontinuity = deliveredEnd < 0 || deliveredEpoch != packet.epoch ||
                        Math.abs(deliveredEnd - packet.startUs) > ROUNDING_US ||
                        deliveredFormat != packet.format || deliveredRate != packet.sampleRate ||
                        deliveredChannels != packet.channels;
            }
            // No callback runs with a guard held. A callback which already started
            // can finish after disposal; downstream deferred work must revalidate.
            final MpvFixturePcmSample sample = new MpvFixturePcmSample(packet,
                    discontinuity, () -> gate.current(packet));
            if (!sample.isCurrent()) return;
            listener.accept(sample);
            synchronized (this) {
                if (stopped || scope != target || admission != gate) return;
                deliveredEnd = packet.endUs;
                deliveredEpoch = packet.epoch;
                deliveredFormat = packet.format;
                deliveredRate = packet.sampleRate;
                deliveredChannels = packet.channels;
            }
        } finally {
            final boolean posted;
            synchronized (this) {
                outputPosted = false;
                posted = scheduleOutputLocked();
            }
            if (!posted) close();
        }
    }

}
