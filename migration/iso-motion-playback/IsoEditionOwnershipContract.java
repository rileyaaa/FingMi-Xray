package androidx.media3.exoplayer.source.iso;
import androidx.media3.common.Timeline;
import androidx.media3.common.C;
final class IsoEditionOwnershipContract {
  static int n;
  static void check(boolean v, String why) { if (!v) throw new AssertionError(why); n++; }
  static final class ChildTimeline extends Timeline {
    @Override public int getIndexOfPeriod(Object uid) { return "same-uid".equals(uid) ? 0 : C.INDEX_UNSET; }
    @Override public Object getUidOfPeriod(int index) { if (index != 0) throw new IllegalArgumentException(); return "same-uid"; }
    @Override public Period getPeriod(int index, Period p, boolean setIds) { p.uid = setIds ? getUidOfPeriod(index) : null; p.durationUs=100; return p; }
  }
  public static void main(String[] args) {
    IsoEditionOwnership<String, Object> owners = new IsoEditionOwnership<>();
    IsoEditionOwnership.Child<String> a = owners.add(0, "a"), b = owners.add(1, "b");
    Timeline ta = new IsoEditionTimeline(a, new ChildTimeline());
    Timeline tb = new IsoEditionTimeline(b, new ChildTimeline());
    Object ua = ta.getUidOfPeriod(0), ub = tb.getUidOfPeriod(0);
    check(!ua.equals(ub), "different editions equal raw UID");
    check(ua.equals(ta.getUidOfPeriod(0)), "stable uid");
    check(ua.hashCode()==ta.getUidOfPeriod(0).hashCode(), "stable hash");
    check(ta.getIndexOfPeriod(ua)==0 && tb.getIndexOfPeriod(ub)==0, "own timeline lookup");
    check(ta.getIndexOfPeriod(ub)==C.INDEX_UNSET && tb.getIndexOfPeriod(ua)==C.INDEX_UNSET, "foreign timeline rejected");
    check(ta.getIndexOfPeriod("same-uid")==C.INDEX_UNSET, "raw uid rejected");
    Timeline.Period p=ta.getPeriod(0,new Timeline.Period(),true);
    check(ua.equals(p.uid)&&p.durationUs==100,"period ID matches timeline without duration change");
    check(ta.getPeriod(0,new Timeline.Period(),false).uid==null,"setIds false");
    check(owners.resolve(ua)==a && owners.resolve(ub)==b,"late period create uses advertised owner");
    check(owners.resolve("same-uid")==null,"unowned raw UID rejected");
    Object pa=new String("period"),pb=new String("period");
    owners.remember(pa,a);owners.remember(pb,b);
    check(owners.forget(pb)==b && owners.forget(pa)==a,"identity-based release in reverse order");
    check(owners.forget(pa)==null,"no selected edition fallback on duplicate release");
    check(owners.child(0)==a && owners.owns(b),"retained edition still available");
    owners.clear();
    IsoEditionOwnership.Child<String> a2=owners.add(0,"a2");
    check(!owners.owns(a)&&owners.owns(a2),"old child callback rejected after reprepare");
    check(owners.resolve(ua)==null,"old preparation UID rejected");
    check(!ua.equals(a2.wrap("same-uid")),"new same-edition UID distinct");
    check(owners.resolve(a2.wrap("same-uid"))==a2,"new owner accepted");
    check(a2.unwrap(ua)==null&&"same-uid".equals(a2.unwrap(a2.wrap("same-uid"))),"unwrap same owner only");
    try { owners.remember(pa,a); throw new AssertionError("remember old owner"); } catch(IllegalStateException expected){n++;}
    try { owners.add(0,"duplicate"); throw new AssertionError("duplicate child"); } catch(IllegalStateException expected){n++;}
    owners.remember(pa,a2);
    try { owners.remember(pa,a2); throw new AssertionError("duplicate period"); } catch(IllegalStateException expected){n++;}
    System.out.println("PASS_ISO_EDITION_OWNER "+n+" NOT_ANDROID_OR_DISC_VM");
  }
}
