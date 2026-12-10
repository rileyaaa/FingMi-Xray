// SPDX-License-Identifier: GPL-3.0-only
package com.fingmi593.tv;

import android.net.Uri;

import androidx.media3.datasource.ByteArrayDataSource;
import androidx.media3.datasource.DataSpec;
import androidx.media3.datasource.TransferListener;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.FutureTask;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;

public final class TvUdfImageTest {
    private static final String FILE = "/BDMV/STREAM/00001.m2ts";
    private static final String INDEX = "/BDMV/index.bdmv";
    private static final String DVD = "/VIDEO_TS/VIDEO_TS.IFO";
    private static final int CLIP_LEN = 38009;
    private static final byte MARKER = 0x6b;

    public static void main(String[] args) throws Exception {
        System.load(args[0]);
        System.load(args[1]);
        byte[] bytes = Files.readAllBytes(Path.of(args[2]));
        expectsIOException(() -> directShapeBeforeOpen(bytes));
        // Reuse the independently verified genuine Media3 HTTP + OkHttp App carrier.
        // The fixture records the exact scoped auth/header on all requests and opens no sockets.
        MpvOwnerHttpInputTest.withOwnedBytes(bytes, true, input -> {
            try (var image = new TvUdfImage(input)) {
                image.open();
                verifyOpticalBytes(image);
            }
        });
        var healthy = new Counted(bytes);
        try (var image = healthy.openImage()) {
            check(healthy.open.get() == 0, "preparation is not authorization to read yet");
            image.open();
            verifyOpticalBytes(image);
            int calls = healthy.read.get();
            var detached = new FutureTask<>(() -> {
                try {
                    image.size(INDEX);
                    throw new AssertionError("wrong worker read");
                } catch (IllegalStateException expected) {
                    return true;
                }
            });
            new Thread(detached, "foreign-test-worker").start();
            check(detached.get(2, TimeUnit.SECONDS) && healthy.read.get() == calls, "foreign worker never enters the backend");
            expectsIOException(() -> image.size("/BDMV/../INDEX.BDM"));
            expectsIOException(() -> image.size("/VIDEO_TS/not-there.ifo"));
            check(image.size(FILE) == CLIP_LEN, "internal missing file does not affect the live image");
        }
        check(healthy.open.get() > 1 && healthy.read.get() > healthy.open.get() && healthy.open.get() == healthy.close.get(),
                "real short reads, lazy position changes and exact close");

        var before = new Counted(bytes);
        try (var image = before.openImage()) {
            image.cancel();
            expectsIOException(image::open);
        }
        check(before.open.get() == 0 && before.close.get() == 0, "retirement before open does not use backend");

        var failed = new Counted(bytes);
        byte[] noPublish = new byte[19];
        Arrays.fill(noPublish, MARKER);
        try (var image = failed.openImage()) {
            image.open();
            failed.eof.set(true);
            expectsIOException(() -> image.read(FILE, 12000, noPublish, 0, noPublish.length));
            check(allMarker(noPublish), "known source truncation is not successful UDF output");
        }
        check(failed.open.get() == failed.close.get(), "failing range closes all actual sources");

        var blocked = new Counted(bytes);
        var image = blocked.openImage();
        byte[] discarded = new byte[701];
        Arrays.fill(discarded, MARKER);
        var worker = new FutureTask<Void>(() -> {
            try (image) {
                image.open();
                blocked.block.set(true);
                expectsIOException(() -> image.read(FILE, 12395, discarded, 0, discarded.length));
            }
            return null;
        });
        new Thread(worker, "owned-optical-test-worker").start();
        check(blocked.blocked.await(3, TimeUnit.SECONDS), "real UDF worker entered the source range");
        image.cancel();
        worker.get(3, TimeUnit.SECONDS);
        check(blocked.aborted.get() == 1 && blocked.open.get() == blocked.close.get() && allMarker(discarded),
                "asynchronous cancellation only aborts its own lease without stale bytes");
        healthy.owner.set(false);
        try (var replacement = new Counted(bytes).openImage()) {
            replacement.open();
            verifyOpticalBytes(replacement);
        }
        System.out.println("PASS actual libudfread 1.2.0 over TV JNI+Media3: both disc-marker paths, forward/reverse sectors, EOF, wrong owner, canceled/truncated range and no partial bytes");
    }

