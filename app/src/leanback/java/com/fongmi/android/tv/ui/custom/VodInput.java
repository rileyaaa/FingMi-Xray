package com.fongmi.android.tv.ui.custom;

import android.content.Context;
import android.view.KeyEvent;
import android.view.MotionEvent;

import com.fongmi.android.tv.utils.KeyUtil;

import java.util.HashMap;
import java.util.Map;

public final class VodInput extends SeekInput<VodInput.Listener> {

    private record RemoteKey(int device, int code) {}

    private final Map<RemoteKey, Long> presses = new HashMap<>();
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
        long time = event.getDownTime();
        if (KeyUtil.isActionDown(event)) {
            if (event.getRepeatCount() == 0) {
                // A new DOWN can replace a press whose UP was consumed by another view.
                if (key.equals(speedKey)) {
                    speedKey = null;
                    finishSpeedPress();
                }
                presses.put(key, time);
            }
            // A first long-press repeat may arrive after the title or binding changed.
            if (event.isLongPress() && KeyUtil.isUpKey(event) && !isSpeedPressActive()
                    && Long.valueOf(time).equals(presses.get(key))) {
                beginSpeedPress();
                if (isSpeedPressActive()) speedKey = key;
            }
        } else if (KeyUtil.isActionUp(event) && presses.remove(key, time)) {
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
