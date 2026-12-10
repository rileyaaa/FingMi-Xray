package com.fingmi593.tv;

import android.net.Uri;
import androidx.media3.datasource.ByteArrayDataSource;
import androidx.media3.datasource.DataSource;
import androidx.media3.datasource.DataSpec;
import androidx.media3.datasource.TransferListener;

import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;
import java.util.Map;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicLong;
import java.util.function.BooleanSupplier;

public final class MpvProgressiveStreamHostTest {
    private static final int READY = 8, SEEK = 20, STOPPED = -102, FAILED = -104;
    private static final int RATE = 8000, SECONDS = 60;
    private static final byte[] WAV = wave();
    private static final String A = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
    private static final String B = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb";

    private static native long create();
    private static native long createOwned();
    private static native boolean loadOwned(long handle, String token, MpvProgressiveInput source, long requestId);
    private static native boolean stage(long handle, String token, MpvProgressiveInput input);
    private static native boolean load(long handle, String token);
    private static native boolean seek(long handle, int seconds);
    private static native boolean stop(long handle);
    private static native int next(long handle, int waitMs);
    private static native double property(long handle, int choice);
    private static native long version();
    private static native void destroy(long handle);

    private static native long directCreate();
    private static native boolean directStage(long handle, String token, MpvProgressiveInput input);
    private static native int directOpen(long handle, String token);
    private static native byte[] directRead(long handle, int length);
    private static native long directSeek(long handle, long position);
    private static native long directSize(long handle);
    private static native void directCancel(long handle);
    private static native void directClose(long handle);
    private static native void directDestroy(long handle);

    private static class Case {
        final AtomicInteger opens = new AtomicInteger(), closes = new AtomicInteger();
        final AtomicInteger cancels = new AtomicInteger(), reads = new AtomicInteger();
        final AtomicLong furthest = new AtomicLong();
        final CountDownLatch opening = new CountDownLatch(1);
        final CountDownLatch reading = new CountDownLatch(1), released = new CountDownLatch(1);
        final boolean block, fail, blockOpen;

        Case(boolean block, boolean fail) { this(block, fail, false); }
        Case(boolean block, boolean fail, boolean blockOpen) {
            this.block = block; this.fail = fail; this.blockOpen = blockOpen;
        }

        MpvProgressiveInput source() {
            DataSpec request = new DataSpec.Builder().setUri("memory://fixture/synthetic.wav")
                    .setHttpRequestHeaders(Map.of("X-Fingmi-Fixture", "host"))
                    .setLength(WAV.length).build();
            return new MpvProgressiveInput(() -> new Slice(this), request, () -> true, true);
        }
    }

    private static final class Slice implements MpvProgressiveInput.SourceLease {
        final Case owner;
        final DataSource input = new ByteArrayDataSource(WAV);
        Slice(Case owner) { this.owner = owner; }
        @Override public long open(DataSpec spec) throws IOException {
            check("memory://fixture/synthetic.wav".equals(spec.uri.toString()), "URI ownership");
            check(spec.httpRequestHeaders.equals(Map.of("X-Fingmi-Fixture", "host")), "headers ownership");
            owner.opens.incrementAndGet();
            owner.opening.countDown();
            if (owner.blockOpen) awaitRelease();
            owner.furthest.accumulateAndGet(spec.position, Math::max);
            if (owner.fail) throw new IOException("CONFIDENTIAL-LOCAL-FIXTURE-ERROR");
            return input.open(spec);
        }
        @Override public int read(byte[] data, int offset, int size) throws IOException {
            owner.reads.incrementAndGet();
            owner.reading.countDown();
            if (owner.block) awaitRelease();
            return input.read(data, offset, size);
        }
        private void awaitRelease() throws IOException {
            try {
                if (!owner.released.await(4, TimeUnit.SECONDS)) throw new IOException("fixture timeout");
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
                throw new IOException("fixture interrupted");
            }
        }
        @Override public void abort() { owner.cancels.incrementAndGet(); owner.released.countDown(); }
        @Override public void close() throws IOException { owner.closes.incrementAndGet(); input.close(); }
        @Override public Uri getUri() { return input.getUri(); }
        @Override public void addTransferListener(TransferListener l) { input.addTransferListener(l); }
    }

    public static void main(String[] args) throws Exception {
        System.load(args[0]);
        System.load(args[1]);
        if (args.length == 3 && args[2].equals("callbacks-only")) {
            inspectCallbackAbi();
            System.out.println("PASS JNI/libmpv public callback ABI with real Media3; no libmpv runtime loaded");
            return;
        }
        check(version() >= (1L << 16) + 106, "libmpv stream cancel version");
        playedAndSeeked();
        cancelledWhileReading();
        cancelledWhileOpening();
        unknownAndFailedSource();
        System.out.println("PASS libmpv progressive stream: real WAV, seek, replacement, cancellation and rejection, API "
                + (version() >>> 16) + "." + (version() & 0xffff));
    }

