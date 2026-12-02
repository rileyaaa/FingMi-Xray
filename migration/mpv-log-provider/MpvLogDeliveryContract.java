// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.mpvplayer.nativebridge;

import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Queue;
import java.util.concurrent.Executor;

public final class MpvLogDeliveryContract {
  private static int checks;

  private static void check(boolean result, String label) {
    ++checks;
    if (!result) throw new AssertionError(label);
  }

  private static final class Looper implements Executor {
    final Queue<Runnable> pending = new ArrayDeque<>();
    public void execute(Runnable r) { pending.add(r); }
    void drain() { while (!pending.isEmpty()) pending.remove().run(); }
  }

  public static void main(String[] args) throws Exception {
    MpvLogDelivery delivery = new MpvLogDelivery();
    Looper looper = new Looper();
    List<String> received = new ArrayList<>();
    MpvLogDelivery.Listener first = (p, l, t) -> received.add(p + ":" + l + ":" + t);
    delivery.set(20, looper, first);
    delivery.emit(new Object(), "early", 10, "no session");
    check(looper.pending.isEmpty(), "inactive session");
    Object s1 = delivery.start();
    check(delivery.isCurrent(s1), "session active");
    delivery.emit(s1, "script", 30, "warn");
    delivery.emit(s1, "script", 20, "");
    check(looper.pending.isEmpty(), "threshold and empty text");
    Thread nativeThread = new Thread(() -> {
      delivery.emit(s1, "script", 10, "fatal");
      delivery.emit(s1, "script", 20, "error");
    });
    nativeThread.start(); nativeThread.join();
    check(received.isEmpty(), "not native thread");
    looper.drain();
    check(received.equals(Arrays.asList("script:10:fatal", "script:20:error")), "ordered delivery");
    delivery.emit(s1, "script", 20, "old registration");
    delivery.set(30, looper, (p,l,t) -> received.add("new:" + t));
    delivery.emit(s1, "script", 30, "warn");
    looper.drain();
    check(received.size() == 3 && received.get(2).equals("new:warn"), "replaced registration");
    delivery.emit(s1, "script", 10, "clear queued");
    delivery.clear();
    delivery.emit(s1, "script", 10, "after clear");
    looper.drain();
    check(received.size() == 3, "clear cancels pending");
    delivery.set(20, looper, first);
    delivery.emit(s1, "script", 10, "old session queued");
    delivery.stop();
    check(!delivery.isCurrent(s1), "session stopped");
    Object s2 = delivery.start();
    check(delivery.isCurrent(s2) && !delivery.isCurrent(s1), "new session identity");
    delivery.emit(s1, "script", 10, "old observer");
    delivery.emit(s2, "script", 10, "new session");
    looper.drain();
    check(received.size() == 4 && received.get(3).equals("script:10:new session"), "restart stale guard");
    delivery.set(20, looper, (p,l,t) -> { received.add(t); delivery.clear(); });
    delivery.emit(s2, "script", 20, "reentrant");
    delivery.emit(s2, "script", 20, "after reentrant");
    looper.drain();
    check(received.size() == 5 && received.get(4).equals("reentrant"), "reentrant cancellation");
    delivery.stop();
    check(!delivery.isCurrent(s2), "shutdown inactive");
    System.out.println("PASS_MPV_LOG_DELIVERY " + checks + " LOCAL_JVM_NOT_ANDROID_NATIVE");
  }
}
