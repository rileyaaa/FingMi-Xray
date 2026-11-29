// SPDX-License-Identifier: GPL-3.0-only
import androidx.media3.mpvplayer.nativebridge.MpvFileEventOwner;
import androidx.media3.mpvplayer.nativebridge.MpvFileEventOwner.Event;
import is.xyz.mpv.MPVLib;
import java.util.ArrayList;
import java.util.List;

public final class IdentityContract {
  static final int START = MPVLib.MpvEvent.MPV_EVENT_START_FILE;
  static final int LOADED = MPVLib.MpvEvent.MPV_EVENT_FILE_LOADED;
  static final int END = MPVLib.MpvEvent.MPV_EVENT_END_FILE;
  static final int OVERFLOW = MPVLib.MpvEvent.MPV_EVENT_QUEUE_OVERFLOW;
  static final long A = (1L << 40) + 101;
  static final long B = A + 1;
  static int checks;
  static native void emit(int kind, long entry, int reason, int error, String detail);
  static void send(int kind, long entry) { emit(kind, entry, 0, 0, null); }
  static void check(boolean value, String name) {
    if (!value) throw new AssertionError(name);
    checks++;
  }
  static class Legacy implements MPVLib.EventObserver {
    final List<Integer> events = new ArrayList<>();
    int reason, error;
    String detail;
    public void eventProperty(String p) {}
    public void eventProperty(String p, long v) {}
    public void eventProperty(String p, boolean v) {}
    public void eventProperty(String p, double v) {}
    public void eventProperty(String p, String v) {}
    public void event(int id) { events.add(id); }
    public void eventEndFile(int r, int e, String d) {
      events.add(END); reason = r; error = e; detail = d;
    }
  }
  static final class Typed extends Legacy {
    final MpvFileEventOwner owner = new MpvFileEventOwner();
    final List<Event> raw = new ArrayList<>();
    final List<Event> accepted = new ArrayList<>();
    public void eventFileLifecycle(int k, long id, int r, int e, String d) {
      Event event = new Event(k, id, r, e, d);
      raw.add(event);
      accepted.addAll(owner.event(event));
    }
    public void eventCommandReply(long request, int error, long result) {
      accepted.addAll(owner.acknowledge(request, error, result));
    }
    public void event(int id) {
      if (id == OVERFLOW || id == 1) owner.invalidate();
      super.event(id);
    }
    void reset() { raw.clear(); accepted.clear(); events.clear(); owner.invalidate(); }
  }
  static void expect(List<Event> events, int index, int kind, long id, String name) {
    check(events.size() > index && events.get(index).kind == kind
        && events.get(index).entryId == id, name);
  }
  public static void main(String[] args) {
    System.load(args[0]);
    Legacy legacy = new Legacy();
    Typed typed = new Typed();
    MPVLib.addObserver(legacy);
    MPVLib.addObserver(typed);
    typed.owner.begin(1); // A and B may have exactly the same URI; only IDs enter the gate.
    typed.owner.begin(2);
    send(START, A); send(LOADED, 999); send(END, A);
    MPVLib.eventCommandReply(1, 0, A);
    check(typed.accepted.isEmpty(), "old ACK/old events not accepted");
    send(START, B); send(LOADED, 999);
    check(typed.accepted.isEmpty(), "no acceptance before matching reply");
    MPVLib.eventCommandReply(2, 0, B);
    check(typed.accepted.size() == 2, "only B early lifecycle");
    expect(typed.accepted, 0, START, B, "B START identity");
    expect(typed.accepted, 1, LOADED, B, "B LOADED identity");
    emit(END, B, 4, -13, "fixture failure");
    expect(typed.accepted, 2, END, B, "B END identity");
    check(typed.accepted.get(2).reason == 4 && typed.accepted.get(2).error == -13
        && "fixture failure".equals(typed.accepted.get(2).errorString), "typed error unchanged");
    check(legacy.events.equals(java.util.Arrays.asList(START, LOADED, END, START, LOADED, END)),
        "legacy exactly once in original order");
    check(legacy.reason == 4 && legacy.error == -13 && "fixture failure".equals(legacy.detail),
        "legacy error unchanged");
    check(typed.events.isEmpty(), "typed observer no duplicate legacy dispatch");
    expect(typed.raw, 0, START, A, "64-bit old START preserved");
    expect(typed.raw, 1, LOADED, A, "LOADED ignores unrelated argument");
    expect(typed.raw, 2, END, A, "explicit old END");
    typed.reset();
    typed.owner.begin(3); MPVLib.eventCommandReply(3, 0, B);
    send(LOADED, B); send(START, 0); send(LOADED, B); send(END, 0);
    check(typed.accepted.isEmpty(), "unowned/missing start not accepted");
    expect(typed.raw, 0, LOADED, 0, "no active entry");
    expect(typed.raw, 2, LOADED, 0, "null START does not invent ID");
    expect(typed.raw, 3, END, 0, "null END does not invent ID");
    send(START, B); send(LOADED, 0); send(LOADED, 0); send(END, A);
    expect(typed.raw, 6, LOADED, 0, "duplicate LOADED unknown");
    expect(typed.raw, 7, END, A, "END uses payload not active B");
    check(typed.accepted.size() == 2, "wrong END and duplicate dropped");
    send(LOADED, B);
    expect(typed.raw, 8, LOADED, 0, "END clears native association");
    typed.reset();
    typed.owner.begin(4); MPVLib.eventCommandReply(4, 0, B); send(START, B);
    send(OVERFLOW, 0); send(LOADED, B); send(END, B);
    expect(typed.raw, 1, LOADED, 0, "overflow resets native identity");
    check(typed.accepted.size() == 1, "overflow retires application owner");
    typed.owner.begin(5); MPVLib.eventCommandReply(5, -12, B); send(START, B);
    check(typed.accepted.size() == 1, "failed reply never binds");
    typed.owner.begin(6); MPVLib.eventCommandReply(6, 0, 0); send(START, B);
    check(typed.accepted.size() == 1, "missing command result never binds");
    typed.owner.begin(7); send(START, B); send(LOADED, B); send(END, B);
    MPVLib.eventCommandReply(7, 0, B);
    check(typed.accepted.size() == 4, "complete early lifecycle replayed");
    typed.owner.begin(8);
    for (int i = 0; i < 65; ++i) send(START, A + i);
    MPVLib.eventCommandReply(8, 0, B);
    check(typed.accepted.size() == 4, "bounded early queue fails closed");
    typed.owner.begin(9); MPVLib.eventCommandReply(9, 0, B); send(START, B);
    send(1, 0); send(LOADED, B);
    expect(typed.raw, typed.raw.size()-1, LOADED, 0, "shutdown clears native identity");
    check(typed.accepted.size() == 5, "shutdown retires owner");
    MPVLib.removeObserver(legacy); MPVLib.removeObserver(typed);
    int before = typed.raw.size(); send(START, A);
    check(typed.raw.size() == before, "observer removal honored");
    System.out.println("PASS_MPV_FILE_IDENTITY_SYNTHETIC_JNI checks=" + checks);
  }
}
