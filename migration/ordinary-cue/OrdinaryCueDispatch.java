/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.exoplayer.text;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Objects;
import java.util.function.BiPredicate;
import java.util.function.BooleanSupplier;

/** Playback-thread cue provenance, with immutable deliveries on the playback-info acknowledgement lane.
 * One slot is one actual renderer index; only registered owned outputs use this path.
 * The application half never reads a mutable playback-thread slot or stamps received cues anew.
 */
public final class OrdinaryCueDispatch<T> {
  public interface Sink<T> {
    void invalidateCueCache();
    void deliver(T cues, BooleanSupplier stillCurrent);
  }

  public static final class Origin<T> {
    private final Slot<T> slot;
    private final Object period, stream;
    public final long streamOffsetUs;
    private boolean retired;
    private T latest;

    private Origin(Slot<T> slot, Object period, Object stream, long offset) {
      this.slot = slot;
      this.period = Objects.requireNonNull(period);
      this.stream = Objects.requireNonNull(stream);
      streamOffsetUs = offset;
    }
  }

  public static final class Slot<T> {
    private final OrdinaryCueDispatch<T> dispatch;
    private final int index;
    private final Sink<T> sink;
    private Origin<T> current, previous, selected;
    private Delivery<T> published;

    private Slot(OrdinaryCueDispatch<T> dispatch, int index, Sink<T> sink) {
      this.dispatch = dispatch;
      this.index = index;
      this.sink = Objects.requireNonNull(sink);
      published = new Delivery<>(index, null, dispatch.boundary);
    }

    /** Called from the actual stream replacement, before decoding or posting output. */
    public void replace(Object period, Object stream, long offset) {
      if (matches(current, period, stream)) current.retired = true;
      if (matches(previous, period, stream)) previous.retired = true;
      if (matches(selected, period, stream)) selected.retired = true;
      previous = current;
      current = new Origin<>(this, period, stream, offset);
    }

    public Origin<T> current() { return current; }

    /** A seek/reset on the very same stream is a new decoding generation. */
    public void reset() {
      if (current == null) throw new IllegalStateException("reset without stream");
      Origin<T> old = current;
      replace(old.period, old.stream, old.streamOffsetUs);
    }

    public void retire() {
      if (current != null) current.retired = true;
      if (previous != null) previous.retired = true;
      if (selected != null) selected.retired = true;
      current = previous = null;
    }

    /** Legacy decoder drain passes its original token, not the replacement stream token. */
    public void emit(Origin<T> origin, T value) {
      if (origin == null || origin.slot != this || origin.retired
          || (origin != current && origin != previous && origin != selected)) return;
      origin.latest = Objects.requireNonNull(value);
      dispatch.pending.add(new Delivery<>(index, origin, value));
    }

    private boolean matches(Origin<T> origin, Object period, Object stream) {
      return origin != null && !origin.retired && period != null && stream != null
          && origin.stream == stream && dispatch.samePeriod.test(origin.period, period);
    }

    private Origin<T> select(Object period, Object stream) {
      if (matches(current, period, stream)) return current;
      // Reading ahead can replace the renderer's stream before the playing period advances.
      if (matches(previous, period, stream)) return previous;
      if (matches(selected, period, stream)) return selected;
      return null;
    }
  }

  private static final class Delivery<T> {
    final int slot;
    final Object origin; // identity only on application thread
    final T value;
    Delivery(int slot, Object origin, T value) {
      this.slot = slot; this.origin = origin; this.value = value;
    }
  }

  public static final class Batch<T> {
    private final List<Delivery<T>> events, snapshots;
    private Batch(List<Delivery<T>> events, List<Delivery<T>> snapshots) {
      this.events = Collections.unmodifiableList(events);
      this.snapshots = Collections.unmodifiableList(snapshots);
    }
  }

  private final List<Slot<T>> slots;
  private final List<Delivery<T>> pending = new ArrayList<>();
  private final T boundary;
  private final BiPredicate<Object, Object> samePeriod;
  private boolean sealed;

  public OrdinaryCueDispatch(int count, T boundary, BiPredicate<Object, Object> samePeriod) {
    if (count < 0) throw new IllegalArgumentException("slot count");
    slots = new ArrayList<>(Collections.nCopies(count, null));
    this.boundary = Objects.requireNonNull(boundary);
    this.samePeriod = Objects.requireNonNull(samePeriod);
  }

  public Slot<T> register(int index, Sink<T> sink) {
    if (sealed || slots.get(index) != null) throw new IllegalStateException("slot registration");
    Slot<T> slot = new Slot<>(this, index, sink);
    slots.set(index, slot);
    return slot;
  }

  /** Construct once, before playback starts. The two halves subsequently share immutable messages only. */
  public Application<T> application() {
    if (sealed) throw new IllegalStateException("already sealed");
    sealed = true;
    List<Sink<T>> sinks = new ArrayList<>();
    for (Slot<T> slot : slots) sinks.add(slot == null ? null : slot.sink);
    return new Application<>(sinks, boundary);
  }

