package org.fingmi593.wholeproof;

/** One real timed D-pad hold. An unproven release is always canceled. */
final class A04HeldGesture {
    enum Stage { NORMAL, EDITING, UNWITNESSED }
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
        if(own==null||own.owner()==null||own.stage()!=Stage.NORMAL||delay<300||delay>1200)return "NOT_READY";
        final long beforeRecheck=dev.now();
        if(!own.equals(dev.read())||dev.now()>beforeRecheck+180)return "NOT_READY";
        final long start=dev.now(), end=start+delay+900;
        boolean editing=false, sent=false, release=false, attempted=false;
        try {
            attempted=true;
            sent=dev.down(start);
            if(sent)for(int i=0;i<12&&dev.now()<end;i++){
                dev.pause(Math.min(125,Math.max(1,end-dev.now())));
                if(dev.now()>=end)break;
                var later=dev.read();
                if(later==null||!own.owner().equals(later.owner())||later.stage()==Stage.UNWITNESSED)break;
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
        return editing&&dev.now()<end?"EDITING_AND_RELEASE":"HOLD_UNWITNESSED";
    }
}
