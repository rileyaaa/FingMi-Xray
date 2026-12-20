package org.fingmi593.wholeproof;

/** One real timed D-pad hold. An unproven release is always canceled. */
final class A04HeldGesture {
    enum Stage { NORMAL, PARTIAL_EDIT, EDITING, UNWITNESSED }
    record View<T>(T owner, Stage stage) { }
    interface Device<T> {
        long now();
        long longPressTimeout();
        View<T> read();
        boolean down(long stamp);
        boolean up(long stamp, boolean canceled);
        void pause(long millis) throws InterruptedException;
    }
    static <T> String run(Device<T> dev) {
        var own=dev.read();
        long delay=dev.longPressTimeout();
        if(own==null||own.owner()==null||own.stage()!=Stage.NORMAL||delay<300||delay>1200)return "PRECHECK_UNWITNESSED";
        final long beforeRecheck=dev.now();
        if(!own.equals(dev.read()))return "PRECHECK_NOT_STABLE";
        if(dev.now()>beforeRecheck+180)return "PRECHECK_LATE";
        final long start=dev.now(), end=start+delay+900;
        boolean editing=false, changing=false, sent=false, release=false, attempted=false, ownerChanged=false;
        try {
            attempted=true;
            sent=dev.down(start);
            if(sent)for(int i=0;i<12&&dev.now()<end;i++){
                dev.pause(Math.min(125,Math.max(1,end-dev.now())));
                if(dev.now()>=end)break;
                var later=dev.read();
                if(later==null||!own.owner().equals(later.owner())||later.stage()==Stage.UNWITNESSED) {
                    ownerChanged=true;
                    break;
                }
                if(later.stage()==Stage.PARTIAL_EDIT) {
                    // RecyclerView may bind the two exact history cards in
                    // separate updates. Only the original held key remains
                    // pressed: do not treat this view as edit confirmation.
                    if(dev.now()-start<delay)break;
                    changing=true;
                    continue;
                }
                if(changing&&later.stage()!=Stage.EDITING)break;
                if(later.stage()==Stage.EDITING) {
                    editing=dev.now()-start>=delay&&dev.now()<end;
                    break;
                }
            }
        } catch(InterruptedException stop) {
            Thread.currentThread().interrupt();
        } catch(RuntimeException refused) {
            editing=false;
        } finally {
            if(attempted)try { release=dev.up(start,!editing); }
            catch(RuntimeException ignored) { release=false; }
        }
        if(!release)return "RELEASE_UNWITNESSED";
        if(!sent)return "DOWN_UNWITNESSED";
        return editing&&dev.now()<end?"EDITING_AND_RELEASE":ownerChanged?"HOLD_OWNER_NOT_WITNESSED":"HOLD_UNWITNESSED";
    }
}
