package com.fongmi.android.tv.ui.activity;

import android.view.KeyEvent;

/** One dedicated MENU press belonging to the current ordinary TV browse screen. */
final class TvScreenMenuInput {

    private record Press(int device, long downTime) {}
    private Press active;

    boolean handle(KeyEvent event, boolean owned, Runnable action) {
        if (event.getKeyCode() != KeyEvent.KEYCODE_MENU) return false;
        Press press = new Press(event.getDeviceId(), event.getDownTime());
        if (event.getAction() == KeyEvent.ACTION_DOWN) {
            if (event.getRepeatCount() == 0) active = owned && !event.isCanceled() ? press : null;
            else if (!owned || event.isCanceled() || !press.equals(active)) retire();
        } else if (event.getAction() == KeyEvent.ACTION_UP) {
            boolean invoke = owned && !event.isCanceled() && press.equals(active);
            retire();
            if (invoke) action.run();
        } else {
            retire();
        }
        return true;
    }

    void retire() {
        active = null;
    }
}
