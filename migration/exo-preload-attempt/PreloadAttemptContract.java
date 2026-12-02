/* SPDX-License-Identifier: Apache-2.0 */
package androidx.media3.exoplayer.source.preload;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

public final class PreloadAttemptContract {
  private static int checks;
  private static void check(boolean ok, String label) {
    checks++;
    if (!ok) throw new AssertionError(label);
  }

  // Controlled manager/preload-looper handoff; the token class is the exact production input.
  private static final class Harness {
    final ArrayDeque<Runnable> application = new ArrayDeque<>();
    final List<String> events = new ArrayList<>();
    PreloadAttempt current;
    Object source;
    void start(Object next) {
      if (current != null) current.retire();
      source = next;
      current = new PreloadAttempt(next);
    }
    void pressure(PreloadAttempt attempt, Object owner) {
      Object event = attempt.pause(owner);
      if (event != null) application.add(() -> {
        if (current == attempt && attempt.claimPause(owner, event)) events.add("pause");
      });
    }
    void terminal(PreloadAttempt attempt, Object owner, String result) {
      application.add(() -> {
        if (current == attempt && attempt.claimTerminal(owner)) events.add(result);
      });
      attempt.stopWork();
    }
    void drain() { while (!application.isEmpty()) application.remove().run(); }
  }

  // Unclaimed events isolate invalidation from the duplicate-delivery guard.
  private static void resumedStalePause() {
    Object source = new Object();
    PreloadAttempt attempt = new PreloadAttempt(source);
    Object oldPause = attempt.pause(source);
    check(oldPause != null, "resume trace initial pause");
    attempt.resume(source);
    check(!attempt.claimPause(source, oldPause), "resumed stale pause");
    Object next = attempt.pause(source);
    check(next != null && next != oldPause, "resume permits new epoch");
    check(attempt.claimPause(source, next), "resume next pause delivered");
  }

  private static void sameSourceLatePause() {
    Object source = new Object();
    PreloadAttempt old = new PreloadAttempt(source);
    Object oldPause = old.pause(source);
    check(oldPause != null, "old attempt pause queued");
    old.retire();
    PreloadAttempt current = new PreloadAttempt(source);
    Object newPause = current.pause(source);
    check(newPause != null && newPause != oldPause, "same source new attempt pause");
    check(!old.claimPause(source, oldPause), "retired attempt late pause rejected");
    check(!current.claimPause(source, oldPause), "same source old attempt event rejected");
    check(current.claimPause(source, newPause), "same source current event delivered");
    check(!current.claimPause(source, newPause), "same source current event once");
  }

  private static void oldPressureEpoch() {
    Object source = new Object();
    PreloadAttempt attempt = new PreloadAttempt(source);
    Object oldPause = attempt.pause(source);
    check(oldPause != null, "epoch trace first pause queued");
    attempt.resume(source);
    Object newPause = attempt.pause(source);
    check(newPause != null && newPause != oldPause, "epoch trace new pressure epoch");
    check(!attempt.claimPause(source, oldPause), "old epoch rejected");
    check(attempt.claimPause(source, newPause), "new epoch unaffected by old event");
    check(!attempt.claimPause(source, newPause), "new epoch delivered once");
  }

  public static void main(String[] args) {
    if (args.length == 1) {
      switch (args[0]) {
        case "resume": resumedStalePause(); break;
        case "attempt": sameSourceLatePause(); break;
        case "epoch": oldPressureEpoch(); break;
        default: throw new IllegalArgumentException(args[0]);
      }
      System.out.println("PASS_EXO_PRELOAD_TRACE " + args[0] + " " + checks);
      return;
    }
    if (args.length != 0) throw new IllegalArgumentException("trace arguments");
    Object s = new String("same-media"), equal = new String("same-media");
    PreloadAttempt a = new PreloadAttempt(s);
    check(a.canWork(s), "initial work");
    check(!a.isCurrent(equal), "identity not equals");
    check(!a.canWork(equal), "foreign work");
    check(a.pause(equal) == null, "foreign pause");
    Object p = a.pause(s);
    check(p != null, "first pressure pause");
    check(a.pause(s) == null, "retry not duplicate pause");
    check(!a.claimPause(equal, p), "foreign delivery");
    check(!a.claimPause(s, null), "null event");
    check(a.claimPause(s, p), "pause delivered");
    check(!a.claimPause(s, p), "duplicate pause delivery");
    check(a.canWork(s), "pause retains retry ownership");
    a.resume(equal);
    check(a.pause(s) == null, "foreign resume ignored");
    a.resume(s);
    check(!a.claimPause(s, p), "resumed stale pause");
    Object p2 = a.pause(s);
    check(p2 != null && p2 != p, "new pressure epoch");
    check(!a.claimPause(s, p), "old epoch rejected");
    check(a.claimPause(s, p2), "second pause delivered");
    a.stopWork();
    check(!a.canWork(s), "stopped no work");
    check(a.isCurrent(s), "stopped terminal still owned");
    check(a.pause(s) == null, "stopped no pause");
    a.resume(s);
    check(!a.canWork(s), "resume cannot revive stopped");
    check(!a.claimTerminal(equal), "foreign terminal");
    check(a.claimTerminal(s), "stopped terminal delivery");
    check(!a.claimTerminal(s), "duplicate terminal");
    a.retire();
    check(!a.isCurrent(s), "retired owner");
    check(!a.claimTerminal(s), "retired terminal rejected");
    check(a.pause(s) == null, "retired no pause");

    Harness h = new Harness();
    h.start(s);
    PreloadAttempt old = h.current;
    h.pressure(old, s); h.pressure(old, s);
    check(h.application.size() == 1, "dedupe before delivery");
    h.start(s);
    check(!old.canWork(s), "same source new generation retires old");
    h.drain();
    check(h.events.isEmpty(), "same source late pause dropped");
    h.pressure(h.current, s);
    h.current.resume(s);
    h.drain();
    check(h.events.isEmpty(), "resume before delivery drops pause");
    h.pressure(h.current, s); h.drain();
    check(h.events.equals(Arrays.asList("pause")), "real paused interval");
    h.current.resume(s);
    h.terminal(h.current, s, "completed"); h.drain();
    check(h.events.equals(Arrays.asList("pause", "completed")), "resume then actual completion");
    h.terminal(h.current, s, "error"); h.drain();
    check(h.events.size() == 2, "terminal only once");
    h.start(s); old = h.current;
    h.terminal(old, s, "error");
    h.start(equal);
    h.drain();
    check(h.events.size() == 2, "replacement drops old error");
    check(!old.canWork(s), "replaced source cannot load");
    h.pressure(h.current, equal);
    h.current.retire();
    h.drain();
    check(h.events.size() == 2, "stop drops pending pause");
    check(!h.current.canWork(equal), "stop no restart");
    resumedStalePause();
    sameSourceLatePause();
    oldPressureEpoch();
    System.out.println("PASS_EXO_PRELOAD_ATTEMPT " + checks + " LOCAL_JVM_NOT_ANDROID_LOADING");
  }
}
