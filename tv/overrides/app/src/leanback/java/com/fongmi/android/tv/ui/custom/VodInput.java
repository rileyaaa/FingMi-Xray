package com.fongmi.android.tv.ui.custom;

import android.content.Context;
import android.view.KeyEvent;
import android.view.MotionEvent;

import com.fongmi.android.tv.utils.KeyUtil;

import java.util.HashMap;
import java.util.Map;

public final class VodInput extends SeekInput<VodInput.Listener> {

    private record RemoteKey(int device, int code) {}
    private record Press(long downTime, boolean up) {}

    private final Map<RemoteKey, Press> presses = new HashMap<>();
    private RemoteKey speedKey;
    private boolean fullscreen;

    public static VodInput create(Context context, Listener listener) {
        return new VodInput(context, listener);
    }

    private VodInput(Context context, Listener listener) {
        super(context, listener);
    }

    @Override
    public boolean onTouchEvent(MotionEvent e) {
        if (!fullscreen) return false;
        return super.onTouchEvent(e);
    }

    public void setFullscreen(boolean fullscreen) {
        if (!fullscreen) cancelControls();
        this.fullscreen = fullscreen;
    }

    public void cancelControls() {
        presses.clear();
        speedKey = null;
        cancelSeek();
        finishSpeedPress();
    }

    public void cancelMenuPress() {
        presses.keySet().removeIf(key -> key.code() == KeyEvent.KEYCODE_MENU);
    }

    // MENU is an Activity-level toggle: it works in fullscreen with the
    // control rail either open or closed, but only for the current press.
    public void onMenuKey(KeyEvent event, boolean allowed, Runnable toggle) {
        if (event.getKeyCode() != KeyEvent.KEYCODE_MENU) return;
        RemoteKey key = new RemoteKey(event.getDeviceId(), event.getKeyCode());
        if (!fullscreen || !allowed) {
            presses.remove(key);
            return;
        }
        Press press = new Press(event.getDownTime(), false);
        if (KeyUtil.isActionDown(event) && event.getRepeatCount() == 0) {
            if (event.isCanceled()) presses.remove(key);
            else {
                cancelSeek();
                presses.put(key, press);
            }
        } else if (KeyUtil.isActionUp(event) && presses.remove(key, press) && !event.isCanceled()) {
            toggle.run();
        }
    }

    public void cancelSpeedPress() {
        // A held UP can start a new speed gesture on its first repeat, even on another remote.
        presses.values().removeIf(Press::up);
        speedKey = null;
        finishSpeedPress();
    }

    private boolean isSupportedKey(KeyEvent event) {
        return KeyUtil.isEnterKey(event) || KeyUtil.isUpKey(event) || KeyUtil.isDownKey(event) || KeyUtil.isLeftKey(event) || KeyUtil.isRightKey(event);
    }

    public boolean onKeyEvent(KeyEvent event) {
        if (!isSupportedKey(event)) return false;
        handleKeyEvent(event);
        return true;
    }

    private void handleKeyEvent(KeyEvent event) {
        if (onSeekKey(event)) return;
        RemoteKey key = new RemoteKey(event.getDeviceId(), event.getKeyCode());
        Press press = new Press(event.getDownTime(), KeyUtil.isUpKey(event));
        if (KeyUtil.isActionDown(event)) {
            if (event.getRepeatCount() == 0) {
                // A new DOWN can replace a press whose UP was consumed by another view.
                if (key.equals(speedKey)) {
                    speedKey = null;
                    finishSpeedPress();
                }
                presses.put(key, press);
            }
            // A first long-press repeat may arrive after the title or binding changed.
            if (event.isLongPress() && press.up() && !isSpeedPressActive()
                    && press.equals(presses.get(key))) {
                beginSpeedPress();
                if (isSpeedPressActive()) speedKey = key;
            }
        } else if (KeyUtil.isActionUp(event) && presses.remove(key, press)) {
            if (key.equals(speedKey)) {
                speedKey = null;
                finishSpeedPress(); // Canceled releases still restore the old speed.
            } else if (!event.isCanceled()) {
                if (KeyUtil.isEnterKey(event)) listener.onKeyCenter();
                else if (KeyUtil.isDownKey(event)) listener.onKeyDown();
                else if (!isSpeedPressActive()) listener.onKeyUp();
            }
        }
    }


    @Override
    protected boolean onSpeedPressBegin() {
        return listener.onSpeedPressStart();
    }

    @Override
    protected void onSpeedPressFinish() {
        listener.onSpeedPressEnd();
    }

    public interface Listener extends SeekInput.Listener {

        boolean onSpeedPressStart();

        void onSpeedPressEnd();

        void onKeyUp();

        void onKeyDown();

        void onKeyCenter();
    }
}
