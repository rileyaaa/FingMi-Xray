// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.mpvplayer.nativebridge;

import is.xyz.mpv.MPVLib;

/** Focused queued-event regression; the native fixture is synthetic, not libmpv. */
public final class OrderContract {
  private static final int SEEK = MPVLib.MpvEvent.MPV_EVENT_SEEK;
  private static final int RESTART = MPVLib.MpvEvent.MPV_EVENT_PLAYBACK_RESTART;

  public static void main(String[] args) {
    System.load(args[0]);
    OwnerContract t = new OwnerContract();
    long a = t.load();
    t.send(OwnerContract.START, OwnerContract.A);
    t.send(OwnerContract.LOADED, 0);
    // The old seek/restart are already queued, but the application has replaced A.
    MPVLib.event(SEEK);
    MPVLib.event(RESTART);
    long b = t.load();
    t.ack(a, 0, OwnerContract.A);
    t.drain();
    t.expect();
    // Early native events for B replay after B's exact ACK, in their original order.
    t.send(OwnerContract.START, OwnerContract.B);
    MPVLib.event(SEEK);
    MPVLib.event(RESTART); // no loaded event yet
    t.send(OwnerContract.LOADED, 0);
    MPVLib.event(RESTART);
    t.drain();
    t.expect();
    int snapshot = t.snapshot;
    t.ack(b, 0, OwnerContract.B);
    t.drain();
    t.expect("START", "SEEK", "LOADED:" + snapshot, "RESTART");
    MPVLib.event(SEEK);
    MPVLib.event(RESTART);
    t.drain();
    t.expect("SEEK", "RESTART");

    // Fixed client.h permits an early playlist property. It has no authority
    // to refresh host state or establish a child, even before a valid REDIRECT.
    int invalidations = t.invalidations;
    MPVLib.eventProperty("playlist");
    MPVLib.eventProperty("playlist", 123L);
    t.drain();
    OwnerContract.check(t.invalidations == invalidations, "unknown playlist changed host state");
    t.expect();
    t.redirect(OwnerContract.B, OwnerContract.C, 2);
    MPVLib.event(SEEK);
    MPVLib.event(RESTART);
    t.send(OwnerContract.START, OwnerContract.D);
    t.send(OwnerContract.LOADED, 0);
    MPVLib.event(RESTART);
    snapshot = t.snapshot;
    t.drain();
    t.expect("START", "LOADED:" + snapshot, "RESTART");

    // A replacement is registered before delivery of the old parent's REDIRECT.
    long replaced = t.load();
    t.ack(replaced, 0, OwnerContract.D + 2);
    t.send(OwnerContract.START, OwnerContract.D + 2);
    t.drain();
    t.expect("START");
    invalidations = t.invalidations;
    MPVLib.eventProperty("playlist");
    t.redirect(OwnerContract.D + 2, OwnerContract.D + 3, 1);
    long replacement = t.load();
    t.ack(replacement, 0, OwnerContract.D + 4);
    t.send(OwnerContract.START, OwnerContract.D + 3);
    t.send(OwnerContract.LOADED, 0);
    MPVLib.event(RESTART);
    t.send(OwnerContract.END, OwnerContract.D + 3);
    t.drain();
    t.expect();
    OwnerContract.check(t.invalidations == invalidations, "old redirect property refreshed replacement");
    t.send(OwnerContract.START, OwnerContract.D + 4);
    t.send(OwnerContract.LOADED, 0);
    MPVLib.event(RESTART);
    snapshot = t.snapshot;
    t.drain();
    t.expect("START", "LOADED:" + snapshot, "RESTART");

    // Stop before queued seek/restart delivery; then old redirect cannot reattach.
    MPVLib.event(SEEK);
    MPVLib.event(RESTART);
    t.dispatcher.stop();
    t.redirect(OwnerContract.D + 4, OwnerContract.D + 5, 1);
    t.send(OwnerContract.START, OwnerContract.D + 5);
    t.send(OwnerContract.LOADED, 0);
    MPVLib.event(RESTART);
    t.drain();
    t.expect();
    t.close();
    System.out.println("PASS_MPV_ORDERED_EVENT_CONTRACT checks=" + OwnerContract.checks);
  }
}
