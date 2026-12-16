package com.fongmi.android.tv.ui.custom;

import android.content.Context;
import android.graphics.Rect;
import android.os.SystemClock;
import android.util.AttributeSet;
import android.view.KeyEvent;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;

import com.fongmi.android.tv.utils.KeyUtil;
import com.google.android.material.textview.MaterialTextView;

public class CustomTypeView extends MaterialTextView {

    private static final long FOCUS_SETTLE_MS = 500;
    private static final long REFRESH_COOLDOWN_MS = 3000;

    private Listener listener;
    private long nextRefreshAt;

    public CustomTypeView(@NonNull Context context) {
        super(context);
    }

    public CustomTypeView(@NonNull Context context, @Nullable AttributeSet attrs) {
        super(context, attrs);
    }

    public void setListener(Listener listener) {
        this.listener = listener;
    }

    private boolean hasEvent(KeyEvent event) {
        return isFocused() && KeyUtil.isActionDown(event) && KeyUtil.isUpKey(event)
                && event.getRepeatCount() == 0 && !event.isCanceled()
                && SystemClock.uptimeMillis() >= nextRefreshAt;
    }

    @Override
    public boolean dispatchKeyEvent(KeyEvent event) {
        if (listener != null && hasEvent(event)) return onKeyDown();
        else return super.dispatchKeyEvent(event);
    }

    private boolean onKeyDown() {
        nextRefreshAt = SystemClock.uptimeMillis() + REFRESH_COOLDOWN_MS;
        listener.onRefresh();
        return true;
    }

    @Override
    protected void onFocusChanged(boolean focused, int direction, Rect previouslyFocusedRect) {
        super.onFocusChanged(focused, direction, previouslyFocusedRect);
        // A previous focus change must not shorten this settle time or a refresh cooldown.
        if (focused) nextRefreshAt = Math.max(nextRefreshAt, SystemClock.uptimeMillis() + FOCUS_SETTLE_MS);
    }

    public interface Listener {

        void onRefresh();
    }
}
