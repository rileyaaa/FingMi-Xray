/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.exoplayer.text;

import androidx.media3.common.text.CueGroup;
import androidx.media3.common.util.UnstableApi;
import java.util.Objects;
import java.util.concurrent.CopyOnWriteArrayList;

/** Actual TextRenderer output for the second text slot, independent of Player.getCurrentCues(). */
@UnstableApi
public final class SecondaryTextOutput implements TextOutput {
  public interface Listener {
    void onSecondaryCues(CueGroup cues);
  }

  private final CopyOnWriteArrayList<Listener> listeners = new CopyOnWriteArrayList<>();
  private volatile CueGroup current = CueGroup.EMPTY_TIME_ZERO;

  public CueGroup getCurrentCues() {
    return current;
  }

  /** Call on the same application looper as the secondary TextRenderer output. */
  public void addListener(Listener listener) {
    if (listeners.addIfAbsent(Objects.requireNonNull(listener))) listener.onSecondaryCues(current);
  }

  public void removeListener(Listener listener) {
    listeners.remove(listener);
  }

  @Override public void onCues(CueGroup cues) {
    current = Objects.requireNonNull(cues);
    for (Listener listener : listeners) listener.onSecondaryCues(cues);
  }

  /** Clears a detached/disabled slot without altering the primary TextRenderer. */
  public void clear() {
    onCues(CueGroup.EMPTY_TIME_ZERO);
  }
}
