/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.exoplayer.text;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Objects;
import java.util.function.BooleanSupplier;

/** Real generic dispatch compiled at Java 8; stand-ins for actual period/stream/cues, not Android. */
public final class OrdinaryCueDispatchContract {
  private static int checks;
  private static final String BOUNDARY = new String("boundary");
  private static final String CLEAR = new String("clear");
  private static void check(boolean value, String why) {
    if (!value) throw new AssertionError(why);
    checks++;
  }
  private static final class Period {
    final String uri = "same://uri";
    final int sequence;
    Period(int sequence) { this.sequence = sequence; }
    @Override public boolean equals(Object other) {
      return other instanceof Period && sequence == ((Period) other).sequence;
    }
    @Override public int hashCode() { return sequence; }
  }
  private static final class Stream {
    // Equal by value, deliberately distinct actual sample stream instances.
    @Override public boolean equals(Object other) { return other instanceof Stream; }
    @Override public int hashCode() { return 1; }
  }
  private static final class Sink implements OrdinaryCueDispatch.Sink<String> {
    final String name;
    final List<String> log;
    String cache = BOUNDARY;
    Runnable duringDelivery;
    Sink(String name, List<String> log) { this.name = name; this.log = log; }
    @Override public void invalidateCueCache() { cache = BOUNDARY; }
    @Override public void deliver(String cue, BooleanSupplier current) {
      if (!current.getAsBoolean()) return;
      if (duringDelivery != null) {
        Runnable nested = duringDelivery;
        duringDelivery = null;
        nested.run(); // Models reentry between legacy list and CueGroup callbacks.
      }
      if (!current.getAsBoolean()) return;
      cache = cue;
      log.add(name + ":" + cue);
    }
  }
  private static final class Rig {
    final List<String> log = new ArrayList<>();
    final Sink primary = new Sink("P", log), secondary = new Sink("S", log);
    final OrdinaryCueDispatch<String> dispatch = new OrdinaryCueDispatch<>(3, BOUNDARY, Objects::equals);
    final OrdinaryCueDispatch.Slot<String> p = dispatch.register(0, primary);
    final OrdinaryCueDispatch.Slot<String> s = dispatch.register(2, secondary);
    final OrdinaryCueDispatch.Application<String> app = dispatch.application();
    boolean allowed = true;
    OrdinaryCueDispatch.Batch<String> collect(Period period, Stream a, Stream b, boolean force) {
      return dispatch.collect(period, new Object[] {a, null, b}, force);
    }
    void deliver(OrdinaryCueDispatch.Batch<String> batch, boolean boundary) {
      long ticket = app.begin(batch, boundary);
      app.finish(batch, boundary, ticket, () -> allowed);
    }
    void expect(String why, String... expected) {
      check(log.equals(Arrays.asList(expected)), why + ": " + log);
      log.clear();
    }
    void start(Period period, Stream a, Stream b) {
      p.replace(period, a, 10); s.replace(period, b, 20);
      p.emit(p.current(), "A"); s.emit(s.current(), "B");
      deliver(collect(period, a, b, false), false);
      expect("initial owned slots", "P:boundary", "S:boundary", "P:A", "S:B");
    }
  }
  private static void orderedAndSelection() {
    Rig r = new Rig(); Period a = new Period(1); Stream p = new Stream(), s = new Stream();
    r.start(a, p, s);
    check(r.p.current().streamOffsetUs == 10 && r.s.current().streamOffsetUs == 20, "captured stream offset");
    r.p.emit(r.p.current(), "A1"); r.s.emit(r.s.current(), "B1");
    r.p.emit(r.p.current(), CLEAR); r.s.emit(r.s.current(), "B2"); r.p.emit(r.p.current(), "A2");
    r.deliver(r.collect(new Period(1), p, s, false), false);
    r.expect("current production order", "P:A1", "S:B1", "P:clear", "S:B2", "P:A2");
    check(r.collect(a, p, s, false) == null, "no duplicate idle deliveries");
    r.deliver(r.collect(a, p, s, true), false); r.expect("same snapshot no duplicate");
    OrdinaryCueDispatch.Origin<String> old = r.s.current();
    Stream newS = new Stream();
    check(newS.equals(s) && newS != s, "equal but distinct sample streams");
    r.s.replace(a, newS, 30);
    r.s.emit(r.s.current(), "future selection");
    check(r.collect(a, p, s, false) == null, "equal stream is not actual selected stream");
    check(r.secondary.cache.equals("B2"), "future same-period selection remains hidden");
    r.s.emit(old, "OLD SECONDARY"); r.s.emit(r.s.current(), "NEW SECONDARY");
    r.s.emit(old, CLEAR); r.p.emit(r.p.current(), "A3");
    OrdinaryCueDispatch.Batch<String> batch = r.collect(a, p, newS, false);
    long ticket = r.app.begin(batch, false);
    check(r.primary.cache.equals("A2"), "unaffected primary cache");
    check(r.secondary.cache == BOUNDARY, "changed slot invalidated before track callbacks");
    r.app.finish(batch, false, ticket, () -> true);
    r.expect("track switch rejects old cue and old clear", "S:boundary", "S:NEW SECONDARY", "P:A3");
    check(r.secondary.cache.equals("NEW SECONDARY"), "new selection not overwritten");
    r.s.emit(old, "late");
    check(r.collect(a, p, newS, false) == null, "late old origin no publication");
    r.s.retire(); r.s.emit(r.s.current(), "no stream");
    r.deliver(r.collect(a, p, null, false), false);
    r.expect("disable second slot only", "S:boundary");
    check(r.primary.cache.equals("A3") && r.secondary.cache == BOUNDARY, "disabled slot cache");
  }
  private static void readAheadAndLegacyDrain() {
    Rig r = new Rig(); Period a = new Period(1), b = new Period(2); Stream p = new Stream(), s = new Stream();
    r.start(a, p, s);
    check(a.uri.equals(b.uri) && !a.equals(b), "same URI different period sequence");
    OrdinaryCueDispatch.Origin<String> oldP = r.p.current(), oldS = r.s.current();
    Stream nextP = new Stream(), nextS = new Stream();
    r.p.replace(b, nextP, 100); r.s.replace(b, nextS, 200);
    r.p.emit(r.p.current(), "future P"); r.s.emit(r.s.current(), "future S");
    r.p.emit(oldP, "old decoder drain"); r.s.emit(oldS, CLEAR);
    r.deliver(r.collect(a, p, s, false), false);
    r.expect("reading ahead must not cover playing period", "P:old decoder drain", "S:clear");
    check(oldP.streamOffsetUs == 10 && r.p.current().streamOffsetUs == 100, "legacy origin offset not replacement offset");
    r.deliver(r.collect(b, nextP, nextS, false), true);
    r.expect("future selected snapshot after transition", "P:boundary", "S:boundary", "P:future P", "S:future S");
    r.p.emit(oldP, "late old decoder"); r.s.emit(oldS, CLEAR);
    check(r.collect(b, nextP, nextS, false) == null, "legacy drain cannot relabel new period");
    check(r.primary.cache.equals("future P") && r.secondary.cache.equals("future S"), "new same URI caches intact");
    // Same stream identity but different period sequence is not enough.
    r.deliver(r.collect(a, nextP, nextS, true), true);
    r.expect("period mismatches even reused stream", "P:boundary", "S:boundary");
  }
  private static void maskAckAndReset() {
    Rig r = new Rig(); Period a = new Period(1), b = new Period(2); Stream p = new Stream(), s = new Stream();
    r.start(a, p, s);
    r.p.emit(r.p.current(), "queued OLD"); r.s.emit(r.s.current(), CLEAR);
    OrdinaryCueDispatch.Batch<String> oldBatch = r.collect(a, p, s, false);
    // Application masking happens before the old playback-info message is received.
    r.deliver(null, true); r.expect("immediate masked clear", "P:boundary", "S:boundary");
    r.allowed = false; // old playback-info delivery skipped while operations are unacknowledged
    // The real host skips begin AND finish for pending acks. Keep the guard test independent.
    r.deliver(oldBatch, false); r.expect("pending acknowledgement guard");
    r.allowed = true;
    Stream nextP = new Stream(), nextS = new Stream();
    r.p.replace(b, nextP, 0); r.s.replace(b, nextS, 0);
    r.p.emit(r.p.current(), "new P"); r.s.emit(r.s.current(), "new S");
    r.collect(b, nextP, nextS, false); // another update skipped while multiple acks remain
    r.deliver(r.collect(b, nextP, nextS, true), false);
    r.expect("final acknowledgement recovers selected snapshot only", "P:boundary", "S:boundary", "P:new P", "S:new S");
    OrdinaryCueDispatch.Origin<String> stale = r.p.current();
    r.p.emit(stale, "queued preseek"); r.p.reset();
    r.p.emit(stale, "old decoder after reset"); r.p.emit(r.p.current(), CLEAR);
    r.p.emit(r.p.current(), "seek P"); r.s.emit(r.s.current(), "still S");
    r.deliver(r.collect(b, nextP, nextS, false), true);
    r.expect("same stream reset has fresh generation", "P:boundary", "S:boundary", "P:clear", "P:seek P", "S:still S");
    r.p.emit(stale, CLEAR); check(r.collect(b, nextP, nextS, false) == null, "old clear retired");
    // No reset on a no-op seek: snapshot of still-selected source remains valid.
    r.deliver(null, true); r.expect("masked no-op seek", "P:boundary", "S:boundary");
    r.deliver(r.collect(b, nextP, nextS, true), false);
    r.expect("no-op ack recovers both", "P:boundary", "S:boundary", "P:seek P", "S:still S");
    r.p.retire(); r.s.retire();
    r.deliver(r.dispatch.collect(null, null, false), true);
    r.expect("stop clears both", "P:boundary", "S:boundary");
  }
  private static void reentryAndRelease() {
    Rig r = new Rig(); Period a = new Period(1); Stream p = new Stream(), s = new Stream();
    r.start(a, p, s);
    r.p.emit(r.p.current(), "trigger"); r.s.emit(r.s.current(), "not after new mask");
    r.primary.duringDelivery = () -> r.deliver(null, true);
    r.deliver(r.collect(a, p, s, false), false);
    r.expect("reentry cancels remainder of old application delivery", "P:boundary", "S:boundary");
    check(r.primary.cache == BOUNDARY && r.secondary.cache == BOUNDARY, "reentry cache clear");
    r.p.emit(r.p.current(), "late"); OrdinaryCueDispatch.Batch<String> pending = r.collect(a, p, s, false);
    long ticket = r.app.begin(pending, false);
    r.app.close(); r.app.finish(pending, false, ticket, () -> true);
    r.expect("release revokes in-flight delivery");
    check(r.primary.cache == BOUNDARY && r.secondary.cache == BOUNDARY, "release invalidates caches");
    r.deliver(pending, false); r.expect("closed cannot reopen");
    try { r.dispatch.register(1, r.primary); throw new AssertionError("late registration"); }
    catch (IllegalStateException expected) { check(true, "registration sealed"); }
  }
  public static void main(String[] args) {
    orderedAndSelection(); readAheadAndLegacyDrain(); maskAckAndReset(); reentryAndRelease();
    System.out.println("PASS_ORDINARY_CUE_DISPATCH_CONTRACT " + checks);
  }
}
