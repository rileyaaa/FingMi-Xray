package org.fingmi593.wholeproof;

import java.util.Objects;
import org.fingmi593.wholeproof.SkipControlsRead.Chip;
import org.fingmi593.wholeproof.SkipControlsRead.Label;
import org.fingmi593.wholeproof.SkipControlsRead.Owned;
import org.fingmi593.wholeproof.SkipControlsRead.Role;

/** One ordinary remote action inside one checked UiAutomation connection.
 * This class does not own the input API. The same in-session owner/surface
 * verifier supplies snapshots proved against the outer WMS activity and PID.
 */
final class SkipControlAction {
    enum Key { MENU, LEFT, RIGHT, DOWN, UP, LONG_CENTER }
    enum Failure { SCOPE, INITIAL_OWNER_UNAVAILABLE, INITIAL_OWNER_CHANGED, INITIAL_PROJECTION_UNWITNESSED,
                   INITIAL_VIEW_UNSTABLE, OWNER_CHANGED, PRE_KEY_OWNER_UNAVAILABLE, PRE_KEY_VIEW_CHANGED,
                   POST_KEY_OWNER_UNAVAILABLE, POST_MENU_VIEW_UNWITNESSED, POST_FOCUS_MOVE_VIEW_UNWITNESSED, POST_VALUE_VIEW_UNWITNESSED, POST_OP_SHORTCUT_FOCUS_UNWITNESSED, POST_OP_SHORTCUT_VIEW_UNWITNESSED,
                   POST_ED_SHORTCUT_FOCUS_UNWITNESSED, POST_ED_SHORTCUT_VIEW_UNWITNESSED,
                   FINAL_OWNER_UNAVAILABLE, FINAL_VIEW_CHANGED, BAD_FOCUS, BAD_STATE,
                   UNEXPECTED_TRANSITION, NO_ACK, POST_KEY_TIME, BAD_MODE, DEADLINE }
    record Outcome(Role target, Label mode, Failure failure, Owned witness) { }
    interface Wire {
        long now();
        Owned owned();
        boolean input(Key key);
        void waitRead(long delay) throws InterruptedException;
    }
    static final class Refuse extends Exception {
        final Failure cause;
        Refuse(Failure f){cause=f;}
    }
    private final Wire wire;
    private final long until;
    private final Role positionedShortcut;
    private int keys;
    private SkipControlAction(Wire wire,long until,Role positionedShortcut){
        this.wire=wire;this.until=until;this.positionedShortcut=positionedShortcut;
    }
    private static void need(boolean value,Failure error) throws Refuse{
        if(!value)throw new Refuse(error);
    }
    private static boolean root(Owned a,Owned b){
        return a!=null&&b!=null&&a.window()==b.window()&&a.root().equals(b.root());
    }
    private static boolean same(Owned a,Owned b){return root(a,b)&&a.view()!=null&&Objects.equals(a.view(),b.view());}
    private static Role focus(Owned a) throws Refuse {
        Role selected=null;
        for(Chip chip:a.view().controls())if(chip.focused()){
            need(selected==null,Failure.BAD_FOCUS);
            selected=chip.role();
        }
        need(selected!=null,Failure.BAD_FOCUS);
        return selected;
    }
    private static Chip find(Owned a,Role role){
        for(Chip chip:a.view().controls())if(chip.role()==role)return chip;
        return null;
    }
    private void budget() throws Refuse {need(wire.now()<until,Failure.DEADLINE);}
    private Owned initial() throws Refuse,InterruptedException{
        budget();
        long cut=Math.min(until,wire.now()+750L);
        Owned anchor=wire.owned();
        need(anchor!=null,Failure.INITIAL_OWNER_UNAVAILABLE);
        budget();
        Owned prior=anchor.view()==null?null:anchor;
        boolean projected=prior!=null;
        // A paused video may be showing/hiding its control rail. Observe
        // for at most six short intervals, never issuing input until two
        // consecutive projections agree under the original window + root.
        for(int read=0;read<6&&wire.now()+125L<=cut;read++){
            wire.waitRead(125L);
            budget();
            if(wire.now()>cut)break;
            Owned sample=wire.owned();
            budget();
            need(sample!=null,Failure.INITIAL_OWNER_UNAVAILABLE);
            need(root(anchor,sample),Failure.INITIAL_OWNER_CHANGED);
            if(wire.now()>cut)break; // a slow read is not evidence inside the window
            if(sample.view()==null){prior=null;continue;}
            projected=true;
            if(same(prior,sample))return sample;
            prior=sample;
        }
        throw new Refuse(projected?Failure.INITIAL_VIEW_UNSTABLE:Failure.INITIAL_PROJECTION_UNWITNESSED);
    }
    private Owned after(Owned old,Key key,Role expected,Label from,Label mode)
            throws Refuse,InterruptedException {
        budget();
        need(keys<4,Failure.SCOPE);
        var fresh=wire.owned();
        need(fresh!=null,Failure.PRE_KEY_OWNER_UNAVAILABLE);
        need(root(old,fresh),Failure.OWNER_CHANGED);
        need(same(old,fresh),Failure.PRE_KEY_VIEW_CHANGED);
        // Leave time for the actual held DOWN/UP; never hurry it into a
        // short or repeat the same activation when the read budget is low.
        if(key==Key.LONG_CENTER)need(wire.now()+1900L<until,Failure.DEADLINE);
        keys++;
        need(wire.input(key),Failure.NO_ACK);
        long time=Math.min(until,wire.now()+2000L);
        Owned first=null;
        boolean fullView=false;
        boolean nativeShortcut=positionedShortcut!=null&&old.view().fullscreen()&&key==Key.UP&&expected==positionedShortcut;
        while(wire.now()<time){
            wire.waitRead(100L);
            budget();
            if(wire.now()>=time)break;
            Owned n=wire.owned();
            need(n!=null,Failure.POST_KEY_OWNER_UNAVAILABLE);
            need(root(old,n),Failure.OWNER_CHANGED);
            // During the normal focus/scroll animation a still-owned
            // window can temporarily have no complete action projection.
            // Observe only; do not send or retry a key on that evidence.
            if(n.view()==null){first=null;continue;}
            fullView=true;
            if(n.view().fullscreen()){
                need(key==Key.MENU||nativeShortcut,Failure.UNEXPECTED_TRANSITION);
                first=null;continue;
            }
            Role f=focus(n);
            if(mode!=null){
                need(f==expected,Failure.BAD_FOCUS);
                Label label=find(n,expected).label();
                need(label==mode||label==from,Failure.BAD_MODE);
                if(label!=mode){first=null;continue;}
            } else if(f!=expected){
                if(!old.view().fullscreen())need(f==focus(old),Failure.UNEXPECTED_TRANSITION);
                first=null;continue;
            }
            if(same(first,n))return n;
            first=n;
        }
        if(nativeShortcut)throw new Refuse(positionedShortcut==Role.OP ?
            (fullView?Failure.POST_OP_SHORTCUT_FOCUS_UNWITNESSED:Failure.POST_OP_SHORTCUT_VIEW_UNWITNESSED) :
            (fullView?Failure.POST_ED_SHORTCUT_FOCUS_UNWITNESSED:Failure.POST_ED_SHORTCUT_VIEW_UNWITNESSED));
        if(fullView)throw new Refuse(Failure.POST_KEY_TIME);
        if(key==Key.MENU)throw new Refuse(Failure.POST_MENU_VIEW_UNWITNESSED);
        if(mode!=null)throw new Refuse(Failure.POST_VALUE_VIEW_UNWITNESSED);
        throw new Refuse(Failure.POST_FOCUS_MOVE_VIEW_UNWITNESSED);
    }
    private Outcome action(Role target,Label expected) throws Refuse,InterruptedException{
        need(target!=null&&target!=Role.NEXT&&expected!=null&&expected!=Label.NONE,Failure.SCOPE);
        Owned a=initial();
        if(a.view().fullscreen())a=positionedShortcut!=null?after(a,Key.UP,positionedShortcut,null,null):
                                                      after(a,Key.MENU,Role.NEXT,null,null);
        if(focus(a)==Role.NEXT&&positionedShortcut==null)a=after(a,Key.LEFT,Role.ED,null,null); // exact XML link
        if(focus(a)!=target){
            var op=find(a,Role.OP);
            var ed=find(a,Role.ED);
            need(op!=null&&ed!=null,Failure.BAD_FOCUS);
            if(positionedShortcut!=null) {
                need(focus(a)!=Role.NEXT&&op.area().r()<=ed.area().l()&&
                     Math.max(op.area().t(),ed.area().t())<Math.min(op.area().b(),ed.area().b()),Failure.BAD_FOCUS);
            }
            a=after(a,target==Role.OP?Key.LEFT:Key.RIGHT,target,null,null);
        }
        Label current=find(a,target).label();
        Key state=null;
        if(current==Label.AUTO&&expected==Label.OFF)state=Key.DOWN;
        if(current==Label.OFF&&expected==Label.ONE)state=Key.UP;
        if((current==Label.ONE||current==Label.OFF)&&expected==Label.AUTO)state=Key.LONG_CENTER;
        need(state!=null,Failure.BAD_STATE);
        Owned settled=after(a,state,target,current,expected);
        budget();
        var finalView=wire.owned();
        need(finalView!=null,Failure.FINAL_OWNER_UNAVAILABLE);
        need(root(settled,finalView),Failure.OWNER_CHANGED);
        need(same(settled,finalView),Failure.FINAL_VIEW_CHANGED);
        return new Outcome(target,expected,null,settled);
    }
    static Outcome run(Wire wire,Role target,Label wanted,long timeout) throws InterruptedException {
        return run(wire,target,wanted,timeout,false);
    }
    static Outcome run(Wire wire,Role target,Label wanted,long timeout,boolean useEarlyOpShortcut) throws InterruptedException {
        return run(wire,target,wanted,timeout,useEarlyOpShortcut?Role.OP:null);
    }
    static Outcome positioned(Wire wire,Role target,Label wanted,long timeout) throws InterruptedException {
        if(target!=Role.OP&&target!=Role.ED)return new Outcome(target,null,Failure.SCOPE,null);
        return run(wire,target,wanted,timeout,target);
    }
    private static Outcome run(Wire wire,Role target,Label wanted,long timeout,Role shortcut) throws InterruptedException {
        if(wire==null||timeout<1000||timeout>7600)return new Outcome(target,null,Failure.SCOPE,null);
        try {
            return new SkipControlAction(wire,wire.now()+timeout,shortcut).action(target,wanted);
        } catch (Refuse f) {
            return new Outcome(target,null,f.cause,null);
        }
    }
}
