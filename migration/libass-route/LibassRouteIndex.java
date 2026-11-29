// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.libass;

import java.lang.ref.WeakReference;
import java.util.ArrayList;
import java.util.Iterator;
import java.util.Objects;
import java.util.function.Function;

/** Exact group-instance aliases of one actual progressive period. No URI or merged-ID decoding. */
final class LibassRouteIndex<G, O> {
  static final long UNSET = Long.MIN_VALUE + 1;
  private final ArrayList<Entry<G, O>> entries = new ArrayList<>();

  static final class Period<O> {
    private volatile O owner;
    Period(O owner) { this.owner = Objects.requireNonNull(owner); }
    synchronized <R> R use(Function<O, R> action) {
      return owner == null ? null : action.apply(owner);
    }
    boolean open() { return owner != null; }
    synchronized void close() { owner = null; }
  }

  static final class Route<O> {
    private final WeakReference<Period<O>> period;
    final String rawId;
    final boolean embedded;
    final long childOffsetUs;
    Route(Period<O> period, String rawId, boolean embedded, long offset) {
      this.period = new WeakReference<>(period);
      this.rawId = rawId; this.embedded = embedded; this.childOffsetUs = offset;
    }
    <R> R use(Function<O, R> action) {
      Period<O> p = period.get();
      return p == null ? null : p.use(action);
    }
    boolean live() { Period<O> p = period.get(); return p != null && p.open(); }
    boolean sameTrack(Route<O> other) {
      Period<O> p = period.get();
      return other != null && p != null && p == other.period.get()
          && embedded == other.embedded && rawId.equals(other.rawId);
    }
  }

  private static final class Entry<G, O> {
    final WeakReference<G> group;
    final Route<O> route;
    Entry(G group, Route<O> route) { this.group = new WeakReference<>(group); this.route = route; }
  }

  synchronized void register(G group, Period<O> period, String rawId, boolean embedded) {
    Objects.requireNonNull(group); Objects.requireNonNull(rawId);
    if (!period.open() || rawId.isEmpty() || (embedded && !trackNumber(rawId))) return;
    removeDead();
    if (lookup(group) != null) throw new IllegalStateException("Native ASS group already bound");
    entries.add(new Entry<>(group, new Route<>(period, rawId, embedded, 0)));
  }

  synchronized void alias(G merged, G child, long childOffsetUs) {
    Objects.requireNonNull(merged);
    Route<O> source = lookup(child);
    if (source == null || childOffsetUs == UNSET || childOffsetUs == Long.MIN_VALUE) return;
    Period<O> period = source.period.get();
    if (period == null || !period.open()) return;
    long offset;
    try { offset = Math.addExact(source.childOffsetUs, childOffsetUs); }
    catch (ArithmeticException invalid) { return; }
    if (offset == UNSET || offset == Long.MIN_VALUE) return;
    if (lookup(merged) != null) throw new IllegalStateException("Native ASS alias already bound");
    entries.add(new Entry<>(merged, new Route<>(period, source.rawId, source.embedded, offset)));
  }

  synchronized Route<O> lookup(G group) {
    removeDead();
    for (Entry<G, O> entry : entries) if (entry.group.get() == group) return entry.route;
    return null;
  }

  void retire(Period<O> period) {
    // Do not hold the index while waiting for a synchronous native render.
    period.close();
    synchronized (this) { removeDead(); }
  }

  private void removeDead() {
    Iterator<Entry<G, O>> it = entries.iterator();
    while (it.hasNext()) {
      Entry<G, O> entry = it.next();
      if (entry.group.get() == null || !entry.route.live()) it.remove();
    }
  }

  static boolean trackNumber(String id) {
    if (id == null) return false;
    try { int number = Integer.parseInt(id); return number > 0 && Integer.toString(number).equals(id); }
    catch (NumberFormatException invalid) { return false; }
  }

  /** Native samples use child period time; offset is the real merge offset and signed UI delay. */
  static long nativeTime(long playingPeriodUs, long childOffsetUs, long textOffsetUs) {
    if (playingPeriodUs < 0 || childOffsetUs == UNSET || childOffsetUs == Long.MIN_VALUE
        || textOffsetUs == UNSET || textOffsetUs == Long.MIN_VALUE) return UNSET;
    try {
      long child = Math.subtractExact(playingPeriodUs, childOffsetUs);
      if (child == UNSET || child == Long.MIN_VALUE) return UNSET;
      long result = Math.subtractExact(child, textOffsetUs);
      return result == Long.MIN_VALUE ? UNSET : result;
    } catch (ArithmeticException invalid) { return UNSET; }
  }
}
