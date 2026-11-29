/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.mpvplayer.options;

import androidx.media3.mpvplayer.MpvPlayerConfig;
import androidx.media3.mpvplayer.MpvSubtitleOptions;
import androidx.media3.mpvplayer.MpvSubtitleOptions.Builder;
import java.util.LinkedHashMap;
import java.util.Locale;
import java.util.Map;

public final class LayoutContract {
  private static int passed;
  private static void check(boolean ok, String label) {
    if (!ok) throw new AssertionError(label);
    passed++;
  }
  private static void reject(Runnable operation, String label) {
    try { operation.run(); }
    catch (IllegalArgumentException | IllegalStateException expected) { passed++; return; }
    throw new AssertionError(label);
  }
  private static Map<String, Object> collect(MpvSubtitleOptions value) {
    Map<String, Object> map = new LinkedHashMap<>();
    MpvPlayerConfig config = MpvSubtitleOptionDefaults.addSubtitleOptions(
        new MpvPlayerConfig.Builder(), null, value).build();
    config.applySubtitle((key, val) -> put(map, key, val), (key, val) -> put(map, key, val));
    return map;
  }
  private static void put(Map<String, Object> map, String key, Object value) {
    if (map.put(key, value) != null) throw new AssertionError("duplicate " + key);
  }
  private static void value(Map<String, Object> map, String key, Object expected) {
    check(expected.equals(map.get(key)), key + " expected " + expected + " got " + map.get(key));
  }
  private static void absent(Map<String, Object> map, String key) {
    check(!map.containsKey(key), "unexpected " + key);
  }
  public static void main(String[] args) {
    Locale.setDefault(Locale.GERMANY);
    check(collect(new Builder().build()).isEmpty(), "old unset defaults");
    Builder host = new Builder().setPosition(100).setVerticalOffset(12.5).setScale(1.25)
        .setBitmapSubtitleBrightness(1.5).setSecondarySubtitlePosition(100)
        .setSecondaryVerticalOffset(85).setSecondaryAssStyleOverride(false)
        .setDefaultStyle(0xFFAABBCC, 0, 1, 0xFF112233, 1.75, 2.0);
    Map<String, Object> actual = collect(host.build());
    value(actual, "sub-pos", 100.0); value(actual, "sub-offset-y", 12.5);
    value(actual, "sub-scale", 1.25); value(actual, "sub-scale-signs", "yes");
    value(actual, "image-subs-brightness", 1.5);
    value(actual, "secondary-sub-pos", 100.0); value(actual, "secondary-sub-offset-y", 85.0);
    value(actual, "secondary-sub-ass-override", "scale");
    value(actual, "sub-color", "#FFAABBCC"); value(actual, "sub-back-color", "#00000000");
    value(actual, "sub-border-style", "outline-and-shadow");
    value(actual, "sub-outline-color", "#FF112233"); value(actual, "sub-outline-size", 1.75);
    value(actual, "sub-shadow-offset", 0.0);
    absent(actual, "secondary-sid"); absent(actual, "sid");
    absent(actual, "sub-ass-override"); absent(actual, "embeddedfonts");
    check(actual.size() == 14, "host exact property inventory");
    Map<String, Object> custom = collect(new Builder().setCustomStyle(0xFFAABBCC, 0, 1,
        0xFF112233, 1.75, 2.0).setSecondaryAssStyleOverride(true).build());
    value(custom, "embeddedfonts", "no"); value(custom, "sub-ass-override", "force");
    value(custom, "secondary-sub-ass-override", "force"); absent(custom, "secondary-sid");
    absent(custom, "secondary-sub-pos"); absent(custom, "image-subs-brightness");
    Map<String, Object> legacyOff = collect(new Builder().setSecondarySubtitle(-2, 40, false).build());
    value(legacyOff, "secondary-sid", "no"); value(legacyOff, "secondary-sub-ass-override", "scale");
    absent(legacyOff, "secondary-sub-pos"); check(legacyOff.size() == 2, "legacy off exact");
    Map<String, Object> legacyAuto = collect(new Builder().setSecondarySubtitle(-1, 40, true).build());
    value(legacyAuto, "secondary-sid", "auto"); value(legacyAuto, "secondary-sub-pos", 40.0);
    value(legacyAuto, "secondary-sub-ass-override", "force"); check(legacyAuto.size() == 3, "legacy auto exact");
    Map<String, Object> mixed = collect(new Builder().setSecondarySubtitle(3, 40, true)
        .setSecondarySubtitlePosition(80).setSecondaryAssStyleOverride(false).build());
    value(mixed, "secondary-sid", "3"); value(mixed, "secondary-sub-pos", 80.0);
    value(mixed, "secondary-sub-ass-override", "scale"); check(mixed.size() == 3, "mixed exact");
    mixed = collect(new Builder().setSecondarySubtitlePosition(80).setSecondaryAssStyleOverride(true)
        .setSecondarySubtitle(-2, 40, false).build());
    check(mixed.equals(legacyOff), "legacy last wins");
    mixed = collect(new Builder().setSecondarySubtitle(-2, 40, true).setSecondarySubtitlePosition(80).build());
    value(mixed, "secondary-sub-pos", 80.0); value(mixed, "secondary-sid", "no");
    Map<String, Object> limits = collect(new Builder().setVerticalOffset(-100).setSecondaryVerticalOffset(100)
        .setBitmapSubtitleBrightness(0.5).setSecondarySubtitlePosition(0).build());
    value(limits, "sub-offset-y", -100.0); value(limits, "secondary-sub-offset-y", 100.0);
    value(limits, "image-subs-brightness", 0.5); value(limits, "secondary-sub-pos", 0.0);
    limits = collect(new Builder().setVerticalOffset(100).setSecondaryVerticalOffset(-100)
        .setBitmapSubtitleBrightness(2).setSecondarySubtitlePosition(150).build());
    value(limits, "sub-offset-y", 100.0); value(limits, "secondary-sub-offset-y", -100.0);
    value(limits, "image-subs-brightness", 2.0); value(limits, "secondary-sub-pos", 150.0);
    Map<String, Object> neutral = collect(new Builder().setVerticalOffset(0).setSecondaryVerticalOffset(0)
        .setBitmapSubtitleBrightness(1).setSecondaryAssStyleOverride(false).build());
    value(neutral, "sub-offset-y", 0.0); value(neutral, "secondary-sub-offset-y", 0.0);
    value(neutral, "image-subs-brightness", 1.0); value(neutral, "secondary-sub-ass-override", "scale");
    absent(neutral, "secondary-sid");
    for (double x : new double[]{Double.NaN, Double.POSITIVE_INFINITY, Double.NEGATIVE_INFINITY, -101, 101}) {
      reject(() -> new Builder().setVerticalOffset(x), "primary invalid");
      reject(() -> new Builder().setSecondaryVerticalOffset(x), "secondary invalid");
    }
    for (double x : new double[]{Double.NaN, Double.POSITIVE_INFINITY, Double.NEGATIVE_INFINITY, 0.49, 2.01})
      reject(() -> new Builder().setBitmapSubtitleBrightness(x), "brightness invalid");
    for (double x : new double[]{Double.NaN, Double.POSITIVE_INFINITY, Double.NEGATIVE_INFINITY, -1, 151})
      reject(() -> new Builder().setSecondarySubtitlePosition(x), "position invalid");
    reject(() -> host.setVerticalOffset(0), "built primary");
    reject(() -> host.setSecondaryVerticalOffset(0), "built secondary");
    reject(() -> host.setBitmapSubtitleBrightness(1), "built brightness");
    reject(() -> host.setSecondarySubtitlePosition(100), "built position");
    reject(() -> host.setSecondaryAssStyleOverride(true), "built style");
    reject(() -> host.setDefaultStyle(0, 0, 0, 0, 0, 0), "built default style");
    System.out.println("PASS_MPV_SUBTITLE_LAYOUT_CONTRACT " + passed);
  }
}
