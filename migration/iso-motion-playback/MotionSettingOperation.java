// SPDX-License-Identifier: GPL-3.0-only
package com.fongmi.android.tv.setting;

/** Shared preference-operation ordering, independent of any view or playback session. */
final class MotionSettingOperation {
  private Object latest;

  synchronized Object begin() {
    return latest = new Object();
  }

  synchronized boolean complete(Object operation, Runnable persist) {
    if (operation == null || latest != operation) return false;
    latest = null;
    persist.run();
    return true;
  }

  synchronized void cancel(Object operation) {
    if (operation != null && latest == operation) latest = null;
  }

  /** An explicit non-playback settings write supersedes every pending playback receipt. */
  synchronized void replace(Runnable persist) {
    latest = null;
    persist.run();
  }
}
