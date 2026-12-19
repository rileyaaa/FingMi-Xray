package org.fingmi593.wholeproof;

import android.app.UiAutomation;
import android.os.SystemClock;
import android.view.InputDevice;
import android.view.KeyEvent;
import android.view.ViewConfiguration;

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
        int hold=0;
        if(action==SkipControlAction.Key.LONG_CENTER) {
            hold=ViewConfiguration.getLongPressTimeout();
            // A focused View schedules the genuine long-click after the
            // physical DOWN. An immediate repeat/UP is still a short click.
            if(hold<200||hold>1500)return false;
            hold+=80;
        }
        long now=SystemClock.uptimeMillis();
        var down=new KeyEvent(now,now,KeyEvent.ACTION_DOWN,code,0,0,-1,0,0,InputDevice.SOURCE_DPAD);
        boolean first=false,up;
        try {
            first=ui.injectInputEvent(down,true);
            if(first&&hold!=0)SystemClock.sleep(hold);
        } finally {
            // Release the same key once with its original down time. An
            // ambiguous initial inject may not become a click on release.
            var release=new KeyEvent(now,SystemClock.uptimeMillis(),KeyEvent.ACTION_UP,code,0,0,-1,0,
                    first?0:KeyEvent.FLAG_CANCELED,InputDevice.SOURCE_DPAD);
            up=ui.injectInputEvent(release,true);
        }
        return first&&up;
    }
}
