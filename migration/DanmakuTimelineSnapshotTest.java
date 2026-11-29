package androidx.media3.ui.danmaku;

import static org.junit.Assert.*;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import org.junit.Test;

/** Actual source timeline contract, with the real immutable Danmaku class. */
public class DanmakuTimelineSnapshotTest {
  private final DanmakuTimeline timeline = new DanmakuTimeline(100, 10, 20);

  private static Danmaku item(String text, long time) {
    return new Danmaku(text, time, Danmaku.TYPE_SCROLL, 0xff123456, 18f);
  }

  @Test public void emptyAndWindowOperationsKeepIdentity() {
    List<Danmaku> initial = timeline.snapshot();
    assertTrue(initial.isEmpty());
    timeline.clear();
    timeline.extend(50, 0, true);
    timeline.remap(500, 10);
    assertSame(initial, timeline.snapshot());
  }

  @Test public void sortedChunksAndEqualTimesUseActualTimelineOrder() {
    Danmaku late = item("late", 30), first = item("first", 10);
    Danmaku tied = item("tie", 10), earlier = item("earlier", 1);
    timeline.setItems(Arrays.asList(late, first));
    List<Danmaku> before = timeline.snapshot();
    assertEquals(Arrays.asList(first, late), before);
    timeline.merge(Arrays.asList(tied, earlier));
    List<Danmaku> after = timeline.snapshot();
    assertEquals(Arrays.asList(earlier, first, tied, late), after);
    assertNotSame(before, after);
    assertEquals(Arrays.asList(first, late), before);
    assertSame(after, timeline.snapshot());
    assertEquals(after, timeline.remap(20, 0));
  }

  @Test public void immutableSnapshotSurvivesClear() {
    Danmaku a = item("a", 1);
    timeline.setItems(Collections.singletonList(a));
    List<Danmaku> old = timeline.snapshot();
    try {
      old.set(0, item("bad", 2));
      fail("snapshot is mutable");
    } catch (UnsupportedOperationException expected) {}
    timeline.clear();
    assertTrue(timeline.snapshot().isEmpty());
    assertEquals(Collections.singletonList(a), old);
    assertNotSame(old, timeline.snapshot());
  }

  @Test public void emptyMergeAndUnchangedReplacementKeepIdentity() {
    Danmaku a = item("a", 10), b = item("b", 20);
    timeline.setItems(Arrays.asList(a, b));
    List<Danmaku> current = timeline.snapshot();
    timeline.mergeSorted(new Danmaku[0]);
    timeline.extend(500, 0, true);
    assertSame(current, timeline.snapshot());
    timeline.setItems(Arrays.asList(b, a));
    assertSame(current, timeline.snapshot());
    for (int i = 0; i < 1000; i++) assertSame(current, timeline.snapshot());
  }

  @Test public void actualPayloadFieldsAndGradientArePreserved() {
    int[] colors = {0xff000001, 0xff000002};
    Danmaku a = new Danmaku("typed", 17, Danmaku.TYPE_REVERSE, 0xff123456,
        21f, Danmaku.POOL_SPECIAL, "synthetic", 9L, colors);
    timeline.setItems(Collections.singletonList(a));
    Danmaku actual = timeline.snapshot().get(0);
    assertSame(a, actual);
    assertEquals(Danmaku.TYPE_REVERSE, actual.type);
    assertEquals(17L, actual.timeMs);
    assertEquals(9L, actual.rowId);
    assertArrayEquals(colors, actual.getSourceGradientColors());
    actual.getSourceGradientColors()[0] = 0;
    assertArrayEquals(colors, actual.getSourceGradientColors());
  }
}
