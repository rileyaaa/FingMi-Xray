package org.fingmi593.wholeproof;

import android.app.UiAutomation;
import android.os.SystemClock;
import android.view.InputDevice;
import android.view.KeyEvent;

/** Fixed ordinary remote keys for an already witnessed V10 control. */
final class SkipRemoteAndroid {
    private SkipRemoteAndroid(){}

    static boolean input(UiAutomation ui,SkipControlAction.Key action) {
        if(ui==null||action==null)return false;
        int code=switch(action) {
            case MENU -> KeyEvent.KEYCODE_MENU;
            case LEFT -> KeyEvent.KEYCODE_DPAD_LEFT;
            case RIGHT -> KeyEvent.KEYCODE_DPAD_RIGHT;
            case UP -> KeyEvent.KEYCODE_DPAD_UP;
            case DOWN -> KeyEvent.KEYCODE_DPAD_DOWN;
            case LONG_CENTER -> KeyEvent.KEYCODE_DPAD_CENTER;
        };
        long now=SystemClock.uptimeMillis();
        var down=new KeyEvent(now,now,KeyEvent.ACTION_DOWN,code,0,0,-1,0,0,InputDevice.SOURCE_DPAD);
        boolean first=false,repeat=action!=SkipControlAction.Key.LONG_CENTER,up;
        try {
            first=ui.injectInputEvent(down,true);
            if(first&&!repeat)
                repeat=ui.injectInputEvent(KeyEvent.changeTimeRepeat(down,now,1,KeyEvent.FLAG_LONG_PRESS),true);
        } finally {
            // Treat a partial dispatch as ambiguous; release the same key,
            // and never retry or substitute a second activation.
            up=ui.injectInputEvent(KeyEvent.changeAction(down,KeyEvent.ACTION_UP),true);
        }
        return first&&repeat&&up;
    }
}
