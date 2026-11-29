/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.exoplayer;

import androidx.media3.common.text.SubtitleOffsets;
import java.util.Arrays;

public final class OffsetContract {
  private static int checks;
  private static void check(boolean value) {
    if (!value) throw new AssertionError("offset check " + checks);
    checks++;
  }
  private static final class Holder {
    final boolean text;
    long offset = 777;
    Holder(boolean text) { this.text = text; }
  }
  private static void apply(Holder[] holders, long first, long second) {
    SubtitleOffsetDispatch.apply(holders, new SubtitleOffsets(first, second),
        h -> h.text, (h, value) -> h.offset = value);
  }
  public static void main(String[] args) {
    Holder a = new Holder(false), p = new Holder(true), v = new Holder(false);
    Holder s = new Holder(true), extra = new Holder(true);
    Holder[] holders = {a, p, v, s, extra};
    apply(holders, 125, -640);
    check(a.offset == 777); check(v.offset == 777);
    check(p.offset == 125); check(s.offset == -640); check(extra.offset == 125);
    apply(holders, 0, 0);
    check(p.offset == 0); check(s.offset == 0); check(extra.offset == 0);
    apply(holders, -1, 2);
    check(p.offset == -1); check(s.offset == 2);
    apply(new Holder[] {a, s}, 3, 4);
    check(s.offset == 3); check(a.offset == 777);
    apply(new Holder[] {a, v}, 5, 6); check(a.offset == 777 && v.offset == 777);
    apply(new Holder[0], 7, 8); check(true);
    for (long[] pair : Arrays.asList(new long[] {Long.MAX_VALUE, 0},
        new long[] {0, Long.MIN_VALUE}, new long[] {0, Long.MAX_VALUE / 1000 + 1},
        new long[] {Long.MIN_VALUE / 1000 - 1, 0})) {
      long before = p.offset, before2 = s.offset;
      try { apply(holders, pair[0], pair[1]); throw new AssertionError("accepted overflow"); }
      catch (ArithmeticException expected) { check(p.offset == before && s.offset == before2); }
    }
    try { SubtitleOffsetDispatch.checked(null); throw new AssertionError("accepted null"); }
    catch (NullPointerException expected) { check(true); }
    apply(holders, Long.MAX_VALUE / 1000, Long.MIN_VALUE / 1000);
    check(p.offset == Long.MAX_VALUE / 1000); check(s.offset == Long.MIN_VALUE / 1000);
    SubtitleOffsets pair = new SubtitleOffsets(1, 2);
    check(SubtitleOffsetDispatch.checked(pair) == pair);
    System.out.println("PASS_DUAL_SUBTITLE_OFFSET_CONTRACT " + checks);
  }
}
