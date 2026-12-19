package org.fingmi593.wholeproof;

import java.util.List;
import java.util.Objects;

/** One fixed normal remote test, before waiting passively for the same episode. */
final class RepeatAction {
    enum Role { NEXT, PREV, PARSE, PLAYER, ROUTE, DECODER, RESET, REPLAY, REPEAT }
    enum Key { MENU, RIGHT, CENTER }
    enum Result {
        REPEAT_SELECTED_READBACK, REPEAT_BUDGET, REPEAT_KNOWN_RAIL_NOT_WITNESSED,
        REPEAT_OWNER_CHANGED, REPEAT_FOCUS_CHANGED, REPEAT_STATE_NOT_NEW,
        REPEAT_KEY_NOT_ACKNOWLEDGED, REPEAT_INPUT_STALE
    }
    record Frame(int window,Object root,boolean full,List<Role> visible,Role focus,Boolean on,Object shape) {}
    interface Wire {
        long time();
        Frame read();
        void waitRead(long millis) throws InterruptedException;
        boolean input(Key edge);
    }
    private static final List<Role> ORDER=List.of(Role.values());
    private final Wire w;
    private final long until;
    private int keys;

    private RepeatAction(Wire w,long until){this.w=w;this.until=until;}

    private record Stop(Result why) {}
    private static final class Fault extends Exception {
        final Stop error;
        Fault(Result why){error=new Stop(why);}
    }
    private static void need(boolean ok,Result why) throws Fault {
        if(!ok)throw new Fault(why);
    }
    private static boolean own(Frame a,Frame b){
        return a!=null&&b!=null&&a.root()!=null&&b.root()!=null&&a.window()==b.window()&&Objects.equals(a.root(),b.root());
    }
    private static Role expected(Role current,List<Role> extended) {
        int i=ORDER.indexOf(current);
        if(i<0||i>=ORDER.size()-1)return null;
        // Only these controls are optional in the exact TV layout.
        for(int a=i+1;a<ORDER.size();a++){
            Role candidate=ORDER.get(a);
            if(extended.contains(candidate)||!optional(candidate))return candidate;
        }
        return null;
    }
    private static boolean optional(Role role) {
        return role==Role.PARSE||role==Role.ROUTE||role==Role.DECODER;
    }
    private static boolean known(Frame x){
        if(x==null||x.root()==null||x.window()<0||x.visible()==null||x.shape()==null)return false;
        if(x.full())return x.visible().isEmpty()&&x.focus()==null&&x.on()==null;
        if(x.focus()==null||!x.visible().contains(x.focus())||x.visible().isEmpty()||
                (x.visible().contains(Role.REPEAT)!=(x.on()!=null)))return false;
        int p=-1;
        for(Role r:x.visible()){
            int slot=ORDER.indexOf(r);
            if(slot<=p)return false;
            for(int missing=p+1; p>=0&&missing<slot;missing++)
                if(!optional(ORDER.get(missing)))return false;
            p=slot;
        }
        return true;
    }
    private void clock() throws Fault {need(w.time()<until,Result.REPEAT_BUDGET);}
    private Frame baseline() throws Fault,InterruptedException {
        clock();Frame a=w.read();w.waitRead(110);clock();
        need(known(a)&&a.equals(w.read()),Result.REPEAT_KNOWN_RAIL_NOT_WITNESSED);
        return a;
    }
    private Frame motion(Frame before,Key key) throws Fault,InterruptedException {
        clock();
        need(++keys<=10,Result.REPEAT_BUDGET);
        need(before.equals(w.read()),Result.REPEAT_INPUT_STALE);
        need(w.input(key),Result.REPEAT_KEY_NOT_ACKNOWLEDGED);
        long cut=Math.min(until,w.time()+1500);
        Frame p=null;
        while(w.time()<cut){
            w.waitRead(95);clock();
            Frame a=w.read();
            need(own(before,a),Result.REPEAT_OWNER_CHANGED);
            need(known(a),Result.REPEAT_KNOWN_RAIL_NOT_WITNESSED);
            boolean accepted=false;
            if(key==Key.MENU){
                if(!a.full()){
                    need(a.focus()==Role.NEXT,Result.REPEAT_FOCUS_CHANGED);
                    accepted=true;
                }
            }else{
                need(!a.full(),Result.REPEAT_KNOWN_RAIL_NOT_WITNESSED);
                if(key==Key.RIGHT){
                    if(a.focus()!=before.focus()){
                        var together=new java.util.ArrayList<>(before.visible());
                        together.addAll(a.visible());
                        need(a.focus()==expected(before.focus(),together),Result.REPEAT_FOCUS_CHANGED);
                        accepted=true;
                    }
                }else{
                    need(a.focus()==Role.REPEAT,Result.REPEAT_FOCUS_CHANGED);
                    accepted=Boolean.TRUE.equals(a.on());
                }
            }
            if(accepted&&a.equals(p))return a;
            p=accepted?a:null;
        }
        throw new Fault(Result.REPEAT_INPUT_STALE);
    }
    private Result run() throws Fault,InterruptedException {
        var a=baseline();
        if(a.full())a=motion(a,Key.MENU);
        else need(a.focus()==Role.NEXT,Result.REPEAT_FOCUS_CHANGED);
        while(a.focus()!=Role.REPEAT){
            need(!a.full()&&a.focus()!=null,Result.REPEAT_KNOWN_RAIL_NOT_WITNESSED);
            a=motion(a,Key.RIGHT);
        }
        need(Boolean.FALSE.equals(a.on()),Result.REPEAT_STATE_NOT_NEW);
        var b=motion(a,Key.CENTER);
        clock();
        need(b.equals(w.read()),Result.REPEAT_INPUT_STALE);
        return Result.REPEAT_SELECTED_READBACK;
    }
    static Result run(Wire w,long maxMillis) throws InterruptedException {
        if(w==null||maxMillis<3500||maxMillis>9000)return Result.REPEAT_BUDGET;
        try{return new RepeatAction(w,w.time()+maxMillis).run();}
        catch(Fault fail){return fail.error.why();}
    }
}
