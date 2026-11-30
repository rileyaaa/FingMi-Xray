// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.mpvplayer.nativebridge;

import androidx.media3.common.DiscMenuState;
import java.util.function.Supplier;

/** Application-looper consumer of an entry-qualified native VM snapshot. */
final class MpvDiscMenuState {
  private final MpvFileEventOwner owner;
  private long request;
  private long entry;
  private DiscMenuState state = DiscMenuState.EMPTY;
  private boolean navigationActive;

  MpvDiscMenuState(MpvFileEventOwner owner) { this.owner = owner; }

  DiscMenuState get() {
    return owner.isCurrentRequest(request) && owner.isLoadedEntry(entry)
        ? state : DiscMenuState.EMPTY;
  }

  boolean isNavigationPlayback() {
    return owner.isCurrentRequest(request) && owner.isLoadedEntry(entry) && navigationActive;
  }

  void clear() {
    request = entry = 0;
    navigationActive = false;
    state = DiscMenuState.EMPTY;
  }

  boolean ownsNotification(String payload) {
    return owner.isLoadedEntry(entryOf(payload));
  }

  boolean onProperty(String payload, Supplier<String> readCurrent) {
    // A late old-entry notification must not read or publish for the new owner.
    if (!owner.isLoadedEntry(entryOf(payload))) return false;
    // A notification is a wakeup, not necessarily the latest VM value.
    return refresh(readCurrent);
  }

  boolean refresh(Supplier<String> readCurrent) {
    DiscMenuState before = get();
    long currentRequest = owner.currentRequest();
    long currentEntry = owner.loadedEntryId();
    if (currentEntry == 0) {
      clear();
      return !before.equals(get());
    }
    String payload = readCurrent.get();
    if (!owner.isCurrentRequest(currentRequest) || !owner.isLoadedEntry(currentEntry)) return false;
    int flags = flagsOf(payload);
    if (entryOf(payload) != currentEntry || flags < 0) {
      clear();
    } else {
      request = currentRequest;
      entry = currentEntry;
      navigationActive = (flags & 4) != 0;
      DiscMenuState next = new DiscMenuState(
          (flags & 1) != 0 ? DiscMenuState.AVAILABILITY_AVAILABLE : DiscMenuState.AVAILABILITY_UNAVAILABLE,
          (flags & 2) != 0 ? DiscMenuState.PHASE_ACTIVE : DiscMenuState.PHASE_IDLE,
          (flags & 14) != 0);
      state = next.equals(DiscMenuState.EMPTY) ? DiscMenuState.EMPTY : next;
    }
    return !before.equals(get());
  }

  private static long entryOf(String payload) {
    if (payload == null) return 0;
    int colon = payload.indexOf(':');
    if (colon <= 0 || flagsOf(payload) < 0) return 0;
    try {
      long value = Long.parseLong(payload.substring(0, colon));
      return value > 0 && Long.toString(value).equals(payload.substring(0, colon)) ? value : 0;
    } catch (NumberFormatException e) { return 0; }
  }

  private static int flagsOf(String payload) {
    if (payload == null) return -1;
    int colon = payload.indexOf(':');
    if (colon <= 0 || colon != payload.lastIndexOf(':')) return -1;
    try {
      String suffix = payload.substring(colon + 1);
      int value = Integer.parseInt(suffix);
      return value >= 0 && value <= 15 && Integer.toString(value).equals(suffix) ? value : -1;
    } catch (NumberFormatException e) { return -1; }
  }
}
