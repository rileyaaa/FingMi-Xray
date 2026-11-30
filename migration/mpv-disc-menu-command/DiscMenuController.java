// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.common;

/** Navigation of the current disc. A queued open is not an opened menu. */
public interface DiscMenuController {
  enum OpenResult { OPENED, UNAVAILABLE, TIMED_OUT, RUNTIME_MISSING }

  interface OpenCallback {
    void onResult(OpenResult result);
  }

  boolean open(String action, OpenCallback callback);
  boolean sendAction(String action);
  boolean isActive();
  boolean isNavigationPlayback();
  boolean supportsPointer();

  /** Pointer position in the actual video output viewport, normalized to [0, 1]. */
  boolean sendPointer(boolean click, double x, double y);
}
