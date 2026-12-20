package org.fingmi593.wholeproof;

import android.app.UiAutomation;
import android.os.SystemClock;
import android.view.InputDevice;
import android.view.KeyCharacterMap;
import android.view.KeyEvent;

/** Regular TV remote input only, restricted to the current owned stock subtitle settings surface. */
final class DualAndroidRemote {
    static DualNavigator.State run(UiAutomation ui,DualNavigator.Action action)throws InterruptedException{
        return DualNavigator.run(new DualNavigator.Driver(){
            private OffsetUi.Picking latest;
            @Override public long clock(){return SystemClock.elapsedRealtime();}
            @Override public void sleep(long ms)throws InterruptedException{Thread.sleep(ms);}
            @Override public OffsetUi.Picking pick(){latest=OffsetUi.pick(ui);return latest;}
            @Override public boolean press(DualFocus.Key key){
                var intended=latest;
                if(intended==null||!intended.equals(OffsetUi.pick(ui)))return false;
                int code=switch(key){
                    case UP->KeyEvent.KEYCODE_DPAD_UP;
                    case DOWN->KeyEvent.KEYCODE_DPAD_DOWN;
                    case LEFT->KeyEvent.KEYCODE_DPAD_LEFT;
                    case RIGHT->KeyEvent.KEYCODE_DPAD_RIGHT;
                    case CENTER->KeyEvent.KEYCODE_DPAD_CENTER;
                };
                if(code==KeyEvent.KEYCODE_DPAD_CENTER){
                    var advanced=DualFocus.read(intended,action==DualNavigator.Action.SELECT_SECOND?
                          DualFocus.Goal.SELECT:DualFocus.Goal.OFF);
                    if(action==DualNavigator.Action.READ_DEFAULT||advanced==null||advanced.key()!=key)return false;
                }
                long now=SystemClock.uptimeMillis();
                KeyEvent down=new KeyEvent(now,now,KeyEvent.ACTION_DOWN,code,0,0,
                       KeyCharacterMap.VIRTUAL_KEYBOARD,0,0,InputDevice.SOURCE_DPAD);
                boolean ack=false,same=false,release;
                try{
                    ack=ui.injectInputEvent(down,true);
                    if(ack){
                        var under=OffsetUi.pick(ui);
                        same=under!=null&&under.window()==intended.window()&&under.root().equals(intended.root());
                    }
                }finally{
                    var up=new KeyEvent(now,SystemClock.uptimeMillis(),KeyEvent.ACTION_UP,code,0,0,
                                       KeyCharacterMap.VIRTUAL_KEYBOARD,0,ack&&same?0:KeyEvent.FLAG_CANCELED,
                                       InputDevice.SOURCE_DPAD);
                    release=ui.injectInputEvent(up,true);
                }
                return ack&&same&&release;
            }
        },action);
    }
}
