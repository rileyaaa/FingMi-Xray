// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.libass;

import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;

/** Compiles the actual route/lease and clock implementation, without Android stand-ins. */
public final class LibassRouteContract {
  private static int checks;
  private static void check(boolean ok, String why) {
    if (!ok) throw new AssertionError(why);
    checks++;
  }
  private static final long U = LibassRouteIndex.UNSET;
  private static void await(CountDownLatch l) throws InterruptedException {
    if (!l.await(5, TimeUnit.SECONDS)) throw new AssertionError("fixture timeout");
  }
  public static void main(String[] args) throws Exception {
    LibassRouteIndex<String, String> index = new LibassRouteIndex<>();
    LibassRouteIndex.Period<String> old = new LibassRouteIndex.Period<>("old extractor");
    LibassRouteIndex.Period<String> next = new LibassRouteIndex.Period<>("next extractor");
    LibassRouteIndex.Period<String> external = new LibassRouteIndex.Period<>("external extractor");
    String raw = new String("7"), merged = new String("0:7"), nextRaw = new String("7"), nextMerged = new String("0:7");
    String secondRaw = new String("9"), secondMerged = new String("0:9");
    String extRaw = new String("external:same"), extMerged = new String("1:external:same");
    index.register(raw, old, "7", true); index.register(secondRaw, old, "9", true);
    index.register(nextRaw, next, "7", true); index.register(extRaw, external, "external:same", false);
    index.alias(merged, raw, 0); index.alias(secondMerged, secondRaw, -300123);
    index.alias(nextMerged, nextRaw, 1000123); index.alias(extMerged, extRaw, 2000049);
    LibassRouteIndex.Route<String> a = index.lookup(merged), b = index.lookup(secondMerged);
    LibassRouteIndex.Route<String> n = index.lookup(nextMerged), e = index.lookup(extMerged);
    check(a != null && b != null && n != null && e != null, "actual group aliases");
    check(index.lookup(new String("0:7")) == null, "equal but foreign selected group");
    check(index.lookup("7") == null, "string ID not group identity");
    check(a.rawId.equals("7") && a.embedded && a.childOffsetUs == 0, "exact raw embedded ID");
    check(a.use(x -> x).equals("old extractor") && n.use(x -> x).equals("next extractor"), "same IDs isolated by actual period");
    check(!a.sameTrack(n), "equal track across periods not same owner");
    check(a.sameTrack(index.lookup(raw)), "actual alias same native track");
    check(!a.sameTrack(b), "two tracks within one extractor");
    check(!e.embedded && e.rawId.equals("external:same") && e.use(x -> x).equals("external extractor"), "external original ID and separate extractor");
    check(index.lookup(new String("1:external:same")) == null, "external text lookalike not alias");
    check(LibassRouteIndex.nativeTime(4000123, n.childOffsetUs, 250000) == 2750000, "actual positive merge offset and user delay");
    check(LibassRouteIndex.nativeTime(4000123, b.childOffsetUs, -250000) == 4550246, "negative merge offset and second offset");
    check(LibassRouteIndex.nativeTime(4000123, e.childOffsetUs, 1000) == 1999074, "external child time");
    check(LibassRouteIndex.nativeTime(0, 0, 1000000) == -1000000, "delay before zero is not clamped to zero");
    check(LibassRouteIndex.nativeTime(7000, 0, -3000) == 10000, "negative user delay");
    check(LibassRouteIndex.nativeTime(1000000, 0, 0) == 1000000, "seek backward exact time");
    check(LibassRouteIndex.nativeTime(9000000, 0, 0) == 9000000, "seek forward exact time");
    check(LibassRouteIndex.nativeTime(U, 0, 0) == U, "unknown playing position");
    check(LibassRouteIndex.nativeTime(0, U, 0) == U, "unknown child offset");
    check(LibassRouteIndex.nativeTime(0, 0, U) == U, "unknown user offset");
    check(LibassRouteIndex.nativeTime(Long.MAX_VALUE, -1, 0) == U, "first subtraction overflow");
    check(LibassRouteIndex.nativeTime(Long.MAX_VALUE, 0, -1) == U, "second subtraction overflow");
    String nested = new String("2:0:9"); index.alias(nested, secondMerged, 500000);
    check(index.lookup(nested).childOffsetUs == 199877 && index.lookup(nested).sameTrack(b), "actual nested alias offset composition");
    String huge = new String("huge"), overflow = new String("overflow");
    index.alias(huge, raw, Long.MAX_VALUE); index.alias(overflow, huge, 1);
    check(index.lookup(overflow) == null, "alias overflow rejected");
    String missing = new String("missing"); index.alias(missing, new String("7"), 0);
    check(index.lookup(missing) == null, "unknown child cannot make route");
    for (String id : new String[]{"0", "07", "+7", "0:7", "-7", "2147483648", " 7", null}) {
      check(!LibassRouteIndex.trackNumber(id), "noncanonical source track number " + id);
    }
    check(LibassRouteIndex.trackNumber("2147483647"), "canonical track number");
    // Hold a real lease while a period is retired from a different thread.
    CountDownLatch entered = new CountDownLatch(1), resume = new CountDownLatch(1), retired = new CountDownLatch(1);
    AtomicReference<Throwable> failure = new AtomicReference<>();
    Thread render = new Thread(() -> {
      try { a.use(owner -> { entered.countDown(); try { await(resume); } catch (InterruptedException x) { throw new AssertionError(x); } return owner; }); }
      catch (Throwable x) { failure.set(x); }
    });
    Thread release = new Thread(() -> { try { index.retire(old); retired.countDown(); } catch (Throwable x) { failure.set(x); } });
    render.start(); await(entered); release.start();
    try {
      check(!retired.await(50, TimeUnit.MILLISECONDS), "release cannot overtake native render");
    } finally { resume.countDown(); render.join(5000); release.join(5000); }
    check(!render.isAlive() && !release.isAlive() && retired.getCount() == 0 && failure.get() == null, "render and release finished");
    check(a.use(x -> x) == null && b.use(x -> x) == null, "retained old aliases cannot render");
    check(index.lookup(raw) == null && index.lookup(nested) == null && index.lookup(merged) == null, "all aliases retired");
    check(n.use(x -> x).equals("next extractor") && e.use(x -> x).equals("external extractor"), "old release cannot touch promoted or external period");
    index.alias(new String("late"), raw, 0);
    check(a.use(x -> { throw new AssertionError("old callback invoked"); }) == null, "late route rejected");
    index.retire(next); index.retire(external);
    check(n.use(x -> x) == null && e.use(x -> x) == null, "close all independent periods");
    System.out.println("PASS_LIBASS_ROUTE_LOCAL " + checks + " EXACT_GROUP_LEASE_CLOCK_NOT_ANDROID_OR_JNI");
  }
}
