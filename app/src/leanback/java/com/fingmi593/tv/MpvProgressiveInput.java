package com.fingmi593.tv;

import androidx.media3.common.C;
import androidx.media3.datasource.DataSource;
import androidx.media3.datasource.DataSpec;

import java.io.IOException;
import java.io.InterruptedIOException;
import java.nio.ByteBuffer;
import java.nio.channels.FileChannel;
import java.util.Arrays;
import java.util.Objects;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicReference;
import java.util.function.BooleanSupplier;

/**
 * One owned progressive byte stream for a future libmpv stream callback cookie. Only the
 * app-supplied DataSpec or an already open bounded local descriptor, never a URI from mpv.
 * All operations except cancel are serialized by the demux owner; this is not an engine.
 */
final class MpvProgressiveInput implements AutoCloseable {
    static final int MAX_READ_BYTES = 64 * 1024;
    static final int MPV_UNSUPPORTED = -18;

    interface Provider {
        /** May allocate, but neither connect nor read before returning a cancellable lease. */
        SourceLease acquire() throws IOException;
    }

    interface SourceLease extends DataSource {
        /** Nonblocking, no-throw and safe to race close(); interrupts this lease only. */
        void abort();
    }

    private static final class Cursor {
        private final SourceLease source;
        private final AtomicBoolean aborted = new AtomicBoolean();

        Cursor(SourceLease lease) {
            this.source = lease;
        }

        void abort() {
            if (aborted.compareAndSet(false, true)) source.abort();
        }
    }

    private final Provider provider;
    private final DataSpec original;
    private final FileChannel borrowed;
    private final long localOffset;
    // Nonblocking, no-throw read of the already owned session/media generation.
    private final BooleanSupplier ownerCurrent;
    private final boolean maySeek;
    private final AtomicBoolean cancelled = new AtomicBoolean();
    private final AtomicBoolean nativeClaimed = new AtomicBoolean();
    private final AtomicReference<Cursor> active = new AtomicReference<>();
    private final byte[] staged = new byte[MAX_READ_BYTES];
    private long position;
    private long total;
    private boolean opened;
    private boolean sequentialEof;
    private volatile boolean closed;

    MpvProgressiveInput(Provider provider, DataSpec request, BooleanSupplier ownerCurrent, boolean maySeek) {
        this.provider = Objects.requireNonNull(provider);
        this.original = Objects.requireNonNull(request);
        this.borrowed = null;
        this.localOffset = 0;
        this.ownerCurrent = Objects.requireNonNull(ownerCurrent);
        this.maySeek = maySeek && !request.isFlagSet(DataSpec.FLAG_ALLOW_GZIP);
        if (request.httpMethod != DataSpec.HTTP_METHOD_GET || request.httpBody != null) {
            throw new IllegalArgumentException("Progressive input requires a read-only request");
        }
        for (String name : request.httpRequestHeaders.keySet()) {
            if (name.equalsIgnoreCase("Range")) {
                throw new IllegalArgumentException("Progressive input uses a structured byte range");
            }
        }
        total = request.length;
    }

    /**
     * Read a selected local asset without resolving a path or reopening a content URI.
     * Borrow only a seekable regular-file channel from the owner, never an HTTP response
     * or a pipe. The owner keeps it open until the worker's final native join. Multiple
     * ranges can share a descriptor; no callback moves its position or closes a sibling.
     */
    static MpvProgressiveInput borrowLocal(FileChannel channel, long start, long length,
                                           BooleanSupplier owner) throws IOException {
        Objects.requireNonNull(channel);
        Objects.requireNonNull(owner);
        if (!owner.getAsBoolean() || start < 0 || length <= 0) throw rejected();
        long size;
        try {
            size = channel.size();
        } catch (IOException | RuntimeException unavailable) {
            throw rejected();
        }
        if (start > size || length > size - start || !owner.getAsBoolean()) throw rejected();
        return new MpvProgressiveInput(channel, start, length, owner);
    }

    private MpvProgressiveInput(FileChannel channel, long start, long length, BooleanSupplier owner) {
        provider = null;
        original = null;
        borrowed = channel;
        localOffset = start;
        ownerCurrent = owner;
        maySeek = true;
        total = length;
    }

    // The initial MPV seek(0) probe happens before its cancel callback is installed.
    // These declarations never acquire the provider or resolve an unknown length.
    // Even a mistakenly shared Java object may belong to at most one native stream.
    boolean maySubmitToNative() {
        return !nativeClaimed.get() && stillOwned();
    }

    boolean belongsTo(BooleanSupplier owner) { return ownerCurrent == owner; }

    // Playback ownership is distinct from a demuxer closing a stream at normal EOF.
    boolean ownerCurrent() { return ownerCurrent.getAsBoolean(); }

    boolean stillOwned() {
        return !closed && !cancelled.get() && (borrowed == null || borrowed.isOpen()) && ownerCurrent.getAsBoolean();
    }

    boolean claimForNative() {
        return maySubmitToNative() && nativeClaimed.compareAndSet(false, true);
    }

    long declaredSize() { return borrowed != null ? total : original.length; }

    boolean declaredSeekable() { return maySeek && declaredSize() != C.LENGTH_UNSET; }

