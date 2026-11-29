/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.mpvplayer.core;

import androidx.media3.common.text.SubtitleOffsets;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** Runs the product's actual pair state and property mapping, not a native player. */
public final class MpvSubtitleDelayContract {
  private static int checks;
  private static void check(boolean condition, String label) {
    if (!condition) throw new AssertionError(label);
    checks++;
  }
  private static void value(SubtitleOffsets offsets, long p, long s, String label) {
    check(offsets.primaryMs == p && offsets.secondaryMs == s, label);
  }
  private static final class Writer implements MpvSubtitleDelay.Writer {
    final Map<String, Double> values = new LinkedHashMap<>();
    final List<String> keys = new ArrayList<>();
    @Override public void set(String key, double seconds) {
      values.put(key, seconds);
      keys.add(key);
    }
    void expect(double p, double s, String label) {
      check(values.size() == 2 && keys.size() == 2
          && keys.get(0).equals("sub-delay") && keys.get(1).equals("secondary-sub-delay")
          && values.get("sub-delay") == p && values.get("secondary-sub-delay") == s, label);
    }
  }
  private static Writer write(SubtitleOffsets pair) {
    Writer writer = new Writer();
    MpvSubtitleDelay.write(pair, writer);
    return writer;
  }
  public static void main(String[] args) {
    MpvSubtitleDelay first = new MpvSubtitleDelay();
    value(first.get(), 0, 0, "new player zero");
    write(first.get()).expect(0, 0, "both zeros explicitly written");
    first.set(new SubtitleOffsets(125, -640));
    value(first.get(), 125, -640, "independent desired values");
    write(first.get()).expect(.125, -.640, "independent runtime property mapping");
    first.setPrimary(-35);
    value(first.get(), -35, -640, "legacy primary must retain secondary");
    write(first.get()).expect(-.035, -.640, "negative primary mapping");
    first.set(new SubtitleOffsets(-35, 721));
    write(first.get()).expect(-.035, .721, "secondary-only adjustment");
    first.set(new SubtitleOffsets(0, 721));
    write(first.get()).expect(0, .721, "primary-only reset");
    first.set(new SubtitleOffsets(-1, 0));
    write(first.get()).expect(-.001, 0, "secondary-only reset");
    first.set(new SubtitleOffsets(300000, -300000));
    write(first.get()).expect(300, -300, "fixed TV range and units");
    first.set(new SubtitleOffsets(-300000, 300000));
    write(first.get()).expect(-300, 300, "fixed TV reversed range");
    first.set(new SubtitleOffsets(1, -1));
    write(first.get()).expect(.001, -.001, "millisecond precision");
    SubtitleOffsets queuedLoad = first.get();
    first.set(new SubtitleOffsets(53, -87));
    write(queuedLoad).expect(.001, -.001, "immutable earlier load snapshot");
    write(first.get()).expect(.053, -.087, "file-loaded uses latest pair");
    write(first.get()).expect(.053, -.087, "same URI reload uses requested pair");
    write(first.get()).expect(.053, -.087, "new selection uses same logical slots");
    MpvSubtitleDelay replacement = new MpvSubtitleDelay();
    value(replacement.get(), 0, 0, "separate player has no inherited values");
    replacement.set(first.get());
    value(replacement.get(), 53, -87, "explicit host snapshot restore");
    replacement.setPrimary(900);
    value(replacement.get(), 900, -87, "restored primary adjustment");
    value(first.get(), 53, -87, "old instance not mutated by new player");
    first.set(new SubtitleOffsets(-53, 87));
    value(replacement.get(), 900, -87, "old instance cannot change restored pair");
    replacement.set(SubtitleOffsets.ZERO);
    write(replacement.get()).expect(0, 0, "reset restored player");
    try { replacement.set(null); throw new AssertionError("accepted null"); }
    catch (NullPointerException expected) { value(replacement.get(), 0, 0, "null rejected before mutation"); }
    Writer invalid = new Writer();
    try { MpvSubtitleDelay.write(null, invalid); throw new AssertionError("accepted null pair"); }
    catch (NullPointerException expected) { check(invalid.keys.isEmpty(), "null pair no native writes"); }
    try { MpvSubtitleDelay.write(first.get(), null); throw new AssertionError("accepted null writer"); }
    catch (NullPointerException expected) { check(true, "null writer rejected"); }
    System.out.println("PASS_MPV_SUBTITLE_DELAY_CONTRACT " + checks);
  }
}
