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
        default boolean beginDrain() { return false; }
        default MpvPcmReader.Packet pollTail() { return poll(); }
        default boolean drained() { return false; }
        default boolean tailCurrent(MpvPcmReader.Packet packet) { return current(packet); }
        @Override void close();
    }

    static Reader nativeReader(MpvPcmReader reader) {
        if (reader == null) return null;
        return new Reader() {
            @Override public boolean active() { return reader.isActive(); }
            @Override public MpvPcmReader.Packet poll() { return reader.poll(); }
            @Override public boolean current(MpvPcmReader.Packet packet) { return reader.isCurrent(packet); }
            @Override public boolean beginDrain() { return reader.beginDrain(); }
            @Override public MpvPcmReader.Packet pollTail() { return reader.pollTail(); }
            @Override public boolean drained() { return reader.drained(); }
            @Override public boolean tailCurrent(MpvPcmReader.Packet packet) { return reader.tailCurrent(packet); }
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
    private final Consumer<MpvFixturePcmSample.End> endListener;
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
        boolean current(MpvPcmReader.Packet packet, boolean tail) {
            final Reader owner = lease.get();
            return owner != null && (tail ? owner.tailCurrent(packet) : owner.current(packet)) && lease.get() == owner;
        }
    }
    private boolean capturePosted, outputPosted, stopped;
    private boolean waitingForEnd, endRequested, endReady, endDelivered;
    private long lastStart = -1, lastEpoch, deliveredEnd = -1, deliveredEpoch, deliveredEntry;
    private int deliveredFormat, deliveredRate, deliveredChannels;

    MpvMedia3PcmFeed(Scheduler capture, Scheduler output, Supplier<Reader> source,
                    Consumer<MpvFixturePcmSample> listener) {
        this(capture, output, source, listener, ignored -> {});
    }

    MpvMedia3PcmFeed(Scheduler capture, Scheduler output, Supplier<Reader> source,
                    Consumer<MpvFixturePcmSample> listener, Consumer<MpvFixturePcmSample.End> endListener) {
        this.capture = capture;
        this.output = output;
        this.source = source;
        this.listener = Objects.requireNonNull(listener);
        this.endListener = Objects.requireNonNull(endListener);
    }

    void update(Scope next) {
        final Reader old;
        synchronized (this) {
            if (stopped) return;
            if (scope == null ? next == null : scope.same(next)) {
                if (waitingForEnd) {
                    waitingForEnd = false; // A fresh non-terminal applied state won.
                    scheduleCaptureLocked(0);
                }
                return;
            }
            old = resetLocked();
            scope = next;
            scheduleCaptureLocked(0);
        }
        if (old != null) old.close();
    }

    void awaitEndReceipt(long media) {
        synchronized (this) {
            if (!stopped && !endRequested && scope != null && scope.media == media) waitingForEnd = true;
        }
    }

    void finish(long media) {
        synchronized (this) {
            if (stopped || endRequested || scope == null || scope.media != media) return;
            waitingForEnd = false;
            endRequested = true;
            scheduleCaptureLocked(0);
        }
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
        lastEpoch = deliveredEpoch = deliveredEntry = 0;
        waitingForEnd = endRequested = endReady = endDelivered = false;
        return old;
    }

    private void scheduleCaptureLocked(long delayMs) {
        if (!stopped && scope != null && !capturePosted && !waitingForEnd && !endReady)
            capturePosted = capture.post(this::sample, delayMs);
    }

    private void sample() {
        final Scope target;
        final boolean draining;
        Reader candidate;
        synchronized (this) {
            target = waitingForEnd ? null : scope;
            candidate = reader;
            draining = endRequested;
        }
        try {
            if (target == null) return;
            if (candidate != null && !candidate.active()) {
                synchronized (this) {
                    if (scope != target || reader != candidate) return;
                    if (endRequested) scope = null;
                    resetLocked();
                }
                candidate.close();
                candidate = null;
                if (draining) return;
            }
            if (candidate == null) {
                if (draining) {
                    synchronized (this) {
                        if (scope == target) { scope = null; resetLocked(); }
                    }
                    return;
                }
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
            if (draining && !candidate.beginDrain()) return;
            for (int i = 0; i < READS_PER_TICK; i++) {
                synchronized (this) {
                    if (scope != target || reader != candidate || (draining && queue.size() >= MAX_PACKETS)) break;
                }
                final MpvPcmReader.Packet packet = draining ? candidate.pollTail() : candidate.poll();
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
                if (!posted) { close(); return; }
            }
            if (draining && candidate.drained()) {
                final boolean posted;
                synchronized (this) {
                    if (stopped || scope != target || reader != candidate) return;
                    endReady = true;
                    posted = scheduleOutputLocked();
                }
                if (!posted) close();
            }
        } finally {
            synchronized (this) {
                capturePosted = false;
                scheduleCaptureLocked(POLL_MS);
            }
        }
    }

    private boolean scheduleOutputLocked() {
        if (!stopped && (!queue.isEmpty() || (endReady && !endDelivered)) && !outputPosted) {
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
        final boolean tail, finished;
        final long entry, epoch, endUs;
        synchronized (this) {
            target = scope;
            owner = reader;
            gate = admission;
            packet = queue.pollFirst();
            tail = endRequested;
            finished = packet == null && endReady && !endDelivered;
            entry = deliveredEntry;
            epoch = deliveredEpoch;
            endUs = deliveredEnd;
            if (finished) endDelivered = true;
        }
        try {
            if (gate == null || target == null) return;
            if (finished) {
                final MpvFixturePcmSample.End event = new MpvFixturePcmSample.End(target.media, entry, target.seek,
                        target.track, epoch, endUs, () -> gate.current(null, true));
                if (event.isCurrent()) endListener.accept(event);
                return;
            }
            if (!target.matches(packet) || !gate.current(packet, tail)) return;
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
                    discontinuity, () -> gate.current(packet, tail));
            if (!sample.isCurrent()) return;
            listener.accept(sample);
            synchronized (this) {
                if (stopped || scope != target || admission != gate) return;
                deliveredEnd = packet.endUs;
                deliveredEpoch = packet.epoch;
                deliveredEntry = packet.playlistEntry;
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
