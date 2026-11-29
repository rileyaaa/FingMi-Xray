// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.common.text;

import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.List;
import java.util.Objects;
import java.util.TreeSet;

/** Immutable timed content for the TV subtitle content panel. */
public final class SubtitleContent {
  public enum State { LOADING, ERROR, UNSUPPORTED, PARTIAL, TRUNCATED, COMPLETE }
  public static final long TIME_UNSET = Long.MIN_VALUE + 1;
  public static final SubtitleContent LOADING = empty(State.LOADING);
  public static final SubtitleContent ERROR = empty(State.ERROR);
  public static final SubtitleContent UNSUPPORTED = empty(State.UNSUPPORTED);
  public static final SubtitleContent TRUNCATED = empty(State.TRUNCATED);
  public final State state;
  public final List<Entry> entries;

  private SubtitleContent(State state, List<Entry> entries) {
    this.state = state;
    this.entries = Collections.unmodifiableList(new ArrayList<>(entries));
  }

  private static SubtitleContent empty(State state) {
    return new SubtitleContent(state, Collections.emptyList());
  }

  /** Shift display time without changing source entries or the completeness state. */
  public SubtitleContent offsetByMs(long offsetMs) {
    if (offsetMs == 0 || entries.isEmpty()) return this;
    long offsetUs = Math.multiplyExact(offsetMs, 1000L);
    List<Entry> shifted = new ArrayList<>(entries.size());
    for (Entry entry : entries) {
      long start = Math.addExact(entry.startTimeUs, offsetUs);
      long end = entry.endTimeUs == TIME_UNSET ? TIME_UNSET
          : Math.addExact(entry.endTimeUs, offsetUs);
      if (start == TIME_UNSET || (entry.endTimeUs != TIME_UNSET && end == TIME_UNSET)) {
        throw new ArithmeticException("Subtitle offset collides with unknown time");
      }
      shifted.add(new Entry(start, end, entry.text, entry.image));
    }
    return new SubtitleContent(state, shifted);
  }

  @Override public boolean equals(Object other) {
    if (!(other instanceof SubtitleContent)) return false;
    SubtitleContent value = (SubtitleContent) other;
    return state == value.state && entries.equals(value.entries);
  }

  @Override public int hashCode() { return Objects.hash(state, entries); }

  public static final class Entry {
    public final long startTimeUs, endTimeUs;
    public final String text;
    public final boolean image;

    private Entry(long start, long end, String text, boolean image) {
      this.startTimeUs = start;
      this.endTimeUs = end;
      this.text = text;
      this.image = image;
    }

    @Override public boolean equals(Object other) {
      if (!(other instanceof Entry)) return false;
      Entry e = (Entry) other;
      return startTimeUs == e.startTimeUs && endTimeUs == e.endTimeUs
          && image == e.image && text.equals(e.text);
    }

    @Override public int hashCode() { return Objects.hash(startTimeUs, endTimeUs, text, image); }
  }

  /** A bounded accumulator of actual parser events; never stores image pixels. */
  public static final class Builder {
    private static final Comparator<Entry> ORDER = Comparator
        .comparingLong((Entry e) -> e.startTimeUs).thenComparingLong(e -> e.endTimeUs)
        .thenComparing(e -> e.image).thenComparing(e -> e.text);
    private final TreeSet<Entry> entries = new TreeSet<>(ORDER);
    private final int maxEntries, maxChars;
    private int chars;
    private boolean partial, truncated;
    private SubtitleContent cached;

    public Builder(int maxEntries, int maxChars) {
      if (maxEntries <= 0 || maxChars <= 0) throw new IllegalArgumentException("content budget");
      this.maxEntries = maxEntries;
      this.maxChars = maxChars;
    }

    public void add(long start, long end, CharSequence text, boolean image) {
      if (start < 0 || (end != TIME_UNSET && end <= start)) { markPartial(); return; }
      if (!image && (text == null || text.length() == 0)) return;
      int length = image ? 0 : text.length();
      if (length > maxChars) { markTruncated(); return; }
      Entry entry = new Entry(start, end, image ? "" : text.toString(), image);
      if (entries.contains(entry)) return;
      if (entries.size() >= maxEntries || length > maxChars - chars) { markTruncated(); return; }
      entries.add(entry);
      cached = null;
      chars += length;
      if (end == TIME_UNSET) markPartial();
    }

    private void markPartial() {
      if (!partial) { partial = true; cached = null; }
    }

    private void markTruncated() {
      if (!truncated) { truncated = true; cached = null; }
    }

    /** Only some samples of the source have been observed, even if none have arrived yet. */
    public SubtitleContent buildPartial() {
      markPartial();
      return build();
    }

    public SubtitleContent build() {
      if (cached == null) {
        cached = new SubtitleContent(truncated ? State.TRUNCATED : partial ? State.PARTIAL : State.COMPLETE,
            new ArrayList<>(entries));
      }
      return cached;
    }
  }
}
