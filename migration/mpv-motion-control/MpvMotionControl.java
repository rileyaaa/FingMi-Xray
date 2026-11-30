// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.mpvplayer.nativebridge;

import java.util.Objects;
import java.util.function.LongSupplier;
import java.util.function.Supplier;

/** Actual renderer publication and command receipt, on the application looper. */
public final class MpvMotionControl {
  private final MpvFileEventOwner owner;
  MpvMotionControl(MpvFileEventOwner owner) { this.owner = owner; }

  static final class Ticket {
    final long load, entry, surface, token;
    final int fps;
    boolean accepted;
    Ticket(long load, long entry, long surface, long token, int fps) {
      this.load = load; this.entry = entry; this.surface = surface;
      this.token = token; this.fps = fps;
    }
  }

  Ticket begin(long surface, long token, int fps) {
    long entry = owner.loadedEntryId(), load = owner.currentRequest();
    return load > 0 && entry > 0 && surface > 0 && token > 0 && isTarget(fps)
        ? new Ticket(load, entry, surface, token, fps) : null;
  }

  boolean owns(Ticket ticket, long surface) {
    return ticket != null && surface > 0 && surface == ticket.surface
        && owner.isCurrentRequest(ticket.load) && owner.isLoadedEntry(ticket.entry);
  }

  boolean acknowledge(Ticket ticket, long surface, boolean success) {
    if (!owns(ticket, surface) || !success) return false;
    ticket.accepted = true;
    return true;
  }

  State read(LongSupplier surface, Supplier<String> reader) {
    long attachment = surface.getAsLong(), load = owner.currentRequest(), entry = owner.loadedEntryId();
    if (attachment <= 0 || load <= 0 || entry <= 0) return null;
    State state = State.parse(reader.get());
    return state != null && state.entry == entry && owner.isCurrentRequest(load)
        && owner.isLoadedEntry(entry) && attachment == surface.getAsLong() ? state : null;
  }

  boolean confirmed(Ticket ticket, long surface, State state) {
    return owns(ticket, surface) && ticket.accepted && state != null && state.entry == ticket.entry
        && state.receipt == ticket.token && state.fps == ticket.fps && state.configured();
  }

  public static boolean isTarget(int fps) { return fps == 0 || fps == 60 || fps == 120; }

  public static final class State {
    public final long entry, receipt;
    public final int fps, capMilli;
    public final boolean supported;
    public final String phase;
    State(long entry, int fps, boolean supported, String phase, long receipt, int capMilli) {
      this.entry = entry; this.fps = fps; this.supported = supported;
      this.phase = phase; this.receipt = receipt; this.capMilli = capMilli;
    }
    static State parse(String raw) {
      if (raw == null || raw.length() > 128) return null;
      String[] p = raw.split(":", -1);
      if (p.length != 6 || !(p[2].equals("0") || p[2].equals("1"))) return null;
      try {
        long entry = Long.parseLong(p[0]), receipt = Long.parseLong(p[4]);
        int fps = Integer.parseInt(p[1]), cap = Integer.parseInt(p[5]);
        String phase = p[3];
        if (entry <= 0 || receipt < 0 || fps < 0 || fps > 240 || cap < 0 || cap > fps * 1000
            || !(phase.equals("disabled") || phase.equals("ready") || phase.equals("source")
                || phase.equals("idle") || phase.equals("active") || phase.equals("paused")
                || phase.equals("unsupported") || phase.equals("error"))) return null;
        return new State(entry, fps, p[2].equals("1"), phase, receipt, cap);
      } catch (NumberFormatException e) { return null; }
    }
    boolean configured() {
      if (fps == 0) return phase.equals("disabled");
      return supported && !(phase.equals("disabled") || phase.equals("unsupported") || phase.equals("error"));
    }
    public float effectiveCap() { return capMilli / 1000f; }
    @Override public boolean equals(Object other) {
      if (!(other instanceof State)) return false;
      State s = (State) other;
      return entry == s.entry && receipt == s.receipt && fps == s.fps && capMilli == s.capMilli
          && supported == s.supported && phase.equals(s.phase);
    }
    @Override public int hashCode() { return Objects.hash(entry, receipt, fps, capMilli, supported, phase); }
  }

  /** Actual option values, distinct from a renderer publication. */
  public static final class Settings {
    public final int fps;
    public final String sync, display;
    Settings(int fps, String sync, String display) {
      this.fps = fps; this.sync = sync; this.display = display;
    }
    static Settings parse(String fps, String sync, String display) {
      if (fps == null || sync == null || sync.isEmpty() || display == null) return null;
      try {
        int rate = Integer.parseInt(fps);
        double refresh = Double.parseDouble(display);
        return rate >= 0 && rate <= 240 && Double.isFinite(refresh) && refresh >= 0
            ? new Settings(rate, sync, display) : null;
      } catch (NumberFormatException e) { return null; }
    }
    public Settings target(int fps) {
      if (!isTarget(fps)) throw new IllegalArgumentException("Motion FPS");
      return fps == 0 ? new Settings(0, sync, display) : new Settings(fps, "display-resample", "0");
    }
    public static boolean ownsOption(String name) {
      return "motion-interpolation".equals(name) || "video-sync".equals(name) || "display-fps-override".equals(name);
    }
  }
}
