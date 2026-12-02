/* SPDX-License-Identifier: Apache-2.0 */
package androidx.media3.exoplayer.source.preload;

/** Identity of one actual source's preload attempt. Shared by the manager and preload looper. */
final class PreloadAttempt {
  private final Object source;
  private boolean current = true;
  private boolean working = true;
  private boolean terminalDelivered;
  private Object pause;
  private boolean pauseDelivered;

  PreloadAttempt(Object source) {
    if (source == null) throw new NullPointerException("source");
    this.source = source;
  }

  synchronized boolean isCurrent(Object source) {
    return current && this.source == source;
  }

  synchronized boolean canWork(Object source) {
    return working && isCurrent(source);
  }

  synchronized void stopWork() {
    working = false;
    pause = null;
  }

  synchronized void retire() {
    current = false;
    stopWork();
  }

  /** First pressure-blocked transition only; a retry is not another pause. */
  synchronized Object pause(Object source) {
    if (!canWork(source) || pause != null) return null;
    pause = new Object();
    pauseDelivered = false;
    return pause;
  }

  synchronized void resume(Object source) {
    if (canWork(source)) pause = null;
  }

  synchronized boolean claimPause(Object source, Object event) {
    if (!canWork(source) || event == null || event != pause || pauseDelivered) return false;
    pauseDelivered = true;
    return true;
  }

  /** A completed/error/skipped notification may outlive stopped work, but not retirement. */
  synchronized boolean claimTerminal(Object source) {
    if (!isCurrent(source) || terminalDelivered) return false;
    terminalDelivered = true;
    stopWork();
    return true;
  }
}