    private static void inspectCallbackAbi() throws Exception {
        long h = directCreate();
        check(h != 0, "callback registry");
        try {
            Case first = new Case(false, false);
            var selected = first.source();
            check(directStage(h, A, selected), "stage exact token");
            check(!directStage(h, B, selected), "same Java lease cannot be staged twice");
            check(directOpen(h, B) == -13 && first.opens.get() == 0, "unknown callback safe");
            check(directOpen(h, A) == 0 && first.opens.get() == 0, "opaque callback lazy");
            check(directSize(h) == WAV.length && directSeek(h, 0) == 0 && first.opens.get() == 0,
                    "pre-cancel seek probe does not enter provider");
            byte[] result = directRead(h, 44);
            check(java.util.Arrays.equals(result, java.util.Arrays.copyOf(WAV, 44)), "JNI copies exact WAV bytes");
            long far = 700000;
            check(directSeek(h, far) == far && first.furthest.get() == far, "real Media3 range reopen");
            check(java.util.Arrays.equals(directRead(h, 16), java.util.Arrays.copyOfRange(WAV, (int) far, (int) far + 16)),
                    "JNI copies seeked bytes");
            directClose(h);
            directCancel(h);
            directClose(h);
            check(first.opens.get() == 2 && first.closes.get() == 2 && first.cancels.get() == 0,
                    "late cancel/close do not touch retired Source");
            check(directRead(h, 1) == null && directSeek(h, 0) < 0, "retired cookie denies access");
            check(directOpen(h, A) == -13 && first.opens.get() == 2, "consumed token cannot reopen");

            Case blocked = new Case(true, false);
            check(directStage(h, B, blocked.source()), "stage replacement");
            check(directOpen(h, B) == 0, "open replacement");
            java.util.concurrent.FutureTask<byte[]> resultFuture =
                    new java.util.concurrent.FutureTask<>(() -> directRead(h, 44));
            var missing = new Thread(resultFuture, "mpv-callback-read-fixture");
            missing.setDaemon(true);
            missing.start();
            check(blocked.reading.await(2, TimeUnit.SECONDS), "real JNI read blocks in owned Media3");
            directCancel(h);
            check(blocked.released.await(2, TimeUnit.SECONDS), "native cancel touched exact active lease");
            check(resultFuture.get(2, TimeUnit.SECONDS) == null, "retired bytes not delivered across JNI");
            directClose(h);
            check(blocked.cancels.get() == 1 && blocked.opens.get() == 1 && blocked.closes.get() == 1,
                    "cancel and close reach exact replacement once");
        } finally {
            directDestroy(h);
        }
    }

    private static void playedAndSeeked() throws Exception {
        long h = create(); check(h != 0, "initialize");
        try {
            Case first = new Case(false, false);
            check(stage(h, A, first.source()), "stage");
            check(first.opens.get() == 0 && first.reads.get() == 0, "stage cannot touch source");
            check(load(h, A), "load");
            event(h, READY);
            check(property(h, 1) == WAV.length, "real stream size");
            check(property(h, 2) == 1, "seekable");
            check(Math.abs(property(h, 3) - SECONDS) < .01, "decoded WAV duration");
            check(seek(h, 44), "seek request");
            event(h, SEEK);
            progress(() -> first.furthest.get() > RATE * 2L * 40, "real nonzero Media3 reopen");
            check(stop(h), "stop");
            event(h, STOPPED);
            progress(() -> first.opens.get() == first.closes.get(), "closed by actual mpv");
            check(first.opens.get() >= 2 && first.reads.get() > 0, "actual read and seek lease");
            int prior = first.opens.get();
            check(load(h, A), "replay request");
            event(h, FAILED);
            check(first.opens.get() == prior, "consumed token cannot reopen old provider");
            Case replacement = new Case(false, false);
            check(!stage(h, A, replacement.source()), "no reused token");
            check(stage(h, B, replacement.source()), "replace owner");
            check(load(h, B), "replacement load");
            event(h, READY);
            check(first.opens.get() == prior && replacement.opens.get() == 1, "isolated replacement");
        } finally {
            destroy(h);
        }
    }