  /** The caller supplies the actual playing holder's period and per-renderer SampleStream array.
   * Keep a reading-ahead snapshot until its own stream plays; never publish it to the preceding item.
   */
  public Batch<T> collect(Object period, Object[] streams, boolean force) {
    if (!sealed || (streams != null && streams.length != slots.size()))
      throw new IllegalStateException("playing stream inventory");
    List<Delivery<T>> events = new ArrayList<>();
    boolean[] changed = new boolean[slots.size()], hasEmission = new boolean[slots.size()];
    for (Slot<T> slot : slots) {
      if (slot == null) continue;
      Origin<T> next = slot.select(period, streams == null ? null : streams[slot.index]);
      if (next != slot.selected) {
        slot.selected = next;
        changed[slot.index] = true;
        slot.published = new Delivery<>(slot.index, next, boundary);
        events.add(slot.published);
      }
    }
    // Preserve actual production order across both logical slots, including ordinary empty cues.
    for (Delivery<T> event : pending) {
      Slot<T> slot = slots.get(event.slot);
      if (event.origin == slot.selected) {
        slot.published = event;
        events.add(event);
        hasEmission[event.slot] = true;
      }
    }
    pending.clear();
    for (Slot<T> slot : slots) {
      if (slot != null && changed[slot.index] && !hasEmission[slot.index]
          && slot.selected != null && slot.selected.latest != null) {
        slot.published = new Delivery<>(slot.index, slot.selected, slot.selected.latest);
        events.add(slot.published);
      }
    }
    if (events.isEmpty() && !force) return null;
    List<Delivery<T>> snapshots = new ArrayList<>();
    for (Slot<T> slot : slots) if (slot != null) snapshots.add(slot.published);
    return new Batch<>(events, snapshots);
  }

  /** Application-looper half. A pending/masked operation skips whole old playback-info messages.
   * On acknowledgement, recover only the final selected owners' snapshots, not skipped old events.
   */
  public static final class Application<T> {
    private final List<Sink<T>> sinks;
    private final List<Delivery<T>> applied;
    private final T boundary;
    private boolean[] clearBefore;
    private long generation;
    private boolean closed;

    private Application(List<Sink<T>> sinks, T boundary) {
      this.sinks = sinks;
      this.boundary = boundary;
      applied = new ArrayList<>(Collections.nCopies(sinks.size(), null));
      clearBefore = new boolean[sinks.size()];
    }

    /** Invalidate getters before timeline/track callbacks. The actual clear is delivered after them. */
    public long begin(Batch<T> batch, boolean boundaryChange) {
      if (closed || (batch == null && !boundaryChange)) return generation;
      generation++;
      clearBefore = new boolean[sinks.size()];
      if (boundaryChange) {
        for (int i = 0; i < sinks.size(); i++) invalidate(i);
      } else {
        for (Delivery<T> snapshot : batch.snapshots) {
          Delivery<T> old = applied.get(snapshot.slot);
          if (old == null || old.origin != snapshot.origin) invalidate(snapshot.slot);
        }
      }
      return generation;
    }

    private void invalidate(int i) {
      Sink<T> sink = sinks.get(i);
      if (sink != null) {
        applied.set(i, null);
        clearBefore[i] = true;
        sink.invalidateCueCache();
      }
    }

    public void finish(Batch<T> batch, boolean boundaryChange, long ticket, BooleanSupplier allowed) {
      if (batch == null && !boundaryChange) return;
      BooleanSupplier current = () -> !closed && ticket == generation && allowed.getAsBoolean();
      if (!current.getAsBoolean()) return;
      boolean[] cleared = clearBefore.clone();
      for (int i = 0; i < sinks.size(); i++) {
        if (!current.getAsBoolean()) return;
        if (cleared[i]) sinks.get(i).deliver(boundary, current);
      }
      if (batch == null) return;
      for (Delivery<T> event : batch.events) {
        if (!current.getAsBoolean()) return;
        publish(event, cleared, current);
      }
      for (Delivery<T> snapshot : batch.snapshots) {
        if (!current.getAsBoolean()) return;
        if (applied.get(snapshot.slot) != snapshot) publish(snapshot, cleared, current);
      }
    }

    private void publish(Delivery<T> delivery, boolean[] cleared, BooleanSupplier current) {
      int i = delivery.slot;
      // Only the dedicated boundary sentinel can be coalesced. A decoder's real clear is retained.
      if (!(cleared[i] && delivery.value == boundary)) sinks.get(i).deliver(delivery.value, current);
      cleared[i] = false;
      if (current.getAsBoolean()) applied.set(i, delivery);
    }

    public void close() {
      if (closed) return;
      closed = true;
      generation++;
      for (int i = 0; i < sinks.size(); i++) invalidate(i);
    }
  }
}
