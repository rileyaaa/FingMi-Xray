// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.mpvplayer.nativebridge;

import androidx.media3.mpvplayer.options.MpvFontPreferences;
import java.io.File;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.function.Function;

public final class FontScriptContract {
  private static int checks;
  private static final String KEY = "tv-scripts/0123456789abcdef0123456789abcdef";
  private static final String DATA = "{\"generation\":\"17\",\"completed\":4294967313,\"state\":\"loaded\",\"message\":\"\u4e2d\u6587 \\n \\\"quoted\\\"\",\"nested\":[true,null,{\"n\":-1.25}]}";
  private static final String BINDINGS = "[{\"owner\":\"tv_script\",\"cmd\":\"script-binding tv_script/run\",\"priority\":2,\"is_weak\":false}]";

  private static void check(boolean ok, String label) {
    checks++;
    if (!ok) throw new AssertionError(label);
  }

  private static void rejects(Runnable action, String label) {
    try { action.run(); } catch (IllegalArgumentException expected) { check(true, label); return; }
    check(false, label);
  }

  public static void main(String[] args) throws Exception {
    File root = Files.createTempDirectory("font-preference-contract-").toFile();
    File sub = new File(root, "subtitle \u5b57\u4f53");
    File osd = new File(root, "OSD fonts");
    File ordinary = new File(root, "ordinary.txt");
    try {
      check(sub.mkdir(), "subtitle directory fixture");
      check(ordinary.createNewFile(), "ordinary file fixture");
      String subPath = MpvFontPreferences.directory(sub);
      String osdPath = MpvFontPreferences.directory(osd);
      check(subPath.equals(sub.getPath()), "exact subtitle path");
      check(osdPath.equals(osd.getPath()) && !osd.exists(), "nonexistent default not created");
      check(MpvFontPreferences.directory(null) == null, "unset directory");
      rejects(() -> MpvFontPreferences.directory(new File("relative/fonts")), "relative directory rejected");
      rejects(() -> MpvFontPreferences.directory(ordinary), "regular file rejected");
      rejects(() -> MpvFontPreferences.directory(new File(root, "x\0y")), "NUL directory rejected");
      Map<String, String> options = new LinkedHashMap<>();
      MpvFontPreferences.applyDefaultDirectories(subPath, osdPath, options::put);
      check(new ArrayList<>(options.keySet()).equals(Arrays.asList("sub-fonts-dir", "osd-fonts-dir")), "separate native directory options");
      check(options.get("sub-fonts-dir").equals(subPath), "subtitle directory value");
      check(options.get("osd-fonts-dir").equals(osdPath), "OSD directory value");
      options.put("osd-fonts-dir", "/explicit/override");
      check(options.get("osd-fonts-dir").equals("/explicit/override"), "later explicit option wins");
      options.clear();
      MpvFontPreferences.applyDefaultDirectories(null, osdPath, options::put);
      check(options.size() == 1 && options.containsKey("osd-fonts-dir"), "independent unset subtitle");
      options.clear();
      MpvFontPreferences.applyDefaultDirectories(null, null, options::put);
      check(options.isEmpty(), "unset dirs leave native defaults");
      String family = "Noto Sans CJK TC, \u5b57\u9ad4";
      check(MpvFontPreferences.family(family).equals(family), "family preserved exactly");
      rejects(() -> MpvFontPreferences.family("   "), "empty family rejected");
      rejects(() -> MpvFontPreferences.family("A\nB"), "control family rejected");
      check(MpvFontPreferences.family(null) == null, "family unset");
      MpvFontPreferences.applyFamily(family, options::put);
      check(options.size() == 1 && family.equals(options.get("sub-font")), "real sub-font option only");
      options.clear();
      MpvFontPreferences.applyFamily(null, options::put);
      check(options.isEmpty(), "unset family omitted for restore");
    } finally {
      Files.deleteIfExists(ordinary.toPath());
      Files.deleteIfExists(sub.toPath());
      Files.deleteIfExists(root.toPath());
    }
    Object[] session = {new Object()};
    List<String> reads = new ArrayList<>();
    Function<String, String> reader = p -> { reads.add(p); return p.equals("input-bindings") ? BINDINGS : DATA; };
    check(MpvScriptData.readData(KEY, () -> session[0], reader) == DATA, "native JSON unchanged");
    check(reads.equals(Arrays.asList("user-data/" + KEY)), "exact nested user-data property");
    check(MpvScriptData.readBindings(() -> session[0], reader) == BINDINGS, "binding JSON unchanged");
    check(reads.get(1).equals("input-bindings"), "exact input-bindings property");
    for (String bad : new String[] {null, "", "/x", "x/", "x//y", ".", "a/../b", "a\0b", "a\nb"}) {
      check(MpvScriptData.readData(bad, () -> session[0], reader) == null, "invalid key rejected");
    }
    check(reads.size() == 2, "invalid keys do not read");
    check(MpvScriptData.readData(KEY, () -> session[0], p -> null) == null, "missing native property");
    check(MpvScriptData.readData(KEY, () -> session[0], p -> "\"{\\\"generation\\\":1}\"") == null, "string node not map");
    check(MpvScriptData.readData(KEY, () -> session[0], p -> "[]") == null, "array not map");
    check(MpvScriptData.readData(KEY, () -> session[0], p -> "{") == null, "incomplete map shape");
    check(MpvScriptData.readBindings(() -> session[0], p -> "{}") == null, "map not binding array");
    check(MpvScriptData.readBindings(() -> session[0], p -> "[]").equals("[]"), "actual empty array preserved");
    check(MpvScriptData.readData(KEY, () -> session[0], p -> "{}") .equals("{}"), "actual empty map preserved");
    check(MpvScriptData.readData(KEY, () -> session[0], p -> { session[0] = new Object(); return DATA; }) == null, "replaced native owner rejected");
    check(MpvScriptData.readBindings(() -> session[0], p -> { session[0] = null; return BINDINGS; }) == null, "released native owner rejected");
    check(MpvScriptData.readData(KEY, () -> session[0], reader) == null, "inactive owner rejected");
    check(reads.size() == 2, "inactive owner does not read");
    System.out.println("PASS_MPV_FONT_SCRIPT_DATA " + checks + " LOCAL_JVM_NOT_NATIVE_JSON_OR_RENDERING");
  }
}
