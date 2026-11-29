/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.ui.libass;

public final class SubtitleViewEpochContract {
  private static int checks;
  private static void check(boolean ok) {
    if (!ok) throw new AssertionError("view epoch check " + checks);
    checks++;
  }
  public static void main(String[] args) {
    SubtitleViewEpoch state = new SubtitleViewEpoch();
    Object a = new String("same-uri"), b = new String("same-uri");
    state.bind(a);
    check(state.owns(a)); check(!state.owns(b)); check(!state.active(a));
    long t = state.ticket();
    state.attach(a, true);
    check(state.active(a)); check(!state.accepts(a, t));
    t = state.ticket(); check(state.accepts(a, t)); check(!state.accepts(b, t));
    state.reset(a); check(!state.accepts(a, t));
    t = state.ticket(); check(state.accepts(a, t));
    state.reset(b); check(state.accepts(a, t));
    state.attach(a, false); check(!state.accepts(a, t)); check(state.owns(a));
    state.attach(a, true); check(!state.accepts(a, t));
    t = state.ticket(); state.attach(b, false); check(state.accepts(a, t));
    state.unbind(b); check(state.accepts(a, t));
    state.unbind(a); check(!state.accepts(a, t)); check(!state.owns(a));
    state.bind(b); state.attach(b, true);
    check(!state.accepts(b, t)); check(!state.owns(a));
    t = state.ticket(); state.unbind(a); check(state.accepts(b, t));
    state.reset(b); check(!state.accepts(b, t));
    t = state.ticket(); state.close(); check(!state.accepts(b, t)); check(!state.owns(b));
    try { state.bind(a); throw new AssertionError("reopened closed binding"); }
    catch (IllegalStateException expected) { check(true); }
    for (int i = 0; i < 16; i++) {
      boolean available = (i & 1) != 0, canvas = (i & 2) != 0;
      boolean style = (i & 4) != 0, font = (i & 8) != 0;
      check(SubtitleViewEpoch.nativeAllowed(available, canvas, style, font) == (i == 3));
    }
    System.out.println("PASS_LIBASS_VIEW_EPOCH_CONTRACT " + checks);
  }
}
