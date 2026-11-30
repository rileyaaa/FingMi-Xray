// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.mpvplayer.nativebridge;

import androidx.media3.common.DiscMenuController.OpenResult;
import androidx.media3.common.DiscMenuState;
import is.xyz.mpv.MPVLib.MpvEvent;
import is.xyz.mpv.MPVLib.MpvEndFileReason;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.function.Consumer;

final class DiscMenuCommandsContract {
  private static int checks;
  private static void check(boolean ok, String label) {
    if (!ok) throw new AssertionError(label);
    checks++;
  }
  private static MpvFileEventOwner.Event event(int kind, long entry) {
    return new MpvFileEventOwner.Event(kind, entry, 0, 0, null, 0, 0, () -> {});
  }
  private static final class Fixture implements MpvDiscMenuCommands.Queue, MpvDiscMenuCommands.Timer {
    final MpvFileEventOwner owner = new MpvFileEventOwner();
    final MpvDiscMenuState state = new MpvDiscMenuState(owner);
    final MpvDiscMenuCommands commands = new MpvDiscMenuCommands(owner, state, () -> { this.reads++; return this.raw; });
    final List<String[]> sent = new ArrayList<>();
    final List<Consumer<Boolean>> replies = new ArrayList<>();
    final List<OpenResult> results = new ArrayList<>();
    int reads, publications;
    String raw;
    Runnable timer, lastTimer;
    boolean queueOk = true, timerOk = true;
    void loaded(long request, long entry, int flags) {
      owner.begin(request);
      commands.cancelIfStale();
      owner.acknowledge(request, 0, entry);
      owner.event(event(MpvEvent.MPV_EVENT_START_FILE, entry));
      owner.event(event(MpvEvent.MPV_EVENT_FILE_LOADED, entry));
      property(entry, flags);
    }
    void property(long entry, int flags) {
      raw = entry + ":" + flags;
      state.onProperty(raw, () -> raw);
      commands.onStateChanged();
    }
    boolean open(String action) {
      return commands.open(action, results::add, this, this, () -> publications++);
    }
    void reply(int index, boolean success) { replies.get(index).accept(success); }
    @Override public boolean submit(String[] command, Consumer<Boolean> reply) {
      if (!queueOk) return false;
      sent.add(command.clone()); replies.add(reply); return true;
    }
    @Override public boolean post(Runnable task, long delayMs) {
      check(delayMs == 10000, "bounded open timeout");
      if (!timerOk) return false;
      timer = lastTimer = task; return true;
    }
    @Override public void remove(Runnable task) { if (timer == task) timer = null; }
  }
  public static void main(String[] args) {
    Fixture f = new Fixture();
    check(!f.open("menu"), "not loaded");
    f.loaded(1, 11, 0);
    check(!f.open("menu"), "not available");
    f.property(11, 1);
    check(!f.open("up"), "not open action");
    check(f.open("menu"), "queued open");
    check(Arrays.equals(f.sent.get(0), new String[]{"discnav-for-entry","menu","-1.0","-1.0","11"}), "native owner arg");
    check(f.commands.get().phase == DiscMenuState.PHASE_OPENING && f.results.isEmpty(), "queue is not opened");
    check(!f.commands.sendAction("up", f), "input held during open");
    f.reply(0, true);
    check(f.results.isEmpty() && f.commands.get().phase == DiscMenuState.PHASE_OPENING, "ack without active is not opened");
    f.property(11, 7);
    check(f.results.equals(Arrays.asList(OpenResult.OPENED)), "active after ack opens");
    check(f.timer == null && f.publications == 1, "timer cleared and state published");
    f.reply(0, true);
    f.lastTimer.run();
    check(f.results.size() == 1, "duplicate completion ignored");
    check(f.state.isNavigationPlayback(), "nav active bit");
    check(f.commands.sendAction("left", f), "active directional input");
    check(Arrays.equals(f.sent.get(1), new String[]{"discnav-for-entry","left","-1.0","-1.0","11"}), "owned direction");
    check(!f.commands.sendAction("menu", f) && !f.commands.sendAction("stop", f), "action allowlist");
    check(f.commands.sendPointer(true, .25, .75, f), "owned pointer");
    check(Arrays.equals(f.sent.get(2), new String[]{"discnav-for-entry","mouse-click","0.25","0.75","11"}), "pointer coordinates");
    check(!f.commands.sendPointer(false, Double.NaN, 0, f) && !f.commands.sendPointer(false, 1.1, 0, f), "pointer bounds");
    f.property(11, 1);
    check(f.open("title-menu"), "second open");
    f.property(11, 7);
    check(f.results.size() == 1, "active before ack is not opened");
    f.reply(3, true);
    check(f.results.size() == 2 && f.results.get(1) == OpenResult.OPENED, "active plus ack");
    check(f.open("popup"), "open while active");
    f.reply(4, false);
    check(f.results.get(2) == OpenResult.UNAVAILABLE, "native failure even if active");
    f.property(11, 1);
    check(f.open("menu"), "timeout open");
    f.reply(5, true);
    f.timer.run();
    check(f.results.get(3) == OpenResult.TIMED_OUT, "accepted but no active times out");
    check(f.open("menu"), "no reply open");
    f.timer.run();
    check(f.results.get(4) == OpenResult.TIMED_OUT, "no native ack times out");
    f.reply(6, true);
    check(f.results.size() == 5, "late timeout reply suppressed");
    f.queueOk = false;
    check(!f.open("menu") && f.timer == null && f.results.size() == 5, "queue rejection returns false");
    f.queueOk = true; f.timerOk = false;
    int n = f.sent.size();
    check(!f.open("menu") && f.sent.size() == n, "timer rejection no command");
    f.timerOk = true;
    check(f.open("menu"), "old owner queued");
    Runnable oldTimer = f.timer;
    f.loaded(2, 22, 1);
    check(f.timer == null && !f.state.isNavigationPlayback(), "load replacement retires old open");
    check(f.open("menu"), "new owner queued");
    int readCount = f.reads;
    f.reply(7, true); oldTimer.run();
    check(f.reads == readCount && f.results.size() == 5, "old entry reply and timeout no read or delivery");
    f.raw = "22:7";
    f.reply(8, true);
    check(f.results.size() == 6 && f.results.get(5) == OpenResult.OPENED, "new owner real read succeeds");
    f.property(22, 1);
    check(f.open("menu"), "same entry older ticket");
    oldTimer = f.timer;
    check(f.open("popup"), "same entry latest ticket");
    readCount = f.reads;
    f.reply(9, true); oldTimer.run();
    check(f.reads == readCount && f.results.size() == 6, "same entry stale ticket rejected");
    f.reply(10, true);
    f.property(22, 7);
    check(f.results.size() == 7, "same entry latest ticket delivered");
    f.property(22, 1);
    check(f.open("menu"), "redirect pending");
    oldTimer = f.timer;
    f.owner.event(new MpvFileEventOwner.Event(MpvEvent.MPV_EVENT_END_FILE, 22,
        MpvEndFileReason.MPV_END_FILE_REASON_REDIRECT, 0, null, 33, 1, () -> {}));
    f.commands.cancelIfStale();
    f.owner.event(event(MpvEvent.MPV_EVENT_START_FILE, 33));
    f.owner.event(event(MpvEvent.MPV_EVENT_FILE_LOADED, 33));
    f.property(33, 1);
    readCount = f.reads;
    f.reply(11, true); oldTimer.run();
    check(f.reads == readCount && f.results.size() == 7, "redirect old entry no read");
    check(f.open("menu"), "redirect successor");
    f.raw = "33:7"; f.reply(12, true);
    check(f.results.size() == 8, "redirect successor delivered");
    f.property(33, 1);
    check(f.commands.open("menu", f.results::add, f, f, () -> f.loaded(3, 44, 1)), "reentrant publication open");
    f.raw = "33:7"; f.reply(13, true);
    check(f.results.size() == 8, "publication changed owner suppresses receipt");
    check(f.commands.get().phase == DiscMenuState.PHASE_IDLE, "new owner's idle state retained");
    check(f.open("menu"), "cancel pending");
    oldTimer = f.timer;
    f.commands.cancel(); f.owner.invalidate();
    f.reply(14, true); oldTimer.run();
    check(f.results.size() == 8 && f.commands.get().equals(DiscMenuState.EMPTY), "stop clears pending");
    System.out.println("PASS_DISC_MENU_COMMAND_OWNER " + checks + " NOT_ANDROID_OR_NATIVE_RUNTIME");
  }
}