    private static void cancelledWhileReading() throws Exception {
        long h = create(); check(h != 0, "initialize");
        Case source = new Case(true, false);
        try {
            check(stage(h, A, source.source()), "blocked fixture stage");
            check(load(h, A), "blocked fixture load");
            check(source.reading.await(3, TimeUnit.SECONDS), "real libmpv read blocked");
            check(source.cancels.get() == 0, "not already cancelled");
            check(stop(h), "actual mpv stop");
            check(source.released.await(2, TimeUnit.SECONDS), "mpv cancel unblocked the Java lease");
            event(h, STOPPED);
            check(source.cancels.get() == 1 && source.opens.get() == 1 && source.closes.get() == 1,
                    "cancel once, close once");
        } finally {
            destroy(h);
        }
    }

    private static void cancelledWhileOpening() throws Exception {
        long h = create(); check(h != 0, "initialize");
        Case source = new Case(false, false, true);
        try {
            check(stage(h, A, source.source()), "blocked open stage");
            check(load(h, A), "blocked open load");
            check(source.opening.await(3, TimeUnit.SECONDS), "real libmpv enters lazy Java open");
            check(source.cancels.get() == 0, "not already cancelled");
            check(stop(h), "actual mpv stop during open");
            check(source.released.await(2, TimeUnit.SECONDS), "mpv cancel unblocked the owned DataSource open");
            event(h, STOPPED);
            check(source.cancels.get() == 1 && source.opens.get() == 1 && source.closes.get() == 1 &&
                    source.reads.get() == 0, "cancel while opening without delivering a read");
        } finally {
            destroy(h);
        }
    }

    private static void unknownAndFailedSource() throws Exception {
        long h = create(); check(h != 0, "initialize");
        try {
            Case never = new Case(false, false);
            check(stage(h, A, never.source()), "stage known owner");
            check(!load(h, "http://example.invalid/secret"), "non-token rejected");
            check(load(h, B), "unknown but syntactically valid token");
            event(h, FAILED);
            check(never.opens.get() == 0 && never.reads.get() == 0, "unknown never reaches owner");
            Case fail = new Case(false, true);
            check(stage(h, B, fail.source()), "failing owner");
            check(load(h, B), "failing owner load");
            event(h, FAILED);
            check(fail.opens.get() == 1 && fail.closes.get() == 1 && fail.reads.get() == 0, "no fallback on failure");
        } finally {
            destroy(h);
        }
    }

    // Test-only entry for the genuine App-owned Media3 HTTP fixture.
    static void playOwnedHttp(MpvProgressiveInput source, int expectedBytes,
                              BooleanSupplier sawOwnedSeek) throws Exception {
        long h = createOwned(); check(h != 0, "initialize native owned binding");
        try {
            check(!loadOwned(h, "http://example.invalid/no", source, 1), "native binding denies native URL");
            check(loadOwned(h, A, source, 1), "native binding starts App HTTP owner");
            check(!loadOwned(h, B, source, 1), "native binding declines old generation");
            event(h, READY);
            check(property(h, 1) == expectedBytes && Math.abs(property(h, 3) - SECONDS) < .01,
                    "real owned HTTP audio size and duration");
            check(seek(h, 44), "seek through App HTTP owner");
            event(h, SEEK);
            progress(sawOwnedSeek, "real far seek went through the App HTTP owner");
            check(stop(h), "stop owned HTTP");
            event(h, STOPPED);
        } finally {
            destroy(h);
        }
    }

    static byte[] wave() {
        int frames = RATE * SECONDS, size = frames * 2;
        ByteBuffer out = ByteBuffer.allocate(44 + size).order(ByteOrder.LITTLE_ENDIAN);
        out.put("RIFF".getBytes(StandardCharsets.US_ASCII)).putInt(36 + size)
                .put("WAVEfmt ".getBytes(StandardCharsets.US_ASCII)).putInt(16).putShort((short) 1)
                .putShort((short) 1).putInt(RATE).putInt(RATE * 2).putShort((short) 2).putShort((short) 16)
                .put("data".getBytes(StandardCharsets.US_ASCII)).putInt(size);
        for (int i = 0; i < frames; i++) out.putShort((short)(i % 36 * 200 - 3400));
        return out.array();
    }

    private static void event(long h, int wanted) {
        long until = System.nanoTime() + TimeUnit.SECONDS.toNanos(6);
        int seen = 0, previous = 0;
        while (System.nanoTime() < until) {
            seen = next(h, 100);
            if (seen == wanted) return;
            if (seen != 0) previous = seen;
        }
        throw new AssertionError("event " + wanted + " missing, last " + previous);
    }

    private static void progress(BooleanSupplier check, String name) throws InterruptedException {
        long until = System.nanoTime() + TimeUnit.SECONDS.toNanos(3);
        while (System.nanoTime() < until) {
            if (check.getAsBoolean()) return;
            Thread.sleep(10);
        }
        throw new AssertionError(name);
    }

    private static void check(boolean ok, String name) {
        if (!ok) throw new AssertionError(name);
    }
}
