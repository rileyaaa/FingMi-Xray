package com.fingmi593.tv;

import android.net.Uri;

import androidx.media3.common.C;
import androidx.media3.datasource.ByteArrayDataSource;
import androidx.media3.datasource.DataSource;
import androidx.media3.datasource.DataSpec;
import androidx.media3.datasource.TransferListener;

import java.io.IOException;
import java.io.InterruptedIOException;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Map;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.FutureTask;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;

public final class MpvProgressiveInputTest {
    private static final byte[] MATERIAL = new byte[141_000];
    private static final Map<String, String> HEADERS = Map.of("X-Fingmi-Fixture", "unit");
    private static final String EXAMPLE = "memory://fixture/synthetic";
    private static final Object TAG = new Object();

    private static class Lease implements MpvProgressiveInput.SourceLease {
        final DataSource input = new ByteArrayDataSource(MATERIAL);
        final AtomicInteger calls = new AtomicInteger();
        final AtomicInteger closed = new AtomicInteger();
        final AtomicInteger aborted = new AtomicInteger();
        final List<DataSpec> specs = new ArrayList<>();

        @Override public long open(DataSpec spec) throws IOException {
            specs.add(spec);
            return input.open(spec);
        }
        @Override public int read(byte[] data, int offset, int count) throws IOException {
            calls.incrementAndGet();
            return input.read(data, offset, count);
        }
        @Override public void close() throws IOException {
            closed.incrementAndGet();
            input.close();
        }
        @Override public void abort() { aborted.incrementAndGet(); }
        @Override public Uri getUri() { return input.getUri(); }
        @Override public void addTransferListener(TransferListener listener) { input.addTransferListener(listener); }
    }

    @FunctionalInterface
    private interface Checked { void run() throws Exception; }

    public static void main(String[] args) throws Exception {
        for (int i = 0; i < MATERIAL.length; i++) MATERIAL[i] = (byte) (i % 127);
        windowAndReopen();
        largeReadRemainsBounded();
        sequentialUnknownLength();
        knownTruncationIsError();
        staleOwnerDoesNotConnect();
        cancellationDuringRead();
        cancellationDuringAcquire();
        cancellationDuringSeekClose();
        errorsAreRedactedAndRetired();
        nonGetAndOutOfRange();
        rangeOverflowBeforeAcquire();
        gzipCannotClaimRandomAccess();
        System.out.println("PASS MPV progressive Media3 contract: 12 cases, memory DataSource only, no Android or native playback");
    }

    private static DataSpec request(long position, long length) {
        return new DataSpec.Builder().setUri(EXAMPLE).setUriPositionOffset(70).setPosition(position)
                .setLength(length).setHttpRequestHeaders(HEADERS).setKey("fixture-key").setFlags(4)
                .setCustomData(TAG).build();
    }

    private static void windowAndReopen() throws Exception {
        List<Lease> opened = new ArrayList<>();
        try (MpvProgressiveInput m = new MpvProgressiveInput(() -> {
            Lease l = new Lease(); opened.add(l); return l;
        }, request(3, 8), () -> true, true)) {
            m.open();
            same(m.size(), 8);
            same(m.seek(0), 0); // libmpv seekability probe must not reopen the connection
            byte[] result = new byte[7];
            same(m.read(result, 2, 4), 4);
            check(Arrays.equals(result, new byte[]{0, 0, 3, 4, 5, 6, 0}));
            same(m.seek(7), 7);
            same(m.read(result, 0, result.length), 1);
            same(result[0], 10);
            same(m.read(result, 0, 1), 0);
            same(m.seek(8), 8);
            same(opened.size(), 2);
            same(m.seek(0), 0);
            same(opened.size(), 3);
            for (Lease l : opened) {
                DataSpec s = l.specs.get(0);
                check(s.uri.toString().equals(EXAMPLE) && s.httpRequestHeaders.equals(HEADERS));
                check(s.customData == TAG && s.key.equals("fixture-key") && s.flags == 4);
                same(s.uriPositionOffset, 70);
            }
            same(opened.get(1).specs.get(0).position, 10);
            same(opened.get(1).specs.get(0).length, 1);
        }
        for (Lease l : opened) same(l.closed.get(), 1);
    }

    private static void largeReadRemainsBounded() throws Exception {
        try (MpvProgressiveInput m = new MpvProgressiveInput(Lease::new, request(0, MATERIAL.length),
                () -> true, true)) {
            m.open();
            byte[] result = new byte[138_000];
            same(m.read(result, 15, 137_000), 65_536);
            check(Arrays.equals(Arrays.copyOfRange(result, 15, 65_551), Arrays.copyOf(MATERIAL, 65_536)));
            same(result[65_551], 0);
        }
    }

