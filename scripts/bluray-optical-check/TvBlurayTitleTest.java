// SPDX-License-Identifier: GPL-3.0-only
package com.fingmi593.tv;

import android.net.Uri;
import androidx.media3.datasource.ByteArrayDataSource;
import androidx.media3.datasource.DataSpec;
import androidx.media3.datasource.TransferListener;

import java.io.IOException;
import java.io.OutputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.FutureTask;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.concurrent.atomic.AtomicInteger;

public final class TvBlurayTitleTest {
    private static final byte SENTINEL = 0x6b;
    private static final long SIZE = 5_474_304;
    private static final long CHAPTER_MARK = 2_698_560;
    private static final int SIGNAL_PREROLL = 576;

    public static void main(String[] args) throws Exception {
        System.load(args[0]);
        System.load(args[1]);
        Path stage = Path.of(args[2]);
        byte[] image = Files.readAllBytes(stage.resolve("clear.iso"));
        MpvOwnerHttpInputTest.withOwnedBytes(image, true, input -> {
            try (var title = new TvBlurayTitle(input)) {
                metadata(title.open());
                long front = title.epoch();
                byte[] out = sentinel();
                var first = title.read(front, out, 1, TvBlurayTitle.CHUNK);
                require(first.epoch() == front && first.firstByte() == 0 && first.bytes() == TvBlurayTitle.CHUNK,
                        "native select title genuinely returned its first range");
                reject(() -> title.seekChapter(2));
                var next = title.read(front, out, 1, TvBlurayTitle.CHUNK);
                require(next.firstByte() == first.afterByte(), "invalid mark preserves existing title");
                var chapter = title.seekChapter(1); // active seek, not a second volume opened by filename
                require(chapter.epoch() != front && chapter.mark90k() == 270270 && chapter.markByte() == CHAPTER_MARK,
                        "real playlist marker returned once with a new generation");
                Arrays.fill(out, SENTINEL);
                reject(() -> title.read(front, out, 1, TvBlurayTitle.CHUNK));
                require(unwritten(out), "superseded position reads cannot publish any buffered range");
                try (var ps = Files.newOutputStream(stage.resolve("seek-active.m2ts"))) {
                    copy(title, chapter.epoch(), CHAPTER_MARK - SIGNAL_PREROLL, ps);
                }
                var start = title.seekChapter(0);
                require(start.mark90k() == 0 && start.markByte() == SIGNAL_PREROLL, "native backwards seek back to the real first mark");
                try (var ps = Files.newOutputStream(stage.resolve("full.m2ts"))) {
                    copy(title, start.epoch(), 0, ps);
                }
            }
        });
        try (var next = new Counted(image).title()) {
            metadata(next.open());
            var seek = next.seekChapter(1);
            try (var ps = Files.newOutputStream(stage.resolve("seek-fresh.m2ts"))) {
                copy(next, seek.epoch(), CHAPTER_MARK - SIGNAL_PREROLL, ps);
            }
        }
        require(Files.mismatch(stage.resolve("seek-active.m2ts"), stage.resolve("seek-fresh.m2ts")) == -1,
                "active and fresh chapter selection produce identical transport");
        var marker = new Counted(Files.readAllBytes(stage.resolve("protected-marker.iso")));
        try (var title = marker.title()) { reject(title::open); }
        require(marker.opens.get() > 0 && marker.opens.get() == marker.closes.get(), "marker denies before title/read and closes source");
        var flagged = new Counted(Files.readAllBytes(stage.resolve("flagged-packet.iso")));
        byte[] unchanged = sentinel();
        try (var title = flagged.title()) {
            title.open();
            reject(() -> title.read(title.epoch(), unchanged, 1, TvBlurayTitle.CHUNK));
            require(unwritten(unchanged), "flagged transport data never escapes");
        }
        require(flagged.opens.get() == flagged.closes.get(), "packet rejection retires known ranges");
        var broken = new Counted(image);
        try (var title = broken.title()) {
            title.open();
            broken.truncate.set(true);
            reject(() -> title.read(title.epoch(), unchanged, 1, TvBlurayTitle.CHUNK));
        }
        require(broken.opens.get() == broken.closes.get() && unwritten(unchanged), "truncation before native EOF must fail");
        var blocked = new Counted(image);
        var title = blocked.title();
        var owner = new FutureTask<Void>(() -> {
            try (title) {
                title.open();
                blocked.block.set(true);
                reject(() -> title.read(title.epoch(), unchanged, 1, TvBlurayTitle.CHUNK));
            }
            return null;
        });
        new Thread(owner, "clear-bd-owner").start();
        require(blocked.entered.await(5, TimeUnit.SECONDS), "actual native read entered the original transport");
        var stranger = new FutureTask<>(() -> {
            try {
                title.read(1, sentinel(), 1, TvBlurayTitle.CHUNK);
                return false;
            } catch (IllegalStateException expected) {
                return true;
            }
        });
        new Thread(stranger, "clear-bd-foreign").start();
        require(stranger.get(2, TimeUnit.SECONDS), "foreign thread must not enter BD JNI");
        blocked.active.set(false);
        title.cancel();
        owner.get(5, TimeUnit.SECONDS);
        require(blocked.aborts.get() == 1 && blocked.opens.get() == blocked.closes.get() && unwritten(unchanged),
                "only original in-flight source is aborted, no byte publication when the native read returns");
        System.out.println("CLEAR_BD_OWNER_PASS exact scoped title+ranges, original native track PID, two seeks, stale/owner/cancel/EOF/markers");
    }

