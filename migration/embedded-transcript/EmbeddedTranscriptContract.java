// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.text;

import androidx.media3.common.text.SubtitleContent;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashSet;
import java.util.Objects;
import java.util.Set;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;

public final class EmbeddedTranscriptContract {
  private static int checks;
  private static final long U = SubtitleContent.TIME_UNSET;
  private static final String MEDIA = "same-uri";
  private static final String A = "0:7", B = "0:9";
  private static final class Period {
    final String uid; final long sequence;
    Period(String uid, long sequence) { this.uid = uid; this.sequence = sequence; }
    @Override public boolean equals(Object o) {
      return o instanceof Period && uid.equals(((Period) o).uid) && sequence == ((Period) o).sequence;
    }
    @Override public int hashCode() { return Objects.hash(uid, sequence); }
  }
  private static void check(boolean ok, String message) {
    if (!ok) throw new AssertionError(message);
    checks++;
  }
  private static Set<String> selected(String... values) { return new HashSet<>(Arrays.asList(values)); }
  private static void await(CountDownLatch latch) throws InterruptedException {
    if (!latch.await(5, TimeUnit.SECONDS)) throw new AssertionError("fixture timeout");
  }
  private static void interval(SubtitleContent content, int index, long start, long end, String text) {
    SubtitleContent.Entry entry = content.entries.get(index);
    check(entry.startTimeUs == start && entry.endTimeUs == end && entry.text.equals(text), "actual window interval " + text);
  }
  private static void timingAndSelection() {
    Object attachment = new Object(), owner = new Object();
    Period id = new Period("period", 3);
    EmbeddedTranscriptStore<Period, String, String> store = new EmbeddedTranscriptStore<>(8, 64);
    store.attach(attachment); store.enable(true); store.update(id, MEDIA, owner, -500123, 4000000, selected(A, B));
    SubtitleContent empty = store.content(A, 0);
    check(empty.state == SubtitleContent.State.PARTIAL && empty.entries.isEmpty(), "empty partial, not complete");
    check(store.content(A, 0) == empty, "stable empty snapshot");
    check(store.begin(attachment, id, MEDIA, owner, "7") == null, "raw id not merged format");
    check(store.begin(attachment, id, MEDIA, owner, "1:7") == null, "wrong merged child");
    check(store.content("0:8", 0) == SubtitleContent.UNSUPPORTED, "unselected track");
    EmbeddedTranscriptStore.Ticket<String> a = store.begin(attachment, new Period("period", 3), MEDIA, owner, A);
    EmbeddedTranscriptStore.Ticket<String> b = store.begin(attachment, id, MEDIA, owner, B);
    check(a != null && b != null, "exact period and two selected tracks");
    long offset = 1000000000000L;
    StringBuilder mutable = new StringBuilder("first");
    store.append(a, offset + 1000123, offset, 600000, mutable);
    mutable.setLength(0);
    SubtitleContent first = store.content(A, 0);
    check(first.state == SubtitleContent.State.PARTIAL && first.entries.size() == 1, "captured not whole file");
    interval(first, 0, 500000, 1100000, "first");
    check(store.content(A, 0) == first, "unchanged snapshot identity");
    store.append(a, offset + 1000123, offset, 600000, "first");
    check(store.content(A, 0) == first, "seek/re-read dedup");
    store.append(b, 8000000 + 2000123, 8000000, 1000000, "second");
    SubtitleContent second = store.content(B, -250);
    interval(second, 0, 1250000, 2250000, "second");
    check(store.content(B, -250) == second, "secondary independent stable offset");
    interval(store.content(A, 200), 0, 700000, 1300000, "first");
    interval(store.content(A, 0), 0, 500000, 1100000, "first");
    check(store.content(A, Long.MAX_VALUE) == SubtitleContent.UNSUPPORTED, "offset overflow rejected");
    store.append(a, offset + 300123, offset, 500000, "cross-start");
    store.append(a, offset + 4400123, offset, 300000, "cross-end");
    store.append(a, offset + 100123, offset, 100000, "before");
    store.append(a, offset + 4500123, offset, 100000, "after");
    store.append(a, offset + 300123, offset, U, "unknown before");
    store.append(a, offset + 2000123, offset, U, "unknown end");
    store.append(a, U, offset, 1, "sentinel");
    store.append(a, offset, U, 1, "offset sentinel");
    store.append(a, Long.MAX_VALUE, -2, 1, "overflow subtract");
    store.append(a, offset + 1000123, offset, Long.MAX_VALUE, "overflow end");
    store.append(a, offset + 1000123, offset, 0, "zero length");
    SubtitleContent clipped = store.content(A, 0);
    check(clipped.entries.size() == 4, "only valid window intervals");
    interval(clipped, 0, 0, 300000, "cross-start");
    interval(clipped, 1, 500000, 1100000, "first");
    interval(clipped, 2, 1500000, U, "unknown end");
    interval(clipped, 3, 3900000, 4000000, "cross-end");
    check(first.entries.size() == 1 && first.state == SubtitleContent.State.PARTIAL, "old immutable snapshot");
    store.update(id, MEDIA, owner, -500123, 4000000, selected(A, B));
    check(store.content(A, 0) == clipped, "same context not cleared by poll");
    store.update(id, MEDIA, owner, 750001, 4000000, selected(A, B));
    store.append(a, offset + 1000123, offset, 10, "old origin");
    check(store.content(A, 0).entries.isEmpty(), "changed mapping invalidates ticket");
    a = store.begin(attachment, id, MEDIA, owner, A);
    store.append(a, offset + 1000123, offset, 200000, "positive origin");
    interval(store.content(A, 0), 0, 1750124, 1950124, "positive origin");
    store.update(id, MEDIA, owner, 750001, 1000000, selected(A, B));
    store.append(a, offset + 1000123, offset, 1, "old duration");
    check(store.content(A, 0).entries.isEmpty(), "changed window duration invalidates ticket");
  }
  private static void cancellationAndOwnership() throws Exception {
    Object attach = new Object(), owner = new Object(), other = new Object();
    Period a = new Period("period", 3), b = new Period("period", 4);
    EmbeddedTranscriptStore<Period, String, String> store = new EmbeddedTranscriptStore<>(2, 10);
    store.attach(attach); store.enable(true); store.update(a, MEDIA, owner, 0, U, selected(A, B));
    check(store.begin(new Object(), a, MEDIA, owner, A) == null, "wrong player attachment");
    check(store.begin(attach, b, MEDIA, owner, A) == null, "same uid other window sequence");
    check(store.begin(attach, a, MEDIA, other, A) == null, "same uri other request owner");
    check(store.begin(attach, a, "different item", owner, A) == null, "different item with same owner token");
    EmbeddedTranscriptStore.Ticket<String> stale = store.begin(attach, a, MEDIA, owner, A);
    EmbeddedTranscriptStore.Ticket<String> secondary = store.begin(attach, a, MEDIA, owner, B);
    store.append(secondary, 4, 0, 1, "b");
    SubtitleContent second = store.content(B, 0);
    store.update(a, MEDIA, owner, 0, U, selected(B));
    check(store.content(A, 0) == SubtitleContent.UNSUPPORTED, "deselect");
    store.update(a, MEDIA, owner, 0, U, selected(A, B));
    store.append(stale, 1, 0, 1, "old");
    check(store.content(A, 0).entries.isEmpty(), "old selection ticket rejected after reselect");
    check(store.content(B, 0) == second, "other selected track survives selection change");
    EmbeddedTranscriptStore.Ticket<String> beforeSwitch = store.begin(attach, a, MEDIA, owner, A);
    CountDownLatch ready = new CountDownLatch(1), resume = new CountDownLatch(1);
    AtomicReference<Throwable> failure = new AtomicReference<>();
    Thread old = new Thread(() -> {
      try { ready.countDown(); await(resume); store.append(beforeSwitch, 1, 0, 1, "late"); }
      catch (Throwable error) { failure.set(error); }
    }, "old-renderer-fixture");
    old.start();
    try {
      await(ready);
      store.update(b, MEDIA, owner, 0, U, selected(A));
      EmbeddedTranscriptStore.Ticket<String> fresh = store.begin(attach, b, MEDIA, owner, A);
      store.append(fresh, 2, 0, 1, "new");
      SubtitleContent now = store.content(A, 0);
      resume.countDown(); old.join(5000);
      check(!old.isAlive() && failure.get() == null, "late producer actually returned");
      check(store.content(A, 0) == now && now.entries.size() == 1, "late old period cannot change snapshot");
      interval(now, 0, 2, 3, "new");
      store.enable(false); store.enable(true); store.update(b, MEDIA, owner, 0, U, selected(A));
      store.append(fresh, 4, 0, 1, "closed panel");
      check(store.content(A, 0).entries.isEmpty(), "disable/reopen invalidates ticket");
      fresh = store.begin(attach, b, MEDIA, owner, A);
      store.update(b, MEDIA, other, 0, U, selected(A));
      store.append(fresh, 4, 0, 1, "old media");
      check(store.content(A, 0).entries.isEmpty(), "new media token invalidates ticket");
      fresh = store.begin(attach, b, MEDIA, other, A);
      store.attach(null); store.attach(new Object()); store.update(b, MEDIA, other, 0, U, selected(A));
      store.append(fresh, 4, 0, 1, "old player");
      check(store.content(A, 0).entries.isEmpty(), "detach invalidates ticket");
      check(store.begin(attach, b, MEDIA, other, A) == null, "old attachment can't obtain new ticket");
    } finally { resume.countDown(); old.join(5000); }
  }
  private static void boundedAndPartial() {
    Object token = new Object(), owner = new Object(); Period id = new Period("p", 0);
    EmbeddedTranscriptStore<Period, String, String> store = new EmbeddedTranscriptStore<>(2, 5);
    store.attach(token); store.enable(true); store.update(id, MEDIA, owner, 0, U, selected(A));
    EmbeddedTranscriptStore.Ticket<String> t = store.begin(token, id, MEDIA, owner, A);
    store.append(t, 0, 0, 1, "abc"); store.append(t, 1, 0, 1, "de");
    SubtitleContent full = store.content(A, 0);
    check(full.state == SubtitleContent.State.PARTIAL && full.entries.size() == 2, "at budget partial");
    store.append(t, 0, 0, 1, "abc");
    check(store.content(A, 0) == full, "duplicate at budget does not truncate");
    store.append(t, 2, 0, 1, "f");
    SubtitleContent truncated = store.content(A, 0);
    check(truncated.state == SubtitleContent.State.TRUNCATED && truncated.entries.size() == 2, "bounded truncation");
    store.append(t, 3, 0, 1, "g");
    check(store.content(A, 0) == truncated, "stable truncated snapshot");
    store.update(id, MEDIA, owner, 0, U, selected(A, B, "0:11"));
    check(store.content(A, 0) == SubtitleContent.UNSUPPORTED, "ambiguous track capacity");
    store.update(id, MEDIA, owner, U, U, selected(A));
    check(store.content(A, 0) == SubtitleContent.UNSUPPORTED, "unproven origin");
    store.update(id, MEDIA, owner, 0, -1, selected(A));
    check(store.content(A, 0) == SubtitleContent.UNSUPPORTED, "invalid duration");
    store.update(id, MEDIA, owner, 0, U, Collections.emptySet());
    check(store.content(A, 0) == SubtitleContent.UNSUPPORTED, "no selected track");
  }
  public static void main(String[] args) throws Exception {
    timingAndSelection(); cancellationAndOwnership(); boundedAndPartial();
    System.out.println("PASS_EMBEDDED_TRANSCRIPT_LOCAL " + checks + " PERIOD_MAPPING_AND_TICKET_NOT_ANDROID_RENDERER");
  }
}