    private static void sequentialUnknownLength() throws Exception {
        Lease l = new Lease() {
            @Override public long open(DataSpec s) throws IOException {
                super.open(s);
                return C.LENGTH_UNSET;
            }
        };
        try (MpvProgressiveInput m = new MpvProgressiveInput(() -> l,
                request(MATERIAL.length - 4, C.LENGTH_UNSET), () -> true, true)) {
            m.open();
            same(m.size(), -18);
            same(m.seek(0), -18);
            byte[] result = new byte[8];
            same(m.read(result, 0, 8), 4);
            same(m.read(result, 0, 8), 0);
            same(m.read(result, 0, 8), 0);
            same(l.calls.get(), 2);
        }
    }

    private static void knownTruncationIsError() throws Exception {
        Lease l = new Lease();
        try (MpvProgressiveInput m = new MpvProgressiveInput(() -> l,
                request(MATERIAL.length - 4, 8), () -> true, true)) {
            m.open();
            same(m.read(new byte[8], 0, 8), 4);
            expect(IOException.class, () -> m.read(new byte[8], 0, 8));
            expect(IOException.class, m::size);
            same(l.closed.get(), 1);
        }
    }

    private static void staleOwnerDoesNotConnect() throws Exception {
        AtomicInteger leases = new AtomicInteger();
        try (MpvProgressiveInput m = new MpvProgressiveInput(() -> {
            leases.incrementAndGet(); return new Lease();
        }, request(0, 4), () -> false, true)) {
            expect(InterruptedIOException.class, m::open);
            same(leases.get(), 0);
        }
        AtomicBoolean current = new AtomicBoolean(true);
        Lease l = new Lease() {
            @Override public int read(byte[] buffer, int offset, int count) throws IOException {
                current.set(false);
                return super.read(buffer, offset, count);
            }
        };
        try (MpvProgressiveInput m = new MpvProgressiveInput(() -> l, request(3, 4), current::get, true)) {
            m.open();
            byte[] dst = new byte[]{99, 99};
            expect(InterruptedIOException.class, () -> m.read(dst, 0, dst.length));
            check(Arrays.equals(dst, new byte[]{99, 99}));
            same(l.closed.get(), 1);
        }
    }

    private static void cancellationDuringRead() throws Exception {
        CountDownLatch begun = new CountDownLatch(1), interrupted = new CountDownLatch(1);
        Lease l = new Lease() {
            @Override public int read(byte[] buffer, int offset, int count) throws IOException {
                begun.countDown();
                await(interrupted); // return real bytes even after abort to make the race observable
                return super.read(buffer, offset, count);
            }
            @Override public void abort() { super.abort(); interrupted.countDown(); }
        };
        try (MpvProgressiveInput m = new MpvProgressiveInput(() -> l, request(3, 4), () -> true, true)) {
            m.open();
            byte[] dst = new byte[]{88, 88};
            FutureTask<Integer> read = work(() -> m.read(dst, 0, dst.length));
            await(begun);
            same(l.closed.get(), 0);
            m.cancel();
            m.cancel();
            futureFailure(read);
            check(Arrays.equals(dst, new byte[]{88, 88}));
            same(l.aborted.get(), 1);
            same(l.closed.get(), 1);
        }
    }

    private static void cancellationDuringAcquire() throws Exception {
        CountDownLatch begun = new CountDownLatch(1), proceed = new CountDownLatch(1);
        Lease l = new Lease();
        try (MpvProgressiveInput m = new MpvProgressiveInput(() -> {
            begun.countDown(); await(proceed); return l;
        }, request(0, 4), () -> true, true)) {
            FutureTask<Void> open = work(() -> { m.open(); return null; });
            await(begun);
            m.cancel();
            proceed.countDown();
            futureFailure(open);
            same(l.aborted.get(), 1);
            same(l.specs.size(), 0);
            same(l.closed.get(), 1);
        }
    }

