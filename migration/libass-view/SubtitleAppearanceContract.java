/* SPDX-License-Identifier: GPL-3.0-only */
package androidx.media3.ui.libass;

import androidx.media3.common.text.SubtitleFontFile;
import java.io.File;

/** Exact production settings publication and original eligibility; no Android/Typeface/JNI claim. */
public final class SubtitleAppearanceContract {
  private static int checks;
  private static void check(boolean ok) {
    if (!ok) throw new AssertionError("appearance check " + checks);
    checks++;
  }
  private static SubtitleAppearance<Object> state(Object style, boolean forced, boolean requested,
      String family, SubtitleFontFile face, long revision, boolean resolved) {
    return new SubtitleAppearance<>(style, forced, requested, family, face, revision, resolved);
  }
  public static void main(String[] args) {
    Object ordinary = new Object(), forcedStyle = new Object();
    File file = new File("owned/selected.ttc");
    SubtitleFontFile a = new SubtitleFontFile(file, 0), b = new SubtitleFontFile(file, 1);
    SubtitleFontFile other = new SubtitleFontFile(new File("owned/other.ttc"), 1);
    String family = "Same family";
    SubtitleAppearance<Object> original = state(ordinary, false, false, null, null, 0, false);
    check(original.fontState == SubtitleAppearance.NO_FONT);
    check(original.ordinaryStyle == ordinary);
    check(original.nativeAllowed(true, true));
    check(!original.nativeAllowed(false, true));
    check(!original.nativeAllowed(true, false));
    SubtitleAppearance<Object> missing = state(ordinary, false, true, null, null, 0, false);
    check(missing.fontState == SubtitleAppearance.UNRESOLVED_FONT);
    check(!missing.nativeAllowed(true, true));
    check(!missing.sameFontRequest(original));
    check(!missing.isCurrent(original));
    check(missing.isCurrent(missing));
    SubtitleAppearance<Object> first = state(ordinary, false, true, family, a, 10, true);
    SubtitleAppearance<Object> second = state(ordinary, false, true, family, b, 10, true);
    check(first.fontState == SubtitleAppearance.RESOLVED_FONT);
    check(second.fontState == SubtitleAppearance.RESOLVED_FONT);
    check(first.face.faceIndex == 0 && second.face.faceIndex == 1);
    check(first.face.file.equals(second.face.file));
    check(first.family.equals(second.family));
    check(!second.sameFontRequest(first));
    check(!second.isCurrent(first));
    check(!first.nativeAllowed(true, true) && !second.nativeAllowed(true, true));
    SubtitleAppearance<Object> repeated = state(ordinary, false, true, family, new SubtitleFontFile(file, 1), 10, true);
    check(repeated.sameFontRequest(second));
    check(!repeated.isCurrent(second));
    check(!repeated.sameFontRequest(state(ordinary, false, true, family, other, 10, true)));
    check(!repeated.sameFontRequest(state(ordinary, false, true, family, b, 11, true)));
    check(repeated.revision == 10);
    SubtitleAppearance<Object> failed = state(ordinary, false, true, family, b, 11, false);
    check(failed.fontState == SubtitleAppearance.UNRESOLVED_FONT);
    check(failed.face == b && failed.revision == 11);
    check(!failed.nativeAllowed(true, true));
    check(!failed.sameFontRequest(repeated));
    check(!failed.isCurrent(repeated));
    check(state(ordinary, false, false, family, null, 0, true).fontState == SubtitleAppearance.UNRESOLVED_FONT);
    check(state(ordinary, false, false, null, b, 10, true).fontState == SubtitleAppearance.UNRESOLVED_FONT);
    check(state(ordinary, false, true, "  ", b, 10, true).fontState == SubtitleAppearance.UNRESOLVED_FONT);
    SubtitleAppearance<Object> forced = state(forcedStyle, true, false, null, null, 0, false);
    check(forced.ordinaryStyle == forcedStyle && forced.forcedStyle);
    check(!forced.nativeAllowed(true, true));
    SubtitleAppearance<Object> forcedMissing = state(forcedStyle, true, true, null, null, 0, false);
    check(forcedMissing.fontState == SubtitleAppearance.UNRESOLVED_FONT && !forcedMissing.nativeAllowed(true, true));
    SubtitleAppearance<Object> reset = state(ordinary, false, false, null, null, 0, false);
    check(reset.nativeAllowed(true, true));
    check(reset.ordinaryStyle == ordinary && !reset.forcedStyle);
    check(!reset.isCurrent(forcedMissing) && !reset.isCurrent(original));
    check(reset.sameFontRequest(original));
    check(SubtitleAppearance.original().nativeAllowed(true, true));
    SubtitleViewEpoch epoch = new SubtitleViewEpoch();
    Object view = new Object();
    epoch.bind(view); epoch.attach(view, true);
    long ticket = epoch.ticket();
    check(epoch.accepts(view, ticket) && reset.isCurrent(reset));
    epoch.reset(view);
    check(!epoch.accepts(view, ticket));
    check(!missing.isCurrent(reset));
    epoch.close();
    check(!epoch.accepts(view, epoch.ticket()));
    System.out.println("PASS_LIBASS_APPEARANCE_CONTRACT " + checks);
  }
}
