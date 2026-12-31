package com.fongmi.android.tv.ui.custom;

import android.content.Context;
import android.view.KeyEvent;

import com.fongmi.android.tv.App;
import com.fongmi.android.tv.utils.KeyUtil;

import java.util.HashMap;
import java.util.Map;

public final class LiveInput extends SeekInput<LiveInput.Listener> {

    private static final int CHANNEL_NUMBER_TIMEOUT_MS = 2000;
    private static final int MAX_CHANNEL_DIGITS = 4;

    private record RemoteKey(int device, int code, boolean digit) {}
    private record DirectionKey(int device, int code) {}
    private record Press(long downTime, Object channelEntry) {}

    private final Map<RemoteKey, Press> presses = new HashMap<>();
    private final Map<DirectionKey, Long> directionPresses = new HashMap<>();
    private final StringBuilder channelNumber;
    private Object channelEntry;
    private boolean switchingByKey;

    private final Runnable findChannel = this::findChannel;

    public static LiveInput create(Context context, Listener listener) {
        return new LiveInput(context, listener);
    }

    private LiveInput(Context context, Listener listener) {
        super(context, listener);
        this.channelNumber = new StringBuilder();
    }

    private boolean isSupportedKey(KeyEvent event) {
        return KeyUtil.isEnterKey(event) || KeyUtil.isUpKey(event) || KeyUtil.isDownKey(event) || KeyUtil.isLeftKey(event) || KeyUtil.isRightKey(event) || KeyUtil.isDigitKey(event) || event.getKeyCode() == KeyEvent.KEYCODE_MENU;
    }

    public boolean onKeyEvent(KeyEvent event) {
        if (!isSupportedKey(event) || !listener.canHandleKeyEvent()) return false;
        handleKeyEvent(event);
        return true;
    }

    private void handleKeyEvent(KeyEvent event) {
        if (KeyUtil.isUpKey(event) || KeyUtil.isDownKey(event)) {
            handleDirection(event);
            return;
        }
        if (onSeekKey(event)) return;
        if (KeyUtil.isDigitKey(event) || KeyUtil.isEnterKey(event) || event.getKeyCode() == KeyEvent.KEYCODE_MENU) {
            handleReleaseKey(event);
        }
    }

    private void handleDirection(KeyEvent event) {
        DirectionKey key = new DirectionKey(event.getDeviceId(), event.getKeyCode());
        long downTime = event.getDownTime();
        if (KeyUtil.isActionUp(event) || event.isCanceled()) {
            directionPresses.remove(key, downTime);
            return;
        }
        if (!KeyUtil.isActionDown(event)) return;
        if (event.getRepeatCount() == 0) directionPresses.put(key, downTime);
        if (!Long.valueOf(downTime).equals(directionPresses.get(key))) return;
        cancelSeek();
        boolean previous = switchingByKey;
        switchingByKey = true;
        try {
            if (KeyUtil.isUpKey(event)) listener.onKeyUp();
            else listener.onKeyDown();
        } finally {
            switchingByKey = previous;
        }
    }

    // Releases are valid only for presses admitted by this screen. Overlapping
    // digits must still work and a stale release must not erase a newer press.
    private void handleReleaseKey(KeyEvent event) {
        RemoteKey key = new RemoteKey(event.getDeviceId(), event.getKeyCode(), KeyUtil.isDigitKey(event));
        boolean menu = key.code() == KeyEvent.KEYCODE_MENU;
        if (KeyUtil.isActionDown(event)) {
            if (event.getRepeatCount() == 0) {
                if (menu && event.isCanceled()) {
                    presses.remove(key);
                    return;
                }
                presses.put(key, new Press(event.getDownTime(), key.digit() || menu ? null : channelEntry));
                if (key.digit() && channelNumber.length() > 0 && channelNumber.length() < MAX_CHANNEL_DIGITS) {
                    App.post(findChannel, CHANNEL_NUMBER_TIMEOUT_MS);
                }
            }
        }
        Press press = presses.get(key);
        if (press == null || press.downTime() != event.getDownTime()) return;
        if (KeyUtil.isActionDown(event) && event.isLongPress() && !key.digit() && !menu) {
            presses.remove(key);
            if (press.channelEntry() == null || press.channelEntry() == channelEntry) listener.onMenu();
        } else if (KeyUtil.isActionUp(event)) {
            presses.remove(key);
            if (event.isCanceled()) return;
            // The dedicated MENU key opens controls only for its admitted press.
            if (menu) listener.onMenu();
            else if (key.digit()) appendChannelDigit(event);
            else if (press.channelEntry() == null) listener.onKeyCenter();
            else confirmChannelEntry(press.channelEntry());
        }
    }

    private void confirmChannelEntry(Object entry) {
        // A timeout or another digit can change the visible number before
        // OK is released. Only confirm the number shown at the original press.
        if (entry != channelEntry) return;
        if (channelNumber.length() < MAX_CHANNEL_DIGITS && presses.keySet().stream().anyMatch(RemoteKey::digit)) return;
        App.removeCallbacks(findChannel);
        findChannel();
    }

    @Override
    protected void onSeekUnavailable(KeyEvent event) {
        if (KeyUtil.isLeftKey(event)) listener.onKeyLeft();
        else listener.onKeyRight();
    }

    public void cancelPendingInput() {
        directionPresses.clear();
        clearTransientInput();
    }

    public void onChannelSelection(boolean changed) {
        // A held direction may keep surfing across channels selected by that gesture.
        if (!switchingByKey) directionPresses.clear();
        if (changed) clearTransientInput();
    }

    private void clearTransientInput() {
        presses.clear();
        cancelSeek();
        App.removeCallbacks(findChannel);
        channelEntry = null;
        channelNumber.setLength(0);
    }

    private void appendChannelDigit(KeyEvent event) {
        if (channelNumber.length() >= MAX_CHANNEL_DIGITS) return;
        if (channelNumber.length() == 0) {
            // A lost UP from an earlier input session cannot block a new number.
            presses.entrySet().removeIf(press -> press.getKey().digit()
                    && event.getEventTime() - press.getValue().downTime() >= CHANNEL_NUMBER_TIMEOUT_MS);
        }
        channelNumber.append(getNumber(event.getKeyCode()));
        channelEntry = new Object();
        listener.onShow(channelNumber.toString());
        App.post(findChannel, CHANNEL_NUMBER_TIMEOUT_MS);
    }

    private void findChannel() {
        if (channelNumber.length() == 0) return;
        String number = channelNumber.toString();
        channelEntry = null;
        channelNumber.setLength(0);
        boolean incomplete = presses.keySet().removeIf(RemoteKey::digit);
        // A lost or still-held digit must not tune the prefix by itself.
        if (incomplete && number.length() < MAX_CHANNEL_DIGITS) listener.onShow("");
        else listener.onFind(number);
    }

    private int getNumber(int keyCode) {
        return keyCode >= KeyEvent.KEYCODE_NUMPAD_0 ? keyCode - KeyEvent.KEYCODE_NUMPAD_0 : keyCode - KeyEvent.KEYCODE_0;
    }

    public interface Listener extends SeekInput.Listener {

        boolean canHandleKeyEvent();

        void onShow(String number);

        void onFind(String number);

        void onKeyUp();

        void onKeyDown();

        void onKeyLeft();

        void onKeyRight();

        void onKeyCenter();

        void onMenu();
    }
}
