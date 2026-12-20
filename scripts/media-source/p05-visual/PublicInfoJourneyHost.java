package org.fingmi593.wholeproof;
import android.view.KeyEvent;
import java.util.ArrayList;
import java.util.List;

final class PublicInfoJourneyHost {
    static final class Rig implements PublicInfoJourney.Device {
        final List<Integer> keys=new ArrayList<>();
        String fault="";
        int opens,centers;
        long clock=5000;
        boolean dialog,focus;
        final Object owner=new Object(),root=new Object(),other=new Object();
        public long now(){return clock;}
        public Object owner(){return dialog||fault.equals("wrongReturn")&&centers!=0?null:owner;}
        public boolean open(){
            if(fault.equals("lateOpen"))clock+=25000;
            if(!dialog){dialog=true;focus=false;opens++;return true;}
            return false;
        }
        public PublicInfoJourney.Panel panel(){
           if(!dialog)return null;
           if(fault.equals("focusMissing")&&focus)return null;
           boolean changed=(fault.equals("changedRoot")&&focus)||(fault.equals("secondChanged")&&focus&&opens==2);
           if(fault.equals("otherChip")&&focus)return new PublicInfoJourney.Panel(root,55,"other");
           return new PublicInfoJourney.Panel(changed?other:root,55,focus?"debug":"mpv");
        }
        public boolean key(int code){
            keys.add(code);
            if(code==KeyEvent.KEYCODE_DPAD_UP){focus=true;return !fault.equals("partialAck");}
            if(code!=KeyEvent.KEYCODE_DPAD_CENTER||!focus)throw new AssertionError("not a scoped key");
            dialog=false;centers++;return true;
        }
        public String info(boolean off){
            if(off&&fault.equals("alreadyOn")&&centers==0)return PublicInfoJourney.UNSEEN;
            if(off&&fault.equals("stillOn")&&centers==2)return PublicInfoJourney.UNSEEN;
            return off?PublicInfoJourney.OFF:fault.equals("badObservation")?PublicInfoJourney.UNSEEN:PublicInfoJourney.TOKEN;
        }
        public void pause(){clock+=100;}
        String run(String fault)throws InterruptedException{this.fault=fault;return PublicInfoJourney.run(this);}
    }
    static int U=KeyEvent.KEYCODE_DPAD_UP,C=KeyEvent.KEYCODE_DPAD_CENTER;
    static void need(boolean val){if(!val)throw new AssertionError();}
    public static void main(String[] args)throws Exception {
        var r=new Rig();need(r.run("").equals(PublicInfoJourney.TOKEN)&&r.keys.equals(List.of(U,C,U,C)));
        for(String wrong:new String[]{"focusMissing","changedRoot","otherChip","partialAck"}){
            r=new Rig();need(r.run(wrong).equals(PublicInfoJourney.UNSEEN)&&r.keys.equals(List.of(U)));
        }
        for(String wrong:new String[]{"alreadyOn","lateOpen"}){
            r=new Rig();need(r.run(wrong).equals(PublicInfoJourney.UNSEEN)&&r.keys.isEmpty());
        }
        r=new Rig();need(r.run("wrongReturn").equals(PublicInfoJourney.UNSEEN)&&r.keys.equals(List.of(U,C)));
        r=new Rig();need(r.run("secondChanged").equals(PublicInfoJourney.RESET)&&r.keys.equals(List.of(U,C,U)));
        r=new Rig();need(r.run("stillOn").equals(PublicInfoJourney.RESET)&&r.keys.equals(List.of(U,C,U,C)));
        r=new Rig();need(r.run("badObservation").equals(PublicInfoJourney.UNSEEN)&&r.keys.equals(List.of(U,C,U,C)));
        System.out.println("P05_PUBLIC_INFO_NORMAL_CYCLE 11/11, only ordinary owned Info toggle+restore; reference compile, not Android");
    }
}
