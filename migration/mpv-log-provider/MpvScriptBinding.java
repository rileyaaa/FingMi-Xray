// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.mpvplayer.nativebridge;

import java.util.function.Predicate;

/** Submits an existing script binding. The return value is queue acceptance, not execution. */
final class MpvScriptBinding {
  private MpvScriptBinding() {}

  static boolean submit(String command, String binding, Predicate<String[]> enqueue) {
    if (binding == null || binding.length() > 256) {
      return false;
    }
    int slash = binding.indexOf('/');
    if (slash <= 0 || slash == binding.length() - 1) {
      return false;
    }
    for (int i = 0; i < binding.length(); i++) {
      if (Character.isISOControl(binding.charAt(i))) {
        return false;
      }
    }
    return enqueue.test(new String[] {command, binding});
  }
}