    private static void metadata(TvBlurayTitle.Info m) {
        require(m.playlist() == 1 && m.duration90k() == 540540 && m.bytes() == SIZE && m.chapters().size() == 2 &&
                m.chapters().get(0).equals(new TvBlurayTitle.Chapter(0, SIGNAL_PREROLL)) &&
                m.chapters().get(1).equals(new TvBlurayTitle.Chapter(270270, CHAPTER_MARK)), "real libbluray playlist/chapter");
        require(m.tracks().size() == 3 &&
                m.tracks().get(0).equals(new TvBlurayTitle.Track(0x1011, 0x1b, true, "")) &&
                m.tracks().get(1).equals(new TvBlurayTitle.Track(0x1100, 0x81, false, "eng")) &&
                m.tracks().get(2).equals(new TvBlurayTitle.Track(0x1101, 0x81, false, "jpn")), "official playlist PIDs; do not invent a null-PID audio track");
    }

    private static void copy(TvBlurayTitle t, long epoch, long start, OutputStream sink) throws IOException {
        byte[] out = sentinel();
        long cursor = start;
        for (int reads = 0; reads < 250; reads++) {
            var r = t.read(epoch, out, 1, TvBlurayTitle.CHUNK);
            require(r.epoch() == epoch && r.firstByte() == cursor && r.afterByte() == r.firstByte() + r.bytes() &&
                    out[0] == SENTINEL && out[out.length - 1] == SENTINEL, "exact logical position, ranges and copy width");
            if (r.bytes() == 0) {
                require(r.afterByte() == SIZE && t.read(epoch, out, 1, TvBlurayTitle.CHUNK).bytes() == 0, "true bounded EOF");
                return;
            }
            sink.write(out, 1, r.bytes());
            cursor = r.afterByte();
        }
        throw new AssertionError("synthetic title exceeded expected bound");
    }

    private static final class Counted {
        final byte[] bytes;
        final AtomicBoolean active = new AtomicBoolean(true), block = new AtomicBoolean(), truncate = new AtomicBoolean();
        final AtomicInteger opens = new AtomicInteger(), closes = new AtomicInteger(), aborts = new AtomicInteger();
        final CountDownLatch entered = new CountDownLatch(1), released = new CountDownLatch(1);
        Counted(byte[] bytes) { this.bytes = bytes; }
        TvBlurayTitle title() throws IOException {
            var spec = new DataSpec.Builder().setUri("memory://clear-bd-fixture").setLength(bytes.length).build();
            return new TvBlurayTitle(new MpvProgressiveInput(() -> new MpvProgressiveInput.SourceLease() {
                private final ByteArrayDataSource data = new ByteArrayDataSource(bytes);
                @Override public long open(DataSpec requested) throws IOException {
                    require(spec.uri.equals(requested.uri), "never another image locator");
                    opens.incrementAndGet();
                    return data.open(requested);
                }
                @Override public int read(byte[] b, int start, int n) throws IOException {
                    if (block.get()) {
                        entered.countDown();
                        try {
                            if (!released.await(5, TimeUnit.SECONDS)) throw new IOException("not retired");
                        } catch (InterruptedException e) {
                            Thread.currentThread().interrupt();
                            throw new IOException("fixture interrupted");
                        }
                    }
                    return truncate.get() ? -1 : data.read(b, start, Math.min(n, 439));
                }
                @Override public void abort() { aborts.incrementAndGet(); released.countDown(); }
                @Override public void close() throws IOException { closes.incrementAndGet(); data.close(); }
                @Override public Uri getUri() { return data.getUri(); }
                @Override public void addTransferListener(TransferListener listener) { data.addTransferListener(listener); }
            }, spec, active::get, true));
        }
    }

    private static byte[] sentinel() {
        byte[] b = new byte[TvBlurayTitle.CHUNK + 2];
        Arrays.fill(b, SENTINEL);
        return b;
    }
    private static boolean unwritten(byte[] b) {
        for (byte item : b) if (item != SENTINEL) return false;
        return true;
    }
    @FunctionalInterface private interface Checked { void run() throws IOException; }
    private static void reject(Checked action) throws IOException {
        try { action.run(); }
        catch (IOException expected) { return; }
        throw new AssertionError("unsupported Blu-ray input accepted");
    }
    private static void require(boolean ok, String issue) {
        if (!ok) throw new AssertionError(issue);
    }
}
