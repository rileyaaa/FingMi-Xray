package org.fingmi593.wholeproof;

import android.app.UiAutomation;
import android.os.SystemClock;
import android.view.InputDevice;
import android.view.KeyEvent;
import java.util.Objects;

/** Synthetic ordinary TV remote proof. Owns only 1, 2 and one short OK. */
final class NumericRemote {
    private static final long DEVICE_CONTROL_LIMIT_MS=1250, AUTO_TUNE_MS=2000;
    record View(int window,Object owner,String digits) {}
    record Trial(String status,long firstDown,long okUpSent,long okAck) {
        static Trial stop(String status){return new Trial(status,-1,-1,-1);}
    }
    interface Device {
        View read();
        long now();
        boolean key(int code);
        long lastReleaseSent();
        void delay() throws InterruptedException;
    }

    private static boolean sameOwner(View a,View b) {
        return a!=null&&b!=null&&a.window()==b.window()&&Objects.equals(a.owner(),b.owner());
    }

    private static boolean before(long origin,long t){return t>=origin&&t-origin<=DEVICE_CONTROL_LIMIT_MS;}

    static Trial trial(Device d) throws InterruptedException {
        View head=null;
        // Wait for an ordinary channel-info or accessibility repaint before
        // beginning. Once any digit is sent, no key is ever retried.
        for(int i=0;i<24;i++){
            var next=d.read();
            if(next!=null&&"".equals(next.digits())&&next.equals(head))break;
            head=next;
            if(i==23)return Trial.stop("NUMBER_BASELINE_UNWITNESSED");
            d.delay();
        }
        if(head==null||!"".equals(head.digits()))
            return Trial.stop("NUMBER_BASELINE_UNWITNESSED");
        long first=d.now();
        if(!d.key(KeyEvent.KEYCODE_1))return Trial.stop("NUMBER_FIRST_DIGIT_UNACKNOWLEDGED");
        if(!before(first,d.now())||!sameOwner(head,d.read()))
            return Trial.stop("NUMBER_OWNER_CHANGED");
        if(!d.key(KeyEvent.KEYCODE_2))return Trial.stop("NUMBER_SECOND_DIGIT_UNACKNOWLEDGED");
        View last=null;
        for(int step=0;step<16&&before(first,d.now());step++){
            View seen=d.read();
            if(!sameOwner(head,seen))return Trial.stop("NUMBER_OWNER_CHANGED");
            if(("12").equals(seen.digits())&&seen.equals(last)){
                if(!seen.equals(d.read()))return Trial.stop("NUMBER_DIGITS_CHANGED_BEFORE_OK");
                long down=d.now();
                if(!before(first,down)||down-first>=AUTO_TUNE_MS)
                    return Trial.stop("NUMBER_AUTOMATIC_WINDOW_OVERLAP");
                if(!d.key(KeyEvent.KEYCODE_DPAD_CENTER))return Trial.stop("NUMBER_OK_UNACKNOWLEDGED");
                long up=d.lastReleaseSent(), ack=d.now();
                if(!before(first,ack)||up<down||ack<up)return Trial.stop("NUMBER_KEY_TIMING_UNWITNESSED");
                for(int settle=0;settle<4&&d.now()-ack<=250;settle++){
                    View retired=d.read();
                    if(!sameOwner(head,retired))return Trial.stop("NUMBER_OWNER_CHANGED");
                    if("".equals(retired.digits()))
                        // This proves the exact UI handling, not media bytes or progress.
                        return new Trial("TV_NUMERIC_INPUT_WITNESSED",first,up,ack);
                    d.delay();
                }
                return Trial.stop("NUMBER_ENTRY_NOT_DISMISSED");
            }
            last=seen;
            d.delay();
        }
        return Trial.stop("NUMBER_TWELVE_NOT_WITNESSED");
    }

    private static View androidView(UiAutomation automation) {
        var f=WholeProof.foreground(automation);
        var root=f.root();
        if(root==null||f.id()<0||!"ACTIVE_TARGET".equals(f.status())||!WholeProof.own(root)
                ||!WholeProof.ids(root,"control").isEmpty()||!WholeProof.ids(root,"recycler").isEmpty()
                ||!WholeProof.ids(root,"channel").isEmpty()||!WholeProof.ids(root,"group").isEmpty()
                ||!WholeProof.ids(root,"epgData").isEmpty()
                ||WholeProof.ids(root,"video").size()!=1)return null;
        var digits=WholeProof.ids(root,"digital");
        if(digits.size()>1)return null;
        var value=digits.isEmpty()?"":String.valueOf(digits.get(0).getText());
        if(!digits.isEmpty()&&(!WholeProof.own(digits.get(0))||digits.get(0).getWindowId()!=f.id()||
                             !("1".equals(value)||"12".equals(value))))return null;
        return new View(f.id(),root,value);
    }

    static Trial android(UiAutomation automation) throws InterruptedException {
        return trial(new Device(){
            private long releaseSent;
            public long lastReleaseSent(){return releaseSent;}
            public View read(){return androidView(automation);}
            public long now(){return SystemClock.elapsedRealtime();}
            public void delay() throws InterruptedException{Thread.sleep(65);}
            public boolean key(int code){
                long time=SystemClock.uptimeMillis();
                var down=new KeyEvent(time,time,KeyEvent.ACTION_DOWN,code,0,0,-1,0,0,InputDevice.SOURCE_DPAD);
                boolean a=automation.injectInputEvent(down,true);
                releaseSent=SystemClock.elapsedRealtime();
                boolean b=automation.injectInputEvent(KeyEvent.changeAction(down,KeyEvent.ACTION_UP),true);
                return a&&b;
            }
        });
    }
}
