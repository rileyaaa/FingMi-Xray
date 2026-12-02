// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.mpvplayer.nativebridge;

import java.util.function.Function;
import java.util.function.Supplier;

/** Reads mpv's existing native node-to-JSON string conversion, without rewriting JSON. */
public final class MpvScriptData {
  private MpvScriptData() {}

  static String readData(String key, Supplier<Object> session, Function<String, String> reader) {
    if (!validKey(key)) return null;
    return read("user-data/" + key, '{', '}', session, reader);
  }

  static String readBindings(Supplier<Object> session, Function<String, String> reader) {
    return read("input-bindings", '[', ']', session, reader);
  }

  private static boolean validKey(String key) {
    if (key == null || key.isEmpty()) return false;
    for (int i = 0; i < key.length(); i++) {
      if (Character.isISOControl(key.charAt(i))) return false;
    }
    for (String part : key.split("/", -1)) {
      if (part.isEmpty() || part.equals(".") || part.equals("..")) return false;
    }
    return true;
  }

  private static String read(String property, char open, char close, Supplier<Object> session,
      Function<String, String> reader) {
    Object owner = session.get();
    if (owner == null) return null;
    String value = reader.apply(property);
    if (session.get() != owner || value == null) return null;
    // Native json_write supplies JSON syntax. Only check the required root shape here;
    // the TV consumer remains responsible for parsing and generation/field validation.
    String trimmed = value.trim();
    return trimmed.length() >= 2 && trimmed.charAt(0) == open
        && trimmed.charAt(trimmed.length() - 1) == close ? value : null;
  }
}
