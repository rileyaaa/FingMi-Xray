// SPDX-License-Identifier: GPL-3.0-only
package com.fongmi.android.tv.ui.dialog;

/** One pending settings receipt belongs to a particular bound playback item and panel lifetime. */
final class MotionUpdateOwner {
  static final class Ticket {
    private final Object player, item;
    private Ticket(Object player, Object item) { this.player = player; this.item = item; }
  }
  private Ticket pending;
  private boolean released;

  Ticket begin(Object player, Object item) {
    if (released || pending != null || player == null || item == null) return null;
    return pending = new Ticket(player, item);
  }
  boolean finish(Ticket ticket, Object player, Object item) {
    if (released || ticket == null || pending != ticket) return false;
    pending = null;
    return ticket.player == player && ticket.item == item;
  }
  boolean pending() { return pending != null; }
  void invalidate() { pending = null; }
  void release() { released = true; invalidate(); }
}
