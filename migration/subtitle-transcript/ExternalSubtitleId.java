// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.text;

import java.util.List;

/** Exact DefaultMediaSourceFactory/MergingMediaPeriod side-loaded track identity. */
final class ExternalSubtitleId {
  static int indexOf(String mergedId, List<String> configuredIds) {
    if (mergedId == null) return -1;
    for (int i = 0; i < configuredIds.size(); i++) {
      String id = configuredIds.get(i);
      // Child zero is the underlying media; child i+1 is config i.
      if (id == null || !id.startsWith("external:") || id.length() == "external:".length()
          || !mergedId.equals((i + 1) + ":" + id)) continue;
      // Multiple configs with the same identity are ambiguous even if their
      // child indices differ (the content cache is per configured identity).
      if (configuredIds.indexOf(id) != configuredIds.lastIndexOf(id)) return -1;
      return i;
    }
    return -1;
  }
}
