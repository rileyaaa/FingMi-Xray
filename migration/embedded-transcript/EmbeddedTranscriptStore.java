// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.text;

import androidx.media3.common.text.SubtitleContent;
import java.util.HashMap;
import java.util.Map;
import java.util.Objects;
import java.util.Set;

/** Bounded snapshots of actually consumed embedded text, scoped to one playing period. */
final class EmbeddedTranscriptStore<P, M, F> {
  private static final long UNSET = SubtitleContent.TIME_UNSET;
  private static final int MAX_TRACKS = 2;
  private final int maxEntries, maxChars;
  private final Map<F, Slot> slots = new HashMap<>();
  private Object attachment, generation;
  private P period;
  private M media;
  private long originUs, durationUs;
  private boolean enabled;

  EmbeddedTranscriptStore(int maxEntries, int maxChars) {
    if (maxEntries <= 0 || maxChars <= 0) throw new IllegalArgumentException("content budget");
    this.maxEntries = maxEntries;
    this.maxChars = maxChars;
  }

  synchronized void attach(Object token) {
    if (attachment == token) return;
    attachment = token;
    clear();
  }

  synchronized void enable(boolean value) {
    if (enabled == value) return;
    enabled = value;
    if (!value) clear();
  }

  synchronized void clear() {
    slots.clear(); period = null; media = null; generation = null;
  }

  synchronized void update(P id, M item, Object owner, long origin, long duration, Set<F> selected) {
    if (!enabled || attachment == null || id == null || item == null || owner == null
        || origin == UNSET || origin == Long.MIN_VALUE || (duration != UNSET && duration < 0)
        || selected.size() > MAX_TRACKS) {
      clear(); return;
    }
    if (!Objects.equals(period, id) || !Objects.equals(media, item) || generation != owner
        || originUs != origin || durationUs != duration) {
      slots.clear();
      period = id; media = item; generation = owner; originUs = origin; durationUs = duration;
    }
    slots.keySet().retainAll(selected);
    for (F format : selected) slots.computeIfAbsent(format, unused -> new Slot(maxEntries, maxChars));
  }

  /** Obtain the exact slot ticket before consuming a renderer buffer. */
  synchronized Ticket<F> begin(Object token, P id, M item, Object owner, F format) {
    if (!enabled || token == null || attachment != token || period == null || !period.equals(id)
        || generation != owner || !Objects.equals(media, item)) return null;
    Slot slot = slots.get(format);
    return slot == null ? null : new Ticket<>(format, slot);
  }

  synchronized void append(Ticket<F> ticket, long rendererStart, long streamOffset, long duration,
      CharSequence text) {
    if (ticket == null || slots.get(ticket.format) != ticket.slot) return;
    if (rendererStart == UNSET || rendererStart == Long.MIN_VALUE || streamOffset == UNSET
        || streamOffset == Long.MIN_VALUE || (duration != UNSET && duration <= 0)) return;
    long start, end;
    try {
      long periodStart = Math.subtractExact(rendererStart, streamOffset);
      if (periodStart == UNSET || periodStart == Long.MIN_VALUE) return;
      start = Math.addExact(periodStart, originUs);
      if (start == UNSET || start == Long.MIN_VALUE) return;
      end = duration == UNSET ? UNSET : Math.addExact(start, duration);
      if (duration != UNSET && (end == UNSET || end == Long.MIN_VALUE)) return;
    } catch (ArithmeticException invalidTime) { return; }
    // A known interval can cross the clipped window origin. Never invent an
    // end for an unknown interval or infer a time for pre-window unknown text.
    if (end == UNSET && start < 0) return;
    if (end != UNSET && end <= 0) return;
    if (durationUs != UNSET && start >= durationUs) return;
    start = Math.max(0, start);
    if (end != UNSET && durationUs != UNSET) end = Math.min(end, durationUs);
    if (end != UNSET && end <= start) return;
    ticket.slot.builder.add(start, end, text, false);
  }

  synchronized SubtitleContent content(F format, long offsetMs) {
    Slot slot = slots.get(format);
    if (!enabled || slot == null) return SubtitleContent.UNSUPPORTED;
    return slot.content(offsetMs);
  }

  static final class Ticket<F> {
    final F format;
    private final Slot slot;
    private Ticket(F format, Slot slot) { this.format = format; this.slot = slot; }
  }

  private static final class Slot {
    final SubtitleContent.Builder builder;
    SubtitleContent raw, shifted;
    long lastOffset;
    Slot(int maxEntries, int maxChars) { builder = new SubtitleContent.Builder(maxEntries, maxChars); }
    SubtitleContent content(long offset) {
      SubtitleContent next = builder.buildPartial();
      if (raw != next || lastOffset != offset) {
        try { shifted = next.offsetByMs(offset); }
        catch (ArithmeticException invalidOffset) { return SubtitleContent.UNSUPPORTED; }
        raw = next; lastOffset = offset;
      }
      return shifted;
    }
  }
}
