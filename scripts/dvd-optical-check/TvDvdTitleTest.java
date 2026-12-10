// SPDX-License-Identifier: GPL-3.0-only
package com.fingmi593.tv;

import android.net.Uri;
import androidx.media3.datasource.ByteArrayDataSource;
import androidx.media3.datasource.DataSpec;
import androidx.media3.datasource.TransferListener;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.FutureTask;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;

public final class TvDvdTitleTest {
    private static final int BLOCK = TvDvdTitle.SECTOR_BYTES;
    private static final byte SENTINEL = 0x6b;

    public static void main(String[] args) throws Exception {
        System.load(args[0]);
        System.load(args[1]);
        byte[] bytes = Files.readAllBytes(Path.of(args[2]));
        byte[] flagged = Files.readAllBytes(Path.of(args[3]));
        byte[] all = capture(bytes, 1);
        byte[] second = capture(bytes, 2);
        require(all.length > second.length && second.length > 100 * BLOCK, "these are not identical chapter selections");
        require(Arrays.equals(all, all.length - second.length, all.length, second, 0, second.length),
                "chapter two yields the exact matching suffix of the full native title");
        Files.write(Path.of(args[4], "full-title.ps"), all);
        Files.write(Path.of(args[4], "chapter-two.ps"), second);
        var invalid = new Input(bytes);
        try (var title = invalid.title()) {
            rejects(() -> title.open(2, 1));
        }
        var chapter = new Input(bytes);
        try (var title = chapter.title()) {
            rejects(() -> title.open(1, 3));
        }
        require(invalid.opens.get() > 1 && invalid.closes.get() == invalid.opens.get() &&
                chapter.closes.get() == chapter.opens.get(), "native failure retires real image ranges");

        var bad = new Input(flagged);
        byte[] untouched = filled();
        try (var title = bad.title()) {
            title.open(1, 1);
            rejects(() -> title.next(untouched, 1));
            require(filled(untouched), "flagged PES must not be published or retried in the same title");
            rejects(() -> title.next(untouched, 1));
        }
        require(bad.closes.get() == bad.opens.get(), "flagged program retires its lease");

        var cancelled = new Input(bytes);
        try (var title = cancelled.title()) {
            title.cancel();
            rejects(() -> title.open(1, 1));
        }
        require(cancelled.opens.get() == 0, "cancel before open is local");

        var truncated = new Input(bytes);
        try (var title = truncated.title()) {
            title.open(1, 1);
            truncated.truncate.set(true);
            rejects(() -> title.next(untouched, 1));
            require(filled(untouched), "premature EOF is not natural title STOP");
        }
        require(truncated.closes.get() == truncated.opens.get(), "truncated disc closes exactly");

        var blocked = new Input(bytes);
        var title = blocked.title();
        var owner = new FutureTask<Void>(() -> {
            try (title) {
                title.open(1, 1);
                blocked.block.set(true);
                rejects(() -> title.next(untouched, 1));
            }
            return null;
        });
        new Thread(owner, "dvd-callback-fixture-owner").start();
        require(blocked.entered.await(5, TimeUnit.SECONDS), "actual native library is in the blocked image read");
        var stranger = new FutureTask<>(() -> {
            try {
                title.next(new byte[BLOCK], 0);
                return false;
            } catch (IllegalStateException expected) {
                return true;
            }
        });
        new Thread(stranger, "dvd-callback-fixture-stranger").start();
        require(stranger.get(2, TimeUnit.SECONDS), "other worker must not enter JNI");
        blocked.current.set(false);
        title.cancel();
        owner.get(5, TimeUnit.SECONDS);
        require(blocked.aborts.get() == 1 && blocked.closes.get() == blocked.opens.get() && filled(untouched),
                "supersession/cancellation interrupts exactly one in-flight source and publishes no stale sector");
        try (var replacement = new Input(bytes).title()) {
            replacement.open(1, 2);
            require(replacement.next(untouched, 1) == BLOCK, "a fresh owner can still stream");
        }
        System.out.printf("DVD_RANGE_PASS scopes=real-Media3/OkHttp chapter1-packs=%d chapter2-packs=%d invalid-title/chapter, flagged-PES, premature-EOF, wrong-worker, cancel/stale, exact-close%n",
                all.length / BLOCK, second.length / BLOCK);
    }

    private static byte[] capture(byte[] bytes, int chapter) throws Exception {
        var data = new ByteArrayOutputStream();
        MpvOwnerHttpInputTest.withOwnedBytes(bytes, true, input -> {
            try (var title = new TvDvdTitle(input)) {
                title.open(1, chapter);
                byte[] block = filled();
                for (int i = 0; i < 3000; i++) {
                    int n = title.next(block, 1);
                    if (n == 0) {
                        require(title.next(block, 1) == 0, "natural STOP is terminal and repeatable");
                        return;
                    }
                    require(n == BLOCK && block[0] == SENTINEL && block[BLOCK + 1] == SENTINEL,
                            "one complete pack, guard bytes untouched");
                    data.write(block, 1, n);
                }
                throw new AssertionError("title did not finish within its synthetic sector limit");
            }
        });
        return data.toByteArray();
    }

    private static final class Input {
        final byte[] bytes;
        final AtomicBoolean current = new AtomicBoolean(true), truncate = new AtomicBoolean(), block = new AtomicBoolean();
        final AtomicInteger opens = new AtomicInteger(), closes = new AtomicInteger(), aborts = new AtomicInteger();
        final CountDownLatch entered = new CountDownLatch(1), retired = new CountDownLatch(1);

        Input(byte[] bytes) { this.bytes = bytes; }

        TvDvdTitle title() throws IOException {
            var spec = new DataSpec.Builder().setUri("memory://dvd-test-lease").setLength(bytes.length).build();
            return new TvDvdTitle(new MpvProgressiveInput(() -> new MpvProgressiveInput.SourceLease() {
                private final ByteArrayDataSource data = new ByteArrayDataSource(bytes);
                @Override public long open(DataSpec request) throws IOException {
                    require(spec.uri.equals(request.uri), "only original scoped image can open");
                    opens.incrementAndGet();
                    return data.open(request);
                }
                @Override public int read(byte[] dest, int offset, int length) throws IOException {
                    if (block.get()) {
                        entered.countDown();
                        try {
                            if (!retired.await(5, TimeUnit.SECONDS)) throw new IOException("abort not received");
                        } catch (InterruptedException e) {
                            Thread.currentThread().interrupt();
                            throw new IOException("fixture interrupted");
                        }
                        // Deliberately complete the media read despite abort; owner may not publish.
                    }
                    return truncate.get() ? -1 : data.read(dest, offset, Math.min(length, 241));
                }
                @Override public void abort() { aborts.incrementAndGet(); retired.countDown(); }
                @Override public void close() throws IOException { closes.incrementAndGet(); data.close(); }
                @Override public Uri getUri() { return data.getUri(); }
                @Override public void addTransferListener(TransferListener listener) { data.addTransferListener(listener); }
            }, spec, current::get, true));
        }
    }

    private static byte[] filled() {
        var b = new byte[BLOCK + 2];
        Arrays.fill(b, SENTINEL);
        return b;
    }
    private static boolean filled(byte[] value) {
        for (byte item : value) if (item != SENTINEL) return false;
        return true;
    }
    @FunctionalInterface private interface Checked { void run() throws IOException; }
    private static void rejects(Checked action) throws IOException {
        try { action.run(); }
        catch (IOException expected) { return; }
        throw new AssertionError("invalid DVD input accepted");
    }
    private static void require(boolean ok, String what) {
        if (!ok) throw new AssertionError(what);
    }
}
