package org.fingmi593.wholeproof;
/** For one paused ordinary TV TimeBar. The outgoing result never contains UI text. */
final class SeekPreviewCore {
    enum Action { CANCEL_BACK, COMMIT_OK }
    enum Key { DPAD_RIGHT, BACK, DPAD_CENTER }
    enum Result { CANCEL_KEY_ACK, COMMIT_KEY_ACK, OWNER, TIMER, RIGHT, PREVIEW, FINAL_KEY }
    static final long CUT_AFTER_RIGHT=710,MIN_WAIT=70,PRECHECK_MAX_MS=105;
    record Mark(Object window,Object root,Object bar,int seconds,int duration,boolean focused) {
        boolean ready(){return window!=null&&root!=null&&bar!=null&&
            seconds>=5&&seconds<=52&&duration>=69&&duration<=73&&seconds+12<duration&&focused;}
        boolean samePath(Mark m){return m!=null&&window.equals(m.window)&&root.equals(m.root)&&bar.equals(m.bar)&&
            duration==m.duration&&m.focused;}
    }
    interface Remote {
        Mark read();
        boolean key(Key key,Mark exact,long stopAt);
        long mono();
        void sleep(long ms)throws InterruptedException;
    }
    static Result check(Remote remote, Action action)throws InterruptedException{
        if(action==null)return Result.OWNER;
        final long firstStart=remote.mono();
        Mark base=remote.read();
        final long firstEnd=remote.mono();
        if(firstStart<=0||firstEnd<firstStart||firstEnd-firstStart>PRECHECK_MAX_MS)return Result.TIMER;
        if(base==null||!base.ready())return Result.OWNER;
        remote.sleep(MIN_WAIT);
        long secondStart=remote.mono();
        if(!base.equals(remote.read()))return Result.OWNER;
        long zero=remote.mono();
        if(secondStart<firstEnd||zero<secondStart||zero-secondStart>PRECHECK_MAX_MS||
            zero>Long.MAX_VALUE-CUT_AFTER_RIGHT)return Result.TIMER;
        long limit=zero+CUT_AFTER_RIGHT,prev=zero;
        if(!remote.key(Key.DPAD_RIGHT,base,limit))return Result.RIGHT;
        Mark last=null;
        for(int read=0;read<8;read++){
            long before=remote.mono();
            if(before<prev||before>=limit)return Result.TIMER;
            Mark next=remote.read();
            long after=remote.mono();
            if(after<before||after>=limit)return Result.TIMER;
            if(!base.samePath(next))return Result.OWNER;
            if(next.seconds!=base.seconds&&next.seconds!=base.seconds+10)return Result.PREVIEW;
            if(next.seconds==base.seconds+10&&next.equals(last)){
                Mark exact=remote.read();
                long lastCheck=remote.mono();
                if(lastCheck<after||lastCheck>=limit)return Result.TIMER;
                if(!next.equals(exact))return Result.OWNER;
                if(!remote.key(action==Action.CANCEL_BACK?Key.BACK:Key.DPAD_CENTER,exact,limit))return Result.FINAL_KEY;
                long returned=remote.mono();
                if(returned<lastCheck||returned>=limit)return Result.TIMER;
                return action==Action.CANCEL_BACK?Result.CANCEL_KEY_ACK:Result.COMMIT_KEY_ACK;
            }
            prev=after;
            last=next;
            remote.sleep(MIN_WAIT);
        }
        return Result.PREVIEW;
    }
}
