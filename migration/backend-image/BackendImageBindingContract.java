/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.ui;

import java.util.IdentityHashMap;
import java.util.Map;

/** Real binding policy; the writer is a recording boundary, not Android or a decoder. */
public final class BackendImageBindingContract {
  private static int count;
  private static void check(boolean ok, String label) {
    if (!ok) throw new AssertionError(label);
    count++;
  }
  private static final class Backend {
    @Override public boolean equals(Object other) { return other instanceof Backend; }
    @Override public int hashCode() { return 1; }
  }
  private static final class Writer implements BackendImageBinding.Writer<Backend> {
    final Map<Backend, Object> outputs = new IdentityHashMap<>();
    int writes;
    @Override public void set(Backend backend, Object ticket) {
      writes++;
      if (ticket == null) outputs.remove(backend);
      else outputs.put(backend, ticket);
    }
  }
  public static void main(String[] args) {
    Backend a = new Backend(), b = new Backend();
    BackendImageBinding<Backend> first = new BackendImageBinding<>();
    BackendImageBinding<Backend> second = new BackendImageBinding<>();
    Writer writer = new Writer();
    check(!first.replace(null, writer), "unbound no write");
    check(!first.accepts(null), "null ticket not owner");
    check(first.replace(a, writer), "attach raw");
    Object firstA = writer.outputs.get(a);
    check(first.accepts(firstA), "actual current ticket");
    check(!first.replace(a, writer) && writer.writes == 1, "same raw no churn");
    check(first.replace(b, writer), "equal but distinct raw changes");
    Object firstB = writer.outputs.get(b);
    check(!writer.outputs.containsKey(a) && writer.writes == 3, "old output detached");
    check(!first.accepts(firstA) && first.accepts(firstB), "late old callback rejected");
    check(second.replace(b, writer), "new view owns same raw");
    Object secondB = writer.outputs.get(b);
    check(!first.accepts(firstB) && second.accepts(secondB), "handoff invalidates old view");
    int writes = writer.writes;
    check(first.replace(null, writer), "old view locally detached");
    check(writer.writes == writes && writer.outputs.get(b) == secondB, "old detach cannot clear new view");
    check(first.replace(a, writer), "independent raw can coexist");
    Object newA = writer.outputs.get(a);
    check(first.accepts(newA) && second.accepts(secondB), "different raw independent");
    check(!first.accepts(firstA), "same raw reopened uses new ticket");
    check(second.replace(null, writer) && !writer.outputs.containsKey(b), "current owner clears raw");
    check(!second.accepts(secondB), "queued callback after detach rejected");
    check(first.replace(null, writer) && !writer.outputs.containsKey(a), "logical wrapper reset clears raw");
    check(first.replace(a, writer) && !first.accepts(newA), "same backend reattached under new logical owner");
    Object latestA = writer.outputs.get(a);
    check(first.accepts(latestA), "new logical owner gets current image");
    Object[] failedTicket = new Object[1];
    try {
      second.replace(a, (raw, token) -> {
        failedTicket[0] = token;
        throw new IllegalStateException("attach failure");
      });
      throw new AssertionError("failure swallowed");
    } catch (IllegalStateException expected) {
      check(!first.accepts(latestA) && !second.accepts(latestA), "failed handoff invalidates former owner");
      check(failedTicket[0] != null && !second.accepts(failedTicket[0]), "failed handoff fail closed");
    }
    check(first.replace(a, writer), "superseded owner can explicitly rebind");
    check(first.accepts(writer.outputs.get(a)), "explicit rebind current");
    first.replace(null, writer);
    check(writer.outputs.isEmpty(), "all current outputs cleared");
    System.out.println("PASS_BACKEND_IMAGE_BINDING " + count);
  }
}
