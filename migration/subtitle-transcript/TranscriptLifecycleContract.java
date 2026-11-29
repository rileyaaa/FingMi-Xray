// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.text;

import androidx.media3.common.text.SubtitleContent;
import java.io.IOException;
import java.util.Arrays;
import java.util.Collections;
import java.util.concurrent.Callable;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.Supplier;

public final class TranscriptLifecycleContract {
  private static int checks;
  private static void check(boolean ok) {
    checks++;
    if (!ok) throw new AssertionError("check " + checks);
  }
  private static SubtitleContent value(String text) {
    SubtitleContent.Builder b = new SubtitleContent.Builder(8, 128);
    b.add(1000000L, 2500000L, text, false);
    return b.build();
  }
  private static void await(CountDownLatch latch) throws InterruptedException {
    if (!latch.await(5, TimeUnit.SECONDS)) throw new AssertionError("latch timed out");
  }
  private static SubtitleContent awaitResult(Supplier<SubtitleContent> poll) throws Exception {
    long end = System.nanoTime() + TimeUnit.SECONDS.toNanos(5);
    SubtitleContent result;
    do {
      result = poll.get();
      if (result.state != SubtitleContent.State.LOADING) return result;
      Thread.sleep(1);
    } while (System.nanoTime() < end);
    throw new AssertionError("load timed out");
  }
  private static SubtitleContent unexpected() { throw new AssertionError("duplicate load"); }
  private static String text(SubtitleContent content) { return content.entries.get(0).text; }

  // Real Callable that deliberately ignores cancellation until a test releases it.
  private static final class Late implements Callable<SubtitleContent> {
    final CountDownLatch entered = new CountDownLatch(1), release = new CountDownLatch(1);
    final CountDownLatch interrupted = new CountDownLatch(1);
    private final String label;
    Late(String label) { this.label = label; }
    @Override public SubtitleContent call() throws Exception {
      entered.countDown();
      long end = System.nanoTime() + TimeUnit.SECONDS.toNanos(5);
      for (;;) {
        try {
          if (!release.await(Math.max(1, end - System.nanoTime()), TimeUnit.NANOSECONDS))
            throw new IOException("late fixture timeout");
          return value(label);
        } catch (InterruptedException ignored) { interrupted.countDown(); }
      }
    }
  }

  // Both workers must reach later tasks, proving the former Callable returned
  // and its attempted publication has completed before the assertion.
  private static void drain(TranscriptLoads loads, Object owner, String prefix) throws Exception {
    CountDownLatch entered = new CountDownLatch(2), release = new CountDownLatch(1);
    Callable<SubtitleContent> barrier = () -> {
      entered.countDown(); await(release); return value("barrier");
    };
    try {
      loads.get(owner, prefix + "1", 0, barrier);
      loads.get(owner, prefix + "2", 0, barrier);
      await(entered);
    } finally { release.countDown(); }
  }

  private static void switchAndLateResults() throws Exception {
    try (TranscriptLoads loads = new TranscriptLoads()) {
      Object a = new Object(), b = new Object();
      loads.activate(a); loads.setEnabled(true);
      Late old = new Late("old");
      try {
        check(loads.get(a, "same", 0, old) == SubtitleContent.LOADING);
        await(old.entered);
        loads.activate(b); await(old.interrupted);
        check(loads.get(a, "same", 0, TranscriptLifecycleContract::unexpected) == SubtitleContent.UNSUPPORTED);
        SubtitleContent fresh = awaitResult(() -> loads.get(b, "same", 0, () -> value("new")));
        check(text(fresh).equals("new"));
        old.release.countDown(); drain(loads, b, "switch-");
        check(loads.get(b, "same", 0, TranscriptLifecycleContract::unexpected) == fresh);
        check(!loads.canRetry(a, "same"));
      } finally { old.release.countDown(); }
    }
  }

  private static void cancelAndReopen() throws Exception {
    try (TranscriptLoads loads = new TranscriptLoads()) {
      Object owner = new Object(); loads.activate(owner); loads.setEnabled(true);
      Late old = new Late("closed-panel");
      try {
        loads.get(owner, "same", 0, old); await(old.entered);
        loads.setEnabled(false); await(old.interrupted);
        check(loads.get(owner, "same", 0, TranscriptLifecycleContract::unexpected) == SubtitleContent.UNSUPPORTED);
        loads.setEnabled(true);
        SubtitleContent fresh = awaitResult(() -> loads.get(owner, "same", 0, () -> value("reopened")));
        check(text(fresh).equals("reopened"));
        old.release.countDown(); drain(loads, owner, "panel-");
        check(loads.get(owner, "same", 0, TranscriptLifecycleContract::unexpected) == fresh);
      } finally { old.release.countDown(); }
    }
  }

