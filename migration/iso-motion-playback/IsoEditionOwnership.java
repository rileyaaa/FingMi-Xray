// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.source.iso;

import java.util.HashMap;
import java.util.IdentityHashMap;
import java.util.Map;
import java.util.Objects;

/** An edition index is not a source identity: each preparation gets a distinct child. */
final class IsoEditionOwnership<S, P> {
  static final class Child<S> {
    final int edition;
    final S source;
    Child(int edition, S source) {
      this.edition = edition;
      this.source = Objects.requireNonNull(source);
    }
    Object wrap(Object uid) { return new Uid(this, uid); }
    Object unwrap(Object uid) {
      return uid instanceof Uid && ((Uid) uid).child == this ? ((Uid) uid).uid : null;
    }
  }

  private static final class Uid {
    final Child<?> child;
    final Object uid;
    Uid(Child<?> child, Object uid) {
      this.child = child;
      this.uid = Objects.requireNonNull(uid);
    }
    @Override public boolean equals(Object other) {
      if (!(other instanceof Uid)) return false;
      Uid that = (Uid) other;
      return child == that.child && uid.equals(that.uid);
    }
    @Override public int hashCode() { return 31 * System.identityHashCode(child) + uid.hashCode(); }
  }

  private final Map<Integer, Child<S>> children = new HashMap<>();
  private final Map<P, Child<S>> periods = new IdentityHashMap<>();

  Child<S> child(int edition) { return children.get(edition); }
  Child<S> add(int edition, S source) {
    if (children.containsKey(edition)) throw new IllegalStateException("edition already prepared");
    Child<S> child = new Child<>(edition, source);
    children.put(edition, child);
    return child;
  }
  boolean owns(Child<S> child) { return child != null && children.get(child.edition) == child; }
  Child<S> resolve(Object uid) {
    if (!(uid instanceof Uid)) return null;
    Child<?> child = ((Uid) uid).child;
    Child<S> current = children.get(child.edition);
    return current == child ? current : null;
  }
  void remember(P period, Child<S> child) {
    if (!owns(child) || periods.containsKey(period)) throw new IllegalStateException("period owner");
    periods.put(period, child);
  }
  Child<S> forget(P period) { return periods.remove(period); }
  void clear() { children.clear(); periods.clear(); }
}
