/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.ui;

import java.lang.ref.WeakReference;
import java.util.ArrayList;
import java.util.Iterator;
import java.util.List;

/** Main-thread image-output ownership; a ticket is checked on delivery, not on production. */
final class BackendImageBinding<T> {
  interface Writer<T> {
    /** Null ticket clears the actual backend's image output. */
    void set(T backend, Object ticket);
  }

  private static final List<WeakReference<Registration<?>>> ACTIVE = new ArrayList<>();
  private Registration<T> current;

  private static final class Registration<T> {
    final T backend;
    Registration(T backend) { this.backend = backend; }
  }

  private static Registration<?> find(Object backend) {
    Registration<?> result = null;
    Iterator<WeakReference<Registration<?>>> it = ACTIVE.iterator();
    while (it.hasNext()) {
      Registration<?> row = it.next().get();
      if (row == null) it.remove();
      else if (row.backend == backend) result = row;
    }
    return result;
  }

  private static void forget(Object backend) {
    Iterator<WeakReference<Registration<?>>> it = ACTIVE.iterator();
    while (it.hasNext()) {
      Registration<?> row = it.next().get();
      if (row == null || row.backend == backend) it.remove();
    }
  }

  boolean accepts(Object ticket) {
    return current != null && current == ticket && find(current.backend) == current;
  }

  boolean replace(T backend, Writer<T> writer) {
    if (current == null && backend == null) return false;
    if (current != null && current.backend == backend && accepts(current)) return false;
    Registration<T> old = current;
    boolean ownsOld = accepts(old);
    current = null;
    if (ownsOld) {
      forget(old.backend);
      writer.set(old.backend, null);
    }
    if (backend != null) {
      // Invalidate the former view before assigning the raw player's single output.
      forget(backend);
      Registration<T> next = new Registration<>(backend);
      ACTIVE.add(new WeakReference<Registration<?>>(next));
      current = next;
      try {
        writer.set(backend, next);
      } catch (RuntimeException | Error failure) {
        if (accepts(next)) forget(backend);
        if (current == next) current = null;
        throw failure;
      }
    }
    return true;
  }
}