  private static void trackChangeAndRetry() throws Exception {
    try (TranscriptLoads loads = new TranscriptLoads()) {
      Object owner = new Object(); loads.activate(owner); loads.setEnabled(true);
      Late old = new Late("deselected");
      try {
        loads.get(owner, "primary", 0, old); await(old.entered);
        loads.retain(owner, Collections.singleton("secondary")); await(old.interrupted);
        SubtitleContent secondary = awaitResult(() -> loads.get(owner, "secondary", 0, () -> value("secondary")));
        check(text(secondary).equals("secondary"));
        SubtitleContent fresh = awaitResult(() -> loads.get(owner, "primary", 0, () -> value("reselected")));
        check(text(fresh).equals("reselected"));
        old.release.countDown(); drain(loads, owner, "selection-");
        check(loads.get(owner, "primary", 0, TranscriptLifecycleContract::unexpected) == fresh);
        AtomicInteger reads = new AtomicInteger();
        check(awaitResult(() -> loads.get(owner, "error", 0, () -> {
          reads.incrementAndGet(); throw new IOException("fixture");
        })) == SubtitleContent.ERROR);
        check(loads.canRetry(owner, "error"));
        check(loads.get(owner, "error", 0, TranscriptLifecycleContract::unexpected) == SubtitleContent.ERROR);
        check(reads.get() == 1);
        loads.retry(owner, "error");
        check(!loads.canRetry(owner, "error"));
        check(text(awaitResult(() -> loads.get(owner, "error", 0, () -> value("retry")))).equals("retry"));
        check(!loads.canRetry(owner, "error"));
      } finally { old.release.countDown(); }
    }
  }

  private static void queuedCancellationAndClose() throws Exception {
    try (TranscriptLoads loads = new TranscriptLoads()) {
      Object owner = new Object(), next = new Object();
      loads.activate(owner); loads.setEnabled(true);
      Late a = new Late("a"), b = new Late("b"); AtomicInteger queued = new AtomicInteger();
      try {
        loads.get(owner, "a", 0, a); loads.get(owner, "b", 0, b);
        await(a.entered); await(b.entered);
        for (int i = 0; i < 4; i++) loads.get(owner, "q" + i, 0, () -> {
          queued.incrementAndGet(); return value("queued");
        });
        check(loads.get(owner, "saturated", 0, TranscriptLifecycleContract::unexpected) == SubtitleContent.ERROR);
        check(loads.canRetry(owner, "saturated"));
        loads.activate(next); await(a.interrupted); await(b.interrupted);
        a.release.countDown(); b.release.countDown(); drain(loads, next, "queue-");
        check(queued.get() == 0);
        check(text(awaitResult(() -> loads.get(next, "same", 0, () -> value("next")))).equals("next"));
      } finally { a.release.countDown(); b.release.countDown(); }
    }
    TranscriptLoads loads = new TranscriptLoads(); Object owner = new Object(); Late late = new Late("released");
    try {
      loads.activate(owner); loads.setEnabled(true); loads.get(owner, "same", 0, late); await(late.entered);
      loads.close(); await(late.interrupted);
      late.release.countDown(); loads.activate(owner); loads.setEnabled(true);
      check(loads.get(owner, "same", 0, TranscriptLifecycleContract::unexpected) == SubtitleContent.UNSUPPORTED);
      check(!loads.canRetry(owner, "same"));
    } finally { late.release.countDown(); loads.close(); }
  }

