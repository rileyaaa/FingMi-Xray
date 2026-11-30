// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.mpvplayer.nativebridge;

import androidx.media3.common.DiscMenuState;
import is.xyz.mpv.MPVLib.MpvEvent;
import is.xyz.mpv.MPVLib.MpvEndFileReason;
import java.util.function.Supplier;

final class DiscMenuStateContract {
  private static int checks;
  private static void check(boolean ok) {
    if (!ok) throw new AssertionError("check " + (checks + 1));
    checks++;
  }
  private static MpvFileEventOwner.Event event(int kind, long entry) {
    return new MpvFileEventOwner.Event(kind, entry, 0, 0, null, 0, 0, () -> {});
  }
  private static void loaded(MpvFileEventOwner owner, long request, long entry) {
    owner.begin(request);
    owner.acknowledge(request, 0, entry);
    owner.event(event(MpvEvent.MPV_EVENT_START_FILE, entry));
    owner.event(event(MpvEvent.MPV_EVENT_FILE_LOADED, entry));
  }
  private static void state(MpvDiscMenuState menu, int flags) {
    DiscMenuState s = menu.get();
    check(s.availability == ((flags & 1) != 0 ? DiscMenuState.AVAILABILITY_AVAILABLE : DiscMenuState.AVAILABILITY_UNAVAILABLE));
    check(s.phase == ((flags & 2) != 0 ? DiscMenuState.PHASE_ACTIVE : DiscMenuState.PHASE_IDLE));
    check(s.navigationPlaybackOngoing == ((flags & 14) != 0));
  }
  public static void main(String[] args) {
    MpvFileEventOwner owner = new MpvFileEventOwner();
    MpvDiscMenuState menu = new MpvDiscMenuState(owner);
    Supplier<String> forbidden = () -> { throw new AssertionError("stale owner caused read"); };
    check(!menu.onProperty("10:7", forbidden));
    owner.begin(1);
    owner.event(event(MpvEvent.MPV_EVENT_START_FILE, 10));
    owner.event(event(MpvEvent.MPV_EVENT_FILE_LOADED, 10));
    check(!menu.onProperty("10:7", forbidden));
    owner.acknowledge(1, 0, 10);
    check(menu.refresh(() -> "10:7"));
    state(menu, 7);
    check(!menu.onProperty("10:1", () -> "10:7")); // delayed value, fresh state wins
    for (int f = 0; f <= 15; f++) {
      final int flags = f;
      menu.onProperty("10:7", () -> "10:" + flags);
      state(menu, flags);
    }
    owner.begin(2);
    state(menu, 0);
    check(!menu.onProperty("10:15", forbidden));
    owner.acknowledge(2, 0, 20);
    owner.event(event(MpvEvent.MPV_EVENT_START_FILE, 20));
    check(!menu.onProperty("20:7", forbidden));
    owner.event(event(MpvEvent.MPV_EVENT_FILE_LOADED, 20));
    check(menu.refresh(() -> "20:1"));
    state(menu, 1);
    check(!menu.onProperty("10:7", forbidden));
    state(menu, 1);
    check(menu.onProperty("20:7", () -> "20:7"));
    state(menu, 7);
    for (String bad : new String[] {null, "20:16", "20:-1", "+20:7", "020:7", "20:07", "20:7:1", "0:7", "9223372036854775808:7"}) {
      check(!menu.onProperty(bad, forbidden));
    }
    check(menu.onProperty("20:7", () -> "30:7"));
    state(menu, 0);
    check(menu.refresh(() -> "20:7"));
    owner.event(new MpvFileEventOwner.Event(MpvEvent.MPV_EVENT_END_FILE, 20,
        MpvEndFileReason.MPV_END_FILE_REASON_REDIRECT, 0, null, 30, 1, () -> {}));
    state(menu, 0);
    check(!menu.onProperty("20:7", forbidden));
    owner.event(event(MpvEvent.MPV_EVENT_START_FILE, 30));
    owner.event(event(MpvEvent.MPV_EVENT_FILE_LOADED, 30));
    check(menu.refresh(() -> "30:3"));
    state(menu, 3);
    check(!menu.onProperty("20:7", forbidden));
    owner.event(event(MpvEvent.MPV_EVENT_END_FILE, 30));
    state(menu, 0);
    check(!menu.onProperty("30:3", forbidden));
    loaded(owner, 3, 40);
    check(menu.refresh(() -> "40:7"));
    check(!menu.refresh(() -> { loaded(owner, 4, 50); return "40:7"; }));
    state(menu, 0);
    check(menu.refresh(() -> "50:1"));
    state(menu, 1);
    menu.clear();
    state(menu, 0);
    check(DiscMenuState.EMPTY.equals(new DiscMenuState(0, 0, false)));
    check(DiscMenuState.EMPTY.hashCode() == new DiscMenuState(0, 0, false).hashCode());
    System.out.println("PASS_DISC_MENU_OWNER_STATE " + checks + " NOT_ANDROID_OR_NATIVE_RUNTIME");
  }
}
