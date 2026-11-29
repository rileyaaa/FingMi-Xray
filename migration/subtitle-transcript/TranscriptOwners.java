// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.text;

import java.util.Objects;
import java.util.function.BiPredicate;

/** Keeps a bounded set of distinct source owners; never keys a generation by URI alone. */
final class TranscriptOwners<M, S> {
  interface Factory<M, S> { S create(M item); }
  private final BiPredicate<M, M> same;
  private final Factory<M, S> factory;
  private M current, preload, pending;
  private S active, retained, next;

  TranscriptOwners(BiPredicate<M, M> same, Factory<M, S> factory) {
    this.same = Objects.requireNonNull(same);
    this.factory = Objects.requireNonNull(factory);
  }

  private boolean matches(M a, M b) { return a != null && b != null && same.test(a, b); }

  S source(M item) {
    S value = factory.create(Objects.requireNonNull(item));
    if (matches(current, item)) active = value;
    else if (matches(preload, item)) retained = value;
    else { pending = item; next = value; }
    return value;
  }

  S activate(M item) {
    if (matches(current, item)) return active;
    current = item;
    if (item == null) { active = null; return null; }
    if (matches(preload, item) && retained != null) { active = retained; retained = null; }
    else if (matches(pending, item) && next != null) { active = next; pending = null; next = null; }
    else active = factory.create(item);
    // A pending source created for a failed or superseded selection must not
    // be reused on a later transition. A separately retained preload survives.
    pending = null;
    next = null;
    return active;
  }

  S current() { return active; }

  void preload(M item) {
    if (!matches(preload, item)) retained = null;
    preload = item;
  }

  void clear() { current = preload = pending = null; active = retained = next = null; }
}
