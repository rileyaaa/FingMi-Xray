package androidx.media3.exoplayer.text;

import androidx.media3.common.text.SubtitleContent;

import java.io.IOException;
import java.util.List;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;

public final class TranscriptCheck {
    private static final SubtitleContent FIRST = new SubtitleContent(List.of(
            new SubtitleContent.Entry(37_000, 900_000, "中", false)), SubtitleContent.State.COMPLETE);
    private static final SubtitleContent SECOND = new SubtitleContent(List.of(
            new SubtitleContent.Entry(37_000, 900_000, "Eng", false)), SubtitleContent.State.COMPLETE);

    private static void check(boolean pass) { if (!pass) throw new AssertionError(); }

    private static void history() {
        var budget = new TranscriptBuffer.Budget();
        var first = new TranscriptBuffer(budget);
        var second = new TranscriptBuffer(budget);
        first.add(290_000, 400_000, "字幕", false);
        first.add(100_000, 600_000, "A", false);
        first.add(100_000, 600_000, "B", false);
        first.add(100_000, 601_000, null, true);
        SubtitleContent before = first.snapshot();
        check(before.state == SubtitleContent.State.PARTIAL && before.entries.size() == 4);
        check(before.entries.get(0).text.equals("A") && before.entries.get(1).text.equals("B")
                && before.entries.get(2).image && before.entries.get(3).text.equals("字幕"));
        first.add(290_000, 400_000, "字幕", false);
        first.add(-1, 1, "relative", false);
        first.add(0, 42, "   ", false);
        first.add(0, 0, "ignore", false);
        check(first.snapshot() == before);
        first.add(37_000, 40_000, "字幕", false);
        check(first.snapshot().entries.size() == 5 && before.entries.size() == 4);
        for (int n = 0; n < 19_995; n++) second.add(n, n + 1, "x", false);
        check(second.snapshot().state == SubtitleContent.State.PARTIAL);
        second.add(0, 1, "x", false); // duplicate at the bound
        check(second.snapshot().state == SubtitleContent.State.PARTIAL);
        second.add(0, 1, "y", false);
        check(second.snapshot().state == SubtitleContent.State.TRUNCATED);
        check(second.snapshot().entries.size() == 19_995);
        var huge = new TranscriptBuffer(new TranscriptBuffer.Budget());
        huge.add(1, 2, "x".repeat(2 * 1024 * 1024 + 1), false);
        check(huge.snapshot().state == SubtitleContent.State.TRUNCATED && huge.snapshot().entries.isEmpty());
    }

    private static void sources() {
        var sources = new TranscriptSources<String, String>();
        String active = new String("same");
        String next = new String("same");
        String key = new String("same");
        Object source1 = new Object(), source2 = new Object();
        sources.add(source1, active, active, "original");
        sources.preload(next);
        sources.add(source2, next, key, "next");
        check(sources.current(active).equals("original"));
        check(sources.current(new String("same")) == null);
        check(sources.current(next).equals("next") && sources.current(key).equals("next"));
        sources.preload(null);
        check(sources.current(key).equals("next"));
        sources.add(source1, key, next, "other");
        check(sources.current(active) == null && sources.current(key) == null);
        sources.clear();
        check(sources.current(next) == null);
        java.lang.ref.Reference.reachabilityFence(source1);
        java.lang.ref.Reference.reachabilityFence(source2);
    }

    private static SubtitleContent waitFor(TranscriptLoads<String> files, Object owner,
                                            String id, TranscriptLoads.Reader reader) throws Exception {
        for (int n = 0; n < 200; n++) {
            var value = files.content(owner, id, reader);
            if (value.state != SubtitleContent.State.LOADING) return value;
            Thread.sleep(5);
        }
        throw new AssertionError("No completion");
    }

    private static void requests() throws Exception {
        var files = new TranscriptLoads<String>();
        Object item = new String("same");
        Object other = new String("same");
        var started = new CountDownLatch(2);
        var release = new CountDownLatch(1);
        var retired = new CountDownLatch(2);
        var count = new AtomicInteger();
        TranscriptLoads.Reader delayed = () -> {
            count.incrementAndGet();
            started.countDown();
            while (true) {
                try { if (release.await(4, TimeUnit.SECONDS)) break; else throw new IOException(); }
                catch (InterruptedException ignored) { /* provider completes late */ }
            }
            retired.countDown();
            return FIRST;
        };
        try (files) {
            check(files.content(item, "main", delayed) == SubtitleContent.UNSUPPORTED);
            files.changeOwner(item);
            check(files.content(item, "main", delayed) == SubtitleContent.LOADING);
            check(files.content(item, "second", delayed) == SubtitleContent.LOADING);
            check(started.await(2, TimeUnit.SECONDS));
            for (int n = 0; n < 100; n++) {
                files.changeOwner(item);
                check(files.content(item, "main", delayed) == SubtitleContent.LOADING);
            }
            check(count.get() == 2);
            files.changeOwner(other);
            check(files.content(item, "main", delayed) == SubtitleContent.UNSUPPORTED);
            check(files.content(other, "main", () -> SECOND) == SubtitleContent.LOADING);
            check(files.content(other, "second", () -> { throw new IOException(); }) == SubtitleContent.LOADING);
            release.countDown();
            check(retired.await(2, TimeUnit.SECONDS));
            check(waitFor(files, other, "main", delayed) == SECOND);
            check(waitFor(files, other, "second", delayed).state == SubtitleContent.State.ERROR);
            check(files.retryable(other, "second") && !files.retryable(item, "second"));
            check(waitFor(files, other, "second", delayed).state == SubtitleContent.State.ERROR);
            files.retry(other, "second");
            check(waitFor(files, other, "second", () -> FIRST) == FIRST);
            check(waitFor(files, other, "main", delayed) == SECOND);
            check(waitFor(files, other, "third", () -> SubtitleContent.LOADING).state == SubtitleContent.State.ERROR);
            check(waitFor(files, other, "second", () -> SECOND) == SECOND); // evicted
            check(count.get() == 2);
            files.changeOwner(null);
            check(files.content(other, "main", delayed) == SubtitleContent.UNSUPPORTED);
        } finally { release.countDown(); }
        files.changeOwner(item);
        check(files.content(item, "main", delayed) == SubtitleContent.UNSUPPORTED);
    }

    public static void main(String[] args) throws Exception {
        history();
        sources();
        requests();
        System.out.println("OPEN_TRANSCRIPT 20000 overlapping/seek history, identity/preload, dual reads, stale retirement, retry and close");
    }
}
