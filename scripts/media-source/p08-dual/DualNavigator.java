package org.fingmi593.wholeproof;

import java.util.HashSet;
import java.util.Set;

/** One fixed, bounded stock Advanced action, with no speculative/repeated key. */
final class DualNavigator {
    enum Action { READ_DEFAULT, SELECT_SECOND, TURN_OFF }
    enum State { DEFAULT_WITNESSED, SECOND_WITNESSED, OFF_WITNESSED, NO_OWNER, NO_ROUTE, FAILED_KEY, LATE }
    interface Driver {
        OffsetUi.Picking pick();
        long clock();
        void sleep(long ms)throws InterruptedException;
        boolean press(DualFocus.Key key);
    }
    private record Anchor(int window,Object root) {}
    private static Anchor owner(OffsetUi.Picking p){return p==null?null:new Anchor(p.window(),p.root());}
    private static String planIdentity(DualTabs.Move tab,DualFocus.Decision mode){
        if(tab!=null)return "T/"+tab.from()+"/"+tab.expected()+"/"+tab.key();
        if(mode!=null)return "M/"+mode.mode()+"/"+mode.from()+"/"+mode.to()+"/"+mode.key();
        return "";
    }
    static State run(Driver driver,Action action)throws InterruptedException{
        if(action==null)return State.NO_ROUTE;
        final long start=driver.clock();
        if(start<=0||start>Long.MAX_VALUE-12600)return State.LATE;
        final long cut=start+12600;
        final var first=driver.pick();
        final Anchor bound=owner(first);
        if(bound==null)return State.NO_OWNER;
        OffsetUi.Picking current=first;
        Set<String> sent=new HashSet<>();
        for(int attempt=0;attempt<12;attempt++){
            if(driver.clock()>=cut||driver.clock()<start)return State.LATE;
            if(!bound.equals(owner(current)))return State.NO_OWNER;
            driver.sleep(95);
            final var stable=driver.pick();
            if(!bound.equals(owner(stable)))return State.NO_OWNER;
            if(!current.equals(stable))return State.NO_ROUTE;
            final var modes=DualModes.read(stable);
            final var tabs=modes==null?DualTabs.next(stable):null;
            final DualFocus.Decision option;
            if(modes!=null){
                if(action==Action.READ_DEFAULT)return modes.mode()==DualModes.Mode.DEFAULT&&
                    !modes.ownSelectedTrack()?State.DEFAULT_WITNESSED:State.NO_ROUTE;
                option=DualFocus.read(stable,action==Action.SELECT_SECOND?DualFocus.Goal.SELECT:DualFocus.Goal.OFF);
            }else option=null;
            final String label=planIdentity(tabs,option);
            if(label.isEmpty()||!sent.add(label))return State.NO_ROUTE;
            final var exact=driver.pick();
            if(!bound.equals(owner(exact)))return State.NO_OWNER;
            if(!stable.equals(exact))return State.NO_ROUTE;
            // focusSearch's target is verified again, independently of the wire label/tree alone.
            if(tabs!=null&&!tabs.equals(DualTabs.next(exact))||
               option!=null&&!option.equals(DualFocus.read(exact,action==Action.SELECT_SECOND?
                                                           DualFocus.Goal.SELECT:DualFocus.Goal.OFF)))
                return State.NO_ROUTE;
            if(driver.clock()>=cut||driver.clock()<start)return State.LATE;
            if(!driver.press(tabs!=null?tabs.key():option.key()))return State.FAILED_KEY;
            OffsetUi.Picking once=null, arrival=null;
            for(int tick=0;tick<11;tick++){
                driver.sleep(110);
                if(driver.clock()>=cut||driver.clock()<start)return State.LATE;
                var returned=driver.pick();
                if(!bound.equals(owner(returned)))return State.NO_OWNER;
                boolean confirms=tabs!=null?DualTabs.arrive(tabs,returned):DualFocus.confirms(option,returned);
                if(confirms){
                    if(returned.equals(once)){arrival=returned;break;}
                    once=returned;
                } else once=null;
            }
            if(arrival==null)return State.NO_ROUTE;
            if(option!=null&&option.key()==DualFocus.Key.CENTER)
                return action==Action.SELECT_SECOND?State.SECOND_WITNESSED:State.OFF_WITNESSED;
            current=arrival;
        }
        return State.NO_ROUTE;
    }
}
