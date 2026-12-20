package org.fingmi593.wholeproof;

/** One real timed D-pad hold. An unproven release is always canceled. */
final class A04HeldGesture {
    enum Stage { NORMAL, PARTIAL_EDIT, EDITING, UNWITNESSED }
    enum Loss {
        HOLD_OWNER_NOT_WITNESSED,
        HOLD_FOREGROUND_NOT_WITNESSED, HOLD_TOOLBAR_RETURNED, HOLD_GRID_NOT_WITNESSED,
        HOLD_CARD_ROLES_NOT_WITNESSED, HOLD_BADGES_NOT_WITNESSED,
        HOLD_INPUT_FOCUS_NOT_WITNESSED, HOLD_ROOT_CHANGED, HOLD_WINDOW_CHANGED,
        HOLD_ROW_CHANGED, HOLD_CARD_INSTANCES_CHANGED, HOLD_CARD_FOCUS_CHANGED
    }
    record View<T>(T owner, Stage stage) { }
    interface Device<T> {
        long now();
        long longPressTimeout();
        View<T> read();
        default Loss explainLoss(View<T> before, View<T> after) { return Loss.HOLD_OWNER_NOT_WITNESSED; }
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
        boolean editing=false, changing=false, sent=false, release=false, attempted=false;
        Loss loss=null;
        long lossAt=-1;
        try {
            attempted=true;
            sent=dev.down(start);
            if(sent)for(int i=0;i<12&&dev.now()<end;i++){
                dev.pause(Math.min(125,Math.max(1,end-dev.now())));
                if(dev.now()>=end)break;
                var later=dev.read();
                if(later==null||!own.owner().equals(later.owner())||later.stage()==Stage.UNWITNESSED) {
                    lossAt=dev.now();
                    loss=dev.explainLoss(own,later);
                    if(loss==null)loss=Loss.HOLD_OWNER_NOT_WITNESSED;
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
        if(editing&&dev.now()<end)return "EDITING_AND_RELEASE";
        // Android can rebind indicators during a valid long-click. The key
        // has already had exactly one acknowledged canceled UP, so observe
        // the original owner read-only instead of retrying a risky held key.
        if(loss!=null&&lossAt>=start+delay&&lossAt<end&&!Thread.currentThread().isInterrupted()
                && stableEditingAfterCanceledRelease(dev,own,lossAt,end))
            return "EDITING_AFTER_CANCELED_RELEASE";
        return loss!=null?loss.name():"HOLD_UNWITNESSED";
    }

    private static <T> boolean stableEditingAfterCanceledRelease(Device<T> dev,View<T> own,long lossAt,long end) {
        final long begin=dev.now();
        if(begin<lossAt||begin>=end)return false;
        final long cut=Math.min(end,begin+345);
        View<T> prior=null;
        long clock=begin,matchedAt=-1;
        try{
            for(int i=0;i<5;i++){
                long before=dev.now();
                if(before<clock||before>=cut)return false;
                View<T> read=dev.read();
                long after=dev.now();
                if(after<before||after>=cut)return false;
                if(read!=null&&!own.owner().equals(read.owner()))return false;
                if(read!=null&&read.stage()==Stage.EDITING){
                    if(read.equals(prior)&&after-matchedAt>=70)return true;
                    if(prior==null){prior=read;matchedAt=after;}
                }else{
                    prior=null;
                    matchedAt=-1;
                }
                clock=after;
                dev.pause(Math.min(80,cut-after));
            }
        }catch(InterruptedException stop){
            Thread.currentThread().interrupt();
        }catch(RuntimeException ignored){
            return false;
        }
        return false;
    }
}
