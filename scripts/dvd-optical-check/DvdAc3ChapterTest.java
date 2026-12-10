// SPDX-License-Identifier: GPL-3.0-only
package com.fingmi593.tv;

import java.io.BufferedWriter;
import java.io.IOException;
import java.io.OutputStream;
import java.nio.file.Files;
import java.nio.file.Path;

public final class DvdAc3ChapterTest {
    public static void main(String[] args) throws Exception {
        System.load(args[0]);
        System.load(args[1]);
        byte[] iso = Files.readAllBytes(Path.of(args[2]));
        var out = Path.of(args[3]);
        run(iso, 1, out, "full");
        run(iso, 2, out, "chapter2");
        run(iso, 2, out, "moved");
        require(Files.mismatch(out.resolve("chapter2.ac3"), out.resolve("moved.ac3")) == -1,
                "opening a chapter and repositioning an active title give identical audio bytes");
        require(Files.mismatch(out.resolve("chapter2.txt"), out.resolve("moved.txt")) == -1 &&
                Files.mismatch(out.resolve("chapter-two.ps"), out.resolve("moved.ps")) == -1,
                "active seek and fresh chapter open preserve identical clock and same original program packs");
        rejectsStale(iso);
        for (int i = 4; i < args.length; i++) rejectsBadPes(Files.readAllBytes(Path.of(args[i])));
        System.out.println("DVD_AC3_SCOPE_PASS actual native NAV, independent chapter ownership and monotonic original PTS");
    }

    private static void run(byte[] iso, int chapter, Path out, String label) throws Exception {
        MpvOwnerHttpInputTest.withOwnedBytes(iso, true, input -> {
            try (var title = new TvDvdTitle(input);
                 var ac3 = Files.newOutputStream(out.resolve(label + ".ac3"));
                 var pts = Files.newBufferedWriter(out.resolve(label + ".txt"));
                 var program = label.equals("moved") ? Files.newOutputStream(out.resolve("moved.ps"))
                         : OutputStream.nullOutputStream()) {
                if (label.equals("moved")) {
                    title.open(1, 1);
                    var previous = new DvdAc3Chapter(title, 0x80);
                    TvDvdTitle.Pack obsolete = null;
                    long previousFrames = 0;
                    for (int i = 0; i < 190; i++) {
                        obsolete = title.nextPack();
                        previousFrames += previous.accept(obsolete).size();
                    }
                    require(previousFrames > 1, "the actual old playing chapter delivered AC-3 before operator seek");
                    rejects(() -> title.seekChapter(3));
                    previous.accept(title.nextPack()); // out-of-range request didn't tear down the old chapter
                    title.seekChapter(2);
                    final var previousReceipt = obsolete;
                    rejects(() -> previous.accept(previousReceipt));
                    rejects(() -> new DvdAc3Chapter(title, 0x80).accept(previousReceipt));
                } else {
                    title.open(1, chapter);
                }
                var clip = new DvdAc3Chapter(title, 0x80);
                long count = 0, firstPts = -1, firstChapter = -1, prior = -1;
                TvDvdTitle.Pack p;
                while ((p = title.nextPack()) != null) {
                    if (label.equals("moved")) {
                        byte[] pack = new byte[TvDvdTitle.SECTOR_BYTES];
                        p.bytes().get(pack);
                        program.write(pack);
                    }
                    if (count == 0 && firstChapter < 0) firstChapter = p.chapter;
                    for (var frame : clip.accept(p)) {
                        if (prior >= 0) require(frame.pts90k - prior == DvdAc3Chapter.TICKS_PER_FRAME, "complete monotonic AC-3 clock");
                        else firstPts = frame.pts90k;
                        write(ac3, pts, frame);
                        prior = frame.pts90k;
                        require(++count < 300, "synthetic audio exceeded its independent cap");
                    }
                }
                clip.finish();
                require(firstChapter == chapter && count > 90 && firstPts >= clip.start90k() &&
                        firstPts - clip.start90k() < 2880, "first complete unit belongs to the intended NAV time");
                require((chapter == 2) == (clip.previousUnitBytesIgnored() == 1198), "only chapter 2 starts with an orphan");
                pts.write("summary " + chapter + " " + clip.start90k() + " " + firstPts + " " + count + " " +
                        clip.previousUnitBytesIgnored() + " " + clip.prerollUnitsIgnored());
                pts.newLine();
                System.out.printf("chapter %d first NAV=%d first AC3=%d frames=%d orphan=%d preroll=%d%n",
                        chapter, clip.start90k(), firstPts, count, clip.previousUnitBytesIgnored(), clip.prerollUnitsIgnored());
            }
        });
    }

    private static void rejectsStale(byte[] iso) throws Exception {
        MpvOwnerHttpInputTest.withOwnedBytes(iso, true, original -> {
            try (var old = new TvDvdTitle(original)) {
                old.open(1, 1);
                var first = old.nextPack();
                var firstRead = new DvdAc3Chapter(old, 0x80);
                require(firstRead.accept(first).isEmpty(), "fixture begins with video");
                rejects(() -> firstRead.accept(first)); // same receipt can't supply samples twice
                old.cancel();
                rejects(() -> new DvdAc3Chapter(old, 0x80).accept(first));
                MpvOwnerHttpInputTest.withOwnedBytes(iso, true, replacement -> {
                    try (var next = new TvDvdTitle(replacement)) {
                        next.open(1, 2);
                        var current = next.nextPack();
                        rejects(() -> new DvdAc3Chapter(next, 0x80).accept(first));
                        var currentRead = new DvdAc3Chapter(next, 0x80);
                        require(currentRead.accept(current).isEmpty(), "foreign input never mutates the active title");
                        rejects(currentRead::finish); // an active title is not EOF
                    }
                });
            }
        });
    }

    private static void rejectsBadPes(byte[] iso) throws Exception {
        MpvOwnerHttpInputTest.withOwnedBytes(iso, true, input -> {
            try (var title = new TvDvdTitle(input)) {
                title.open(1, 1);
                var track = new DvdAc3Chapter(title, 0x80);
                var video = title.nextPack();
                require(track.accept(video).isEmpty(), "video never carries a selected AC-3 unit");
                var malformed = title.nextPack();
                rejects(() -> track.accept(malformed));
                rejects(() -> track.accept(malformed));
            }
        });
    }

    private static void write(OutputStream data, BufferedWriter pts, DvdAc3Chapter.Frame frame) throws IOException {
        var buffer = frame.bytes();
        require(buffer.isReadOnly(), "ownership of original CRC bytes cannot be modified");
        byte[] bytes = new byte[buffer.remaining()];
        buffer.get(bytes);
        data.write(bytes);
        pts.write(frame.pts90k + " " + bytes.length);
        pts.newLine();
    }

    @FunctionalInterface private interface Action { void run() throws IOException; }

    private static void rejects(Action action) throws IOException {
        try {
            action.run();
        } catch (IOException expected) {
            return;
        }
        throw new AssertionError("retired, unfinished, foreign or duplicate chapter data accepted");
    }

    private static void require(boolean ok, String message) {
        if (!ok) throw new AssertionError(message);
    }
}
