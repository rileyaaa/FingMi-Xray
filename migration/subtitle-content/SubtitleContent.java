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

    public Builder(int maxEntries, int maxChars) {
      if (maxEntries <= 0 || maxChars <= 0) throw new IllegalArgumentException("content budget");
      this.maxEntries = maxEntries;
      this.maxChars = maxChars;
    }

    public void add(long start, long end, CharSequence text, boolean image) {
      if (start < 0 || (end != TIME_UNSET && end <= start)) { partial = true; return; }
      if (!image && (text == null || text.length() == 0)) return;
      int length = image ? 0 : text.length();
      if (length > maxChars) { truncated = true; return; }
      Entry entry = new Entry(start, end, image ? "" : text.toString(), image);
      if (entries.contains(entry)) return;
      if (entries.size() >= maxEntries || length > maxChars - chars) { truncated = true; return; }
      entries.add(entry);
      chars += length;
      if (end == TIME_UNSET) partial = true;
    }

    public SubtitleContent build() {
      return new SubtitleContent(truncated ? State.TRUNCATED : partial ? State.PARTIAL : State.COMPLETE,
          new ArrayList<>(entries));
    }
  }
}