    private static void cancellationDuringSeekClose() throws Exception {
        CountDownLatch begun = new CountDownLatch(1), interrupted = new CountDownLatch(1);
        AtomicInteger leases = new AtomicInteger();
        Lease l = new Lease() {
            @Override public void close() throws IOException {
                begun.countDown(); await(interrupted); super.close();
            }
            @Override public void abort() { super.abort(); interrupted.countDown(); }
        };
        try (MpvProgressiveInput m = new MpvProgressiveInput(() -> {
            if (leases.incrementAndGet() != 1) throw new AssertionError("unexpected second lease");
            return l;
        }, request(0, 8), () -> true, true)) {
            m.open();
            FutureTask<Long> seek = work(() -> m.seek(5));
            await(begun);
            m.cancel();
            futureFailure(seek);
            same(l.aborted.get(), 1);
            same(l.closed.get(), 1);
            same(leases.get(), 1);
        }
    }

    private static void errorsAreRedactedAndRetired() throws Exception {
        Lease l = new Lease() {
            @Override public long open(DataSpec s) throws IOException { throw new IOException("INTERNAL-FIXTURE-MARKER"); }
            @Override public void close() throws IOException {
                super.close();
                throw new IOException("INTERNAL-FIXTURE-CLOSE-MARKER");
            }
        };
        try (MpvProgressiveInput m = new MpvProgressiveInput(() -> l, request(0, 4), () -> true, true)) {
            try {
                m.open();
                throw new AssertionError("expected failure");
            } catch (IOException caught) {
                check(caught.getMessage().equals("Media input unavailable") && caught.getCause() == null);
                same(caught.getSuppressed().length, 0);
            }
            same(l.closed.get(), 1);
        }
    }

    private static void nonGetAndOutOfRange() throws Exception {
        expect(IllegalArgumentException.class, () -> new MpvProgressiveInput(Lease::new,
                request(0, 4).buildUpon().setHttpMethod(DataSpec.HTTP_METHOD_POST).build(), () -> true, true));
        expect(IllegalArgumentException.class, () -> new MpvProgressiveInput(Lease::new,
                request(0, 4).buildUpon().setHttpRequestHeaders(Map.of("rAnGe", "bytes=0-3")).build(),
                () -> true, true));
        Lease l = new Lease();
        try (MpvProgressiveInput m = new MpvProgressiveInput(() -> l, request(0, 4), () -> true, true)) {
            m.open();
            expect(IOException.class, () -> m.seek(5));
            expect(IOException.class, () -> m.seek(-1));
            expect(IOException.class, () -> m.read(new byte[1], 1, 1));
            expect(IOException.class, () -> m.read(new byte[1], 0, 0));
            same(m.read(new byte[1], 0, 1), 1);
            same(l.specs.size(), 1);
        }
    }

    private static void rangeOverflowBeforeAcquire() throws Exception {
        AtomicInteger leases = new AtomicInteger();
        DataSpec spec = request(Long.MAX_VALUE - 78, 12);
        try (MpvProgressiveInput m = new MpvProgressiveInput(() -> {
            leases.incrementAndGet(); return new Lease();
        }, spec, () -> true, true)) {
            expect(IOException.class, m::open);
            same(leases.get(), 0);
        }
    }

    private static void gzipCannotClaimRandomAccess() throws Exception {
        Lease l = new Lease();
        DataSpec spec = request(0, 4).buildUpon().setFlags(DataSpec.FLAG_ALLOW_GZIP).build();
        try (MpvProgressiveInput m = new MpvProgressiveInput(() -> l, spec, () -> true, true)) {
            m.open();
            same(m.seek(0), -18);
            same(m.read(new byte[1], 0, 1), 1);
            same(l.specs.size(), 1);
        }
    }

    private static void expect(Class<? extends Exception> kind, Checked callback) throws Exception {
        try { callback.run(); }
        catch (Exception e) { check(kind.isInstance(e)); return; }
        throw new AssertionError("expected operation failure");
    }
    private static <T> FutureTask<T> work(java.util.concurrent.Callable<T> call) {
        FutureTask<T> result = new FutureTask<>(call);
        Thread thread = new Thread(result, "mpv-fixture-demux");
        thread.setDaemon(true);
        thread.start();
        return result;
    }
    private static void futureFailure(FutureTask<?> done) throws Exception {
        try { done.get(2, TimeUnit.SECONDS); }
        catch (ExecutionException result) { check(result.getCause() instanceof InterruptedIOException); return; }
        throw new AssertionError("expected cancellation");
    }
    private static void await(CountDownLatch latch) throws IOException {
        try {
            if (!latch.await(2, TimeUnit.SECONDS)) throw new IOException("fixture thread handoff expired");
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new InterruptedIOException("fixture interrupted");
        }
    }
    private static void same(long a, long b) {
        if (a != b) throw new AssertionError(a + " != " + b);
    }
    private static void check(boolean ok) {
        if (!ok) throw new AssertionError("unexpected fixture result");
    }
}
