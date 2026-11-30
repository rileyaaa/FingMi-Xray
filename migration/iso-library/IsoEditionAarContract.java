// SPDX-License-Identifier: GPL-3.0-only
package androidx.media3.exoplayer.source.iso;

/** Run against the real AAR's pure Java owner class, not a replacement Timeline. */
final class IsoEditionAarContract {
  private static int count;
  private static void check(boolean value, String message) {
    if (!value) throw new AssertionError(message);
    count++;
  }
  public static void main(String[] args) {
    IsoEditionOwnership<Object, Object> owner = new IsoEditionOwnership<>();
    Object first = new Object(), second = new Object();
    IsoEditionOwnership.Child<Object> a = owner.add(0, first);
    IsoEditionOwnership.Child<Object> b = owner.add(1, second);
    Object ua = a.wrap("period"), ub = b.wrap("period");
    check(a.source == first && b.source == second, "real source identity");
    check(!ua.equals(ub), "edition collision");
    check(ua.equals(a.wrap("period")) && ua.hashCode() == a.wrap("period").hashCode(), "stable uid");
    check(owner.resolve(ua) == a && owner.resolve(ub) == b, "original edition route");
    check(a.unwrap(ub) == null && b.unwrap(ua) == null, "foreign timeline");
    check("period".equals(a.unwrap(ua)), "child uid unwrapped");
    check(owner.resolve("period") == null, "unowned uid");
    Object p = new String("equal"), q = new String("equal");
    owner.remember(p, a);
    owner.remember(q, b);
    check(owner.forget(q) == b && owner.forget(p) == a, "period identity release");
    check(owner.forget(p) == null, "no release fallback");
    owner.remember(p, a);
    try { owner.remember(p, b); throw new AssertionError("duplicate period"); }
    catch (IllegalStateException expected) { count++; }
    owner.clear();
    IsoEditionOwnership.Child<Object> c = owner.add(0, new Object());
    check(!owner.owns(a) && owner.owns(c), "late source publication");
    check(owner.resolve(ua) == null && owner.resolve(ub) == null, "late preparation uid");
    check(c.unwrap(ua) == null && !ua.equals(c.wrap("period")), "same edition new preparation");
    check(owner.forget(p) == null, "old period retired");
    try { owner.remember(p, a); throw new AssertionError("retired owner"); }
    catch (IllegalStateException expected) { count++; }
    try { owner.add(0, first); throw new AssertionError("duplicate edition"); }
    catch (IllegalStateException expected) { count++; }
    check(owner.resolve(c.wrap("period")) == c, "new source remains valid");
    System.out.println("PASS_ISO_EDITION_OWNER_AAR_JVM " + count);
  }
}