    private static void directShapeBeforeOpen(byte[] bytes) throws IOException {
        var d = new DataSpec.Builder().setUri("memory://optical-fixture").setLength(bytes.length - 1).build();
        // This provider must not be acquired when the optical size is invalid.
        new TvUdfImage(new MpvProgressiveInput(() -> { throw new AssertionError("invalid image entered source"); },
                d, () -> true, true)).close();
    }

    private static void verifyOpticalBytes(TvUdfImage image) throws IOException {
        content(image, INDEX, "unprotected Blu-ray marker\n");
        content(image, DVD, "unprotected DVD marker\n");
        check(image.size(FILE) == CLIP_LEN, "disc file's real UDF size");
        byte[] output = new byte[6003];
        for (int position : new int[] {2001, 25472, 4095, CLIP_LEN - 121, CLIP_LEN}) {
            Arrays.fill(output, MARKER);
            int n = image.read(FILE, position, output, 3, 5996);
            check(n == Math.min(5996, CLIP_LEN - position), "UDF expected range or EOF");
            for (int i = 0; i < n; i++) {
                int j = position + i;
                check(output[i + 3] == (byte)(j * 131 + (j >> 5)), "exact cross-block bytes");
            }
            check(output[0] == MARKER && output[1] == MARKER && output[2] == MARKER && output[3 + n] == MARKER &&
                    output[output.length - 1] == MARKER, "bounded destination/short EOF");
        }
        expectsIOException(() -> image.read(FILE, CLIP_LEN + 1, output, 0, 1));
    }

    private static void content(TvUdfImage image, String path, String expected) throws IOException {
        byte[] truth = expected.getBytes(StandardCharsets.US_ASCII);
        byte[] actual = new byte[truth.length];
        check(image.size(path) == truth.length && image.read(path, 0, actual, 0, actual.length) == truth.length &&
                Arrays.equals(actual, truth), "native optical marker bytes");
    }

    private static final class Counted {
        final byte[] bytes;
        final AtomicBoolean owner = new AtomicBoolean(true);
        final AtomicBoolean block = new AtomicBoolean(), eof = new AtomicBoolean();
        final CountDownLatch blocked = new CountDownLatch(1), released = new CountDownLatch(1);
        final AtomicInteger open = new AtomicInteger(), close = new AtomicInteger(), read = new AtomicInteger(), aborted = new AtomicInteger();
        Counted(byte[] bytes) { this.bytes = bytes; }

        TvUdfImage openImage() throws IOException {
            var spec = new DataSpec.Builder().setUri("memory://optical-fixture").setLength(bytes.length).build();
            return new TvUdfImage(new MpvProgressiveInput(() -> new MpvProgressiveInput.SourceLease() {
                private final ByteArrayDataSource data = new ByteArrayDataSource(bytes);
                @Override public long open(DataSpec request) throws IOException {
                    check(spec.uri.equals(request.uri), "absolute original image only");
                    open.incrementAndGet();
                    return data.open(request);
                }
                @Override public int read(byte[] buffer, int offset, int length) throws IOException {
                    read.incrementAndGet();
                    if (block.get()) {
                        blocked.countDown();
                        try {
                            if (!released.await(2, TimeUnit.SECONDS)) throw new IOException("fixture did not retire");
                        } catch (InterruptedException interrupted) {
                            Thread.currentThread().interrupt();
                            throw new IOException("fixture interrupted");
                        }
                        // Deliberately allow a late ByteArrayDataSource read. The App, not
                        // a fake transfer layer, must enforce no publication after cancel.
                    }
                    if (eof.get()) return -1;
                    return data.read(buffer, offset, Math.min(length, 73));
                }
                @Override public void abort() { aborted.incrementAndGet(); released.countDown(); }
                @Override public void close() throws IOException { close.incrementAndGet(); data.close(); }
                @Override public Uri getUri() { return data.getUri(); }
                @Override public void addTransferListener(TransferListener listener) { data.addTransferListener(listener); }
            }, spec, owner::get, true));
        }
    }

    private static boolean allMarker(byte[] value) {
        for (byte item : value) if (item != MARKER) return false;
        return true;
    }

    @FunctionalInterface private interface Checked { void run() throws IOException; }

    private static void expectsIOException(Checked action) throws IOException {
        try { action.run(); }
        catch (IOException expected) { return; }
        throw new AssertionError("optical failure was accepted");
    }

    private static void check(boolean ok, String what) {
        if (!ok) throw new AssertionError(what);
    }
}