    void open() throws IOException {
        checkCurrent();
        if (opened) throw rejected();
        try {
            long observed = openAt(0, total);
            if (total == C.LENGTH_UNSET) total = observed;
            opened = true;
        } catch (IOException | RuntimeException failure) {
            throw retireAfterFailure();
        }
    }

    long size() throws IOException {
        checkOpened();
        return total == C.LENGTH_UNSET ? MPV_UNSUPPORTED : total;
    }

    long seek(long target) throws IOException {
        checkOpened();
        if (!maySeek || total == C.LENGTH_UNSET) return MPV_UNSUPPORTED;
        if (target < 0 || target > total) throw rejected();
        if (target == position) return target;
        try {
            // The old cursor is never used after a failed reopen.
            releaseActive();
            if (target != total) openAt(target, total - target);
            checkCurrent();
            position = target;
            return target;
        } catch (IOException | RuntimeException failure) {
            throw retireAfterFailure();
        }
    }

    int read(byte[] destination, int offset, int requested) throws IOException {
        if (destination == null || offset < 0 || requested < 0 || offset > destination.length - requested) {
            throw rejected();
        }
        checkOpened();
        if (requested == 0) throw rejected(); // mpv zero is an EOF result, not "nothing done".
        if (position == total || sequentialEof) return 0;
        int count = Math.min(requested, MAX_READ_BYTES);
        if (total != C.LENGTH_UNSET) count = (int) Math.min(count, total - position);
        try {
            Cursor cursor = active.get();
            if ((cursor == null && borrowed == null) || count <= 0) throw rejected();
            final int received;
            try {
                received = borrowed != null
                        ? borrowed.read(ByteBuffer.wrap(staged, 0, count), localOffset + position)
                        : cursor.source.read(staged, 0, count);
            } finally {
                // A blocked source can return data after abort; never copy it to the callback.
                checkCurrent();
            }
            if (received == C.RESULT_END_OF_INPUT) {
                if (total != C.LENGTH_UNSET) throw rejected(); // truncated known-length data
                sequentialEof = true;
                return 0;
            }
            if (received <= 0 || received > count) throw rejected();
            position = Math.addExact(position, received);
            System.arraycopy(staged, 0, destination, offset, received);
            return received;
        } catch (IOException | RuntimeException failure) {
            throw retireAfterFailure();
        } finally {
            Arrays.fill(staged, 0, count, (byte) 0);
        }
    }

    /** Only operation called from a different thread. Does not wait for the demux owner. */
    void cancel() {
        if (cancelled.compareAndSet(false, true)) {
            Cursor cursor = active.get();
            if (cursor != null) cursor.abort();
        }
    }

    @Override
    public void close() throws IOException {
        if (closed) return;
        closed = true;
        try {
            releaseActive();
        } catch (IOException | RuntimeException failure) {
            throw rejected();
        }
    }

    private long openAt(long delta, long length) throws IOException {
        checkCurrent();
        if (borrowed != null) {
            if (borrowed.size() < localOffset + total) throw rejected();
            checkCurrent();
            return length;
        }
        // Uses the original URI, flags, key, customData and request headers, including on seek.
        long start = Math.addExact(original.position, delta);
        long absolute = Math.addExact(original.uriPositionOffset, start);
        if (length != C.LENGTH_UNSET) {
            // Guard both positions Media3 clients use before even acquiring a source.
            Math.addExact(start, length - 1);
            Math.addExact(absolute, length - 1);
        }
        DataSpec spec = original.buildUpon().setPosition(start).setLength(length).build();
        Cursor cursor = new Cursor(Objects.requireNonNull(provider.acquire()));
        active.set(cursor);
        if (cancelled.get()) cursor.abort(); // covers cancel racing lease publication
        checkCurrent();
        long observed = cursor.source.open(spec);
        checkCurrent();
        if (length != C.LENGTH_UNSET ? observed != length : observed < C.LENGTH_UNSET) throw rejected();
        if (length == C.LENGTH_UNSET && observed > 0) {
            Math.addExact(start, observed - 1);
            Math.addExact(absolute, observed - 1);
        }
        return observed;
    }

    private void releaseActive() throws IOException {
        Cursor cursor = active.get();
        if (cursor == null) return;
        try {
            // Keep the lease visible to cancel while a seek is retiring it.
            cursor.source.close(); // also after a failed/partial open
        } finally {
            active.compareAndSet(cursor, null);
        }
    }

    private void checkOpened() throws IOException {
        checkCurrent();
        if (!opened) throw rejected();
    }

    private void checkCurrent() throws IOException {
        if (cancelled.get() || !ownerCurrent.getAsBoolean()) throw new InterruptedIOException("Media input retired");
        if (closed || (borrowed != null && !borrowed.isOpen())) throw rejected();
    }

    private IOException retireAfterFailure() {
        boolean retired = cancelled.get() || !ownerCurrent.getAsBoolean();
        try {
            close();
        } catch (IOException ignored) {
            // Underlying errors may carry owner-private URIs or headers.
        }
        return retired ? new InterruptedIOException("Media input retired") : rejected();
    }

    private static IOException rejected() {
        // Never send an underlying exception (including its suppressed failures) to native logs.
        return new IOException("Media input unavailable");
    }
}