  private static void offsetsAndStableSnapshots() throws Exception {
    SubtitleContent raw = value("offset");
    check(raw.offsetByMs(0) == raw);
    SubtitleContent shifted = raw.offsetByMs(-1500);
    check(shifted.entries.get(0).startTimeUs == -500000L);
    check(shifted.entries.get(0).endTimeUs == 1000000L);
    check(raw.entries.get(0).startTimeUs == 1000000L && shifted.state == raw.state);
    SubtitleContent.Builder b = new SubtitleContent.Builder(1, 8);
    b.add(10, SubtitleContent.TIME_UNSET, "open", false); b.add(20, 30, "over", false);
    SubtitleContent truncated = b.build().offsetByMs(1);
    check(truncated.state == SubtitleContent.State.TRUNCATED);
    check(truncated.entries.get(0).endTimeUs == SubtitleContent.TIME_UNSET);
    check(SubtitleContent.ERROR.offsetByMs(20) == SubtitleContent.ERROR);
    try { raw.offsetByMs(Long.MAX_VALUE); throw new AssertionError(); }
    catch (ArithmeticException expected) { checks++; }
    try (TranscriptLoads loads = new TranscriptLoads()) {
      Object owner = new Object(); AtomicInteger reads = new AtomicInteger();
      loads.activate(owner); loads.setEnabled(true);
      SubtitleContent first = awaitResult(() -> loads.get(owner, "a", 100, () -> { reads.incrementAndGet(); return raw; }));
      check(first.entries.get(0).startTimeUs == 1100000L);
      check(loads.get(owner, "a", 100, TranscriptLifecycleContract::unexpected) == first);
      SubtitleContent second = loads.get(owner, "a", -200, TranscriptLifecycleContract::unexpected);
      check(second.entries.get(0).startTimeUs == 800000L);
      check(loads.get(owner, "a", -200, TranscriptLifecycleContract::unexpected) == second);
      check(loads.get(owner, "a", 0, TranscriptLifecycleContract::unexpected) == raw && reads.get() == 1);
    }
  }

  private static final class Media {
    final Object generation; final String uri;
    Media(Object generation, String uri) { this.generation = generation; this.uri = uri; }
  }
  private static void owners() {
    TranscriptOwners<Media, Object> owners = new TranscriptOwners<>(
        (a, b) -> a.generation == b.generation && a.uri.equals(b.uri), item -> new Object());
    Media a = new Media(new Object(), "same"), b = new Media(new Object(), "same");
    Media c = new Media(new Object(), "same");
    Object sa = owners.source(a); check(owners.activate(a) == sa);
    check(owners.activate(new Media(a.generation, "same")) == sa);
    owners.preload(b); Object sb = owners.source(b); check(owners.current() == sa);
    check(owners.activate(b) == sb); owners.preload(null); check(owners.current() == sb);
    owners.preload(c); Object sc = owners.source(c); owners.preload(null);
    check(owners.current() == sb);
    check(owners.activate(c) != sc); // cancelled retained source is not promoted
    Object replaced = owners.source(c); check(owners.current() == replaced);
    check(owners.activate(a) != sa); // no previous source cache
    owners.clear(); check(owners.current() == null);
    check(owners.activate(a) != sa);
  }

  private static void externalIds() {
    java.util.List<String> ids = Arrays.asList("external:one", "external:two", null);
    check(ExternalSubtitleId.indexOf("1:external:one", ids) == 0);
    check(ExternalSubtitleId.indexOf("2:external:two", ids) == 1);
    check(ExternalSubtitleId.indexOf("external:one", ids) == -1);
    check(ExternalSubtitleId.indexOf("0:external:one", ids) == -1);
    check(ExternalSubtitleId.indexOf("2:external:one", ids) == -1);
    check(ExternalSubtitleId.indexOf("01:external:one", ids) == -1);
    check(ExternalSubtitleId.indexOf("0:1:external:one", ids) == -1);
    check(ExternalSubtitleId.indexOf("1:external:one", Arrays.asList("external:one", "external:one")) == -1);
    check(ExternalSubtitleId.indexOf("3:null", ids) == -1);
    check(ExternalSubtitleId.indexOf(null, ids) == -1);
    check(ExternalSubtitleId.indexOf("1:external:", Collections.singletonList("external:")) == -1);
  }

  public static void main(String[] args) throws Exception {
    owners(); externalIds(); offsetsAndStableSnapshots(); switchAndLateResults(); cancelAndReopen();
    trackChangeAndRetry(); queuedCancellationAndClose();
    System.out.println("PASS_SUBTITLE_TRANSCRIPT_LOCAL " + checks + " REAL_EXECUTOR_OWNERSHIP_NOT_ANDROID_PLAYER");
  }
}
