package org.fingmi593.wholeproof;
import static org.fingmi593.wholeproof.ChipStrip.Result.*;
import org.fingmi593.wholeproof.ChipStrip.*;
final class ScrollPlanBounds {
    static Seen v(String signature) {return new Seen(true,true,true,true,false,false,true,true,signature);}
    static void expect(Result got,Result want){if(got!=want)throw new AssertionError(got+" expected "+want);}
    public static void main(String[] a) {
        Plan p=new Plan();
        expect(p.next(v("A"),0),RIGHT);p.acceptedScroll(RIGHT,"A",0);
        expect(p.next(v("A"),125),WAIT);
        expect(p.next(v("B-motion"),250),WAIT);
        expect(p.next(v("B-more-motion"),375),WAIT);
        expect(p.next(v("A"),500),WAIT);
        expect(p.next(v("C"),625),WAIT);
        expect(p.next(v("C"),749),RIGHT);
        p=new Plan();
        expect(p.next(v("A"),0),RIGHT);p.acceptedScroll(RIGHT,"A",0);
        expect(p.next(new Seen(true,true,true,true,true,true,true,true,"new-chip"),750),SCROLL_UNCONFIRMED);
        p=new Plan();
        expect(p.next(v("A"),0),RIGHT);p.acceptedScroll(RIGHT,"A",0);
        expect(p.next(new Seen(true,true,true,true,true,false,true,true,"new-unsafe"),250),PRESS_UNSAFE);
        p=new Plan();long tick=0;String view="initial";
        for(int i=0;i<8;i++){
            Result dir=i<4?RIGHT:LEFT;
            expect(p.next(v(view),tick),dir);p.acceptedScroll(dir,view,tick);
            view="stable-"+i;
            tick+=125;expect(p.next(v(view),tick),WAIT);
            tick+=125;
        }
        expect(p.next(v(view),tick),NO_TARGET);
        System.out.println("SCROLL_ACK BOUNDED_STABILITY A-B-A REFUSED; DEADLINE_EXACT; 4_RIGHT_4_LEFT; STALE_CHIP_REFUSED");
    }
}
